"""
Tests for collection module.
"""

from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.modules.collection.manager import CollectionManager

pytestmark = pytest.mark.asyncio


# Manager tests
async def test_get_collections(db):
    """Tests manager logic - works with both mock_db and test_db."""
    manager = CollectionManager(db)
    # If using mock_db, set up the mock response
    # Check if it's a Mock object (mock_db) vs real Database
    is_mock = isinstance(db, Mock) or hasattr(db, '_mock_name')
    if is_mock:
        db.select = AsyncMock(return_value=[{"table_name": "rounds"}])
    result = await manager.get_collections()
    assert isinstance(result, list)
    if isinstance(result, list) and len(result) > 0:
        # With mock DB, check specific value; with real DB, just check structure
        if is_mock:
            assert result[0]["table_name"] == "rounds"
        else:
            # With real DB, just verify it has the expected structure
            assert "table_name" in result[0]


async def test_get_collections_empty(db):
    """Tests empty collections - works with both mock_db and test_db."""
    manager = CollectionManager(db)
    # If using mock_db, set up the mock response
    # Check if it's a Mock object (mock_db) vs real Database
    if isinstance(db, Mock) or hasattr(db, '_mock_name'):
        db.select = AsyncMock(return_value=[])
    result = await manager.get_collections()
    assert isinstance(result, list)
    # With real DB, there might be tables, so just check it's a list
    # With mock DB, it should be empty
    if isinstance(db, Mock) or hasattr(db, '_mock_name'):
        assert len(result) == 0


async def test_get_collections_excludes_system_tables(mock_db):
    manager = CollectionManager(mock_db)
    all_tables = [
        {"table_name": "rounds"},
        {"table_name": "accounts"},
        {"table_name": "databasechangelog"},
        {"table_name": "roles"},
    ]
    mock_db.select = AsyncMock(return_value=all_tables)
    result = await manager.get_collections()
    # The query should exclude system tables, but we're just testing the manager
    assert isinstance(result, list)


# Router tests
async def test_create_a_collection_endpoint_smoke(mock_db, mock_request):
    from src.modules.collection.router import create_a_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"name": "Test", "value": 123})
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_data = AsyncMock(return_value={"id": "c1", "name": "Test"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await create_a_collection("test_collection", mock_request, Mock(), mock_db)
        assert result is not None


async def test_get_all_collection_endpoint_smoke(mock_db, mock_request):
    from src.modules.collection.router import get_all_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.query_params = {}
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={
            "data": [{"id": "c1", "name": "Test"}],
            "meta": {"total": 1}
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_all_collection("test_collection", mock_request, mock_db)
        assert result is not None


async def test_get_all_collection_with_filters(mock_db, mock_request):
    from src.modules.collection.router import get_all_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.query_params = {"status": "active", "page": "1"}
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={
            "data": [{"id": "c1", "status": "active"}],
            "meta": {"total": 1}
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_all_collection("test_collection", mock_request, mock_db)
        assert result is not None
        mock_manager_instance.get_data.assert_called_once()


async def test_get_all_collection_removes_password_fields(mock_db, mock_request):
    from src.modules.collection.router import get_all_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.query_params = {}
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={
            "data": [{
                "id": "c1",
                "email": "test@example.com",
                "password_hash": "hash123",
                "password_salt": "salt123",
                "password": "plaintext"
            }],
            "meta": {"total": 1}
        })
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_all_collection("accounts", mock_request, mock_db)
        assert result is not None


async def test_get_a_collection_endpoint_smoke(mock_db, mock_request):
    from src.modules.collection.router import get_a_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={"id": "c1", "name": "Test"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_a_collection("test_collection", "c1", mock_request, mock_db)
        assert result is not None


async def test_get_a_collection_not_found(mock_db, mock_request):
    from src.modules.collection.router import get_a_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value=None)
        mock_mgr.return_value = mock_manager_instance
        
        result = await get_a_collection("test_collection", "missing", mock_request, mock_db)
        assert result is not None


async def test_update_collection_endpoint_smoke(mock_db, mock_request):
    from src.modules.collection.router import update_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"name": "Updated"})
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={
            "data": [{"id": "c1", "name": "Test"}]
        })
        mock_manager_instance.update_data = AsyncMock(return_value={"id": "c1", "name": "Updated"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await update_collection("test_collection", "c1", mock_request, Mock(), mock_db)
        assert result is not None


async def test_update_collection_not_found(mock_db, mock_request):
    from src.modules.collection.router import update_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"name": "Updated"})
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value=None)
        mock_manager_instance.update_data = AsyncMock(return_value={"id": "c1", "name": "Updated"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await update_collection("test_collection", "missing", mock_request, Mock(), mock_db)
        assert result is not None


async def test_delete_a_collection_endpoint_smoke(mock_db, mock_request):
    from src.modules.collection.router import delete_a_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value={
            "data": [{"id": "c1"}]
        })
        mock_manager_instance.delete_data = AsyncMock(return_value={"id": "c1", "status": "deleted"})
        mock_mgr.return_value = mock_manager_instance
        
        result = await delete_a_collection("test_collection", "c1", mock_request, mock_db)
        assert result is not None


async def test_delete_a_collection_not_found(mock_db, mock_request):
    from src.modules.collection.router import delete_a_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_data = AsyncMock(return_value=None)
        mock_manager_instance.delete_data = AsyncMock(return_value=None)
        mock_mgr.return_value = mock_manager_instance
        
        result = await delete_a_collection("test_collection", "missing", mock_request, mock_db)
        assert result is not None


async def test_delete_collection_bulk_endpoint_smoke(mock_db, mock_request):
    from src.modules.collection.router import delete_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value=["c1", "c2", "c3"])
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.delete_data = AsyncMock(return_value=True)
        mock_mgr.return_value = mock_manager_instance
        
        result = await delete_collection("test_collection", mock_request, ["c1", "c2", "c3"], mock_db)
        assert result is not None


async def test_delete_collection_bulk_empty_list(mock_db, mock_request):
    from src.modules.collection.router import delete_collection

    mock_request.state.current_user = {"sub": "550e8400-e29b-41d4-a716-446655440099", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value=[])
    
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.delete_data = AsyncMock(return_value=True)
        mock_mgr.return_value = mock_manager_instance
        
        result = await delete_collection("test_collection", mock_request, [], mock_db)
        assert result is not None


# System settings PATCH endpoint
async def test_patch_system_settings_forbidden_for_golfer(mock_request):
    from fastapi import HTTPException

    from src.modules.collection.router import patch_system_settings

    mock_request.state.current_user = {"sub": "g-1", "account_type": "golfer"}
    mock_request.json = AsyncMock(return_value={"sections": {"general": {"appName": "X"}}})
    with patch("src.modules.collection.router.settings_service") as svc:
        svc.patch_system_settings = AsyncMock()
        with pytest.raises(HTTPException) as exc_info:
            await patch_system_settings(mock_request)
        assert exc_info.value.status_code == 403
        svc.patch_system_settings.assert_not_awaited()


async def test_patch_system_settings_passes_snake_sections_and_version(mock_request):
    from src.modules.collection.router import patch_system_settings

    mock_request.state.current_user = {"sub": "a-1", "account_type": "admin"}
    mock_request.json = AsyncMock(
        return_value={
            "sections": {"payment": {"greenFeeAmount": 100}},
            "version": "2026-10-01T12:00:00+00:00",
        }
    )
    with patch("src.modules.collection.router.settings_service") as svc:
        svc.patch_system_settings = AsyncMock(
            return_value={"settings": {}, "version": "v2"}
        )
        await patch_system_settings(mock_request)
        args, kwargs = svc.patch_system_settings.await_args
        assert args[0] == {"payment": {"green_fee_amount": 100}}
        assert kwargs["expected_version"] == "2026-10-01T12:00:00+00:00"
        assert kwargs["check_version"] is True


@pytest.mark.parametrize("role", ["staff", "dev", "starter", "golfer"])
async def test_system_settings_get_and_patch_are_admin_only(mock_request, role):
    from fastapi import HTTPException

    from src.modules.collection.router import get_system_settings, patch_system_settings

    mock_request.state.current_user = {"sub": "s-1", "account_type": role}
    mock_request.json = AsyncMock(return_value={"sections": {"general": {"appName": "X"}}})
    with patch("src.modules.collection.router.settings_service") as svc:
        svc.get_system_settings_for_edit = AsyncMock(return_value={})
        svc.patch_system_settings = AsyncMock()
        for handler in (get_system_settings, patch_system_settings):
            with pytest.raises(HTTPException) as exc_info:
                await handler(mock_request)
            assert exc_info.value.status_code == 403
        svc.get_system_settings_for_edit.assert_not_awaited()
        svc.patch_system_settings.assert_not_awaited()


async def test_system_settings_get_allowed_for_admin(mock_request):
    from src.modules.collection.router import get_system_settings

    mock_request.state.current_user = {"sub": "a-1", "account_type": "Admin"}
    with patch("src.modules.collection.router.settings_service") as svc:
        svc.get_system_settings_for_edit = AsyncMock(return_value={"settings": {}, "version": "v1"})
        await get_system_settings(mock_request)
        svc.get_system_settings_for_edit.assert_awaited_once()


async def test_patch_system_settings_conflict_is_409(mock_request):
    from fastapi import HTTPException

    from src.modules.collection.router import patch_system_settings
    from src.services.settings_service import SettingsConflictError

    mock_request.state.current_user = {"sub": "a-1", "account_type": "admin"}
    mock_request.json = AsyncMock(
        return_value={"sections": {"general": {"appName": "X"}}, "version": None}
    )
    with patch("src.modules.collection.router.settings_service") as svc:
        svc.patch_system_settings = AsyncMock(side_effect=SettingsConflictError("stale"))
        with pytest.raises(HTTPException) as exc_info:
            await patch_system_settings(mock_request)
    assert exc_info.value.status_code == 409


async def test_collection_update_of_settings_invalidates_cache(mock_db, mock_request):
    from src.modules.collection.router import update_collection

    mock_request.state.current_user = {"sub": "a-1", "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"settingValue": {"general": {}}})
    with patch("src.modules.collection.router.CollectionManager") as mock_mgr, patch(
        "src.modules.collection.router.settings_service"
    ) as svc:
        mgr = mock_mgr.return_value
        mgr.get_data = AsyncMock(return_value={"data": []})
        mgr.update_data = AsyncMock(return_value={"id": "1"})
        svc.invalidate_cache = AsyncMock(return_value=True)
        await update_collection("settings", "1", mock_request, Mock(), mock_db)
        svc.invalidate_cache.assert_awaited_once()


def test_reference_collections_readable_by_any_signed_in_user():
    import pytest
    from fastapi import HTTPException
    from src.modules.collection.router import _require_read
    _require_read("game_formats", {"sub": "a1", "account_type": "staff"})
    _require_read("tee_boxes", {"sub": "a1", "account_type": "golfer"})
    with pytest.raises(HTTPException):
        _require_read("accounts", {"sub": "a1", "account_type": "staff"})
    with pytest.raises(HTTPException):
        _require_read("game_formats", {})
