"""
Tests for scorecard module (manager, router, and utils).
"""
import pytest
from unittest.mock import AsyncMock, Mock, patch
from oguild.response import Error

from src.modules.scorecard.manager import ScorecardManager
from src.modules.scorecard.utils import infer_tee_box_category


# Utils tests
def test_infer_tee_box_category_mens():
    assert infer_tee_box_category("Men's Tee") == "mens"
    assert infer_tee_box_category("Gents") == "mens"
    assert infer_tee_box_category("Male Tee") == "mens"


def test_infer_tee_box_category_ladies():
    assert infer_tee_box_category("Ladies Tee") == "ladies"
    assert infer_tee_box_category("Women's") == "ladies"
    assert infer_tee_box_category("Female") == "ladies"


def test_infer_tee_box_category_senior():
    assert infer_tee_box_category("Senior Tee") == "senior"


def test_infer_tee_box_category_junior():
    assert infer_tee_box_category("Junior Tee") == "junior"
    assert infer_tee_box_category("Youth") == "junior"


def test_infer_tee_box_category_other():
    assert infer_tee_box_category("Other Tee") == "other"
    assert infer_tee_box_category(None) == "other"
    assert infer_tee_box_category("") == "other"


# Manager tests
@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_create_scorecard_success(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    # Create 18 holes for full_18
    hole_ids = [str(uuid.uuid4()) for _ in range(18)]
    tee_ids = [str(uuid.uuid4()) for _ in range(18)]
    scorecard_id = str(uuid.uuid4())
    
    holes = [{"hole_id": hole_ids[i], "tee_boxes": [{"tee_box_id": tee_ids[i]}]} for i in range(18)]
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    manager.service.repository.verify_holes_exist = AsyncMock(return_value=set(hole_ids))
    manager.service.repository.verify_tee_boxes_exist = AsyncMock(return_value=set(tee_ids))
    manager.service.repository.create_data = AsyncMock(side_effect=[
        {"id": scorecard_id},  # scorecard
        [{"id": str(uuid.uuid4())} for _ in range(18)],  # scorecard_holes
        None  # tee_boxes
    ])
    manager.service.repository.fetch_scorecard_holes = AsyncMock(return_value=[
        {"id": str(uuid.uuid4()), "hole_id": hole_ids[i]} for i in range(18)
    ])
    
    with patch.object(manager.service, "get_scorecard_with_holes", return_value={
        "id": scorecard_id,
        "name": "Test Scorecard",
        "holes": []
    }):
        data = {
            "name": "Test Scorecard",
            "hole_type": "full_18",
            "hole_count": 18,
            "holes": holes
        }
        result = await manager.create_scorecard(data)
        assert result["id"] == scorecard_id


@pytest.mark.asyncio
async def test_create_scorecard_missing_name(mock_db):
    manager = ScorecardManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_scorecard({"hole_type": "full_18"})
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_validate_holes_payload_duplicate_hole_id(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    hole_id = str(uuid.uuid4())
    # Two entries with same hole_id
    holes = [
        {"hole_id": hole_id, "tee_boxes": [{"tee_box_id": str(uuid.uuid4())}]},
        {"hole_id": hole_id, "tee_boxes": [{"tee_box_id": str(uuid.uuid4())}]},
    ]

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.service._validate_holes_payload(holes, hole_count=2)
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_validate_holes_payload_missing_tee_boxes(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    # tee_boxes is empty → invalid
    holes = [
        {"hole_id": str(uuid.uuid4()), "tee_boxes": []},
    ]

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.service._validate_holes_payload(holes, hole_count=1)
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_create_scorecard_invalid_hole_ids(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    valid_hole = str(uuid.uuid4())
    missing_hole = str(uuid.uuid4())
    # One valid, one invalid hole id
    holes = [
        {"hole_id": valid_hole, "tee_boxes": [{"tee_box_id": str(uuid.uuid4())}]},
        {"hole_id": missing_hole, "tee_boxes": [{"tee_box_id": str(uuid.uuid4())}]},
    ]

    manager.service.repository.verify_holes_exist = AsyncMock(return_value={valid_hole})
    manager.service.repository.verify_tee_boxes_exist = AsyncMock(return_value=set()) # won't reach here?

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_scorecard(
            {
                "name": "Test",
                "hole_type": "front_9",
                "hole_count": 2,
                "holes": holes,
            }
        )
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_create_scorecard_invalid_hole_type(mock_db):
    manager = ScorecardManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_scorecard({
            "name": "Test",
            "hole_type": "invalid"
        })
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_create_scorecard_invalid_hole_count(mock_db):
    manager = ScorecardManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_scorecard({
            "name": "Test",
            "hole_type": "full_18",
            "hole_count": 10
        })
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_update_scorecard_success(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    hole_ids = [str(uuid.uuid4()) for _ in range(18)]
    tee_ids = [str(uuid.uuid4()) for _ in range(18)]
    
    existing_scorecard = {"id": sc_id, "hole_count": 18, "hole_type": "full_18"}
    manager.service.repository.get_data = AsyncMock(return_value=existing_scorecard)
    
    manager.service.repository.verify_holes_exist = AsyncMock(return_value=set(hole_ids))
    manager.service.repository.verify_tee_boxes_exist = AsyncMock(return_value=set(tee_ids))
    manager.service.repository.clear_scorecard_holes = AsyncMock(return_value=True)
    manager.service.repository.create_data = AsyncMock(side_effect=[
        [{"id": str(uuid.uuid4())} for _ in range(18)], # scorecard_holes
        None # tee_boxes
    ])
    manager.service.repository.fetch_scorecard_holes = AsyncMock(return_value=[
         {"id": str(uuid.uuid4()), "hole_id": hole_ids[i]} for i in range(18)
    ])
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager.service.repository, "update_data", return_value=True):
        with patch.object(manager.service, "get_scorecard_with_holes", return_value={
            "id": sc_id,
            "name": "Updated"
        }):
            data = {
                "name": "Updated",
                "holes": [{"hole_id": hole_ids[i], "tee_boxes": [{"tee_box_id": tee_ids[i]}]} for i in range(18)]
            }
            result = await manager.update_scorecard(sc_id, data)
            assert result["id"] == sc_id


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_update_scorecard_not_found(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    manager.service.repository.get_data = AsyncMock(return_value=None)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.update_scorecard(str(uuid.uuid4()), {})
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_get_scorecard_with_holes_success(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    scorecard_data = {"id": sc_id, "name": "Test"}
    
    manager.service.repository.get_data = AsyncMock(return_value=scorecard_data)
    manager.service.repository.fetch_scorecard_holes = AsyncMock(return_value=[
        {"id": str(uuid.uuid4()), "hole_id": str(uuid.uuid4()), "hole_number": 1, "par": 4, "stroke_index": 5}
    ])
    manager.service.repository.fetch_scorecard_tee_boxes_with_details = AsyncMock(return_value=[
        {
            "scorecard_hole_id": "sh1", # this needs to match fetch_scorecard_holes hole id if we use it, but service logic uses repository result logic directly. 
            # Actually service code: hole_rows = await fetch_scorecard_holes... then tee_totals.setdefault(tee_row["scorecard_hole_id"]...
            # The test mock needs to align IDs.
            # But here we mocked fetch_scorecard_holes to return objects with random IDs. 
            # Using specific logic:
            "tee_box_id": str(uuid.uuid4()),
            "tee_box_name": "Men's",
            "color": "white",
            "is_default": True,
            "meters": 150
        }
    ])
    
    # Actually wait, `fetch_scorecard_tee_boxes_with_details` result must link to holes via `scorecard_hole_id`.
    # Let's align IDs
    sh_id = str(uuid.uuid4())
    manager.service.repository.fetch_scorecard_holes = AsyncMock(return_value=[
        {"id": sh_id, "hole_id": str(uuid.uuid4()), "hole_number": 1, "par": 4, "stroke_index": 5}
    ])
    manager.service.repository.fetch_scorecard_tee_boxes_with_details = AsyncMock(return_value=[
        {
            "scorecard_hole_id": sh_id,
            "tee_box_id": str(uuid.uuid4()),
            "tee_box_name": "Men's",
            "color": "white",
            "is_default": True,
            "meters": 150
        }
    ])
    
    result = await manager.get_scorecard_with_holes(sc_id)
    assert result["id"] == sc_id
    assert "holes" in result


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_get_scorecard_with_holes_not_found(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    manager.service.repository.get_data = AsyncMock(return_value=None)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.get_scorecard_with_holes(str(uuid.uuid4()))
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_get_scorecards(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    manager.service.repository.get_filtered_scorecards = AsyncMock(return_value={
        "data": [{"id": sc_id, "name": "Test"}],
        "total": 1
    })
    
    with patch.object(manager.service, "get_scorecard_with_holes", return_value={
        "id": sc_id,
        "name": "Test",
        "holes": []
    }):
        result = await manager.get_scorecards()
        assert "data" in result
        assert "meta" in result


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_delete_scorecard_success(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    scorecard_data = {"id": sc_id}
    manager.service.repository.get_data = AsyncMock(return_value=scorecard_data)
    manager.service.repository.check_rounds_using_scorecard = AsyncMock(return_value=False)
    manager.service.repository.delete_scorecard_cascade = AsyncMock(return_value=True)

    result = await manager.delete_scorecard(sc_id)
    assert result["id"] == sc_id
    assert result["status"] == "deleted"


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_delete_scorecard_not_found(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    manager.service.repository.get_data = AsyncMock(return_value=None)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_scorecard(str(uuid.uuid4()))
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_delete_scorecard_in_use(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    scorecard_data = {"id": sc_id}
    manager.service.repository.get_data = AsyncMock(return_value=scorecard_data)
    manager.service.repository.check_rounds_using_scorecard = AsyncMock(return_value=True)

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_scorecard(sc_id)
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_add_hole_to_scorecard_success(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    hole_id = str(uuid.uuid4())
    tee_id = str(uuid.uuid4())
    
    scorecard_data = {"id": sc_id}
    hole_data = {"id": hole_id}
    
    async def mock_get_data(table, filters=None, **kwargs):
        if table == "scorecards":
            return scorecard_data
        elif table == "holes":
            return hole_data
        elif table == "scorecard_holes":
            return None  # No existing hole
        return None
    
    manager.service.repository.get_data = AsyncMock(side_effect=mock_get_data)
    manager.service.repository.verify_tee_boxes_exist = AsyncMock(return_value={tee_id})
    manager.service.repository.create_data = AsyncMock(side_effect=[
        {"id": str(uuid.uuid4())}, # scorecard_holes
        None # tee_boxes
    ])
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager.service, "get_scorecard_with_holes", return_value={
        "id": sc_id,
        "holes": []
    }):
        result = await manager.add_hole_to_scorecard(sc_id, hole_id, [tee_id])
        assert result["id"] == sc_id


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_add_hole_to_scorecard_already_exists(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    hole_id = str(uuid.uuid4())
    existing_hole = {"id": str(uuid.uuid4())}
    
    async def mock_get_data(table, filters=None, **kwargs):
        if table == "scorecards":
            return {"id": sc_id}
        elif table == "holes":
            return {"id": hole_id}
        elif table == "scorecard_holes":
            return existing_hole
        return None
    
    manager.service.repository.get_data = AsyncMock(side_effect=mock_get_data)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.add_hole_to_scorecard(sc_id, hole_id, [str(uuid.uuid4())])
    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_update_scorecard_hole_success(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    hole_id = str(uuid.uuid4())
    sh_id = str(uuid.uuid4())
    tee_id = str(uuid.uuid4())
    
    scorecard_data = {"id": sc_id}
    existing_hole = {"data": [{"id": sh_id}]}
    
    manager.service.repository.get_data = AsyncMock(side_effect=[
        scorecard_data,
        existing_hole
    ])
    manager.service.repository.verify_tee_boxes_exist = AsyncMock(return_value={tee_id})
    manager.service.repository.create_data = AsyncMock(return_value=None)
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager.db, "commit", new_callable=AsyncMock):
        with patch.object(manager.service, "get_scorecard_with_holes", return_value={
            "id": sc_id,
            "holes": []
        }):
            result = await manager.update_scorecard_hole(sc_id, hole_id, [tee_id])
            assert result["id"] == sc_id


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_remove_hole_from_scorecard_success(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    hole_id = str(uuid.uuid4())
    sh_id = str(uuid.uuid4())
    
    scorecard_data = {"id": sc_id}
    existing_hole = {"data": [{"id": sh_id}]}
    
    manager.service.repository.get_data = AsyncMock(side_effect=[
        scorecard_data,
        existing_hole
    ])
    
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    with patch.object(manager.db, "commit", new_callable=AsyncMock):
        with patch.object(manager.service, "get_scorecard_with_holes", return_value={
            "id": sc_id,
            "holes": []
        }):
            result = await manager.remove_hole_from_scorecard(sc_id, hole_id)
            assert result["id"] == sc_id


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_remove_hole_from_scorecard_not_found(mock_db):
    import uuid
    manager = ScorecardManager(mock_db)
    sc_id = str(uuid.uuid4())
    hole_id = str(uuid.uuid4())
    scorecard_data = {"id": sc_id}
    manager.service.repository.get_data = AsyncMock(side_effect=[
        scorecard_data,
        None  # Hole not found
    ])
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.remove_hole_from_scorecard(sc_id, hole_id)
    assert exc_info.value.status_code == 404


# Router tests
@pytest.mark.asyncio
async def test_create_scorecard_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import create_scorecard
    mock_request.json = AsyncMock(return_value={
        "name": "Test",
        "hole_type": "full_18",
        "hole_count": 18,
        "holes": []
    })
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_scorecard = AsyncMock(return_value={
            "id": "sc1",
            "name": "Test"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await create_scorecard(mock_request, mock_db)
        assert result is not None


@pytest.mark.asyncio
async def test_get_scorecards_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import get_scorecards

    # Scorecard listing is admin/marshal only.
    mock_request.state.current_user = {"sub": "admin-1", "account_type": "admin"}
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_scorecards = AsyncMock(return_value={
            "data": [],
            "meta": {}
        })
        mock_mgr.return_value = mock_manager_instance
        result = await get_scorecards(mock_request, mock_db)
        assert result is not None


@pytest.mark.asyncio
async def test_get_scorecard_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import get_scorecard
    
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_scorecard_with_holes = AsyncMock(return_value={
            "id": "sc1",
            "name": "Test",
            "holes": []
        })
        mock_mgr.return_value = mock_manager_instance
        result = await get_scorecard("sc1", mock_request, mock_db)
        assert result is not None


@pytest.mark.asyncio
async def test_delete_scorecard_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import delete_scorecard
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.delete_scorecard = AsyncMock(return_value={
            "id": "sc1",
            "status": "deleted"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await delete_scorecard("sc1", mock_request, mock_db)
        assert result is not None


@pytest.mark.asyncio
async def test_add_hole_to_scorecard_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import add_hole_to_scorecard
    mock_request.json = AsyncMock(return_value={
        "hole_id": "hole1",
        "tee_boxes": [{"tee_box_id": "tee1"}]
    })
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.add_hole_to_scorecard = AsyncMock(return_value={
            "id": "sc1",
            "holes": []
        })
        mock_mgr.return_value = mock_manager_instance
        result = await add_hole_to_scorecard("sc1", mock_request, mock_db)
        assert result is not None


@pytest.mark.asyncio
async def test_update_scorecard_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import update_scorecard
    mock_request.json = AsyncMock(return_value={"name": "Updated Scorecard"})
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.update_scorecard = AsyncMock(return_value={"id": "sc1", "name": "Updated Scorecard"})
        mock_mgr.return_value = mock_manager_instance
        result = await update_scorecard("sc1", mock_request, mock_db)
        assert result is not None


@pytest.mark.asyncio
async def test_update_scorecard_hole_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import update_scorecard_hole
    mock_request.json = AsyncMock(return_value={"tee_boxes": [{"tee_box_id": "tee1"}]})
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.update_scorecard_hole = AsyncMock(return_value={"id": "sc1"})
        mock_mgr.return_value = mock_manager_instance
        result = await update_scorecard_hole("sc1", "hole1", mock_request, mock_db)
        assert result is not None


@pytest.mark.asyncio
async def test_remove_hole_from_scorecard_endpoint_smoke(mock_db, mock_request):
    from src.modules.scorecard.router import remove_hole_from_scorecard
    mock_request.state.current_user = {"sub": "acc1", "account_type": "admin", "roles": ["admin"]}
    
    with patch("src.modules.scorecard.router.ScorecardManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.remove_hole_from_scorecard = AsyncMock(return_value={"id": "sc1"})
        mock_mgr.return_value = mock_manager_instance
        result = await remove_hole_from_scorecard("sc1", "hole1", mock_request, mock_db)
        assert result is not None

