import base64
import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from oguild.response import Error

from src import logger

# Apple Root CA - G3 (https://www.apple.com/certificateauthority/AppleRootCA-G3.cer),
# SHA-256 63343abfb89a6a03ebb57e9b3f5fa7be7c4f5c756f3017b3a8c488c3653e9179, expires 2039-04-30.
APPLE_ROOT_CA_G3_SHA256 = "63343abfb89a6a03ebb57e9b3f5fa7be7c4f5c756f3017b3a8c488c3653e9179"
_APPLE_ROOT_CA_G3_B64 = """
    MIICQzCCAcmgAwIBAgIILcX8iNLFS5UwCgYIKoZIzj0EAwMwZzEbMBkGA1UEAwwSQXBwbGUgUm9v
    dCBDQSAtIEczMSYwJAYDVQQLDB1BcHBsZSBDZXJ0aWZpY2F0aW9uIEF1dGhvcml0eTETMBEGA1UE
    CgwKQXBwbGUgSW5jLjELMAkGA1UEBhMCVVMwHhcNMTQwNDMwMTgxOTA2WhcNMzkwNDMwMTgxOTA2
    WjBnMRswGQYDVQQDDBJBcHBsZSBSb290IENBIC0gRzMxJjAkBgNVBAsMHUFwcGxlIENlcnRpZmlj
    YXRpb24gQXV0aG9yaXR5MRMwEQYDVQQKDApBcHBsZSBJbmMuMQswCQYDVQQGEwJVUzB2MBAGByqG
    SM49AgEGBSuBBAAiA2IABJjpLz1AcqTtkyJygRMc3RCV8cWjTnHcFBbZDuWmBSp3ZHtfTjjTuxxE
    tX/1H7YyYl3J6YRbTzBPEVoA/VhYDKX1DyxNB0cTddqXl5dvMVztK517IDvYuVTZXpmkOlEKMaNC
    MEAwHQYDVR0OBBYEFLuw3qFYM4iapIqZ3r6966/ayySrMA8GA1UdEwEB/wQFMAMBAf8wDgYDVR0P
    AQH/BAQDAgEGMAoGCCqGSM49BAMDA2gAMGUCMQCD6cHEFl4aXTQY2e3v9GwOAEZLuN+yRhHFD/3m
    eoyhpmvOwgPUnPWTxnS4at+qIxUCMG1mihDK1A3UT82NQz60imOlM27jbdoXt2QfyFMm+YhidDkL
    F1vLUagM6BgD56KyKA==
"""
# Apple marks the App Store signing leaf and its WWDR intermediate with these.
_APP_STORE_LEAF_OID = x509.ObjectIdentifier("1.2.840.113635.100.6.11.1")
_APPLE_INTERMEDIATE_OID = x509.ObjectIdentifier("1.2.840.113635.100.6.2.1")


def _pinned_apple_root() -> x509.Certificate:
    cert = x509.load_der_x509_certificate(base64.b64decode(_APPLE_ROOT_CA_G3_B64))
    if cert.fingerprint(hashes.SHA256()).hex() != APPLE_ROOT_CA_G3_SHA256:
        raise RuntimeError("Pinned Apple root certificate does not match its fingerprint")
    return cert


def _b64url_decode(value: str) -> bytes:
    value += "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value.encode("utf-8"))


def _decode_jws_unverified(token: str) -> Dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Invalid JWS format")
        header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
        payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        return {"header": header, "payload": payload, "signing_input": ".".join(parts[:2]).encode("utf-8"), "signature": _b64url_decode(parts[2])}
    except Exception as exc:
        raise Error(f"Invalid signed payload: {exc}", 400)


class AppleNotificationVerifier:
    """Verifies App Store Server Notification JWS: the x5c chain must lead to
    the pinned Apple root, and the leaf must have signed the payload."""

    def __init__(self, root: Optional[x509.Certificate] = None):
        self.root = root or _pinned_apple_root()

    def verify_and_decode(self, signed_payload: str) -> Dict[str, Any]:
        decoded = _decode_jws_unverified(signed_payload)
        header = decoded["header"]
        try:
            x5c = header.get("x5c") or []
            if len(x5c) < 2:
                raise ValueError("certificate chain (x5c) must hold the leaf and intermediate")
            certs = [x509.load_der_x509_certificate(base64.b64decode(c)) for c in x5c]
            # A root sent in the chain must be ours; the chain is anchored on the pinned one either way.
            if len(certs) > 2 and certs[2].fingerprint(hashes.SHA256()) != self.root.fingerprint(hashes.SHA256()):
                raise ValueError("chain does not end at the Apple root")
            leaf, intermediate = certs[0], certs[1]
            chain = [leaf, intermediate, self.root]
            now = datetime.now(timezone.utc)
            for cert in chain:
                if not (cert.not_valid_before_utc <= now <= cert.not_valid_after_utc):
                    raise ValueError(f"certificate {cert.subject.rfc4514_string()} is outside its validity period")
            for cert, issuer in zip(chain, chain[1:]):
                if cert.issuer != issuer.subject:
                    raise ValueError("certificate chain is out of order")
                self._verify_cert_signature(cert, issuer.public_key())
            leaf.extensions.get_extension_for_oid(_APP_STORE_LEAF_OID)
            intermediate.extensions.get_extension_for_oid(_APPLE_INTERMEDIATE_OID)
            self._verify_jws_signature(
                decoded["signing_input"],
                decoded["signature"],
                leaf.public_key(),
                header.get("alg"),
            )
        except Exception as exc:
            logger.warning(f"Rejected Apple signed payload: {exc}")
            raise Error("Apple signed payload failed verification", 400)
        return decoded["payload"]

    def _verify_cert_signature(self, cert: x509.Certificate, issuer_public_key: Any) -> None:
        if isinstance(issuer_public_key, rsa.RSAPublicKey):
            issuer_public_key.verify(
                cert.signature,
                cert.tbs_certificate_bytes,
                padding.PKCS1v15(),
                cert.signature_hash_algorithm,
            )
            return
        if isinstance(issuer_public_key, ec.EllipticCurvePublicKey):
            issuer_public_key.verify(
                cert.signature,
                cert.tbs_certificate_bytes,
                ec.ECDSA(cert.signature_hash_algorithm),
            )
            return
        raise ValueError("unsupported certificate key algorithm")

    def _verify_jws_signature(
        self,
        signing_input: bytes,
        signature: bytes,
        public_key: Any,
        algorithm: Optional[str],
    ) -> None:
        if algorithm != "ES256":
            raise ValueError(f"unsupported JWS algorithm: {algorithm}")
        if not isinstance(public_key, ec.EllipticCurvePublicKey):
            raise ValueError("JWS key is not an EC key")
        # JWS ES256 signatures are raw r||s (32 bytes each); cryptography wants DER.
        if len(signature) != 64:
            raise ValueError("ES256 signature must be 64 bytes")
        der = encode_dss_signature(
            int.from_bytes(signature[:32], "big"), int.from_bytes(signature[32:], "big")
        )
        public_key.verify(der, signing_input, ec.ECDSA(hashes.SHA256()))


def iso_ms_to_datetime(value: Optional[Any]) -> Optional[datetime]:
    if value in (None, ""):
        return None
    try:
        ms_int = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(ms_int / 1000, tz=timezone.utc)
