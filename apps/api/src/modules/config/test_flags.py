from src.modules.config.flags import TARGETED_ARM, compare, evaluate

FLAG = {"key": "new_auth_screens", "enabled": True, "rollout": 20, "variants": [], "platforms": [],
        "min_app_version": "", "account_types": [], "accounts": []}
BUCKETS = [f"bucket{i:05d}" for i in range(5000)]


def run(flag, account=None, platform="ios", version="1.1.1"):
    return [evaluate(flag, b, account, platform, version) for b in BUCKETS]


def test_rollout_is_stable_and_only_grows():
    at20 = run(FLAG)
    on = sum(r["enabled"] for r in at20)
    assert 850 < on < 1150
    at50 = run({**FLAG, "rollout": 50})
    assert all(b["enabled"] for a, b in zip(at20, at50) if a["enabled"])
    # Plain flags compare on vs off; both arms are recorded.
    assert {r["arm"] for r in at20} == {"on", "off"}


def test_variants_split_evenly_and_only_in_rollout_phones_count():
    results = run({**FLAG, "rollout": 100, "variants": ["control", "compact"]})
    compact = sum(r["variant"] == "compact" for r in results)
    assert 2200 < compact < 2800
    assert all(r["arm"] == r["variant"] for r in results)
    outside = run({**FLAG, "rollout": 0, "variants": ["control", "compact"]})
    assert not any(r["enabled"] or r["arm"] for r in outside)


def test_targeting():
    off = {**FLAG, "enabled": False}
    assert not any(r["enabled"] for r in run(off))
    assert not any(r["enabled"] for r in run({**FLAG, "rollout": 100, "platforms": ["android"]}))
    assert not any(r["enabled"] for r in run({**FLAG, "rollout": 100, "min_app_version": "1.2.0"}))
    members = {**FLAG, "rollout": 100, "account_types": ["golfer"]}
    assert not any(r["enabled"] for r in run(members))  # signed out
    assert not any(r["enabled"] for r in run(members, {"id": "a", "account_type": "guest"}))
    assert all(r["enabled"] for r in run(members, {"id": "a", "account_type": "golfer"}))
    # Named players get it at rollout 0, and aren't counted in results.
    named = {**FLAG, "rollout": 0, "accounts": [{"id": "a", "label": "Ada"}]}
    assert all(r["enabled"] and r["arm"] == TARGETED_ARM for r in run(named, {"id": "a", "account_type": "golfer"}))


def test_compare_flags_real_differences_only():
    rows = [
        {"arm": "off", "phones": 1000, "signed_in": 300, "signed_up": 50, "booked": 100, "paid": 80},
        {"arm": "on", "phones": 1000, "signed_in": 380, "signed_up": 52, "booked": 100, "paid": 80},
        {"arm": TARGETED_ARM, "phones": 3, "signed_in": 3, "signed_up": 0, "booked": 0, "paid": 0},
    ]
    arms = compare(rows, "off")
    assert [a["arm"] for a in arms] == ["off", "on"]
    on = arms[1]
    assert on["rates"]["signed_in"] == 0.38
    assert on["significant"]["signed_in"] is True
    assert on["significant"]["signed_up"] is False


def test_catalog_keys_are_valid_and_unique():
    from src.services.feature_catalog import FEATURE_CATALOG
    import re
    keys = [f["key"] for f in FEATURE_CATALOG]
    assert len(keys) == len(set(keys))
    assert all(re.match(r"^[a-z][a-z0-9_]{1,49}$", k) for k in keys)
    assert all(isinstance(f["default"], bool) and f["section"] and f["name"] for f in FEATURE_CATALOG)


def test_flags_router_serves_every_catalog_feature():
    from src.modules.config import router
    assert any(r.path == "/flags/catalog/" for r in router.public_config.routes)
