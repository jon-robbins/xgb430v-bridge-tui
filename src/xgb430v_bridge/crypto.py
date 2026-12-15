"""TP-Link Aginet GDPR transport cryptography (AES-128-CBC + raw 512-bit RSA).

Implements the exact wire specification used by the TP-Link XGB430v Pro web UI
(`tpEncrypt.js` and `encrypt.js`):
  - Session AES key & IV: 16 ASCII digit characters each (UTF-8 bytes, not hex).
  - Credential hash: lowercase hex MD5 of raw `username + password`.
  - Payload encryption: AES-128-CBC with PKCS#7 padding, standard Base64 output.
  - Signature encryption: 512-bit RSA with `nopadding` (64-byte chunks right-padded
    with 0x00 bytes, raw modular exponentiation, 128 lowercase hex chars per chunk).
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

AES_BLOCK_SIZE = 16
RSA_BITS = 512
RSA_CHUNK_BYTES = RSA_BITS // 8  # 64 bytes
RSA_CHUNK_HEX = RSA_BITS // 4    # 128 hex chars


def rsa_encrypt_nopadding(plaintext: str, modulus_hex: str, exponent_hex: str) -> str:
    """Encrypt an ASCII/UTF-8 string with raw 512-bit RSA nopadding (tpEncrypt flag=0)."""
    n = int(modulus_hex, 16)
    e = int(exponent_hex, 16)
    raw = plaintext.encode("utf-8")
    if not raw:
        raw = b"\x00"
    chunks: list[str] = []
    for offset in range(0, len(raw), RSA_CHUNK_BYTES):
        chunk = raw[offset : offset + RSA_CHUNK_BYTES].ljust(RSA_CHUNK_BYTES, b"\x00")
        m = int.from_bytes(chunk, "big")
        c = pow(m, e, n)
        chunks.append(f"{c:0{RSA_CHUNK_HEX}x}")
    return "".join(chunks)


def md5_hex(text: str) -> str:
    """Return 32-char lowercase hex MD5 digest of UTF-8 text."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def generate_ascii_16() -> str:
    """Generate a 16-character ASCII digit string matching tpEncrypt.js constraints."""
    ms = str(int(time.time() * 1000))
    suffix = "".join(str(secrets.randbelow(10)) for _ in range(16))
    return (ms + suffix)[:16]


@dataclass
class EncryptedPayload:
    sign: str
    data: str

    def to_wire(self) -> str:
        return f"sign={self.sign}\r\ndata={self.data}\r\n"


class GdprEncryptor:
    """Stateful session encryptor mirroring `$.encrypt.encryptManager` in tpEncrypt.js."""

    def __init__(
        self,
        key: str | None = None,
        iv: str | None = None,
    ) -> None:
        self.key: str = key if key is not None else generate_ascii_16()
        self.iv: str = iv if iv is not None else generate_ascii_16()
        if len(self.key.encode("utf-8")) != AES_BLOCK_SIZE:
            raise ValueError("AES key must be exactly 16 UTF-8 bytes")
        if len(self.iv.encode("utf-8")) != AES_BLOCK_SIZE:
            raise ValueError("AES IV must be exactly 16 UTF-8 bytes")
        self.nn: str = ""
        self.ee: str = ""
        self.seq: int = 0
        self.hash_hex: str = ""

    @property
    def key_bytes(self) -> bytes:
        return self.key.encode("utf-8")

    @property
    def iv_bytes(self) -> bytes:
        return self.iv.encode("utf-8")

    def set_rsa_key(self, nn: str, ee: str) -> None:
        self.nn = nn.strip()
        self.ee = ee.strip()

    def set_seq(self, seq: int | str) -> None:
        self.seq = int(str(seq).strip())

    def set_hash(self, username: str, password: str) -> None:
        self.hash_hex = md5_hex(f"{username}{password}")

    def aes_encrypt_raw(self, plaintext: str) -> str:
        cipher = AES.new(self.key_bytes, AES.MODE_CBC, self.iv_bytes)
        ct = cipher.encrypt(pad(plaintext.encode("utf-8"), AES_BLOCK_SIZE))
        return base64.b64encode(ct).decode("ascii")

    def aes_decrypt_raw(self, b64_ciphertext: str) -> str:
        cleaned = b64_ciphertext.strip()
        if not cleaned:
            return ""
        ct = base64.b64decode(cleaned)
        cipher = AES.new(self.key_bytes, AES.MODE_CBC, self.iv_bytes)
        pt = unpad(cipher.decrypt(ct), AES_BLOCK_SIZE)
        # Some TR-181 objects (e.g. DEV2_SYS_CFG) contain raw 0xFF flash bytes in unused fields.
        return pt.decode("utf-8", errors="replace")

    def build_signature_plain(self, b64_data_len: int, is_login: bool) -> str:
        seq_val = self.seq + b64_data_len
        if is_login:
            return f"key={self.key}&iv={self.iv}&h={self.hash_hex}&s={seq_val}"
        return f"h={self.hash_hex}&s={seq_val}"

    def encrypt_request(self, plaintext: str, *, is_login: bool = False) -> EncryptedPayload:
        if not self.nn or not self.ee:
            raise RuntimeError("RSA public key (nn/ee) not set")
        if not self.hash_hex:
            raise RuntimeError("Credential hash not set")
        b64_data = self.aes_encrypt_raw(plaintext)
        sig_plain = self.build_signature_plain(len(b64_data), is_login=is_login)
        sign_hex = rsa_encrypt_nopadding(sig_plain, self.nn, self.ee)
        return EncryptedPayload(sign=sign_hex, data=b64_data)
