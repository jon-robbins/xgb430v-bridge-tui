"""Unit tests for DES-ECB backup decryption, TP-Link LZSS, and credential extraction."""

from __future__ import annotations

import hashlib
import struct

from Crypto.Cipher import DES

from xgb430v_bridge.backup import (
    BACKUP_KEY,
    build_backup_url,
    decrypt_backup,
    extract_credentials,
    lzss_decompress,
)

SAMPLE_XML = """<?xml version="1.0"?>
<DslCpeConfig>
  <Users>
    <User instance=1>
      <Username val="admin" />
      <Password val="Admin&amp;Pass1" />
    </User>
    <User instance=2>
      <Username val="user" />
      <Password val="UserPass2" />
    </User>
  </Users>
  <PPP>
    <Interface instance=1>
      <Username val="123456@digi" />
      <Password val="PppSecret9" />
    </Interface>
  </PPP>
  <SIP>
    <AuthUsername val="+34910000000" />
    <AuthPassword val="SipSecret8" />
  </SIP>
  <X_TP_GponAuth>
    <SN val="TPLG12345678" />
    <Password val="" />
  </X_TP_GponAuth>
</DslCpeConfig>
"""


def _encrypt_backup_payload(payload: bytes) -> bytes:
    md5 = hashlib.md5(payload).digest()
    raw = md5 + payload
    rem = len(raw) % 8
    if rem:
        raw += b"\x00" * (8 - rem)
    return DES.new(BACKUP_KEY, DES.MODE_ECB).encrypt(raw)


def _encode_literal_only_lzss(xml_bytes: bytes, *, big_endian: bool = True) -> bytes:
    """Encode a valid TP-Link LZSS stream using literal (0-bit) tokens."""
    fmt = ">I" if big_endian else "<I"
    out = bytearray(struct.pack(fmt, len(xml_bytes)))
    out.append(xml_bytes[0])
    # Every 16 literal bytes take a 16-bit 0x0000 flag word
    i = 1
    while i < len(xml_bytes):
        out.extend(b"\x00\x00")
        chunk = xml_bytes[i : i + 16]
        out.extend(chunk)
        i += len(chunk)
    return bytes(out)


def test_decrypt_plain_xml_backup_and_extract_credentials() -> None:
    encrypted = _encrypt_backup_payload(SAMPLE_XML.encode("utf-8"))
    xml = decrypt_backup(encrypted)
    assert "<DslCpeConfig>" in xml

    creds = extract_credentials(xml)
    assert creds.admin_password() == "Admin&Pass1"
    assert len(creds.accounts) == 2
    assert creds.pppoe[0].username == "123456@digi"
    assert creds.pppoe[0].password == "PppSecret9"
    assert creds.sip[0].username == "+34910000000"
    assert creds.sip[0].password == "SipSecret8"
    assert creds.gpon_sn == "TPLG12345678"


def test_decrypt_lzss_backup_both_endiannesses() -> None:
    xml_bytes = SAMPLE_XML.encode("utf-8")
    for be in (True, False):
        compressed = _encode_literal_only_lzss(xml_bytes, big_endian=be)
        assert lzss_decompress(compressed) == xml_bytes
        encrypted = _encrypt_backup_payload(compressed)
        assert decrypt_backup(encrypted) == SAMPLE_XML


def test_build_backup_url_matches_xgb430v_pro() -> None:
    url = build_backup_url(
        dev_info={
            "modelName": "XGB430v Pro",
            "X_TP_DevModelVersion": "1.0",
            "X_TP_BuildDate": "250808",
            "X_TP_BuildTime": "72518",
        },
        sys_cfg={"signStatus": "0"},
        oid_flags={
            "INCLUDE_DIGITAL_SIGNATURE": "0",
            "INCLUDE_BOOT_AGINETCONFIG": "1",
            "INCLUDE_BOOT_AGINETCONFIG_PLATFORM": "agc3000",
            "INCLUDE_BOOT_AGINETCONFIG_CONFIGKEY": "0616049665",
        },
    )
    assert url == "/cgi/XGB430vProV125080872518n_agc3000_0616049665_backupcfg.bin"
