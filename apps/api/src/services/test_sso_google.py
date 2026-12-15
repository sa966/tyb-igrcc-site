"""Google ID token verification: bad credentials are 401, not 500."""
import importlib.util
import pathlib

import pytest

# Load the real module under a private name: other test modules replace
# sys.modules["src.services.sso"] with a Mock.
try:
    _spec = importlib.util.spec_from_file_location(
        "_real_sso_google_for_tests", pathlib.Path(__file__).with_name("sso.py")
    )
    _sso = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_sso)
    GoogleAuth = _sso.GoogleAuth
except Exception:  # pragma: no cover - sso import needs firebase creds in some envs
    _sso = None
    GoogleAuth = None

pytestmark = pytest.mark.skipif(GoogleAuth is None, reason="sso module not importable here")


def _google(client_ids):
    g = GoogleAuth.__new__(GoogleAuth)
    g.client_ids = list(client_ids)
    g.request = object()
    return g


def test_google_malformed_token_is_401_even_without_client_ids():
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        _google([]).decode_token("invalid_token_string")
    assert exc.value.status_code == 401


def test_google_missing_client_ids_is_server_error():
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        _google([]).decode_token("h.p.s")
    assert exc.value.status_code == 500


def test_google_token_failing_verification_is_401(monkeypatch):
    from fastapi import HTTPException

    def _reject(token, request, audience):
        raise ValueError("Wrong signature")

    monkeypatch.setattr(_sso.id_token, "verify_oauth2_token", _reject)
    with pytest.raises(HTTPException) as exc:
        _google(["web-client", "ios-client"]).decode_token("h.p.s")
    assert exc.value.status_code == 401


def test_google_valid_token_returns_claims(monkeypatch):
    seen = []

    def _verify(token, request, audience):
        seen.append(audience)
        if audience != "ios-client":
            raise ValueError("Token has wrong audience")
        return {"sub": "123", "aud": audience}

    monkeypatch.setattr(_sso.id_token, "verify_oauth2_token", _verify)
    assert _google(["web-client", "ios-client"]).decode_token("h.p.s") == {
        "sub": "123",
        "aud": "ios-client",
    }
    assert seen == ["web-client", "ios-client"]
