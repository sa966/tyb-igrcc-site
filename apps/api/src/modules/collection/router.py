from typing import List, Union

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Request, status
from oguild.response import Error, Ok

from src import Database, get_db, logger
from src.core.auth import auth
from src.services.settings_service import (
    SettingsConflictError,
    SettingsUnavailableError,
    SettingsValidationError,
    settings_service,
)
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .manager import CollectionManager

collection = APIRouter()

SETTINGS_TABLE = "settings"


# Reference lists the admin's dropdowns read (game format, tee box, club,
# plan). Any signed-in user may read these; every other table, and every
# write, stays admin-only.
READABLE_COLLECTIONS = frozenset({"game_formats", "tee_boxes", "clubs", "membership_plans"})


# Tables the generic /{collection}/ routes must never touch, even for admins:
# the website CMS password hash is managed only through /settings/website-cms/.
PROTECTED_COLLECTIONS = frozenset({"website_cms_access"})


def _guard(collection: str) -> None:
    if str(collection).strip().lower() in PROTECTED_COLLECTIONS:
        raise Error("Not found", 404)


def _require_read(collection: str, current_user: dict) -> None:
    _guard(collection)
    if collection in READABLE_COLLECTIONS:
        if not current_user.get("sub"):
            raise Error("Authentication required", 401)
        return
    require_admin(current_user)


def _require_system_settings_access(request: Request) -> None:
    # System settings (fees, auth policy, integrations): the "settings"
    # resource, which only admins have unless a role grants it.
    current_user = serialize_request(request.state.current_user) or {}
    require_access(current_user, "settings", VIEW if request.method == "GET" else MANAGE)


async def _invalidate_settings_cache_for(collection_name: str) -> None:
    # The generic collection routes can write the `settings` table directly;
    # without this, settings_service keeps serving its cached copy for up to
    # SETTINGS_CACHE_TTL after an admin edit.
    if collection_name == SETTINGS_TABLE:
        await settings_service.invalidate_cache()


# System settings routes are declared before the generic /{collection}/...
# routes so "/settings/system/" isn't swallowed as collection "settings",
# id "system".
@collection.get("/settings/system/")
async def get_system_settings(request: Request):
    """
    The full stored system settings bundle (fresh from the database, merged
    with defaults) plus its `version` for PATCH's optimistic concurrency.
    """
    _require_system_settings_access(request)
    failure = None
    try:
        result = await settings_service.get_system_settings_for_edit()
    except SettingsUnavailableError as exc:
        failure = (str(exc), 503)
    # Raised outside the except block: oguild's Error adopts an in-flight
    # exception and would turn these into a generic 500.
    if failure:
        raise Error(*failure)
    return Ok(data=serialize_response(result))


@collection.patch("/settings/system/")
async def patch_system_settings(request: Request, db: Database = Depends(get_db)):
    """
    Partially update system settings: body is
    `{"sections": {<section>: {<key>: value, ...}}, "version": <from GET>}`.
    Submitted sections are deep-merged into the stored bundle, so keys the
    caller didn't send (e.g. per-golfer fee overrides) are preserved. A
    stale `version` returns 409. Omit `version` to skip the check.
    """
    _require_system_settings_access(request)
    raw_body = await request.json()
    if not isinstance(raw_body, dict):
        raise Error("Request body must be an object", 400)
    body = serialize_request(raw_body)
    sections = body.get("sections")
    check_version = "version" in raw_body
    failure = None
    try:
        result = await settings_service.patch_system_settings(
            sections,
            expected_version=raw_body.get("version"),
            check_version=check_version,
        )
    except SettingsValidationError as exc:
        failure = (str(exc), 400)
    except SettingsConflictError as exc:
        failure = (str(exc), 409)
    except SettingsUnavailableError as exc:
        failure = (str(exc), 503)
    if failure:
        raise Error(*failure)
    message = "Settings saved"
    if isinstance(sections, dict) and "tee_time_pricing" in sections:
        # Already-generated tee times keep the prices they were created with;
        # bring the unbooked future ones in line so the new price shows now.
        try:
            from src.modules.tee_time.manager import TeeTimeManager

            synced = await TeeTimeManager(db).sync_pricing_to_settings()
            message = f"Settings saved · {synced.get('total_updated', 0)} upcoming tee times re-priced"
        except Exception as exc:
            logger.error(f"Tee time re-pricing after settings save failed: {exc}")
            message = "Settings saved, but upcoming tee times weren't re-priced. Use “Sync settings pricing onto existing tee times”."
    return Ok(message=message, data=serialize_response(result))



@collection.post("/{collection}/", status_code=status.HTTP_201_CREATED)
async def create_a_collection(
    collection: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
):
    current_user = serialize_request(request.state.current_user)
    require_admin(current_user)
    _guard(collection)

    collection_service = CollectionManager(db)

    payload = serialize_request(await request.json())
    collection_name = collection
    collection = await collection_service.create_data(collection, payload)
    await _invalidate_settings_cache_for(collection_name)

    return Ok(data=serialize_response(collection))


@collection.get("/{collection}/")
async def get_all_collection(
    collection: str,
    request: Request,
    db: Database = Depends(get_db),
):
    current_user = serialize_request(request.state.current_user)
    _require_read(collection, current_user)

    collection_service = CollectionManager(db)

    filters = {}

    query_params = dict(request.query_params)
    query_params = serialize_request(query_params)
    for key, value in query_params.items():
        if key not in filters:
            filters[key] = value

    collections = await collection_service.get_data(
        collection, filters=filters
    )
    if (
        "password_hash"
        or "password_salt"
        or "password" in collections.get("data", {})
    ):
        for record in collections.get("data", []):
            record.pop("password_hash", None)
            record.pop("password_salt", None)
            record.pop("password", None)
    return OkList(
        data=serialize_response(collections.get("data", [])),
        meta=serialize_response(collections.get("meta", {})),
    )


@collection.get("/{collection}/{collection_id}/")
async def get_a_collection(
    collection: str,
    collection_id: Union[int, str],
    request: Request,
    db: Database = Depends(get_db),
):
    current_user = serialize_request(request.state.current_user)
    _require_read(collection, current_user)

    collection_service = CollectionManager(db)

    collection = await collection_service.get_data(
        collection, filters={"id": collection_id}
    )
    return Ok(data=serialize_response(collection))


@collection.put("/{collection}/{collection_id}/")
async def update_collection(
    collection: str,
    collection_id: Union[int, str],
    request: Request,
    background_tasks: BackgroundTasks,
    db: Database = Depends(get_db),
):
    current_user = serialize_request(request.state.current_user)
    require_admin(current_user)
    _guard(collection)

    collection_service = CollectionManager(db)
    payload = serialize_request(await request.json())

    current_data = await collection_service.get_data(
        collection, filters={"id": collection_id}
    )

    result = await collection_service.update_data(
        collection, collection_id, payload
    )
    await _invalidate_settings_cache_for(collection)

    if result and current_data and current_data.get("data"):
        current_record = (
            current_data["data"][0] if current_data["data"] else {}
        )
        changed_fields = []
        for key, new_value in payload.items():
            if key in current_record and current_record[key] != new_value:
                changed_fields.append(key)

    return Ok(data=serialize_response(result))


@collection.delete("/{collection}/{collection_id}/")
async def delete_a_collection(
    collection: str,
    collection_id: Union[int, str],
    request: Request,
    db: Database = Depends(get_db),
):
    current_user = serialize_request(request.state.current_user)
    require_admin(current_user)
    _guard(collection)

    collection_service = CollectionManager(db)

    current_data = await collection_service.get_data(
        collection, filters={"id": collection_id}
    )

    response = await collection_service.delete_data(
        collection, [collection_id]
    )
    await _invalidate_settings_cache_for(collection)

    return Ok(data=serialize_response(response), status_code=204)


@collection.delete("/{collection}/")
async def delete_collection(
    collection: str,
    request: Request,
    ids: List[Union[int, str]] = Body(...),
    db: Database = Depends(get_db),
):
    current_user = serialize_request(request.state.current_user)
    require_admin(current_user)
    _guard(collection)

    collection_service = CollectionManager(db)

    await collection_service.delete_data(collection, ids)
    await _invalidate_settings_cache_for(collection)

    return Ok(204)
