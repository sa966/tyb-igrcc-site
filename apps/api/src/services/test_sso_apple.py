"""Apple ID token verification must always pin the audience."""
import pytest

import importlib.util
import pathlib

# Load the real module under a private name: other test modules replace
# sys.modules["src.services.sso"] with a Mock.
try:
    _spec = importlib.util.spec_from_file_location(
        "_real_sso_for_tests", pathlib.Path(__file__).with_name("sso.py")
    )
    _sso = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_sso)
    AppleAuth = _sso.AppleAuth
except Exception:  # pragma: no cover - sso import needs firebase creds in some envs
    _sso = None
    AppleAuth = None


@pytest.mark.skipif(AppleAuth is None, reason="sso module not importable here")
def test_apple_decode_fails_closed_without_client_ids(monkeypatch):
    from fastapi import HTTPException

    a = AppleAuth.__new__(AppleAuth)
    a.client_ids = []
    monkeypatch.setattr(
        _sso.jwt, "get_unverified_header", lambda t: {"kid": "k1"}
    )
    with pytest.raises(HTTPException) as exc:
        a.decode_token("header.payload.sig")
    assert exc.value.status_code == 500


@pytest.mark.skipif(AppleAuth is None, reason="sso module not importable here")
def test_apple_decode_passes_audience_and_issuer(monkeypatch):
    a = AppleAuth.__new__(AppleAuth)
    a.client_ids = ["com.tybigcc.aiq"]
    monkeypatch.setattr(_sso.jwt, "get_unverified_header", lambda t: {"kid": "k1"})
    monkeypatch.setattr(a, "_get_signing_key", lambda kid: {"kid": kid})
    seen = {}

    def fake_decode(token, key, algorithms, audience, issuer, **kw):
        seen.update(audience=audience, issuer=issuer, options=kw.get("options"))
        return {"sub": "x"}

    monkeypatch.setattr(_sso.jwt, "decode", fake_decode)
    assert a.decode_token("t") == {"sub": "x"}
    assert seen["audience"] == "com.tybigcc.aiq"
    assert seen["issuer"] == "https://appleid.apple.com"
    assert not seen["options"]  # audience verification not disabled
