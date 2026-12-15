import base64
import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import NameOID
from fastapi import HTTPException

from src.services.apple_notifications import (
    AppleNotificationVerifier,
    _APP_STORE_LEAF_OID,
    _APPLE_INTERMEDIATE_OID,
)


def _cert(name, key, issuer_name, issuer_key, *, ca, oid=None):
    now = datetime.now(timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer_name)]))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=30))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
    )
    if oid is not None:
        builder = builder.add_extension(x509.UnrecognizedExtension(oid, b"\x05\x00"), critical=False)
    return builder.sign(issuer_key, hashes.SHA256())


def _chain(leaf_oid=_APP_STORE_LEAF_OID):
    root_key, inter_key, leaf_key = (ec.generate_private_key(ec.SECP256R1()) for _ in range(3))
    root = _cert("Test Root", root_key, "Test Root", root_key, ca=True)
    inter = _cert("Test WWDR", inter_key, "Test Root", root_key, ca=True, oid=_APPLE_INTERMEDIATE_OID)
    leaf = _cert("Test Leaf", leaf_key, "Test WWDR", inter_key, ca=False, oid=leaf_oid)
    return root, inter, leaf, leaf_key


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _jws(payload, certs, key, *, raw=True):
    header = {"alg": "ES256", "x5c": [base64.b64encode(c.public_bytes(Encoding.DER)).decode() for c in certs]}
    signing_input = f"{_b64url(json.dumps(header).encode())}.{_b64url(json.dumps(payload).encode())}"
    der = key.sign(signing_input.encode(), ec.ECDSA(hashes.SHA256()))
    if raw:
        r, s = decode_dss_signature(der)
        sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    else:
        sig = der
    return f"{signing_input}.{_b64url(sig)}"


def test_valid_chain_to_pinned_root_with_raw_signature_passes():
    root, inter, leaf, key = _chain()
    token = _jws({"notificationType": "DID_RENEW"}, [leaf, inter, root], key)
    assert AppleNotificationVerifier(root=root).verify_and_decode(token) == {"notificationType": "DID_RENEW"}


def test_self_signed_chain_is_rejected_by_the_real_apple_pin():
    root, inter, leaf, key = _chain()
    token = _jws({"notificationType": "REFUND"}, [leaf, inter, root], key)
    with pytest.raises(HTTPException):
        AppleNotificationVerifier().verify_and_decode(token)


def test_tampered_payload_is_rejected():
    root, inter, leaf, key = _chain()
    header, _, sig = _jws({"type": "DID_RENEW"}, [leaf, inter, root], key).split(".")
    forged = f"{header}.{_b64url(json.dumps({'type': 'REFUND'}).encode())}.{sig}"
    with pytest.raises(HTTPException):
        AppleNotificationVerifier(root=root).verify_and_decode(forged)


def test_der_signature_and_missing_leaf_oid_are_rejected():
    root, inter, leaf, key = _chain()
    with pytest.raises(HTTPException):
        AppleNotificationVerifier(root=root).verify_and_decode(_jws({}, [leaf, inter, root], key, raw=False))
    root, inter, leaf, key = _chain(leaf_oid=None)
    with pytest.raises(HTTPException):
        AppleNotificationVerifier(root=root).verify_and_decode(_jws({}, [leaf, inter, root], key))


def test_chain_signed_by_another_root_is_rejected():
    root, inter, leaf, key = _chain()
    other_root, *_ = _chain()
    with pytest.raises(HTTPException):
        AppleNotificationVerifier(root=other_root).verify_and_decode(_jws({}, [leaf, inter], key))
