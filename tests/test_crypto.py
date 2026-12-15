"""Unit tests for TP-Link GDPR AES-128-CBC + 512-bit raw RSA nopadding crypto."""

from __future__ import annotations

from Crypto.Util.number import getPrime

from xgb430v_bridge.crypto import GdprEncryptor, md5_hex, rsa_encrypt_nopadding


def _gen_test_rsa_512() -> tuple[int, int, int]:
    """Generate a 512-bit RSA (n, e, d) keypair for testing TP-Link's 512-bit RSA."""
    e = 65537
    while True:
        p = getPrime(256)
        q = getPrime(256)
        if p == q:
            continue
        n = p * q
        if n.bit_length() != 512:
            continue
        phi = (p - 1) * (q - 1)
        if phi % e != 0:
            d = pow(e, -1, phi)
            return n, e, d


def test_md5_hex_matches_rfc1321() -> None:
    assert md5_hex("admin123456") == "a66abb5684c45962d887564f08346e8d"


def test_rsa_nopadding_roundtrip_two_chunks() -> None:
    n, e, d = _gen_test_rsa_512()
    nn = f"{n:0128x}"
    ee = f"{e:06x}"
    msg = "key=1234567890123456&iv=6543210987654321&h=a66abb5684c45962d887564f08346e8d&s=514802000"
    assert len(msg) > 64

    ct_hex = rsa_encrypt_nopadding(msg, nn, ee)
    assert len(ct_hex) == 256  # 2 x 128 hex chars

    recovered = bytearray()
    for i in range(0, len(ct_hex), 128):
        c = int(ct_hex[i : i + 128], 16)
        m = pow(c, d, n)
        recovered.extend(m.to_bytes(64, "big"))
    assert recovered.rstrip(b"\x00").decode("ascii") == msg


def test_gdpr_encryptor_aes_roundtrip_and_signature_lengths() -> None:
    n, e, _ = _gen_test_rsa_512()
    enc = GdprEncryptor(key="1234567890123456", iv="6543210987654321")
    enc.set_rsa_key(f"{n:0128x}", f"{e:06x}")
    enc.set_seq("514801882")
    enc.set_hash("admin", "secret")

    plaintext = '{"data":{"stack":"0,0,0,0,0,0"},"operation":"go","oid":"DEV2_DEV_INFO"}\r\n'
    login_pkt = enc.encrypt_request(plaintext, is_login=True)
    normal_pkt = enc.encrypt_request(plaintext, is_login=False)

    assert len(login_pkt.sign) == 256
    assert len(normal_pkt.sign) == 128
    assert enc.aes_decrypt_raw(login_pkt.data) == plaintext
    assert enc.aes_decrypt_raw(normal_pkt.data) == plaintext

    wire = normal_pkt.to_wire()
    assert wire.startswith("sign=")
    assert "\r\ndata=" in wire
    assert wire.endswith("\r\n")

    expected_s = 514801882 + len(normal_pkt.data)
    sig_plain = enc.build_signature_plain(len(normal_pkt.data), is_login=False)
    assert sig_plain.endswith(f"&s={expected_s}")


def test_aes_decrypt_tolerates_raw_flash_0xff_bytes() -> None:
    import base64

    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad

    enc = GdprEncryptor(key="1234567890123456", iv="6543210987654321")
    raw = b'{"success":true,"data":{"signStatus":"0","pad":"\xff\xff"}}'
    ct = AES.new(enc.key_bytes, AES.MODE_CBC, enc.iv_bytes).encrypt(pad(raw, 16))
    decoded = enc.aes_decrypt_raw(base64.b64encode(ct).decode("ascii"))
    assert '"signStatus":"0"' in decoded
    assert "\ufffd" in decoded
