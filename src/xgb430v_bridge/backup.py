"""TP-Link XGB430v Pro backup download, DES-ECB + LZSS decryption, and credential parser."""

from __future__ import annotations

import hashlib
import html
import re
import struct
from dataclasses import dataclass, field
from typing import Any

from Crypto.Cipher import DES

# Key: 748da50bf93e2dcf XOR ASCII "40981e01" (hex of DIGI XGB430v Pro ProductID 1083710977)
_BASE_KEY = bytes([0x74, 0x8D, 0xA5, 0x0B, 0xF9, 0x3E, 0x2D, 0xCF])
DEFAULT_PRODUCT_HEX = "40981e01"
MAX_XML_BYTES = 4 * 1024 * 1024


def derive_backup_key(product_hex: str = DEFAULT_PRODUCT_HEX) -> bytes:
    """Derive the 8-byte DES-ECB backup key for a given 8-char product ID hex string."""
    prod = product_hex.encode("ascii")
    if len(prod) != 8:
        raise ValueError("product_hex must be 8 ASCII characters")
    return bytes(a ^ b for a, b in zip(_BASE_KEY, prod, strict=True))


BACKUP_KEY = derive_backup_key(DEFAULT_PRODUCT_HEX)


class BackupError(RuntimeError):
    """Raised when a backup file cannot be decrypted or decompressed."""


def _is_xml_header(data: bytes) -> bool:
    head = data[:32].lstrip()
    return head.startswith((b"<?xml", b"<DslCpeConfig"))


def lzss_decompress(src: bytes) -> bytes:
    """Decompress TP-Link's variable-length-coded LZSS backup payload."""
    if len(src) < 5:
        raise BackupError("LZSS stream truncated (< 5 bytes)")

    be_size = struct.unpack(">I", src[:4])[0]
    le_size = struct.unpack("<I", src[:4])[0]
    candidate_sizes: list[int] = []
    for sz in (be_size, le_size):
        if 1 <= sz <= MAX_XML_BYTES and sz not in candidate_sizes:
            candidate_sizes.append(sz)
    if not candidate_sizes:
        raise BackupError("LZSS invalid uncompressed size header")

    src_len = len(src)
    valid_outputs: list[bytes] = []
    for target_size in candidate_sizes:
        try:
            pos = 5
            flag_word = 0
            bits_left = 0
            out = bytearray([src[4]])

            def take() -> int:
                nonlocal pos
                if pos >= src_len:
                    raise ValueError("EOF")
                b = src[pos]
                pos += 1
                return b

            def bit() -> int:
                nonlocal flag_word, bits_left
                if bits_left == 0:
                    flag_word = take() | (take() << 8)
                    bits_left = 16
                bits_left -= 1
                return (flag_word >> bits_left) & 1

            def variable() -> int:
                v = 1
                for _ in range(24):
                    v = (v << 1) | bit()
                    if bit() == 0:
                        return v
                raise ValueError("variable overflow")

            while len(out) < target_size:
                if bit():
                    count = variable() + 2
                    distance = ((variable() - 2) << 8) + take() + 1
                    if distance <= 0 or distance > len(out) or count > target_size - len(out):
                        raise ValueError("invalid back-reference")
                    for _ in range(count):
                        out.append(out[-distance])
                else:
                    out.append(take())

            rem = src[pos:]
            if len(rem) > 7 or any(b != 0 for b in rem):
                raise ValueError("unexpected trailing non-zero bytes")
            raw_out = bytes(out)
            if not _is_xml_header(raw_out):
                raise ValueError("decompressed bytes do not start with XML")
            valid_outputs.append(raw_out)
        except ValueError:
            continue

    if len(valid_outputs) != 1:
        raise BackupError("LZSS decompression failed (corrupt or unsupported stream)")
    return valid_outputs[0]


def decrypt_backup(raw_bytes: bytes, key: bytes = BACKUP_KEY) -> str:
    """Decrypt a DIGI XGB430v Pro `_backupcfg.bin` into plain UTF-8 XML."""
    if len(raw_bytes) < 24 or len(raw_bytes) % 8 != 0:
        raise BackupError("Invalid DES-ECB backup length (must be >= 24 bytes and multiple of 8)")

    cipher = DES.new(key, DES.MODE_ECB)
    plain = cipher.decrypt(raw_bytes)
    expected_md5 = plain[:16].hex()

    for pad_len in range(8):
        if pad_len and any(b != 0 for b in plain[-pad_len:]):
            continue
        candidate = plain[16 : len(plain) - pad_len] if pad_len else plain[16:]
        if hashlib.md5(candidate).hexdigest() != expected_md5:
            continue
        if _is_xml_header(candidate):
            return candidate.decode("utf-8", errors="replace")
        return lzss_decompress(candidate).decode("utf-8", errors="replace")

    raise BackupError("Backup MD5 mismatch (wrong product key or corrupted file)")


@dataclass
class CredentialEntry:
    kind: str
    username: str
    password: str


@dataclass
class BackupCredentials:
    accounts: list[CredentialEntry] = field(default_factory=list)
    pppoe: list[CredentialEntry] = field(default_factory=list)
    sip: list[CredentialEntry] = field(default_factory=list)
    gpon_sn: str = ""
    gpon_password: str = ""

    def admin_password(self) -> str | None:
        for entry in self.accounts:
            if entry.username.lower() == "admin" and entry.password:
                return entry.password
        return None


def _extract_val(tag: str, block: str) -> str:
    m = re.search(rf"<{tag}\s+val=(?:\"([\s\S]*?)\"|([^\s<>]*))\s*/>", block)
    if not m:
        return ""
    raw = m.group(1) if m.group(1) is not None else m.group(2)
    return html.unescape(raw)


def extract_credentials(xml_text: str) -> BackupCredentials:
    """Parse admin/user accounts, PPPoE, SIP, and GPON auth from decrypted backup XML."""
    creds = BackupCredentials()

    users_match = re.search(r"<Users>[\s\S]*?</Users>", xml_text)
    if users_match:
        for block in re.findall(r"<User\s+instance=\d+[^>]*>[\s\S]*?</User>", users_match.group(0)):
            user = _extract_val("Username", block)
            pwd = _extract_val("Password", block)
            if user or pwd:
                creds.accounts.append(CredentialEntry("Account", user, pwd))

    ppp_match = re.search(r"<PPP>[\s\S]*?</PPP>", xml_text)
    if ppp_match:
        for block in re.findall(
            r"<Interface\s+instance=\d+[^>]*>[\s\S]*?</Interface>", ppp_match.group(0)
        ):
            user = _extract_val("Username", block)
            pwd = _extract_val("Password", block)
            if user or pwd:
                creds.pppoe.append(CredentialEntry("PPPoE", user, pwd))

    for match in re.finditer(r"<WANPPPConnection[^>]*>([\s\S]*?)</WANPPPConnection>", xml_text):
        block = match.group(1)
        user = _extract_val("Username", block)
        pwd = _extract_val("Password", block)
        if (user or pwd) and not any(
            e.username == user and e.password == pwd for e in creds.pppoe
        ):
            creds.pppoe.append(CredentialEntry("PPPoE", user, pwd))

    for match in re.finditer(r"<SIP[^>]*>([\s\S]*?)</SIP>", xml_text):
        block = match.group(1)
        user = _extract_val("AuthUsername", block) or _extract_val("Username", block)
        pwd = _extract_val("AuthPassword", block) or _extract_val("Password", block)
        if user or pwd:
            creds.sip.append(CredentialEntry("SIP", user, pwd))

    creds.gpon_sn = (
        _extract_val("X_TP_GPONSN", xml_text)
        or _extract_val("SerialNumber", xml_text)
        or _extract_val("GPONSN", xml_text)
    )
    creds.gpon_password = (
        _extract_val("X_TP_GPONPassword", xml_text) or _extract_val("Password", xml_text)
        if "<X_TP_GponAuth" in xml_text
        else ""
    )
    gpon_block = re.search(r"<X_TP_GponAuth[^>]*>[\s\S]*?</X_TP_GponAuth>", xml_text)
    if gpon_block:
        creds.gpon_sn = _extract_val("SN", gpon_block.group(0)) or creds.gpon_sn
        creds.gpon_password = _extract_val("Password", gpon_block.group(0))

    return creds


def build_backup_url(
    dev_info: dict[str, Any],
    sys_cfg: dict[str, Any] | None = None,
    oid_flags: dict[str, str] | None = None,
) -> str:
    """Build the router's `/cgi/..._backupcfg.bin` download path."""
    flags = oid_flags or {}
    model = re.sub(r"\s+", "", str(dev_info.get("modelName", "XGB430vPro")))
    ver = str(dev_info.get("X_TP_DevModelVersion", "1.0"))
    major = ver.split(".", 1)[0] if "." in ver else ver
    build_date = str(dev_info.get("X_TP_BuildDate", ""))
    build_time = str(dev_info.get("X_TP_BuildTime", ""))

    sign = "n"
    if (
        flags.get("INCLUDE_DIGITAL_SIGNATURE") == "1"
        and sys_cfg
        and str(sys_cfg.get("signStatus", "0")) != "0"
    ):
        sign = "s"

    aginet_suffix = ""
    if flags.get("INCLUDE_BOOT_AGINETCONFIG", "1") == "1":
        platform = flags.get("INCLUDE_BOOT_AGINETCONFIG_PLATFORM", "agc3000")
        cfg_key = flags.get("INCLUDE_BOOT_AGINETCONFIG_CONFIGKEY", "0616049665")
        if platform and cfg_key:
            aginet_suffix = f"_{platform}_{cfg_key}"

    return f"/cgi/{model}V{major}{build_date}{build_time}{sign}{aginet_suffix}_backupcfg.bin"
