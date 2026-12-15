import os
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Request
from oguild.logs import logger
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.access import VIEW, require_access
from src.core.optional_auth import signed_in_account_id
from src.services.settings_service import settings_service
from src.utils.serializer import serialize_request, serialize_response

from src.services.feature_catalog import FEATURE_CATALOG
from .flags import BUCKET_ID, FlagRepository, compare, evaluate

public_config = APIRouter()


def _first_client_id(env_value: str) -> str:
    for client_id in (env_value or "").split(","):
        client_id = client_id.strip()
        if client_id:
            return client_id
    return ""


@public_config.get("/public/")
async def get_public_config() -> Dict:
    """
    Publishable app configuration for mobile/web clients. No authentication.
    Only exposes public (publishable) keys — never secret keys.
    """
    try:
        app_update = await settings_service.get_app_update_settings()
    except Exception as e:
        # Never let a settings lookup take down app config for everyone.
        logger.error(f"Failed to load app update settings: {e}")
        app_update = None
    try:
        from src.modules.legal.service import legal_urls

        legal = await legal_urls()
    except Exception as e:
        logger.error(f"Failed to build legal page URLs: {e}")
        legal = {"privacy": "", "terms": "", "club_rules": "", "delete_account": ""}
    try:
        support = await settings_service.get_support_contacts()
    except Exception as e:
        logger.error(f"Failed to load support contact settings: {e}")
        support = {"email": "", "phone": "", "whatsapp": ""}
    try:
        h = await settings_service.get_handicap_settings()
        course = {
            "course_rating": h.get("course_rating", 68.0),
            "slope_rating": h.get("slope_rating", 118),
            "par": h.get("course_par", 72),
        }
    except Exception as e:
        logger.error(f"Failed to load course settings: {e}")
        course = {"course_rating": 68.0, "slope_rating": 118, "par": 72}
    return Ok(
        data={
            # Course rating / slope / par, for showing course handicaps.
            "course": course,
            "paystack_public_key": os.getenv("PAYSTACK_PUBLIC_KEY", ""),
            "google": {
                "web_client_id": os.getenv("GOOGLE_WEB_CLIENT_ID", ""),
                "android_client_id": os.getenv("GOOGLE_ANDROID_CLIENT_ID", ""),
                "ios_client_id": os.getenv("GOOGLE_IOS_CLIENT_ID", ""),
            },
            "apple_client_id": _first_client_id(os.getenv("APPLE_CLIENT_IDS", "")),
            "app_name": os.getenv("APP_NAME", "TYB Golf"),
            # Club contact details (System Settings -> Support); "" when unset.
            "support_email": support["email"],
            "support_phone": support["phone"],
            "support_whatsapp": support["whatsapp"],
            "website_link": os.getenv("WEBSITE_LINK", ""),
            "app_update": app_update,
            # Public website pages the app links to (Settings, sign-up consent).
            "privacy_url": legal["privacy"],
            "terms_url": legal["terms"],
            "club_rules_url": legal["club_rules"],
            "delete_account_url": legal["delete_account"],
        }
    )


@public_config.get("/flags/")
async def get_feature_flags(request: Request, db: Database = Depends(get_db)) -> Dict:
    """This phone's features: {key: {enabled, variant}} for every feature in
    the catalog (its default when nobody has configured it). `bucket` is the
    install's random id; `platform` and `app_version` feed the flag's
    platform / minimum-version rules."""
    params = request.query_params
    bucket_id = str(params.get("bucket") or "").strip().lower()
    if not BUCKET_ID.match(bucket_id):
        raise Error("bucket must be 8-64 lowercase letters or digits", 400)
    platform = str(params.get("platform") or "").strip().lower()
    app_version = str(params.get("app_version") or "").strip()

    repo = FlagRepository(db)
    account = await repo.touch_device(bucket_id, signed_in_account_id(request), platform, app_version)
    configured = {f["key"]: f for f in await settings_service.get_feature_flags()}
    flags, arms = {}, {}
    for feature in FEATURE_CATALOG:
        key = feature["key"]
        flag = configured.get(key)
        if not flag:
            flags[key] = {"enabled": feature["default"], "variant": None}
            continue
        result = evaluate(flag, bucket_id, account, platform, app_version)
        flags[key] = {"enabled": result["enabled"], "variant": result["variant"]}
        if result["arm"]:
            arms[key] = result["arm"]
    try:
        await repo.record_arms(bucket_id, arms)
    except Exception as e:
        # Results are a nice-to-have; never fail the flags because of them.
        logger.error(f"Failed to record feature flag arms: {e}")
    return Ok(data={"flags": flags})


@public_config.get("/flags/catalog/")
async def get_feature_catalog(request: Request, db: Database = Depends(get_db)) -> Dict:
    """Staff: every feature that can be flagged, grouped by section, with its
    default and description, plus the app versions phones have used in the
    last year (the minimum-version dropdown), newest first."""
    require_access(serialize_request(request.state.current_user), "settings", VIEW)
    rows = await db.select(
        """
        SELECT DISTINCT app_version FROM sessions
        WHERE app_version ~ '^[0-9]+(\\.[0-9]+){0,2}$' AND created_at > CURRENT_TIMESTAMP - INTERVAL '365 days'
        UNION
        SELECT DISTINCT app_version FROM feature_flag_devices
        WHERE app_version ~ '^[0-9]+(\\.[0-9]+){0,2}$'
        """,
        (),
    )
    versions = sorted(
        {r["app_version"] for r in rows},
        key=lambda v: [int(p) for p in v.split(".")],
        reverse=True,
    )
    return Ok(data={"features": FEATURE_CATALOG, "app_versions": versions})


@public_config.get("/flags/{flag_key}/results/")
async def get_feature_flag_results(flag_key: str, request: Request, db: Database = Depends(get_db)) -> Dict:
    """Staff: how each arm of a flag did (phones, signed in, new accounts,
    booked, paid) and which differences from the baseline are likely real."""
    require_access(serialize_request(request.state.current_user), "settings", VIEW)
    flag = next((f for f in await settings_service.get_feature_flags() if f["key"] == flag_key), None)
    baseline = None
    if flag:
        baseline = (flag.get("variants") or [None])[0] or "off"
    rows = await FlagRepository(db).results(flag_key)
    return Ok(data=serialize_response({"flag": flag_key, "baseline": baseline, "arms": compare(rows, baseline)}))
