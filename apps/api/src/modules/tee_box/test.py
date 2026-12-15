"""
Tests for tee_box module (manager and router-level smoke where applicable).
"""
import pytest
from unittest.mock import AsyncMock, Mock, patch
from oguild.response import Error

from src.modules.tee_box.manager import TeeBoxManager


pytestmark = pytest.mark.asyncio


async def test_create_tee_box_success(mock_db):
    manager = TeeBoxManager(mock_db)
    holes = [
        {"hole_id": "123e4567-e89b-12d3-a456-426614174001", "meters": 150},
        {"hole_id": "123e4567-e89b-12d3-a456-426614174002", "meters": 200}
    ]
    
    manager.db.select = AsyncMock(return_value=[
        {"id": "123e4567-e89b-12d3-a456-426614174001"},
        {"id": "123e4567-e89b-12d3-a456-426614174002"}
    ])
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager.service.repository, "create_data", side_effect=[
        {"id": "123e4567-e89b-12d3-a456-426614174000"},
        [{"id": "123e4567-e89b-12d3-a456-426614174003"}]
    ]):
        with patch.object(manager.service.repository, "_get_table_columns", return_value={"name", "color", "is_default", "id"}):
             # Mock get_tee_box_with_holes on service since create calls it to return
            with patch.object(manager.service, "get_tee_box_with_holes", return_value={
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "name": "Test Tee Box",
                "holes": []
            }):
                data = {
                    "name": "Test Tee Box",
                    "color": "white",
                    "holes": holes
                }
                result = await manager.create_tee_box(data)
                assert result["id"] == "123e4567-e89b-12d3-a456-426614174000"


async def test_create_tee_box_missing_name(mock_db):
    manager = TeeBoxManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_tee_box({"holes": []})
    assert exc_info.value.status_code == 400


async def test_create_tee_box_no_holes(mock_db):
    manager = TeeBoxManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_tee_box({"name": "Test"})
    assert exc_info.value.status_code == 400


async def test_create_tee_box_invalid_hole_id(mock_db):
    manager = TeeBoxManager(mock_db)
    manager.db.select = AsyncMock(return_value=[])  # Hole not found
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_tee_box({
            "name": "Test",
            "holes": [{"hole_id": "missing", "meters": 150}]
        })
    assert exc_info.value.status_code == 400


async def test_create_tee_box_invalid_meters(mock_db):
    manager = TeeBoxManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_tee_box({
            "name": "Test",
            "holes": [{"hole_id": "123e4567-e89b-12d3-a456-426614174001", "meters": 0}]
        })
    assert exc_info.value.status_code == 400


async def test_validate_holes_payload_duplicate_hole_id(mock_db):
    manager = TeeBoxManager(mock_db)
    holes = [
        {"hole_id": "123e4567-e89b-12d3-a456-426614174001", "meters": 150},
        {"hole_id": "123e4567-e89b-12d3-a456-426614174001", "meters": 200},
    ]

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.service._validate_holes_payload(holes)
    assert exc_info.value.status_code == 400


async def test_validate_holes_payload_missing_meters(mock_db):
    manager = TeeBoxManager(mock_db)
    holes = [
        {"hole_id": "123e4567-e89b-12d3-a456-426614174001"},  # meters missing
    ]

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.service._validate_holes_payload(holes)
    assert exc_info.value.status_code == 400


async def test_update_tee_box_success(mock_db):
    manager = TeeBoxManager(mock_db)
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    manager.service.repository.get_data = AsyncMock(return_value={"id": "hole1"}) # for any get_data logic if needed, but likely bypassed by service mock patches if done right?
    # Wait, update_tee_box in service calls update_data and clear/create holes.
    # We patch update_data.
    
    with patch.object(manager.service.repository, "update_data", return_value=True):
        with patch.object(manager.service.repository, "create_data", return_value=[{"id": "123e4567-e89b-12d3-a456-426614174003"}]):
            with patch.object(manager.service.repository, "clear_tee_box_holes", return_value=True):
                with patch.object(manager.service, "get_tee_box_with_holes", return_value={
                    "id": "123e4567-e89b-12d3-a456-426614174000",
                    "name": "Updated"
                }):
                     # We must patch get_data to return something for validation if necessary, or _get_table_columns
                    with patch.object(manager.service.repository, "_get_table_columns", return_value={"name", "color", "id"}):
                        data = {
                            "name": "Updated",
                            "holes": [{"hole_id": "123e4567-e89b-12d3-a456-426614174001", "meters": 150}]
                        }
                        
                        manager.service.repository.verify_holes_exist = AsyncMock(return_value={"123e4567-e89b-12d3-a456-426614174001"})
                        
                        result = await manager.update_tee_box("123e4567-e89b-12d3-a456-426614174000", data)
                        assert result["id"] == "123e4567-e89b-12d3-a456-426614174000"


async def test_update_tee_box_not_found(mock_db):
    manager = TeeBoxManager(mock_db)
    manager.service.repository.record_exists = AsyncMock(return_value=False)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.update_tee_box("123e4567-e89b-12d3-a456-426614174000", {})
    assert exc_info.value.status_code == 404


async def test_get_tee_box_with_holes_success(mock_db):
    manager = TeeBoxManager(mock_db)
    tee_box_data = {"id": "123e4567-e89b-12d3-a456-426614174000", "name": "Test"}
    
    # Patch repository.get_data
    with patch.object(manager.service.repository, "get_data", side_effect=[
        tee_box_data,
        {"data": [{"id": "123e4567-e89b-12d3-a456-426614174003", "hole_id": "123e4567-e89b-12d3-a456-426614174001", "meters": 150, "hole": {"hole_number": 1}}]}
    ]):
        result = await manager.get_tee_box_with_holes("123e4567-e89b-12d3-a456-426614174000")
        assert result["id"] == "123e4567-e89b-12d3-a456-426614174000"
        assert "holes" in result
        assert "total_meters" in result


async def test_get_tee_box_with_holes_not_found(mock_db):
    manager = TeeBoxManager(mock_db)
    manager.service.repository.get_data = AsyncMock(return_value=None)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.get_tee_box_with_holes("123e4567-e89b-12d3-a456-426614174000")
    assert exc_info.value.status_code == 404


async def test_get_tee_boxes(mock_db):
    manager = TeeBoxManager(mock_db)
    manager.db.select = AsyncMock(side_effect=[
        [{"total": 1}],
        [{"id": "123e4567-e89b-12d3-a456-426614174000", "name": "Test"}]
    ])
    
    with patch.object(manager.service, "get_tee_box_with_holes", return_value={
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "name": "Test",
        "holes": []
    }):
        # Mock _get_table_columns on repository
        with patch.object(manager.service.repository, "_get_table_columns", return_value={"id", "name"}):
            result = await manager.get_tee_boxes()
            assert "data" in result
            assert "meta" in result


async def test_delete_tee_box_success(mock_db):
    manager = TeeBoxManager(mock_db)
    tee_box_data = {"id": "tb1"}
    
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    manager.service.repository.check_usage = AsyncMock(return_value=[])
    manager.service.repository.delete_tee_box_cascade = AsyncMock(return_value=True)
    
    result = await manager.delete_tee_box("tb1")
    assert result["id"] == "tb1"
    assert result["status"] == "deleted"


async def test_delete_tee_box_not_found(mock_db):
    manager = TeeBoxManager(mock_db)
    manager.service.repository.record_exists = AsyncMock(return_value=False)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_tee_box("missing")
    assert exc_info.value.status_code == 404


async def test_delete_tee_box_in_use_by_participants(mock_db):
    manager = TeeBoxManager(mock_db)
    tee_box_data = {"id": "tb1"}
    manager.get_data = AsyncMock(side_effect=[
        tee_box_data,
        {"data": [{"id": "rp1"}]}  # In use
    ])
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_tee_box("tb1")
    assert exc_info.value.status_code == 400


async def test_delete_tee_box_in_use_by_scores(mock_db):
    manager = TeeBoxManager(mock_db)
    tee_box_data = {"id": "tb1"}
    manager.get_data = AsyncMock(side_effect=[
        tee_box_data,
        {"data": []},  # No participants
        {"data": [{"id": "rs1"}]}  # In use by scores
    ])
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_tee_box("tb1")
    assert exc_info.value.status_code == 400


async def test_delete_tee_box_in_use_by_scorecard(mock_db):
    manager = TeeBoxManager(mock_db)
    
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    manager.service.repository.check_usage = AsyncMock(return_value=["scorecards"])
    
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_tee_box("tb1")
    assert exc_info.value.status_code == 400


async def test_add_hole_to_tee_box_success(mock_db):
    manager = TeeBoxManager(mock_db)
    tb_id = "tb1"
    h_id = "hole1"
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    
    # Mock get_data directly
    manager.service.repository.get_data = AsyncMock(return_value=None)
    
    manager.service.repository.create_data = AsyncMock(return_value={"id": "tbh1"})
    
    with patch.object(manager.service, "get_tee_box_with_holes", return_value={
        "id": "tb1",
        "holes": []
    }):
        result = await manager.add_hole_to_tee_box("tb1", "hole1", 150)
        assert result["id"] == "tb1"


async def test_add_hole_to_tee_box_already_exists(mock_db):
    manager = TeeBoxManager(mock_db)
    tee_box_data = {"id": "tb1"}
    hole_data = {"id": "hole1"}
    existing_hole = {"data": [{"id": "tbh1"}]}
    
    async def mock_get_data(table, filters=None):
        if table == "tee_boxes":
            return tee_box_data
        elif table == "holes":
            return hole_data
        elif table == "tee_box_holes":
            return existing_hole
        return None
    
    manager.get_data = AsyncMock(side_effect=mock_get_data)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.add_hole_to_tee_box("tb1", "hole1", 150)
    assert exc_info.value.status_code == 400


async def test_add_hole_to_tee_box_invalid_meters(mock_db):
    manager = TeeBoxManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.add_hole_to_tee_box("tb1", "hole1", 0)
    assert exc_info.value.status_code == 400


async def test_update_tee_box_hole_success(mock_db):
    manager = TeeBoxManager(mock_db)
    tb_id = "tb1"
    h_id = "hole1"
    
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    manager.service.repository.get_data = AsyncMock(return_value={"data": [{"id": "tbh1", "tee_box_id": tb_id, "hole_id": h_id, "meters": 150}]})
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    manager.service.repository.update_data = AsyncMock(return_value=True)

    with patch.object(manager.service, "get_tee_box_with_holes", return_value={
        "id": "tb1",
        "holes": []
    }):
        result = await manager.update_tee_box_hole("tb1", "hole1", 200)
        assert result["id"] == "tb1"


async def test_update_tee_box_hole_not_found(mock_db):
    manager = TeeBoxManager(mock_db)
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    manager.service.repository.get_data = AsyncMock(return_value=None) # Hole not found
    
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.update_tee_box_hole("tb1", "hole1", 200)
    assert exc_info.value.status_code == 404


async def test_remove_hole_from_tee_box_success(mock_db):
    manager = TeeBoxManager(mock_db)
    tb_id = "tb1"
    h_id = "hole1"
    
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    manager.service.repository.get_data = AsyncMock(return_value={"data": [{"id": "tbh1", "tee_box_id": tb_id, "hole_id": h_id, "meters": 150}]})
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    # We need to mock db.commit on service because service calls self.db.commit() directly
    # But wait, service is initialized with db.
    manager.service.db.commit = AsyncMock()
    
    with patch.object(manager.service, "get_tee_box_with_holes", return_value={
        "id": "tb1",
        "holes": []
    }):
        result = await manager.remove_hole_from_tee_box("tb1", "hole1")
        assert result["id"] == "tb1"


async def test_remove_hole_from_tee_box_not_found(mock_db):
    manager = TeeBoxManager(mock_db)
    manager.service.repository.record_exists = AsyncMock(return_value=True)
    manager.service.repository.get_data = AsyncMock(return_value=None)
    
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.remove_hole_from_tee_box("tb1", "hole1")
    assert exc_info.value.status_code == 404


# Router tests
async def test_create_tee_box_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_box.router import create_tee_box
    mock_request.json = AsyncMock(return_value={
        "name": "Test",
        "color": "white",
        "holes": [{"hole_id": "hole1", "meters": 150}]
    })
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_tee_box = AsyncMock(return_value={
            "id": "tb1",
            "name": "Test"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await create_tee_box(mock_request, mock_db)
        assert result is not None


async def test_get_tee_boxes_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_box.router import get_tee_boxes
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_tee_boxes = AsyncMock(return_value={
            "data": [],
            "meta": {}
        })
        mock_mgr.return_value = mock_manager_instance
        result = await get_tee_boxes(mock_request, mock_db)
        assert result is not None


async def test_get_tee_box_endpoint_smoke(mock_db):
    from src.modules.tee_box.router import get_tee_box
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_tee_box_with_holes = AsyncMock(return_value={
            "id": "tb1",
            "name": "Test",
            "holes": []
        })
        mock_mgr.return_value = mock_manager_instance
        result = await get_tee_box("tb1", mock_db)
        assert result is not None


async def test_delete_tee_box_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_box.router import delete_tee_box
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.delete_tee_box = AsyncMock(return_value={
            "id": "tb1",
            "status": "deleted"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await delete_tee_box("tb1", mock_request, mock_db)
        assert result is not None


async def test_add_hole_to_tee_box_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_box.router import add_hole_to_tee_box
    mock_request.json = AsyncMock(return_value={
        "hole_id": "hole1",
        "meters": 150
    })
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.add_hole_to_tee_box = AsyncMock(return_value={
            "id": "tb1",
            "holes": []
        })
        mock_mgr.return_value = mock_manager_instance
        result = await add_hole_to_tee_box("tb1", mock_request, mock_db)
        assert result is not None


async def test_update_tee_box_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_box.router import update_tee_box
    mock_request.json = AsyncMock(return_value={"name": "Updated Tee Box"})
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.update_tee_box = AsyncMock(return_value={"id": "tb1", "name": "Updated Tee Box"})
        mock_mgr.return_value = mock_manager_instance
        result = await update_tee_box("tb1", mock_request, mock_db)
        assert result is not None


async def test_update_tee_box_hole_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_box.router import update_tee_box_hole
    mock_request.json = AsyncMock(return_value={"meters": 200})
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.update_tee_box_hole = AsyncMock(return_value={"id": "tb1"})
        mock_mgr.return_value = mock_manager_instance
        result = await update_tee_box_hole("tb1", "hole1", mock_request, mock_db)
        assert result is not None


async def test_remove_hole_from_tee_box_endpoint_smoke(mock_db, mock_request):
    from src.modules.tee_box.router import remove_hole_from_tee_box
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.tee_box.router.TeeBoxManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.remove_hole_from_tee_box = AsyncMock(return_value={"id": "tb1"})
        mock_mgr.return_value = mock_manager_instance
        result = await remove_hole_from_tee_box("tb1", "hole1", mock_request, mock_db)
        assert result is not None

