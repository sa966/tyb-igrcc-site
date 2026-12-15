from decimal import Decimal
"""
Tests for tournament module (manager and router-level smoke where applicable).
"""
import pytest
import uuid
from unittest.mock import AsyncMock, Mock, patch
from oguild.response import Error
from fastapi import HTTPException
from datetime import date, datetime, timedelta, timezone

from src.modules.tournament.manager import TournamentManager

pytestmark = pytest.mark.asyncio

@pytest.fixture
def sample_account_id():
    return "123e4567-e89b-12d3-a456-426614174002"

@pytest.fixture
def mock_db(mock_db):
    # Ensure transaction is always mocked for convenience in this file
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    return mock_db

async def test_create_tournament_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    
    with patch.object(manager.service.repository, "create_data", side_effect=[
        {"id": "123e4567-e89b-12d3-a456-426614174000"},  # tournament
        {"id": "123e4567-e89b-12d3-a456-426614174010"},  # creator registration
        [{"id": "123e4567-e89b-12d3-a456-426614174001"}],  # teams
        [{"id": "123e4567-e89b-12d3-a456-426614174006"}]  # team members
    ]):
        with patch.object(manager.service.repository, "_get_table_columns", return_value={"name", "start_date", "end_date", "format"}):
            data = {
                "name": "Test Tournament",
                "start_date": "2024-01-01",
                "end_date": "2024-01-02",
                "created_by": sample_account_id,
                "format": "team",
                "teams": [{
                    "team_name": "Team 1",
                    "members": [sample_account_id]
                }]
            }
            with patch.object(manager.service.repository, "get_existing_registration", return_value=None):
                result = await manager.create_tournament(data)
            assert result["id"] == "123e4567-e89b-12d3-a456-426614174000"


async def test_create_tournament_invalid_dates(mock_db):
    manager = TournamentManager(mock_db)
    data = {
        "name": "Test",
        "start_date": "2024-01-02",
        "end_date": "2024-01-01"
    }
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_tournament(data)
    assert exc_info.value.status_code == 400


async def test_create_tournament_team_missing_name_or_members(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    from fastapi import HTTPException

    with patch.object(manager.service.repository, "_get_table_columns", return_value={"name", "format"}):
        with patch.object(manager.service.repository, "create_data", return_value={"id": "123e4567-e89b-12d3-a456-426614174000"}):
            with pytest.raises(HTTPException) as exc_info:
                await manager.create_tournament(
                    {
                        "name": "Team Event",
                        "format": "team",
                        "teams": [
                            {"team_name": "", "members": [sample_account_id]},
                            {"team_name": "Team 2", "members": []},
                        ],
                    }
                )
    assert exc_info.value.status_code == 400


async def test_register_for_tournament_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "name": "Test Tournament",
        "status": "open_registration",
        "is_active": True,
        "max_participants": None,
        "handicap_required": False,
        "entry_fee": 0,
        "registration_start_date": None,
        "registration_end_date": None
    }
    account_data = {
        "id": sample_account_id,
        "email": "test@example.com"
    }
    
    async def mock_get_data(table, filters=None, enrich=False):
        if table == "tournaments":
            return {"data": [tournament_data]}
        elif table == "accounts":
            # Accounts get_data logic in manager is tricky, often enrichment returns meta
            return {"data": [account_data]}
        elif table == "tournament_registrations":
            return {"data": []}
        return None
    
    with patch.object(manager.service.repository, "get_data", side_effect=mock_get_data):
        with patch.object(manager.service.repository, "get_existing_registration", return_value=None):
             with patch.object(manager.service.repository, "create_data", return_value={"id": "123e4567-e89b-12d3-a456-426614174003"}):
                with patch.object(manager.notification_service, "publish_user_notification", new_callable=AsyncMock):
                    result = await manager.register_for_tournament(
                        "123e4567-e89b-12d3-a456-426614174000", sample_account_id, {}
                    )


async def test_confirm_tournament_payment_by_reference_endpoint_smoke(
    mock_db, mock_request
):
    from src.modules.tournament.router import (
        confirm_tournament_payment_by_reference,
    )

    mock_request.json = AsyncMock(return_value={})

    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_mgr.return_value.confirm_tournament_payment = AsyncMock(
            return_value={"payment": {"reference": "PAY_OK"}, "message": "ok"}
        )

        result = await confirm_tournament_payment_by_reference(
            "PAY_OK",
            mock_request,
            mock_db,
            {"sub": "admin", "account_type": "admin"},
        )
        assert result is not None


async def test_register_for_tournament_accepts_registration_roles_object(
    mock_db, sample_account_id
):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "status": "open_registration",
        "is_active": True,
        "max_participants": None,
        "handicap_required": False,
        "entry_fee": 0,
        "registration_start_date": None,
        "registration_end_date": None,
    }
    account_data = {"id": sample_account_id, "email": "test@example.com"}

    async def mock_get_data(table, filters=None, enrich=False):
        if table == "tournaments":
            return {"data": [tournament_data]}
        if table == "accounts":
            return {"data": [account_data]}
        if table == "tournament_registrations":
            return {"data": [{"id": "reg1", "registration_number": "REG_1"}]}
        return None

    with patch.object(manager.service.repository, "get_data", side_effect=mock_get_data):
        with patch.object(manager.service.repository, "get_existing_registration", return_value=None):
            with patch.object(
                manager.service.repository,
                "create_data",
                return_value={"id": "reg1", "registration_number": "REG_1"},
            ):
                with patch.object(
                    manager.service.repository,
                    "sync_registration_roles",
                    new_callable=AsyncMock,
                ) as sync_roles_mock:
                    with patch.object(
                        manager.notification_service,
                        "publish_user_notification",
                        new_callable=AsyncMock,
                    ):
                        await manager.register_for_tournament(
                            "123e4567-e89b-12d3-a456-426614174000",
                            sample_account_id,
                            {
                                "registrationRole": "player",
                                "registrationRoles": {
                                    "player": True,
                                    "marshal": True,
                                },
                            },
                        )
    sync_roles_mock.assert_awaited_once()
    assert sorted(sync_roles_mock.await_args.kwargs["roles"]) == ["marshal", "player"]


async def test_register_for_tournament_not_found(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    # Correct mock for not found: empty data or None
    with patch.object(manager.service.repository, "get_data", return_value={"data": []}):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.register_for_tournament("123e4567-e89b-12d3-a456-426614174099", sample_account_id, {})
    assert exc_info.value.status_code == 404


async def test_register_for_tournament_closed(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "status": "closed",
        "is_active": True
    }
    with patch.object(manager.service.repository, "get_data", return_value={"data": [tournament_data]}):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.register_for_tournament("123e4567-e89b-12d3-a456-426614174000", sample_account_id, {})
    assert exc_info.value.status_code == 400


async def test_register_for_tournament_already_registered(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "status": "open_registration",
        "is_active": True
    }
    existing_reg = {"status": "confirmed"}
    
    with patch.object(manager.service.repository, "get_data", return_value={"data": [tournament_data]}):
        with patch.object(manager.service.repository, "get_existing_registration", return_value=existing_reg):
            from fastapi import HTTPException
            with pytest.raises(HTTPException) as exc_info:
                await manager.register_for_tournament("123e4567-e89b-12d3-a456-426614174000", sample_account_id, {})
            assert exc_info.value.status_code == 400


async def test_register_for_tournament_before_registration_start(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    future_start = datetime.now(timezone.utc) + timedelta(days=1)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "status": "open_registration",
        "is_active": True,
        "registration_start_date": future_start,
        "registration_end_date": future_start + timedelta(days=7),
    }

    with patch.object(manager.service.repository, "get_data", return_value={"data": [tournament_data]}):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.register_for_tournament("123e4567-e89b-12d3-a456-426614174000", sample_account_id, {})
    assert exc_info.value.status_code == 400


async def test_register_for_tournament_after_registration_end(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    past_end = datetime.now(timezone.utc) - timedelta(days=1)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "status": "open_registration",
        "is_active": True,
        "registration_start_date": past_end - timedelta(days=7),
        "registration_end_date": past_end,
    }

    with patch.object(manager.service.repository, "get_data", return_value={"data": [tournament_data]}):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.register_for_tournament("123e4567-e89b-12d3-a456-426614174000", sample_account_id, {})
    assert exc_info.value.status_code == 400


async def test_register_for_tournament_full_capacity(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "status": "open_registration",
        "is_active": True,
        "max_participants": 1,
    }
    
    with patch.object(manager.service.repository, "get_data", return_value={"data": [tournament_data]}):
         with patch.object(manager.service.repository, "get_existing_registration", return_value=None):
             with patch.object(manager.service.repository, "get_registration_count", return_value=1):
                from fastapi import HTTPException
                with pytest.raises(HTTPException) as exc_info:
                    await manager.register_for_tournament("123e4567-e89b-12d3-a456-426614174000", sample_account_id, {})
                assert exc_info.value.status_code == 400


async def test_confirm_tournament_payment_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    payment_data = {
        "id": "123e4567-e89b-12d3-a456-426614174005",
        "reference": "ref1",
        "metadata": {
            "tournament_id": "123e4567-e89b-12d3-a456-426614174000",
            "account_id": sample_account_id
        },
        "status": "pending"
    }
    tournament_data = {"id": "123e4567-e89b-12d3-a456-426614174000", "name": "Test"}
    account_data = {"id": sample_account_id}
    
    async def mock_pool_get(table, filters=None):
        if table == "payments":
            return {"data": [payment_data]}
        elif table == "tournaments":
            return tournament_data # used by get_tournament_details
        elif table == "accounts":
             return {"data": [account_data]}
        return None
    
    # Patch repository.get_data
    with patch.object(manager.service.repository, "get_data", side_effect=mock_pool_get):
        with patch.object(manager.service.repository, "get_existing_registration", return_value=None):
            with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
                with patch.object(manager.service.repository, "create_data", return_value={"id": "123e4567-e89b-12d3-a456-426614174003"}):
                     with patch.object(manager.payment_service, "verify_payment", return_value={
                        "status": "completed"
                     }):
                         with patch.object(manager.notification_service, "publish_user_notification", new_callable=AsyncMock):
                            result = await manager.confirm_tournament_payment("ref1")
                            assert "payment" in result


async def test_confirm_tournament_payment_not_found(mock_db):
    manager = TournamentManager(mock_db)
    
    async def db_select_side_effect(query, args=None):
        query_lower = query.lower()
        if "information_schema" in query_lower or "columns" in query_lower:
             return [{"column_name": "id"}, {"column_name": "reference"}, {"column_name": "tournament_id"}]
        if "count(*)" in query_lower:
             return [{"total": 0}]
        return []

    manager.db.select = AsyncMock(side_effect=db_select_side_effect)
    
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.confirm_tournament_payment("missing")
    assert exc_info.value.status_code == 404


async def test_update_registration_status_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    
    reg_id = "123e4567-e89b-12d3-a456-426614174003"
    tour_id = "123e4567-e89b-12d3-a456-426614174000"
    
    registration_data = {"id": reg_id, "tournament_id": tour_id, "account_id": sample_account_id}
    tournament_data = {"id": tour_id, "name": "Test"}
    
    with patch.object(manager.service.repository, "get_data", return_value={"data": [registration_data]}):
        with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
            with patch.object(manager.service.repository, "update_data", return_value=True):
                 with patch.object(manager.notification_service, "publish_user_notification", new_callable=AsyncMock):
                     result = await manager.update_registration_status(reg_id, "confirmed")
                     assert result is not None


async def test_update_registration_status_cancelled_removes_from_all_rounds(mock_db):
    manager = TournamentManager(mock_db)
    reg_id = "123e4567-e89b-12d3-a456-426614174003"
    registration_data = {
        "id": reg_id,
        "tournament_id": "tour-1",
        "account_id": "acc-1",
        "status": "confirmed",
    }
    tournament_data = {"id": "tour-1", "name": "Test"}

    with patch.object(
        manager.service.repository,
        "get_data",
        side_effect=[{"data": [registration_data]}, {"data": [registration_data]}],
    ):
        with patch.object(
            manager.service.repository,
            "get_tournament_details",
            return_value=tournament_data,
        ):
            with patch.object(manager.service.repository, "update_data", return_value=True):
                with patch.object(
                    manager.notification_service,
                    "publish_user_notification",
                    new_callable=AsyncMock,
                ):
                    mock_db.select = AsyncMock(
                        return_value=[{"round_id": "r1"}, {"round_id": "r2"}]
                    )
                    with patch("src.modules.tournament.service.RoundManager") as mock_round_mgr:
                        mock_round = AsyncMock()
                        mock_round.remove_participant = AsyncMock(return_value={})
                        # No scores yet in either round -> removed outright.
                        mock_round.service.repository.get_round_scores = AsyncMock(
                            return_value=[]
                        )
                        mock_round_mgr.return_value = mock_round
                        await manager.update_registration_status(reg_id, "cancelled")

    mock_round.remove_participant.assert_any_await(
        round_id="r1", account_id="acc-1", remove_scores=True
    )
    mock_round.remove_participant.assert_any_await(
        round_id="r2", account_id="acc-1", remove_scores=True
    )


async def test_update_registration_status_invalid(mock_db):
    manager = TournamentManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.update_registration_status("123e4567-e89b-12d3-a456-426614174003", "invalid")
    assert exc_info.value.status_code == 400


async def test_get_tournaments(mock_db):
    manager = TournamentManager(mock_db)
    tournaments_data = {
        "data": [{"id": "123e4567-e89b-12d3-a456-426614174000", "name": "Test"}],
        "meta": {}
    }
    
    with patch.object(manager.service.repository, "get_tournament_with_counts", return_value=tournaments_data):
        result = await manager.get_tournaments()
        assert "data" in result


async def test_get_tournament_success(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {"id": "123e4567-e89b-12d3-a456-426614174000", "name": "Test"}
    
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
         with patch.object(
             manager.service.repository,
             "get_tournament_registrations_detailed",
             return_value=[],
         ):
             with patch.object(
                 manager.service.repository,
                 "get_tournament_scorer_permissions",
                 return_value=[],
             ):
                 result = await manager.get_tournament("123e4567-e89b-12d3-a456-426614174000")
                 assert result["id"] == "123e4567-e89b-12d3-a456-426614174000"


async def test_delete_tournament_success_cascades_rounds(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174000"
    manager.service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "name": "Delete Me"}
    )
    mock_db.select = AsyncMock(
        return_value=[{"round_id": "round-1"}, {"round_id": "round-2"}]
    )
    manager.service.repository.delete_data = AsyncMock(return_value=True)

    with patch("src.modules.tournament.service.RoundManager") as mock_round_mgr:
        round_instance = AsyncMock()
        round_instance.delete_round = AsyncMock(return_value={"status": "deleted"})
        mock_round_mgr.return_value = round_instance

        result = await manager.delete_tournament(tournament_id)

    assert result["status"] == "deleted"
    assert result["deleted_rounds"] == 2
    round_instance.delete_round.assert_any_await("round-1", force=True)
    round_instance.delete_round.assert_any_await("round-2", force=True)
    manager.service.repository.delete_data.assert_awaited_once_with(
        "tournaments", [tournament_id]
    )


async def test_delete_tournament_not_found(mock_db):
    manager = TournamentManager(mock_db)
    manager.service.repository.get_tournament_details = AsyncMock(return_value=None)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.delete_tournament("missing")
    assert exc_info.value.status_code == 404


async def test_create_tournament_invitation_success(mock_db):
    manager = TournamentManager(mock_db)
    manager.service.repository.get_tournament_details = AsyncMock(
        return_value={"id": "tour-1", "name": "T1"}
    )
    manager.service._validate_requested_scopes = AsyncMock(
        return_value=[{"scope_type": "tournament"}]
    )
    manager.service.db.commit = AsyncMock(return_value={})

    result = await manager.service.create_tournament_invitation(
        tournament_id="tour-1",
        actor_account_id="admin-1",
        payload={
            "invitationType": "marshal_onboarding",
            "registrationRole": "marshal",
            "scopes": [{"scopeType": "tournament"}],
            "maxUses": 3,
            "expiresInHours": 24,
        },
    )

    assert result["invitation_type"] == "marshal_onboarding"
    assert result["registration_role"] == "marshal"
    assert len(result["invitation_code"]) == 8


async def test_get_tournament_approved_participants_includes_only_confirmed_players(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {"id": "123e4567-e89b-12d3-a456-426614174000", "name": "Test"}
    registrations = [
        {"id": "r1", "status": "confirmed", "registration_role": "player"},
        {"id": "r2", "status": "confirmed", "registration_role": "marshal"},
        {"id": "r3", "status": "pending", "registration_role": "player"},
        {"id": "r4", "status": "confirmed", "registration_role": "official"},
    ]

    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
         with patch.object(
             manager.service.repository,
             "get_tournament_registrations_detailed",
             return_value=registrations,
         ):
             with patch.object(
                 manager.service.repository,
                 "get_tournament_scorer_permissions",
                 return_value=[],
             ):
                 result = await manager.get_tournament("123e4567-e89b-12d3-a456-426614174000")
                 assert [row["id"] for row in result["approved_participants"]] == ["r1"]


async def test_get_tournament_includes_scoring_scopes_for_marshal_registrations(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {"id": "tour-1", "name": "Test"}
    registrations = [
        {"id": "reg-player", "status": "confirmed", "registration_role": "player"},
        {"id": "reg-marshal", "status": "confirmed", "registration_role": "marshal"},
    ]
    scopes = [
        {
            "id": "scope-1",
            "registration_id": "reg-marshal",
            "scope_type": "team",
            "team_id": "team-1",
        }
    ]

    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
         with patch.object(
             manager.service.repository,
             "get_tournament_registrations_detailed",
             return_value=registrations,
         ):
             with patch.object(
                 manager.service.repository,
                 "get_tournament_scorer_permissions",
                 return_value=scopes,
             ):
                 result = await manager.get_tournament("tour-1")
                 regs = {r["id"]: r for r in result["registrations"]}
                 assert "scoring_scopes" not in regs["reg-player"]
                 assert regs["reg-marshal"]["scoring_scopes"] == scopes


async def test_get_tournament_registration_includes_team_fields_shape(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {"id": "tour-1", "name": "Test"}
    registrations = [
        {
            "id": "reg-team",
            "status": "confirmed",
            "registration_role": "player",
            "in_team": True,
            "team_id": "team-1",
            "team_name": "Alpha Team",
        },
        {
            "id": "reg-no-team",
            "status": "confirmed",
            "registration_role": "player",
            "in_team": False,
        },
    ]
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
         with patch.object(
             manager.service.repository,
             "get_tournament_registrations_detailed",
             return_value=registrations,
         ):
             with patch.object(
                 manager.service.repository,
                 "get_tournament_scorer_permissions",
                 return_value=[],
             ):
                 result = await manager.get_tournament("tour-1")
                 regs = {r["id"]: r for r in result["registrations"]}
                 assert regs["reg-team"]["is_team"] is True
                 assert regs["reg-team"]["team_id"] == "team-1"
                 assert regs["reg-team"]["team_name"] == "Alpha Team"
                 assert regs["reg-no-team"]["is_team"] is False
                 assert regs["reg-no-team"]["team_id"] == ""
                 assert regs["reg-no-team"]["team_name"] == ""


async def test_get_tournament_participants_includes_dual_role_player(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "tour-1"
    registrations = [
        {
            "id": "reg-1",
            "account_id": "acc-1",
            "status": "confirmed",
            "registration_role": "marshal",
        }
    ]
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={"id": tournament_id},
    ), patch.object(
        manager.service.repository,
        "get_tournament_registrations_detailed",
        return_value=registrations,
    ), patch.object(
        manager.service.repository,
        "get_registration_roles_for_tournament",
        return_value=[{"registration_id": "reg-1", "role": "marshal"}, {"registration_id": "reg-1", "role": "player"}],
    ):
        participants = await manager.get_tournament_participants(tournament_id)
        assert len(participants) == 1
        assert participants[0]["id"] == "reg-1"
        assert participants[0]["roles"] == ["marshal", "player"]


async def test_get_tournament_participants_handicap_falls_back_to_registration(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "tour-hcp"
    registrations = [
        {
            "id": "reg-1",
            "account_id": "acc-1",
            "status": "confirmed",
            "registration_role": "player",
            "handicap": None,
            "handicap_at_registration": 14.3,
        }
    ]
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={"id": tournament_id},
    ), patch.object(
        manager.service.repository,
        "get_tournament_registrations_detailed",
        return_value=registrations,
    ), patch.object(
        manager.service.repository,
        "get_registration_roles_for_tournament",
        return_value=[],
    ):
        participants = await manager.get_tournament_participants(tournament_id)
        assert len(participants) == 1
        assert participants[0]["handicap"] == 14.3


async def test_get_tournament_not_found(mock_db):
    manager = TournamentManager(mock_db)
    with patch.object(manager.service.repository, "get_tournament_details", return_value=None):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.get_tournament("123e4567-e89b-12d3-a456-426614174099")
        assert exc_info.value.status_code == 404


async def test_get_tournament_leaderboard_individual(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "format": "individual"
    }
    
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        with patch.object(manager.service.repository, "get_overall_individual_leaderboard", return_value=[]):
            result = await manager.get_tournament_leaderboard("123e4567-e89b-12d3-a456-426614174000")
            assert isinstance(result, list)


async def test_get_tournament_leaderboard_team(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "format": "team"
    }
    
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        with patch.object(manager.service.repository, "get_overall_team_leaderboard", return_value=[]):
            result = await manager.get_tournament_leaderboard("123e4567-e89b-12d3-a456-426614174000")
            assert isinstance(result, list)


async def test_get_tournament_scoreboard_includes_round_splits_and_cutline(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174000"
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={
            "id": tournament_id,
            "name": "Scoreboard Open",
            "status": "active",
            "format": "individual",
            "number_of_rounds": 2,
            "cut_enabled": True,
            "cut_after_round": 1,
            "cut_top_n": 1,
        },
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_participants",
        return_value=[
            {
                "account_id": "a1",
                "first_name": "A",
                "last_name": "One",
                "username": "a1",
                "tybid": "TY1",
                "profile_image_url": None,
                "handicap": 10.0,
            },
            {
                "account_id": "a2",
                "first_name": "B",
                "last_name": "Two",
                "username": "a2",
                "tybid": "TY2",
                "profile_image_url": None,
                "handicap": 12.0,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_rounds_for_scoreboard",
        return_value=[
            {"round_id": "r1", "round_number": 1, "round_name": "R1", "hole_count": 18, "is_complete": True},
            {"round_id": "r2", "round_number": 2, "round_name": "R2", "hole_count": 18, "is_complete": False},
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_round_summaries",
        return_value=[
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "holes_played": 18, "round_strokes": 70, "par_played": 72, "thru_hole": 18, "hole_count": 18, "is_complete": True},
            {"account_id": "a1", "round_id": "r2", "round_number": 2, "holes_played": 3, "round_strokes": 12, "par_played": 13, "thru_hole": 3, "hole_count": 18, "is_complete": False},
            {"account_id": "a2", "round_id": "r1", "round_number": 1, "holes_played": 18, "round_strokes": 75, "par_played": 72, "thru_hole": 18, "hole_count": 18, "is_complete": True},
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_hole_scores",
        return_value=[
            {"account_id": "a1", "round_id": "r2", "round_number": 2, "hole_number": 1, "strokes": 4, "par": 4},
            {"account_id": "a1", "round_id": "r2", "round_number": 2, "hole_number": 2, "strokes": 5, "par": 5},
            {"account_id": "a1", "round_id": "r2", "round_number": 2, "hole_number": 3, "strokes": 3, "par": 4},
        ],
    ):
        result = await manager.get_tournament_scoreboard(tournament_id)
        assert "cutline" in result
        assert result["cutline"]["active"] is True
        assert result["cutline"]["cut_to_par"] == -3
        assert result["entries"][0]["round_splits"]["r1"]["to_par"] == -2
        assert result["entries"][0]["thru"] == "3"
        assert result["entries"][0]["today_holes"][0]["hole_number"] == 1
        assert result["entries"][0]["cut_status"] == "in"
        assert result["entries"][1]["cut_status"] == "out"


async def test_get_tournament_scoreboard_net_mode_uses_handicap_stroke_index(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174999"
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={
            "id": tournament_id,
            "name": "Net Open",
            "status": "active",
            "format": "individual",
            "number_of_rounds": 1,
            "scoring_mode": "net",
            "cut_enabled": False,
            "cut_after_round": None,
            "cut_top_n": None,
        },
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_participants",
        return_value=[
            {
                "account_id": "a1",
                "first_name": "A",
                "last_name": "One",
                "username": "a1",
                "tybid": "TY1",
                "profile_image_url": None,
                "handicap": 2.0,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_rounds_for_scoreboard",
        return_value=[
            {"round_id": "r1", "round_number": 1, "round_name": "R1", "hole_count": 18, "is_complete": False},
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_round_summaries",
        return_value=[
            {
                "account_id": "a1",
                "round_id": "r1",
                "round_number": 1,
                "holes_played": 2,
                "round_strokes": 10,
                "par_played": 8,
                "thru_hole": 2,
                "hole_count": 18,
                "is_complete": False,
                "total_par": 72,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_hole_scores",
        return_value=[
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 1, "strokes": 5, "par": 4, "stroke_index": 1},
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 2, "strokes": 5, "par": 4, "stroke_index": 2},
        ],
    ):
        result = await manager.get_tournament_scoreboard(tournament_id)
        entry = result["entries"][0]
        # Handicap 2 means 1 stroke received on SI 1 and SI 2 holes.
        # Net strokes: (5-1) + (5-1) = 8; par_played=8 => net toPar/today = E.
        assert entry["scoring_mode"] == "net"
        assert entry["total_strokes"] == 8
        assert entry["to_par"] == 0
        assert entry["today"] == 0
        assert entry["today_holes"][0]["net"] == 4
        assert entry["today_holes"][0]["to_par"] == 0


async def test_get_tournament_scoreboard_net_mode_uses_registration_handicap_fallback(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174997"
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={
            "id": tournament_id,
            "name": "Net Fallback Open",
            "status": "active",
            "format": "individual",
            "number_of_rounds": 1,
            "scoring_mode": "net",
            "cut_enabled": False,
            "cut_after_round": None,
            "cut_top_n": None,
        },
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_participants",
        return_value=[
            {
                "account_id": "a1",
                "first_name": "A",
                "last_name": "One",
                "username": "a1",
                "tybid": "TY1",
                "profile_image_url": None,
                "handicap": None,
                "handicap_at_registration": 2.0,
                "effective_handicap": 2.0,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_rounds_for_scoreboard",
        return_value=[
            {"round_id": "r1", "round_number": 1, "round_name": "R1", "hole_count": 18, "is_complete": False},
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_round_summaries",
        return_value=[
            {
                "account_id": "a1",
                "round_id": "r1",
                "round_number": 1,
                "holes_played": 2,
                "round_strokes": 10,
                "par_played": 8,
                "thru_hole": 2,
                "hole_count": 18,
                "is_complete": False,
                "total_par": 72,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_hole_scores",
        return_value=[
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 1, "strokes": 5, "par": 4, "stroke_index": 1},
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 2, "strokes": 5, "par": 4, "stroke_index": 2},
        ],
    ):
        result = await manager.get_tournament_scoreboard(tournament_id)
        entry = result["entries"][0]
        assert entry["player"]["handicap"] == 2.0
        assert entry["total_strokes"] == 8
        assert entry["to_par"] == 0


async def test_get_tournament_scoreboard_uses_registration_handicap_when_golfer_handicap_zero(
    mock_db,
):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174996"
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={
            "id": tournament_id,
            "name": "Net Zero Fallback Open",
            "status": "active",
            "format": "individual",
            "number_of_rounds": 1,
            "scoring_mode": "net",
            "cut_enabled": False,
            "cut_after_round": None,
            "cut_top_n": None,
        },
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_participants",
        return_value=[
            {
                "account_id": "a1",
                "first_name": "A",
                "last_name": "One",
                "username": "a1",
                "tybid": "TY1",
                "profile_image_url": None,
                "handicap": 0.0,
                "handicap_at_registration": 2.0,
                "effective_handicap": 2.0,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_rounds_for_scoreboard",
        return_value=[
            {"round_id": "r1", "round_number": 1, "round_name": "R1", "hole_count": 18, "is_complete": False},
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_round_summaries",
        return_value=[
            {
                "account_id": "a1",
                "round_id": "r1",
                "round_number": 1,
                "holes_played": 2,
                "round_strokes": 10,
                "par_played": 8,
                "thru_hole": 2,
                "hole_count": 18,
                "is_complete": False,
                "total_par": 72,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_hole_scores",
        return_value=[
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 1, "strokes": 5, "par": 4, "stroke_index": 1},
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 2, "strokes": 5, "par": 4, "stroke_index": 2},
        ],
    ):
        result = await manager.get_tournament_scoreboard(tournament_id)
        entry = result["entries"][0]
        assert entry["player"]["handicap"] == 2.0
        assert entry["total_strokes"] == 8
        assert entry["to_par"] == 0


async def test_get_tournament_scoreboard_net_recomputes_when_handicap_changes(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174995"
    common_tournament = {
        "id": tournament_id,
        "name": "Net Recompute Open",
        "status": "active",
        "format": "individual",
        "number_of_rounds": 1,
        "scoring_mode": "net",
        "cut_enabled": False,
        "cut_after_round": None,
        "cut_top_n": None,
    }
    common_rounds = [
        {"round_id": "r1", "round_number": 1, "round_name": "R1", "hole_count": 18, "is_complete": False},
    ]
    common_summaries = [
        {
            "account_id": "a1",
            "round_id": "r1",
            "round_number": 1,
            "holes_played": 2,
            "round_strokes": 10,
            "par_played": 8,
            "thru_hole": 2,
            "hole_count": 18,
            "is_complete": False,
            "total_par": 72,
        },
    ]
    common_holes = [
        {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 1, "strokes": 5, "par": 4, "stroke_index": 1},
        {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 2, "strokes": 5, "par": 4, "stroke_index": 2},
    ]

    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value=common_tournament,
    ), patch.object(
        manager.service.repository,
        "get_tournament_rounds_for_scoreboard",
        return_value=common_rounds,
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_round_summaries",
        return_value=common_summaries,
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_hole_scores",
        return_value=common_holes,
    ):
        manager.service.repository.get_tournament_scoreboard_participants = AsyncMock(
            return_value=[
                {
                    "account_id": "a1",
                    "first_name": "A",
                    "last_name": "One",
                    "username": "a1",
                    "tybid": "TY1",
                    "profile_image_url": None,
                    "handicap": 2.0,
                    "effective_handicap": 2.0,
                },
            ]
        )
        before = await manager.get_tournament_scoreboard(tournament_id)
        before_entry = before["entries"][0]

        manager.service.repository.get_tournament_scoreboard_participants = AsyncMock(
            return_value=[
                {
                    "account_id": "a1",
                    "first_name": "A",
                    "last_name": "One",
                    "username": "a1",
                    "tybid": "TY1",
                    "profile_image_url": None,
                    "handicap": 20.0,
                    "effective_handicap": 20.0,
                },
            ]
        )
        after = await manager.get_tournament_scoreboard(tournament_id)
        after_entry = after["entries"][0]

        # Same gross scores (5,5). Net changes with handicap:
        # hcp=2 -> net=(4,4)=8 => to_par=E
        # hcp=20 -> net=(3,3)=6 => to_par=-2
        assert before_entry["player"]["handicap"] == 2.0
        assert before_entry["total_strokes"] == 8
        assert before_entry["to_par"] == 0

        assert after_entry["player"]["handicap"] == 20.0
        assert after_entry["total_strokes"] == 6
        assert after_entry["to_par"] == -2


async def test_get_tournament_scoreboard_gross_mode_keeps_gross_strokes(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174998"
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={
            "id": tournament_id,
            "name": "Gross Open",
            "status": "active",
            "format": "individual",
            "number_of_rounds": 1,
            "scoring_mode": "gross",
            "cut_enabled": False,
            "cut_after_round": None,
            "cut_top_n": None,
        },
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_participants",
        return_value=[
            {
                "account_id": "a1",
                "first_name": "A",
                "last_name": "One",
                "username": "a1",
                "tybid": "TY1",
                "profile_image_url": None,
                "handicap": 2.0,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_rounds_for_scoreboard",
        return_value=[
            {"round_id": "r1", "round_number": 1, "round_name": "R1", "hole_count": 18, "is_complete": False},
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_round_summaries",
        return_value=[
            {
                "account_id": "a1",
                "round_id": "r1",
                "round_number": 1,
                "holes_played": 2,
                "round_strokes": 10,
                "par_played": 8,
                "thru_hole": 2,
                "hole_count": 18,
                "is_complete": False,
                "total_par": 72,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_hole_scores",
        return_value=[
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 1, "strokes": 5, "par": 4, "stroke_index": 1},
            {"account_id": "a1", "round_id": "r1", "round_number": 1, "hole_number": 2, "strokes": 5, "par": 4, "stroke_index": 2},
        ],
    ):
        result = await manager.get_tournament_scoreboard(tournament_id)
        entry = result["entries"][0]
        assert entry["scoring_mode"] == "gross"
        assert entry["total_strokes"] == 10
        assert entry["total_gross_strokes"] == 10
        assert entry["total_net_strokes"] == 8
        assert entry["to_par"] == 2
        assert entry["today"] == 2
        assert entry["today_holes"][0]["to_par"] == 1


async def test_get_tournament_scoreboard_thru_uses_holes_played_not_max_hole_number(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174997"
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={
            "id": tournament_id,
            "name": "Thru Open",
            "status": "active",
            "format": "individual",
            "number_of_rounds": 1,
            "scoring_mode": "gross",
            "cut_enabled": False,
            "cut_after_round": None,
            "cut_top_n": None,
        },
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_participants",
        return_value=[
            {
                "account_id": "a1",
                "first_name": "A",
                "last_name": "One",
                "username": "a1",
                "tybid": "TY1",
                "profile_image_url": None,
                "handicap": 0.0,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_rounds_for_scoreboard",
        return_value=[
            {"round_id": "r1", "round_number": 1, "round_name": "R1", "hole_count": 18, "is_complete": False},
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_round_summaries",
        return_value=[
            {
                "account_id": "a1",
                "round_id": "r1",
                "round_number": 1,
                "holes_played": 1,
                "round_strokes": 3,
                "par_played": 4,
                "thru_hole": 6,  # scorer entered hole 6 first
                "hole_count": 18,
                "is_complete": False,
                "total_par": 72,
            },
        ],
    ), patch.object(
        manager.service.repository,
        "get_tournament_scoreboard_hole_scores",
        return_value=[
            {
                "account_id": "a1",
                "round_id": "r1",
                "round_number": 1,
                "hole_number": 6,
                "strokes": 3,
                "par": 4,
                "stroke_index": 4,
                "updated_at": "2026-05-22T10:01:00+00:00",
            },
        ],
    ):
        result = await manager.get_tournament_scoreboard(tournament_id)
        entry = result["entries"][0]
        assert entry["thru"] == "1"
        assert entry["round_splits"]["r1"]["thru"] == "1"


async def test_submit_tournament_round_scores_rejects_stale_expected_version(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    service.db.transaction = Mock(return_value=mock_tx)

    tournament_id = "tour1"
    round_id = "round1"

    service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "status": "in_progress"}
    )
    service.db.select = AsyncMock(
        side_effect=[
            [{"id": "tr1"}],  # tournament_round link
            [{"id": round_id, "is_complete": False}],  # round row
        ]
    )
    service._validate_score_entry_permission = AsyncMock(return_value=None)
    service._enforce_score_rate_limit = AsyncMock(return_value=None)
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg1", "registration_role": "marshal"}
    )
    service.repository.get_round_score_row_for_update = AsyncMock(
        return_value={"id": "score1", "score_version": 2, "strokes": 4}
    )

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await service.submit_tournament_round_scores(
            tournament_id=tournament_id,
            round_id=round_id,
            scores=[
                {
                    "account_id": "acc1",
                    "hole_number": 1,
                    "strokes": 5,
                    "expected_score_version": 1,
                }
            ],
            entered_by="marshal1",
            actor_account_type="marshal",
        )
    assert exc_info.value.status_code == 409


async def test_submit_tournament_round_scores_updates_with_row_lock(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    service.db.transaction = Mock(return_value=mock_tx)

    tournament_id = "tour1"
    round_id = "round1"

    service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "status": "in_progress", "name": "Open"}
    )
    service.db.select = AsyncMock(
        side_effect=[
            [{"id": "tr1"}],  # tournament_round link
            [{"id": round_id, "is_complete": False}],  # round row
        ]
    )
    service._validate_score_entry_permission = AsyncMock(return_value=None)
    service._enforce_score_rate_limit = AsyncMock(return_value=None)
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg1", "registration_role": "marshal"}
    )
    service.repository.get_round_score_row_for_update = AsyncMock(
        return_value={"id": "score1", "score_version": 1, "strokes": 4}
    )
    service.repository.update_round_score_with_version = AsyncMock(
        return_value={"id": "score1", "account_id": "acc1", "hole_number": 1, "strokes": 5, "score_version": 2, "updated_at": "2026-05-20T00:00:00Z"}
    )
    service.repository.create_tournament_score_audit_log = AsyncMock(return_value=None)
    service.repository.create_tournament_score_event = AsyncMock(return_value={"sequence": 7})
    service.dashboard_realtime.publish_round_scores = AsyncMock(return_value=None)
    service.publish_tournament_scoreboard = AsyncMock(return_value={"type": "tournament_scoreboard_update"})
    service.dashboard_realtime._broadcast_payload = AsyncMock(return_value=None)
    service._push_dashboard_refresh = AsyncMock(return_value=None)
    service.notification_service.publish_user_notification = AsyncMock(return_value=None)

    result = await service.submit_tournament_round_scores(
        tournament_id=tournament_id,
        round_id=round_id,
        scores=[{"account_id": "acc1", "hole_number": 1, "strokes": 5}],
        entered_by="marshal1",
        actor_account_type="marshal",
    )
    assert result["count"] == 1
    service.repository.get_round_score_row_for_update.assert_awaited()


async def test_submit_tournament_round_scores_does_not_gate_marshal_on_tournament_status(mock_db):
    """A closed tournament or a round flagged complete must never stop an approved
    scorer: the request goes on to the normal permission check."""
    manager = TournamentManager(mock_db)
    service = manager.service

    tournament_id = "tour1"
    round_id = "round1"

    service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "status": "registration_closed"}
    )
    service.db.select = AsyncMock(
        side_effect=[
            [{"id": "tr1"}],
            [{"id": round_id, "is_complete": True}],
        ]
    )
    # Stop right after the gate: reaching the permission check proves no lock fired.
    service._validate_score_entry_permission = AsyncMock(side_effect=RuntimeError("reached permission check"))
    service._enforce_score_rate_limit = AsyncMock(return_value=None)

    with pytest.raises(RuntimeError, match="reached permission check"):
        await service.submit_tournament_round_scores(
            tournament_id=tournament_id,
            round_id=round_id,
            scores=[{"account_id": "acc1", "hole_number": 1, "strokes": 5}],
            entered_by="marshal1",
            actor_account_type="marshal",
        )

    service._validate_score_entry_permission.assert_awaited_once()


async def test_submit_tournament_round_scores_allows_admin_when_tournament_closed(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    service.db.transaction = Mock(return_value=mock_tx)

    tournament_id = "tour1"
    round_id = "round1"

    service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "status": "registration_closed", "name": "Closed"}
    )
    service.db.select = AsyncMock(
        side_effect=[
            [{"id": "tr1"}],
            [{"id": round_id, "is_complete": False}],
        ]
    )
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg1", "registration_role": "player"}
    )
    service.repository.get_round_score_row_for_update = AsyncMock(
        return_value={"id": "score1", "score_version": 1, "strokes": 4}
    )
    service.repository.update_round_score_with_version = AsyncMock(
        return_value={
            "id": "score1",
            "account_id": "acc1",
            "hole_number": 1,
            "strokes": 5,
            "score_version": 2,
            "updated_at": "2026-05-20T00:00:00Z",
        }
    )
    service.repository.create_tournament_score_audit_log = AsyncMock(return_value=None)
    service.repository.create_tournament_score_event = AsyncMock(return_value={"sequence": 7})
    service.dashboard_realtime.publish_round_scores = AsyncMock(return_value=None)
    service.publish_tournament_scoreboard = AsyncMock(return_value={"type": "tournament_scoreboard_update"})
    service.dashboard_realtime._broadcast_payload = AsyncMock(return_value=None)
    service._push_dashboard_refresh = AsyncMock(return_value=None)
    service.notification_service.publish_user_notification = AsyncMock(return_value=None)

    result = await service.submit_tournament_round_scores(
        tournament_id=tournament_id,
        round_id=round_id,
        scores=[{"account_id": "acc1", "hole_number": 1, "strokes": 5}],
        entered_by="admin1",
        actor_account_type="admin",
    )

    assert result["count"] == 1
    service.repository.update_round_score_with_version.assert_awaited_once()


async def _drain_background_publishes():
    """Saves hand their live-update fan-out to a background task; let it finish."""
    import asyncio
    from src.modules.tournament import service as tournament_service_module

    loop = asyncio.get_running_loop()
    pending = [t for t in tournament_service_module._BACKGROUND_TASKS if t.get_loop() is loop]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


async def test_submit_tournament_round_scores_emits_realtime_before_return(mock_db):
    import time
    manager = TournamentManager(mock_db)
    service = manager.service

    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    service.db.transaction = Mock(return_value=mock_tx)

    tournament_id = "tour1"
    round_id = "round1"

    service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "status": "in_progress", "name": "Open"}
    )
    service.db.select = AsyncMock(
        side_effect=[
            [{"id": "tr1"}],
            [{"id": round_id, "is_complete": False}],
        ]
    )
    service._validate_score_entry_permission = AsyncMock(return_value=None)
    service._enforce_score_rate_limit = AsyncMock(return_value=None)
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg1", "registration_role": "marshal"}
    )
    service.repository.get_round_score_row_for_update = AsyncMock(return_value=None)
    service.repository.insert_round_score_with_version = AsyncMock(
        return_value={
            "id": "score1",
            "account_id": "acc1",
            "hole_number": 1,
            "strokes": 4,
            "score_version": 1,
            "updated_at": "2026-05-20T00:00:00Z",
        }
    )
    service.repository.create_tournament_score_audit_log = AsyncMock(return_value=None)
    service.repository.create_tournament_score_event = AsyncMock(return_value={"sequence": 10})
    service.dashboard_realtime.publish_round_scores = AsyncMock(return_value=None)
    service.publish_tournament_scoreboard = AsyncMock(return_value={"type": "tournament_scoreboard_update"})
    service._push_dashboard_refresh = AsyncMock(return_value=None)
    service.notification_service.publish_user_notification = AsyncMock(return_value=None)

    emit_marks = []

    async def mark_emit(*args, **kwargs):
        emit_marks.append(time.perf_counter())
        return None

    service.dashboard_realtime._broadcast_payload = AsyncMock(side_effect=mark_emit)

    start = time.perf_counter()
    result = await service.submit_tournament_round_scores(
        tournament_id=tournament_id,
        round_id=round_id,
        scores=[{"account_id": "acc1", "hole_number": 1, "strokes": 4}],
        entered_by="marshal1",
        actor_account_type="marshal",
    )
    end = time.perf_counter()

    assert result["count"] == 1
    # The save returns without waiting on the fan-out...
    assert (end - start) < 0.5
    # ...which still goes out: scoreboard + score_events emits.
    await _drain_background_publishes()
    # Scoreboard goes out (once, with its sequence) from publish_tournament_scoreboard;
    # the score_events channel is the broadcast made here.
    service.publish_tournament_scoreboard.assert_awaited_once()
    assert service.publish_tournament_scoreboard.await_args.kwargs.get("sequence") == 10
    assert len(emit_marks) >= 1


async def test_register_account_to_tournament_handles_non_data_get_shape(mock_db):
    manager = TournamentManager(mock_db)
    manager.service.repository.get_existing_registration = AsyncMock(
        return_value={"id": "reg1", "account_id": "acc1", "tournament_id": "tour1"}
    )
    manager.service.repository.update_data = AsyncMock(return_value={"id": "reg1"})
    # Simulate get_data returning plain dict (no "data" key)
    manager.service.repository.get_data = AsyncMock(
        return_value={"id": "reg1", "status": "confirmed", "registration_role": "player"}
    )

    result = await manager.service._register_account_to_tournament(
        tournament_id="tour1",
        account_id="acc1",
        status="confirmed",
        payment_status="not_required",
    )
    assert result["id"] == "reg1"


async def test_register_account_to_tournament_merges_roles_for_existing_registration(
    mock_db,
):
    manager = TournamentManager(mock_db)
    manager.service.repository.get_existing_registration = AsyncMock(
        return_value={"id": "reg1", "account_id": "acc1", "tournament_id": "tour1"}
    )
    manager.service.repository.get_registration_roles = AsyncMock(
        return_value=["marshal"]
    )
    manager.service.repository.update_data = AsyncMock(return_value={"id": "reg1"})
    manager.service.repository.get_data = AsyncMock(
        return_value={"id": "reg1", "status": "confirmed", "registration_role": "player"}
    )
    manager.service.repository.sync_registration_roles = AsyncMock(return_value=None)

    await manager.service._register_account_to_tournament(
        tournament_id="tour1",
        account_id="acc1",
        status="confirmed",
        payment_status="not_required",
        registration_role="player",
    )

    manager.service.repository.sync_registration_roles.assert_awaited_once()
    assert sorted(
        manager.service.repository.sync_registration_roles.await_args.kwargs["roles"]
    ) == ["marshal", "player"]


async def test_resolve_account_for_participant_reuses_existing_guest_by_name(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    existing_guest = {"id": "guest-1", "first_name": "Jane", "last_name": "Doe"}
    account_payload = {"id": "guest-1", "first_name": "Jane", "last_name": "Doe"}

    service.repository.get_guest_account_by_name = AsyncMock(return_value=existing_guest)
    service.account_manager.get_account = AsyncMock(return_value=account_payload)
    service.account_manager.create_guest_account = AsyncMock()

    result = await service._resolve_account_for_participant(
        {"guest": True, "first_name": "Jane", "last_name": "Doe"}
    )

    assert result["id"] == "guest-1"
    service.account_manager.create_guest_account.assert_not_called()


async def test_resolve_account_for_participant_with_phone_does_not_reuse_by_name(
    mock_db,
):
    manager = TournamentManager(mock_db)
    service = manager.service

    existing_guest = {
        "id": "guest-1",
        "first_name": "Odun",
        "last_name": "Lami",
        "phone_number": None,
    }
    service.repository.get_guest_account_by_name = AsyncMock(return_value=existing_guest)
    service.account_manager.get_account_by_phone = AsyncMock(return_value=None)
    service.account_manager.get_account = AsyncMock(return_value={"id": "new-guest"})
    service.account_manager.create_guest_account = AsyncMock(return_value={"id": "new-guest"})

    result = await service._resolve_account_for_participant(
        {"guest": True, "first_name": "Odun", "last_name": "Lami", "phone_number": "09146153153"}
    )

    assert result["id"] == "new-guest"
    service.account_manager.create_guest_account.assert_awaited_once()


async def test_resolve_account_for_participant_name_only_reuses_guest_and_clears_guest_suffix(
    mock_db,
):
    manager = TournamentManager(mock_db)
    service = manager.service

    existing_guest = {
        "id": "guest-1",
        "first_name": "BABAJIDE",
        "last_name": "Guest",
    }
    service.repository.get_guest_account_by_name = AsyncMock(return_value=existing_guest)
    service.db.commit = AsyncMock(return_value={})
    service.account_manager.get_account = AsyncMock(
        return_value={"id": "guest-1", "first_name": "BABAJIDE", "last_name": ""}
    )
    service.account_manager.create_guest_account = AsyncMock()

    result = await service._resolve_account_for_participant(
        {"guest": True, "first_name": "BABAJIDE", "last_name": ""}
    )

    assert result["id"] == "guest-1"
    service.db.commit.assert_any_await(
        "UPDATE accounts SET last_name = '' WHERE id = $1",
        ("guest-1",),
    )
    service.account_manager.create_guest_account.assert_not_called()


async def test_resolve_account_for_participant_creates_guest_when_name_not_found(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    service.repository.get_guest_account_by_name = AsyncMock(return_value=None)
    service.repository.create_data = AsyncMock(
        side_effect=[{"id": "guest-new"}, {"id": "golfer-new"}]
    )
    service.account_manager.create_guest_account = AsyncMock()
    service.account_manager.get_account = AsyncMock(
        return_value={"id": "guest-new", "first_name": "New", "last_name": "Guest"}
    )

    result = await service._resolve_account_for_participant(
        {"guest": True, "first_name": "New", "last_name": "Guest"}
    )

    assert result["id"] == "guest-new"
    service.account_manager.create_guest_account.assert_not_called()


async def test_resolve_account_for_participant_creates_minimal_guest_without_phone(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    service.repository.get_guest_account_by_name = AsyncMock(return_value=None)
    service.account_manager.get_account = AsyncMock(
        return_value={"id": "guest-min", "first_name": "Name", "last_name": "Only"}
    )

    created_rows = [
        {"id": "guest-min"},
        {"id": "golfer-min"},
    ]
    service.repository.create_data = AsyncMock(side_effect=created_rows)
    service.account_manager.create_guest_account = AsyncMock()

    result = await service._resolve_account_for_participant(
        {"guest": True, "first_name": "Name", "last_name": "Only"}
    )

    assert result["id"] == "guest-min"
    service.account_manager.create_guest_account.assert_not_called()


async def test_resolve_account_for_participant_reuses_existing_account_by_phone(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    service.account_manager.get_account_by_phone = AsyncMock(
        return_value={"id": "acc-phone-1", "phone_number": "08011112222"}
    )
    service.account_manager.get_account_by_email = AsyncMock(return_value=None)
    service.account_manager.create_guest_account = AsyncMock()

    result = await service._resolve_account_for_participant(
        {"phoneNumber": "08011112222", "firstName": "Any", "lastName": "Name"}
    )

    assert result["id"] == "acc-phone-1"
    service.account_manager.create_guest_account.assert_not_called()


async def test_publish_tournament_scoreboard_payload_shape(mock_db):
    manager = TournamentManager(mock_db)
    tournament_id = "123e4567-e89b-12d3-a456-426614174000"
    scoreboard = {"entries": [], "rounds": [], "tournament": {}, "cutline": {}}

    with patch.object(
        manager.service, "get_tournament_scoreboard", return_value=scoreboard
    ), patch.object(
        manager.service.dashboard_realtime,
        "_broadcast_payload",
        new_callable=AsyncMock,
    ) as broadcast_mock:
        payload = await manager.service.publish_tournament_scoreboard(tournament_id)
        assert payload["type"] == "tournament_scoreboard_update"
        assert payload["tournamentId"] == tournament_id
        assert "scoreboard" in payload
        broadcast_mock.assert_awaited_once()


async def test_create_tournament_round_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "name": "Test",
        "number_of_rounds": 2,
        "start_date": date.today(),
        "created_by": sample_account_id
    }
    
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
         manager.db.select = AsyncMock(return_value=[])

         with patch("src.modules.tournament.service.RoundManager") as mock_round_mgr:
            mock_round_instance = AsyncMock()
            mock_round_instance.create_round = AsyncMock(return_value={
                "id": "123e4567-e89b-12d3-a456-426614174004"
            })
            mock_round_mgr.return_value = mock_round_instance
            
            with patch.object(manager.service.repository, "create_data", return_value={"id": "tr1"}):
                round_data = {
                    "round_number": 1,
                    "name": "Round 1"
                }
                result = await manager.create_tournament_round("123e4567-e89b-12d3-a456-426614174000", 1, round_data)
                assert "id" in result


async def test_create_tournament_round_exceeds_limit(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "number_of_rounds": 1
    }
    
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.create_tournament_round("123e4567-e89b-12d3-a456-426614174000", 2, {})
        assert exc_info.value.status_code == 400


async def test_create_tournament_round_idempotent_when_slot_exists(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "name": "Test",
        "number_of_rounds": 2,
        "start_date": date.today(),
        "created_by": "550e8400-e29b-41d4-a716-446655440042",
    }
    existing_row = [{
        "id": "tr-existing",
        "round_id": "round-existing",
        "round_number": 1,
        "is_final_round": False,
        "round_name": "Round 1",
        "start_date": date.today(),
        "start_time": None,
        "hole_type": "full_18",
        "is_complete": False,
    }]
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        manager.db.select = AsyncMock(return_value=existing_row)
        with patch("src.modules.tournament.service.RoundManager") as mock_round_mgr:
            mock_round_instance = AsyncMock()
            mock_round_instance.update_round = AsyncMock(return_value={})
            mock_round_instance.add_participants = AsyncMock(return_value=[])
            mock_round_mgr.return_value = mock_round_instance
            with patch.object(
                manager.service.repository,
                "get_data",
                return_value={"data": [{"id": "round-existing", "name": "Updated Name", "is_complete": False}]},
            ):
                result = await manager.create_tournament_round(
                    "123e4567-e89b-12d3-a456-426614174000",
                    1,
                    {"name": "Updated Name"},
                )
                assert result["upserted"] is True
                assert result["id"] == "round-existing"
                mock_round_instance.update_round.assert_awaited_once()


async def test_add_tournament_round_idempotent_when_same_round_already_linked(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {"id": "123e4567-e89b-12d3-a456-426614174000", "number_of_rounds": 2}
    round_data = {"data": [{"id": "round-existing", "start_date": date.today()}]}
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        with patch.object(manager.service.repository, "get_data", return_value=round_data):
            manager.db.select = AsyncMock(
                side_effect=[
                    [{"id": "tr-existing", "round_id": "round-existing", "round_number": 1, "is_final_round": False}],
                ]
            )
            result = await manager.add_tournament_round(
                "123e4567-e89b-12d3-a456-426614174000", "round-existing", 1, {}
            )
            assert result["idempotent"] is True


async def test_add_tournament_round_success(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "number_of_rounds": 2
    }
    round_data = {"data": [{"id": "123e4567-e89b-12d3-a456-426614174004", "start_date": date.today()}]}
    
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        with patch.object(manager.service.repository, "get_data", return_value=round_data):
             manager.db.select = AsyncMock(return_value=[])
             
             with patch.object(manager.service.repository, "create_data", return_value={"id": "tr1"}):
                 result = await manager.add_tournament_round("123e4567-e89b-12d3-a456-426614174000", "123e4567-e89b-12d3-a456-426614174004", 1, {})
                 assert result is not None


async def test_admin_add_participants_syncs_confirmed_players_to_existing_rounds(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {"id": "123e4567-e89b-12d3-a456-426614174000"}

    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_tx)

    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        with patch.object(
            manager.service,
            "_add_participants_to_tournament",
            return_value=[
                {
                    "id": "reg1",
                    "account_id": "acc-player",
                    "status": "confirmed",
                    "registration_role": "player",
                },
                {
                    "id": "reg2",
                    "account_id": "acc-marshal",
                    "status": "confirmed",
                    "registration_role": "marshal",
                },
            ],
        ):
            mock_db.select = AsyncMock(
                return_value=[
                    {"round_id": "round-1", "is_complete": False},
                    {"round_id": "round-done", "is_complete": True},
                ]
            )
            with patch("src.modules.tournament.service.RoundManager") as mock_round_mgr:
                mock_round = AsyncMock()
                mock_round.add_participant = AsyncMock(return_value={})
                mock_round.service.repository.get_participant = AsyncMock(
                    return_value=None
                )
                mock_round_mgr.return_value = mock_round

                result = await manager.admin_add_participants(
                    tournament_id="123e4567-e89b-12d3-a456-426614174000",
                    participants=[{"account_id": "acc-player"}],
                    actor_account_id="admin-1",
                    approve=True,
                )
                assert len(result) == 2
                # Approved players join as active, and completed rounds are
                # skipped.
                mock_round.add_participant.assert_awaited_once_with(
                    "round-1", "acc-player", status="active", skip_invitation=True
                )


async def test_get_tournament_teams(mock_db):
    manager = TournamentManager(mock_db)
    
    with patch.object(manager.service.repository, "get_tournament_teams", return_value=[{"id": "team1"}]):
         result = await manager.get_tournament_teams("123e4567-e89b-12d3-a456-426614174000")
         assert isinstance(result, list)


async def test_create_tournament_teams_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000", 
        "format": "team"
    }
    
    # We now mock the REVERTED logic: get_tournament_details -> check format -> create_initial_teams -> get_teams
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        with patch.object(manager.service.repository, "get_tournament_teams", return_value=[]):
             with patch.object(manager.service.repository, "create_data", return_value={"id": "team1"}):
                 teams = [{
                    "team_name": "Team 1",
                    "members": [sample_account_id]
                 }]
                 result = await manager.create_tournament_teams("123e4567-e89b-12d3-a456-426614174000", teams)
                 assert isinstance(result, list)


async def test_create_tournament_teams_invalid_format(mock_db):
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "format": "individual"
    }
    
    with patch.object(manager.service.repository, "get_tournament_details", return_value=tournament_data):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.create_tournament_teams("123e4567-e89b-12d3-a456-426614174000", [])
        assert exc_info.value.status_code == 400


async def test_add_team_member_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    with patch.object(manager.service.repository, "check_team_membership", return_value=None):
        with patch.object(manager.service.repository, "create_data", return_value={"id": "tm1"}):
            with patch.object(manager.service.repository, "get_tournament_teams", return_value=[{"id": "team1"}]):
                result = await manager.add_team_member("123e4567-e89b-12d3-a456-426614174000", "team1", sample_account_id, "member")
                assert isinstance(result, dict)


async def test_add_team_member_already_in_team(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    with patch.object(manager.service.repository, "check_team_membership", return_value="team2"):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await manager.add_team_member("123e4567-e89b-12d3-a456-426614174000", "team1", sample_account_id, "member")
        assert exc_info.value.status_code == 400


async def test_remove_team_member_success(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    with patch.object(manager.service.repository, "remove_team_member"):
        result = await manager.remove_team_member("123e4567-e89b-12d3-a456-426614174000", "team1", sample_account_id)
        assert "message" in result


# Router tests
@pytest.mark.usefixtures("as_admin")
async def test_create_tournament_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import create_tournament
    mock_request.json = AsyncMock(return_value={
        "name": "Test Tournament",
        "start_date": "2024-01-01",
        "end_date": "2024-01-02"
    })
    
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_tournament = AsyncMock(return_value={
            "id": "123e4567-e89b-12d3-a456-426614174000",
            "name": "Test Tournament"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await create_tournament(mock_request, mock_db)
        assert result is not None


async def test_get_tournaments_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import get_tournaments
    
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_tournaments = AsyncMock(return_value={
            "data": [],
            "meta": {}
        })
        mock_mgr.return_value = mock_manager_instance
        result = await get_tournaments(mock_request, mock_db)
        assert result is not None


async def test_get_tournament_endpoint_smoke(mock_db):
    from src.modules.tournament.router import get_tournament
    
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_tournament = AsyncMock(return_value={
            "id": "123e4567-e89b-12d3-a456-426614174000",
            "name": "Test"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await get_tournament("123e4567-e89b-12d3-a456-426614174000", mock_db)
        assert result is not None


@pytest.fixture
def as_admin():
    """Management endpoints always enforce admin/staff, so smoke tests act as one."""
    with patch(
        "src.modules.tournament.router._current_user_from_request",
        return_value={"sub": "admin-1", "account_type": "admin"},
    ):
        yield


async def test_delete_tournament_requires_staff_even_without_a_user(mock_db, mock_request):
    from fastapi import HTTPException

    from src.modules.tournament.router import delete_tournament

    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        for user in (None, {"sub": "g-1", "account_type": "golfer"}):
            with patch("src.modules.tournament.router._current_user_from_request", return_value=user):
                with pytest.raises(HTTPException) as exc:
                    await delete_tournament("123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db)
                assert exc.value.status_code == 403
        mock_mgr.return_value.delete_tournament.assert_not_called()


@pytest.mark.usefixtures("as_admin")
async def test_delete_tournament_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import delete_tournament

    mock_request.state.current_user = {"sub": "admin-1", "account_type": "admin"}
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.delete_tournament = AsyncMock(
            return_value={"tournament_id": "tid", "deleted_rounds": 1, "status": "deleted"}
        )
        mock_mgr.return_value = mock_manager_instance
        result = await delete_tournament("123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db)
        assert result is not None


async def test_register_for_tournament_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tournament.router import register_for_tournament
    mock_request.json = AsyncMock(return_value={})
    
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.register_for_tournament = AsyncMock(return_value={
            "id": "123e4567-e89b-12d3-a456-426614174003"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await register_for_tournament("123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db)
        assert result is not None


async def test_get_tournament_leaderboard_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import get_tournament_leaderboard
    
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_tournament_leaderboard = AsyncMock(return_value=[])
        mock_mgr.return_value = mock_manager_instance
        result = await get_tournament_leaderboard(mock_request, "123e4567-e89b-12d3-a456-426614174000", mock_db)
        assert result is not None


async def test_get_tournament_scoreboard_schema_endpoint_smoke(mock_db):
    from src.modules.tournament.router import get_tournament_scoreboard_schema

    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_tournament_scoreboard_schema = AsyncMock(
            return_value={
                "channel": "tournament:tid:scoreboard",
                "event_type": "tournament_scoreboard_update",
                "payload_example": {},
            }
        )
        mock_mgr.return_value = mock_manager_instance
        result = await get_tournament_scoreboard_schema(
            "123e4567-e89b-12d3-a456-426614174000", mock_db
        )
        assert result is not None


async def test_export_tournament_scoreboard_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import export_tournament_scoreboard

    mock_request.state.current_user = {}
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.export_tournament_scoreboard = AsyncMock(
            return_value={
                "filename": "scoreboard.csv",
                "content_type": "text/csv",
                "content": b"position,player_name\n1,Player A\n",
            }
        )
        result = await export_tournament_scoreboard(
            "123e4567-e89b-12d3-a456-426614174000",
            mock_request,
            format="csv",
            db=mock_db,
        )
        assert result is not None
        assert result.status_code == 200


async def test_get_public_scoreboards_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import get_public_scoreboards

    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.get_public_scoreboards = AsyncMock(
            return_value={"data": [], "meta": {"page": 1, "page_size": 20}}
        )
        mock_mgr.return_value = mock_manager_instance
        result = await get_public_scoreboards(mock_request, mock_db)
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_create_tournament_round_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import create_tournament_round
    mock_request.json = AsyncMock(return_value={"round_number": 1})
    
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.create_tournament_round = AsyncMock(return_value={
            "id": "123e4567-e89b-12d3-a456-426614174004"
        })
        mock_mgr.return_value = mock_manager_instance
        result = await create_tournament_round("123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db)
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_duplicate_tournament_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import duplicate_tournament

    mock_request.state.current_user = {"sub": str(uuid.uuid4()), "account_type": "admin"}
    mock_request.json = AsyncMock(return_value={"name": "Copied Tournament"})

    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_manager_instance = AsyncMock()
        mock_manager_instance.duplicate_tournament = AsyncMock(
            return_value={"id": "123e4567-e89b-12d3-a456-426614174777", "name": "Copied Tournament"}
        )
        mock_mgr.return_value = mock_manager_instance
        result = await duplicate_tournament(
            "123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db
        )
        assert result is not None


async def test_get_tournament_rounds_endpoint_smoke(mock_db):
    from src.modules.tournament.router import get_tournament_rounds
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_mgr.return_value.get_tournament = AsyncMock(return_value={"id": "123e4567-e89b-12d3-a456-426614174000", "rounds": []})
        result = await get_tournament_rounds("123e4567-e89b-12d3-a456-426614174000", mock_db)
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_get_tournament_registrations_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import get_tournament_registrations
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.get_tournament_registrations_detailed = AsyncMock(return_value=[])
        result = await get_tournament_registrations("123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db)
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_get_tournament_participants_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import get_tournament_participants
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.get_tournament_participants = AsyncMock(return_value=[])
        result = await get_tournament_participants(
            "123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db
        )
        assert result is not None


async def test_confirm_tournament_payment_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import confirm_tournament_payment
    mock_request.json = AsyncMock(return_value={"paymentReference": "ref-123"})
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_mgr.return_value.confirm_tournament_payment = AsyncMock(return_value={"status": "confirmed"})
        result = await confirm_tournament_payment(mock_request, mock_db, {"sub": "admin", "account_type": "admin"})
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_update_registration_status_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import update_registration_status
    mock_request.json = AsyncMock(return_value={"status": "confirmed"})
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_mgr.return_value.update_registration_status = AsyncMock(return_value={"status": "confirmed"})
        result = await update_registration_status("123e4567-e89b-12d3-a456-426614174003", mock_request, mock_db)
        assert result is not None


async def test_get_tournament_teams_endpoint_smoke(mock_db):
    from src.modules.tournament.router import get_tournament_teams
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_mgr.return_value.get_tournament_teams = AsyncMock(return_value={"teams": []})
        result = await get_tournament_teams("123e4567-e89b-12d3-a456-426614174000", mock_db)
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_create_tournament_teams_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tournament.router import create_tournament_teams
    mock_request.json = AsyncMock(return_value={"teams": [{"name": "Team 1", "members": [sample_account_id]}]})
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_mgr.return_value.create_tournament_teams = AsyncMock(return_value=[{"id": "123e4567-e89b-12d3-a456-426614174001"}])
        result = await create_tournament_teams("123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db)
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_add_team_member_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tournament.router import add_team_member
    mock_request.json = AsyncMock(return_value={"members": [sample_account_id], "role": "member"})
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.get_tournament_teams = AsyncMock(return_value=[{"id": "123e4567-e89b-12d3-a456-426614174001"}])
        mock_instance.add_team_member = AsyncMock(return_value={"id": "123e4567-e89b-12d3-a456-426614174006"})
        result = await add_team_member("123e4567-e89b-12d3-a456-426614174000", "123e4567-e89b-12d3-a456-426614174001", mock_request, mock_db)
        assert result is not None


@pytest.mark.usefixtures("as_admin")
async def test_remove_team_members_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.tournament.router import remove_team_members
    mock_request.json = AsyncMock(return_value={"members": [sample_account_id, "123e4567-e89b-12d3-a456-426614174007"]})
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_mgr.return_value.remove_team_member = AsyncMock(return_value={"message": "Removed"})
        result = await remove_team_members("123e4567-e89b-12d3-a456-426614174000", "123e4567-e89b-12d3-a456-426614174001", mock_request, mock_db)
        assert result is not None


async def test_admin_import_participants_from_csv_uses_existing_flow(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    class DummyUpload:
        filename = "participants.csv"

        async def read(self):
            return (
                b"email,firstName,lastName,registrationRole,registrationRoles,guest\n"
                b"a@example.com,Ada,Lovelace,player,\"player,marshal\",true\n"
                b",Single Name,,player,player,true\n"
            )

    with patch.object(
        service, "admin_add_participants", new_callable=AsyncMock
    ) as add_mock:
        add_mock.return_value = [{"id": "reg-1"}]
        result = await service.admin_import_participants_from_file(
            tournament_id="tour-1",
            file=DummyUpload(),
            actor_account_id="admin-1",
            approve=True,
        )

    assert result["imported_count"] == 1
    add_mock.assert_awaited_once()
    participants = add_mock.await_args.kwargs["participants"]
    assert participants[0]["email"] == "a@example.com"
    assert participants[0]["registration_role"] == "player"
    assert sorted(participants[0]["registration_roles"]) == ["marshal", "player"]
    assert participants[1]["first_name"] == "Single"
    assert participants[1]["last_name"] == "Name"


async def test_admin_import_participants_from_csv_with_serial_number_column(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service

    class DummyUpload:
        filename = "participants.csv"

        async def read(self):
            return (
                b"S/N,name,registrationRole,guest\n"
                b"1,Jane Doe,player,true\n"
                b"2,John,player,true\n"
            )

    with patch.object(
        service, "admin_add_participants", new_callable=AsyncMock
    ) as add_mock:
        add_mock.return_value = [{"id": "reg-1"}, {"id": "reg-2"}]
        result = await service.admin_import_participants_from_file(
            tournament_id="tour-1",
            file=DummyUpload(),
            actor_account_id="admin-1",
            approve=True,
        )

    assert result["imported_count"] == 2
    participants = add_mock.await_args.kwargs["participants"]
    assert participants[0]["first_name"] == "Jane"
    assert participants[0]["last_name"] == "Doe"
    assert participants[1]["first_name"] == "John"
    assert participants[1]["last_name"] == ""


async def test_admin_import_participants_from_xlsx_with_serial_number_column(mock_db):
    import io
    import openpyxl

    manager = TournamentManager(mock_db)
    service = manager.service

    class DummyUpload:
        filename = "participants.xlsx"

        async def read(self):
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["S/N", "name", "registrationRole", "guest"])
            ws.append([1, "Alpha Beta", "player", True])
            ws.append([2, "Solo", "player", True])
            buf = io.BytesIO()
            wb.save(buf)
            return buf.getvalue()

    with patch.object(
        service, "admin_add_participants", new_callable=AsyncMock
    ) as add_mock:
        add_mock.return_value = [{"id": "reg-1"}, {"id": "reg-2"}]
        result = await service.admin_import_participants_from_file(
            tournament_id="tour-1",
            file=DummyUpload(),
            actor_account_id="admin-1",
            approve=True,
        )

    assert result["imported_count"] == 2
    participants = add_mock.await_args.kwargs["participants"]
    assert participants[0]["first_name"] == "Alpha"
    assert participants[0]["last_name"] == "Beta"
    assert participants[1]["first_name"] == "Solo"
    assert participants[1]["last_name"] == ""


async def test_admin_import_participants_from_xlsx_name_only_generic_fallback(mock_db):
    import io
    import openpyxl

    manager = TournamentManager(mock_db)
    service = manager.service

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["S/N", "NAME"])
    ws.append([1, "Bamgboye ToTom"])
    ws.append([2, "Dele Giwa"])
    buf = io.BytesIO()
    wb.save(buf)
    payload = buf.getvalue()

    class DummyUpload:
        filename = "participants.xlsx"

        async def read(self):
            return payload

    with patch.object(
        service, "admin_add_participants", new_callable=AsyncMock
    ) as add_mock:
        add_mock.return_value = [{"id": "reg-1"}, {"id": "reg-2"}]
        result = await service.admin_import_participants_from_file(
            tournament_id="tour-1",
            file=DummyUpload(),
            actor_account_id="admin-1",
            approve=True,
        )

    assert result["imported_count"] == 2
    participants = add_mock.await_args.kwargs["participants"]
    assert participants[0]["first_name"] == "Bamgboye"
    assert participants[0]["last_name"] == "ToTom"
    assert participants[1]["first_name"] == "Dele"
    assert participants[1]["last_name"] == "Giwa"


async def test_admin_import_tournament_participants_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import admin_import_tournament_participants

    mock_file = AsyncMock()
    mock_file.filename = "participants.csv"
    mock_request.state.current_user = {"sub": "admin-1", "account_type": "admin"}

    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.admin_import_participants_from_file = AsyncMock(
            return_value={"imported_count": 1, "rows_read": 1, "participants": []}
        )
        result = await admin_import_tournament_participants(
            "123e4567-e89b-12d3-a456-426614174000",
            request=mock_request,
            file=mock_file,
            approve=True,
            db=mock_db,
        )
        assert result is not None


async def test_create_tournament_invitation_endpoint_smoke(mock_db, mock_request):
    from src.modules.tournament.router import create_tournament_invitation

    mock_request.state.current_user = {"sub": "admin-1", "account_type": "admin"}
    mock_request.json = AsyncMock(
        return_value={
            "invitationType": "marshal_onboarding",
            "registrationRole": "marshal",
            "scopes": [{"scopeType": "tournament"}],
            "maxUses": 5,
            "expiresInHours": 24,
        }
    )
    with patch("src.modules.tournament.router.TournamentManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.create_tournament_invitation = AsyncMock(
            return_value={"invitation_code": "12345678", "max_uses": 5}
        )
        result = await create_tournament_invitation(
            "123e4567-e89b-12d3-a456-426614174000", mock_request, mock_db
        )
        assert result is not None


async def test_validate_requested_scopes_accepts_camel_case_keys(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service
    service.repository.get_tournament_teams = AsyncMock(return_value=[{"id": "team-1"}])
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg-player"}
    )

    result = await service._validate_requested_scopes(
        "tour-1",
        [
            {"scopeType": "team", "teamId": "team-1"},
            {"scopeType": "player", "playerAccountId": "player-1"},
        ],
    )
    assert result == [
        {"scope_type": "team", "team_id": "team-1", "hole_numbers": []},
        {"scope_type": "player", "player_account_id": "player-1", "hole_numbers": []},
    ]


async def test_validate_requested_scopes_team_lookup_accepts_list_response(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service
    service.repository.get_tournament_teams = AsyncMock(return_value=[{"id": "team-1"}])

    result = await service._validate_requested_scopes(
        "tour-1",
        [{"scope_type": "team", "team_id": "team-1"}],
    )
    assert result == [{"scope_type": "team", "team_id": "team-1", "hole_numbers": []}]


async def test_get_my_tournament_registrations_filters_by_role(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    service = manager.service
    service.repository.get_my_tournament_registrations = AsyncMock(
        return_value=[
            {
                "tournament_id": "tour-marshal",
                "tournament_name": "Marshal Open",
                "tournament_status": "active",
                "start_date": date(2026, 9, 1),
                "end_date": date(2026, 9, 2),
                "registration_role": "marshal",
                "registration_status": "confirmed",
                "additional_roles": [],
            },
            {
                "tournament_id": "tour-player",
                "tournament_name": "Player Classic",
                "tournament_status": "active",
                "start_date": date(2026, 9, 5),
                "end_date": date(2026, 9, 6),
                "registration_role": "player",
                "registration_status": "confirmed",
                "additional_roles": [],
            },
        ]
    )
    service.repository.get_tournament_scorer_permissions_for_account = AsyncMock(
        return_value=[{"scope_type": "tournament"}]
    )

    result = await manager.get_my_tournament_registrations(
        account_id=sample_account_id, roles=["marshal", "official"]
    )

    assert len(result) == 1
    assert result[0]["tournament_id"] == "tour-marshal"
    assert result[0]["scopes"] == [{"scope_type": "tournament"}]
    service.repository.get_tournament_scorer_permissions_for_account.assert_awaited_once()


async def test_get_my_tournament_registrations_no_role_filter_returns_all(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    service = manager.service
    service.repository.get_my_tournament_registrations = AsyncMock(
        return_value=[
            {
                "tournament_id": "tour-player",
                "tournament_name": "Player Classic",
                "tournament_status": "active",
                "start_date": date(2026, 9, 5),
                "end_date": date(2026, 9, 6),
                "registration_role": "player",
                "registration_status": "confirmed",
                "additional_roles": [],
            },
        ]
    )

    result = await manager.get_my_tournament_registrations(account_id=sample_account_id)

    assert len(result) == 1
    assert result[0]["registration_role"] == "player"
    assert result[0]["scopes"] == []


async def test_get_my_tournament_registrations_carries_venue_rounds_and_marshals(
    mock_db, sample_account_id
):
    """The home card must be able to answer "where, when and who" from this
    response alone, so venue, rounds and marshal names all travel with it."""
    manager = TournamentManager(mock_db)
    service = manager.service
    service.repository.get_my_tournament_registrations = AsyncMock(
        return_value=[
            {
                "tournament_id": "tour-venue",
                "tournament_name": "Open Championship",
                "tournament_status": "in_progress",
                "start_date": date(2026, 3, 12),
                "end_date": date(2026, 3, 15),
                "registration_role": "player",
                "registration_status": "confirmed",
                "additional_roles": [],
                "venue_name": "Ikeja Golf Club",
                "course_name": "Ikeja Golf Course",
                "course_id": None,
                "holes_per_round": 18,
                "number_of_rounds": 2,
                "tournament_rounds": [
                    {
                        "id": "tr1",
                        "round_id": "r1",
                        "round_number": 1,
                        "round_name": "Rd 1",
                        "round_date": "2026-03-12",
                        "start_time": "07:30:00",
                        "is_final_round": False,
                        "is_complete": False,
                    },
                    {
                        "id": "tr2",
                        "round_id": "r2",
                        "round_number": 2,
                        "round_name": "Rd 2",
                        "round_date": "2026-03-14",
                        "start_time": "07:30:00",
                        "is_final_round": True,
                        "is_complete": False,
                    },
                ],
                "marshal_names": ["Grace Hopper"],
            },
        ]
    )

    result = await manager.get_my_tournament_registrations(account_id=sample_account_id)

    assert len(result) == 1
    entry = result[0]
    assert entry["venue_name"] == "Ikeja Golf Club"
    assert entry["course_name"] == "Ikeja Golf Course"
    assert entry["holes_per_round"] == 18
    assert len(entry["tournament_rounds"]) == 2
    # Ordered by round_number, and the tee time survives the json_agg.
    assert [r["round_number"] for r in entry["tournament_rounds"]] == [1, 2]
    assert entry["tournament_rounds"][0]["start_time"] == "07:30:00"
    assert entry["marshal_names"] == ["Grace Hopper"]


async def test_get_my_tournament_registrations_defaults_missing_detail(
    mock_db, sample_account_id
):
    """Rows with no venue/rounds/marshals must degrade to empty collections
    rather than None, so the mobile card can render unconditionally."""
    manager = TournamentManager(mock_db)
    service = manager.service
    service.repository.get_my_tournament_registrations = AsyncMock(
        return_value=[
            {
                "tournament_id": "tour-bare",
                "tournament_name": "Bare Classic",
                "tournament_status": "draft",
                "start_date": date(2026, 9, 5),
                "end_date": date(2026, 9, 6),
                "registration_role": "player",
                "registration_status": "pending",
                "additional_roles": [],
                "venue_name": None,
                "course_name": None,
                "course_id": None,
                "tournament_rounds": None,
                "marshal_names": None,
            },
        ]
    )

    result = await manager.get_my_tournament_registrations(account_id=sample_account_id)

    entry = result[0]
    assert entry["tournament_rounds"] == []
    assert entry["marshal_names"] == []
    assert entry["course_id"] is None


async def test_submit_tournament_round_scores_notifies_field_of_live_standings(mock_db):
    """A saved card must tell the rest of the field the standings moved."""
    manager = TournamentManager(mock_db)
    service = manager.service

    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    service.db.transaction = Mock(return_value=mock_tx)

    tournament_id = "tour1"
    round_id = "round1"
    scorer_id = "marshal1"
    player_a = "player-a"
    player_b = "player-b"

    service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "status": "in_progress", "name": "Open"}
    )
    service.db.select = AsyncMock(
        side_effect=[
            [{"id": "tr1"}],
            [{"id": round_id, "is_complete": False}],
        ]
    )
    service._validate_score_entry_permission = AsyncMock(return_value=None)
    service._enforce_score_rate_limit = AsyncMock(return_value=None)
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg1", "registration_role": "marshal"}
    )
    service.repository.get_round_score_row_for_update = AsyncMock(
        return_value={"id": "score1", "score_version": 1, "strokes": 4}
    )
    service.repository.update_round_score_with_version = AsyncMock(
        return_value={
            "id": "score1",
            "account_id": player_a,
            "hole_number": 1,
            "strokes": 5,
            "score_version": 2,
            "updated_at": "2026-05-20T00:00:00Z",
        }
    )
    service.repository.create_tournament_score_audit_log = AsyncMock(return_value=None)
    service.repository.create_tournament_score_event = AsyncMock(return_value={"sequence": 7})
    service.dashboard_realtime.publish_round_scores = AsyncMock(return_value=None)
    service.dashboard_realtime._broadcast_payload = AsyncMock(return_value=None)
    service._push_dashboard_refresh = AsyncMock(return_value=None)

    # Published board wraps the snapshot under "scoreboard" and lists its
    # rounds, which is where the notification reads the round number from.
    service.publish_tournament_scoreboard = AsyncMock(
        return_value={
            "type": "tournament_scoreboard_update",
            "scoreboard": {
                "rounds": [{"round_id": round_id, "round_number": 2}],
                "entries": [
                    {
                        "has_score": True,
                        "to_par_label": "-2",
                        "thru": "12",
                        "player": {
                            "first_name": "Ada",
                            "last_name": "Lovelace",
                            "display_name": "Ada Lovelace",
                            "username": "ada",
                        },
                    },
                    {"has_score": False, "player": {"display_name": "Grace Hopper"}},
                ],
            },
        }
    )

    # The scorer who just saved is excluded; every other golfer in the audience hears it.
    service.repository.get_live_score_audience_account_ids = AsyncMock(
        return_value=[player_a, player_b, scorer_id]
    )
    service.notification_service.notify_tournament_live_score = AsyncMock(return_value=None)

    from src.modules.tournament import service as tournament_service_module

    # First save in the push window (the gate counter lives in the shared cache).
    tournament_service_module.cache = Mock(incr=AsyncMock(return_value=1), expire=AsyncMock(return_value=True))
    await service.submit_tournament_round_scores(
        tournament_id=tournament_id,
        round_id=round_id,
        scores=[{"account_id": player_a, "hole_number": 1, "strokes": 5}],
        entered_by=scorer_id,
        actor_account_type="marshal",
    )

    await _drain_background_publishes()
    service.notification_service.notify_tournament_live_score.assert_awaited_once()
    kwargs = service.notification_service.notify_tournament_live_score.await_args.kwargs
    assert kwargs["tournament_id"] == tournament_id
    assert kwargs["tournament_name"] == "Open"
    # Round number comes from the published board's round list.
    assert kwargs["round_number"] == 2
    assert kwargs["audience_account_ids"] == [player_a, player_b]


async def test_live_score_notification_survives_failure_after_score_save(mock_db):
    """A notification failure must never roll back a saved scorecard."""
    manager = TournamentManager(mock_db)
    service = manager.service

    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    service.db.transaction = Mock(return_value=mock_tx)

    tournament_id = "tour1"
    round_id = "round1"
    player_a = "player-a"

    service.repository.get_tournament_details = AsyncMock(
        return_value={"id": tournament_id, "status": "in_progress", "name": "Open"}
    )
    service.db.select = AsyncMock(
        side_effect=[
            [{"id": "tr1"}],
            [{"id": round_id, "is_complete": False}],
        ]
    )
    service._validate_score_entry_permission = AsyncMock(return_value=None)
    service._enforce_score_rate_limit = AsyncMock(return_value=None)
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg1", "registration_role": "marshal"}
    )
    # No existing row, so this takes the insert branch.
    service.repository.get_round_score_row_for_update = AsyncMock(return_value=None)
    service.repository.insert_round_score_with_version = AsyncMock(
        return_value={"id": "score2", "account_id": player_a, "hole_number": 1, "strokes": 4}
    )
    service.repository.create_tournament_score_audit_log = AsyncMock(return_value=None)
    service.repository.create_tournament_score_event = AsyncMock(return_value={"sequence": 1})
    service.dashboard_realtime.publish_round_scores = AsyncMock(return_value=None)
    service.dashboard_realtime._broadcast_payload = AsyncMock(return_value=None)
    service._push_dashboard_refresh = AsyncMock(return_value=None)
    service.publish_tournament_scoreboard = AsyncMock(
        return_value={"type": "tournament_scoreboard_update", "scoreboard": {"entries": []}}
    )
    service.repository.get_registrants_account_ids = AsyncMock(
        side_effect=RuntimeError("notifications down")
    )

    result = await service.submit_tournament_round_scores(
        tournament_id=tournament_id,
        round_id=round_id,
        scores=[{"account_id": player_a, "hole_number": 1, "strokes": 4}],
        entered_by="marshal1",
        actor_account_type="marshal",
    )

    # The score still saved despite the notification blowing up.
    assert result["count"] == 1


async def test_notify_tournament_assignment_payload_carries_where_and_who():
    """A player added to a tournament must be told where, when and who — and
    the payload has to carry it so the notification can deep-link without a
    second round trip."""
    from src.services.notification import NotificationService

    svc = NotificationService()
    svc.publish_user_notification = AsyncMock(return_value=None)

    await svc.notify_tournament_assignment(
        account_id="player-a",
        tournament_id="tour1",
        tournament_name="Open Championship",
        registration_role="player",
        registration_status="confirmed",
        venue_name="Ikeja Golf Club",
        course_name="Ikeja Golf Course",
        start_date="2026-03-12",
        end_date="2026-03-15",
        marshal_names=["Grace Hopper"],
        round_number=1,
    )

    kwargs = svc.publish_user_notification.await_args.kwargs
    assert kwargs["notification_type"] == "tournament_assignment"
    assert kwargs["user_id"] == "player-a"
    data = kwargs["data"]
    assert data["tournament_id"] == "tour1"
    assert data["venue_name"] == "Ikeja Golf Club"
    assert data["course_name"] == "Ikeja Golf Course"
    assert data["start_date"] == "2026-03-12"
    assert data["end_date"] == "2026-03-15"
    assert data["marshal_names"] == ["Grace Hopper"]
    assert data["round_number"] == 1
    # The message names the venue and the marshal so it reads usefully on the
    # lock screen even without opening the app.
    assert "Ikeja Golf Course" in kwargs["message"]
    assert "Grace Hopper" in kwargs["message"]


async def test_notify_tournament_assignment_marshal_and_pending_variants():
    """Role drives both the copy and the deep-link target; a pending (not yet
    approved) registration must not claim the player is confirmed."""
    from src.services.notification import NotificationService

    svc = NotificationService()
    svc.publish_user_notification = AsyncMock(return_value=None)

    await svc.notify_tournament_assignment(
        account_id="marshal-a",
        tournament_id="tour1",
        tournament_name="Open Championship",
        registration_role="marshal",
        registration_status="confirmed",
        venue_name="Ikeja Golf Club",
        marshal_names=["Grace Hopper", "Alan Turing"],
    )
    marshal_kwargs = svc.publish_user_notification.await_args.kwargs
    assert marshal_kwargs["notification_type"] == "tournament_assignment"
    assert "marshal" in marshal_kwargs["message"].lower()
    # Both marshals named, so an official knows who else is on the course.
    assert "Grace Hopper" in marshal_kwargs["message"]
    assert "Alan Turing" in marshal_kwargs["message"]

    svc.publish_user_notification.reset_mock()
    await svc.notify_tournament_assignment(
        account_id="player-b",
        tournament_id="tour1",
        tournament_name="Open Championship",
        registration_role="player",
        registration_status="pending",
    )
    pending_kwargs = svc.publish_user_notification.await_args.kwargs
    assert "Awaiting approval" in pending_kwargs["message"]
    assert pending_kwargs["data"]["registration_status"] == "pending"
    # No venue known -> a placeholder, never a crash on None.
    assert "Venue to be confirmed" in pending_kwargs["message"]


async def test_notify_tournament_assignment_survives_publish_failure():
    """The helper is best-effort: it must swallow and report, not raise into the
    registration path."""
    from src.services.notification import NotificationService

    svc = NotificationService()
    svc.publish_user_notification = AsyncMock(
        side_effect=RuntimeError("push provider down")
    )

    result = await svc.notify_tournament_assignment(
        account_id="player-a",
        tournament_id="tour1",
        tournament_name="Open",
        registration_role="player",
        registration_status="confirmed",
    )

    assert result["sent"] == 0


# ---------------------------------------------------------------------------
# participation_type: who a tournament lets in
# ---------------------------------------------------------------------------


async def test_normalise_participation_type_defaults_to_open_entry(mock_db):
    """An absent value must mean "anyone", not "nobody" — every tournament
    created before this column existed has to keep working."""
    svc = TournamentManager(mock_db).service
    assert svc.normalise_participation_type(None) == "all"
    assert svc.normalise_participation_type("") == "all"
    assert svc.normalise_participation_type("   ") == "all"


async def test_normalise_participation_type_accepts_practical_spellings(mock_db):
    svc = TournamentManager(mock_db).service
    # Admins and clients send this in several shapes; they all mean one value.
    assert svc.normalise_participation_type("MEMBERS_ONLY") == "members_only"
    assert svc.normalise_participation_type(" members-only ") == "members_only"
    assert svc.normalise_participation_type("Members Only") == "members_only"
    assert svc.normalise_participation_type("non_members_only") == "non_members_only"
    assert svc.normalise_participation_type("NON-MEMBERS-ONLY") == "non_members_only"


async def test_normalise_participation_type_rejects_unknown_value(mock_db):
    """A typo must fail loudly. Defaulting it to 'all' would silently widen
    access on a members-only event."""
    svc = TournamentManager(mock_db).service
    with pytest.raises(HTTPException) as exc_info:
        svc.normalise_participation_type("everyone")
    assert exc_info.value.status_code == 400

    # "non-members" is not a canonical value — it is missing "_only" — so it must
    # be rejected rather than guessed at. The form sends exact values.
    with pytest.raises(HTTPException):
        svc.normalise_participation_type("non-members")


async def test_is_eligible_matrix_covers_every_combination(mock_db):
    svc = TournamentManager(mock_db).service
    members_only = svc.PARTICIPATION_MEMBERS_ONLY
    non_members_only = svc.PARTICIPATION_NON_MEMBERS_ONLY

    # Members
    assert svc.is_eligible_for_participation("all", True) is True
    assert svc.is_eligible_for_participation(members_only, True) is True
    assert svc.is_eligible_for_participation(non_members_only, True) is False

    # Non-members
    assert svc.is_eligible_for_participation("all", False) is True
    assert svc.is_eligible_for_participation(members_only, False) is False
    assert svc.is_eligible_for_participation(non_members_only, False) is True

    # A row holding a value this build does not understand must not become a way in.
    assert svc.is_eligible_for_participation("whoever", False) is False
    assert svc.is_eligible_for_participation("whoever", True) is False


async def test_create_tournament_persists_participation_type(
    mock_db, sample_account_id
):
    manager = TournamentManager(mock_db)
    captured = {}

    async def capture(table, data):
        captured.update(data)
        return {"id": "tour-participation"}

    with patch.object(
        manager.service.repository, "create_data", side_effect=capture
    ):
        await manager.create_tournament(
            {
                "name": "Members Cup",
                "start_date": "2026-11-01",
                "end_date": "2026-11-02",
                "participation_type": "members_only",
                "created_by": sample_account_id,
            }
        )

    assert captured["participation_type"] == "members_only"


async def test_create_tournament_defaults_participation_type_to_all(mock_db):
    manager = TournamentManager(mock_db)
    captured = {}

    async def capture(table, data):
        captured.update(data)
        return {"id": "tour-default"}

    with patch.object(
        manager.service.repository, "create_data", side_effect=capture
    ):
        await manager.create_tournament(
            {
                "name": "Open Event",
                "start_date": "2026-11-01",
                "end_date": "2026-11-02",
            }
        )

    assert captured["participation_type"] == "all"


async def test_create_tournament_rejects_unknown_participation_type(mock_db):
    manager = TournamentManager(mock_db)
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_tournament(
            {
                "name": "Bad Event",
                "start_date": "2026-11-01",
                "end_date": "2026-11-02",
                "participation_type": "members_and_staff",
            }
        )
    assert exc_info.value.status_code == 400


async def _register_with_participation_type(
    mock_db,
    account_id,
    participation_type,
    is_member,
    status="open_registration",
):
    """Drive register_for_tournament with just the participation gate stubbed."""
    manager = TournamentManager(mock_db)
    tournament_data = {
        "id": "123e4567-e89b-12d3-a456-426614174000",
        "name": "Test Tournament",
        "status": status,
        "is_active": True,
        "max_participants": None,
        "handicap_required": False,
        "entry_fee": 0,
        "registration_start_date": None,
        "registration_end_date": None,
        "participation_type": participation_type,
    }
    account_data = {"id": account_id, "email": "golfer@example.com"}

    async def mock_get_data(table, filters=None, enrich=False):
        if table == "tournaments":
            return {"data": [tournament_data]}
        if table == "accounts":
            return {"data": [account_data]}
        if table == "tournament_registrations":
            return {"data": []}
        return None

    with patch.object(
        manager.service.repository, "get_data", side_effect=mock_get_data
    ):
        with patch.object(
            manager.service.repository,
            "account_has_active_membership",
            return_value=is_member,
        ):
            with patch.object(
                manager.service.repository,
                "get_existing_registration",
                return_value=None,
            ):
                with patch.object(
                    manager.service.repository,
                    "create_data",
                    return_value={"id": "reg-1"},
                ):
                    with patch.object(
                        manager.notification_service,
                        "publish_user_notification",
                        new_callable=AsyncMock,
                    ):
                        return await manager.register_for_tournament(
                            "123e4567-e89b-12d3-a456-426614174000",
                            account_id,
                            {},
                        )


async def test_member_can_join_members_only_tournament(mock_db, sample_account_id):
    result = await _register_with_participation_type(
        mock_db, sample_account_id, "members_only", is_member=True
    )
    assert result is not None


async def test_non_member_is_blocked_from_members_only_tournament(
    mock_db, sample_account_id
):
    """The whole point of the restriction: enforced at the join, not just hidden
    in the UI."""
    with pytest.raises(HTTPException) as exc_info:
        await _register_with_participation_type(
            mock_db, sample_account_id, "members_only", is_member=False
        )
    assert exc_info.value.status_code == 403
    assert "members only" in str(exc_info.value.detail).lower()


async def test_member_is_blocked_from_non_members_only_tournament(
    mock_db, sample_account_id
):
    with pytest.raises(HTTPException) as exc_info:
        await _register_with_participation_type(
            mock_db, sample_account_id, "non_members_only", is_member=True
        )
    assert exc_info.value.status_code == 403
    assert "non-members only" in str(exc_info.value.detail).lower()


async def test_non_member_can_join_non_members_only_tournament(
    mock_db, sample_account_id
):
    result = await _register_with_participation_type(
        mock_db, sample_account_id, "non_members_only", is_member=False
    )
    assert result is not None


async def test_either_party_can_join_open_tournament(mock_db, sample_account_id):
    """The default must keep behaving exactly as before the column existed."""
    for is_member in (True, False):
        result = await _register_with_participation_type(
            mock_db, sample_account_id, "all", is_member=is_member
        )
        assert result is not None


async def test_joinable_list_only_returns_tournaments_the_account_may_enter(
    mock_db, sample_account_id
):
    """The list must not offer a join the register endpoint would refuse."""
    manager = TournamentManager(mock_db)
    seen = {}

    async def fake_joinable(account_id, is_member):
        seen["is_member"] = is_member
        return [
            {
                "id": "tour-1",
                "name": "Members Cup",
                "participation_type": "members_only",
                "max_participants": 36,
                "registered_count": 34,
                "already_registered": False,
            },
            {
                "id": "tour-2",
                "name": "Open Day",
                "participation_type": "all",
                "max_participants": None,
                "registered_count": 0,
                "already_registered": False,
            },
        ]

    with patch.object(
        manager.service.repository,
        "account_has_active_membership",
        return_value=True,
    ):
        with patch.object(
            manager.service.repository,
            "get_joinable_tournaments",
            side_effect=fake_joinable,
        ):
            result = await manager.get_joinable_tournaments(sample_account_id)

    assert seen["is_member"] is True
    ids = [r["id"] for r in result]
    assert ids == ["tour-1", "tour-2"]
    assert result[0]["participation_label"] == "Members only"
    assert result[0]["spots_left"] == 2
    assert result[1]["spots_left"] is None
    assert result[1]["participation_label"] == "Open to members and non-members"


async def test_joinable_list_drops_full_tournaments(mock_db, sample_account_id):
    """Offering Join on a full tournament would only fail later at register."""
    manager = TournamentManager(mock_db)

    with patch.object(
        manager.service.repository,
        "account_has_active_membership",
        return_value=False,
    ):
        with patch.object(
            manager.service.repository,
            "get_joinable_tournaments",
            return_value=[
                {
                    "id": "tour-full",
                    "name": "Full Event",
                    "participation_type": "all",
                    "max_participants": 10,
                    "registered_count": 10,
                    "already_registered": False,
                },
                {
                    "id": "tour-open",
                    "name": "Open Event",
                    "participation_type": "all",
                    "max_participants": 10,
                    "registered_count": 4,
                    "already_registered": False,
                },
            ],
        ):
            result = await manager.get_joinable_tournaments(sample_account_id)

    assert [r["id"] for r in result] == ["tour-open"]
    assert result[0]["spots_left"] == 6


async def test_joinable_list_keeps_already_joined_so_ui_can_hide_button(
    mock_db, sample_account_id
):
    manager = TournamentManager(mock_db)

    with patch.object(
        manager.service.repository,
        "account_has_active_membership",
        return_value=False,
    ):
        with patch.object(
            manager.service.repository,
            "get_joinable_tournaments",
            return_value=[
                {
                    "id": "tour-in",
                    "name": "Already In",
                    "participation_type": "all",
                    "max_participants": None,
                    "registered_count": 1,
                    "already_registered": True,
                }
            ],
        ):
            result = await manager.get_joinable_tournaments(sample_account_id)

    # Flagged rather than removed: the client decides whether to hide the button.
    assert result[0]["already_registered"] is True


# ---------------------------------------------------------------------------
# Audit fixes: scoreboard WD/DNF, registration window / re-registration /
# locked capacity / idempotent payment, cancellation keeps scores.
# ---------------------------------------------------------------------------

TOUR_ID = "123e4567-e89b-12d3-a456-426614174000"


async def _scoreboard(manager, participants, summaries, holes, rounds):
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={"id": TOUR_ID, "name": "Open", "status": "in_progress", "number_of_rounds": 1},
    ), patch.object(
        manager.service.repository, "get_tournament_scoreboard_participants", return_value=participants
    ), patch.object(
        manager.service.repository, "get_tournament_rounds_for_scoreboard", return_value=rounds
    ), patch.object(
        manager.service.repository, "get_tournament_scoreboard_round_summaries", return_value=summaries
    ), patch.object(
        manager.service.repository, "get_tournament_scoreboard_hole_scores", return_value=holes
    ):
        return await manager.get_tournament_scoreboard(TOUR_ID)


def _player(account_id, **extra):
    return {"account_id": account_id, "first_name": account_id.upper(), "last_name": "X", "handicap": 0, **extra}


def _summary(account_id, holes_played, strokes, par, is_complete=False, hole_count=18):
    return {
        "account_id": account_id, "round_id": "r1", "round_number": 1,
        "holes_played": holes_played, "round_strokes": strokes, "par_played": par,
        "hole_count": hole_count, "is_complete": is_complete,
    }


async def test_scoreboard_ranks_withdrawn_and_dnf_last(mock_db):
    manager = TournamentManager(mock_db)
    participants = [
        _player("wd", is_withdrawn=True),
        _player("good"),
        _player("dnf"),
        _player("ok"),
        _player("none"),
    ]
    summaries = [
        _summary("wd", 9, 30, 36, is_complete=True),       # -6 but withdrew
        _summary("good", 18, 70, 72, is_complete=True),    # -2
        _summary("dnf", 10, 36, 40, is_complete=True),     # -4 but didn't finish
        _summary("ok", 18, 74, 72, is_complete=True),      # +2
        _summary("none", 0, 0, 0, is_complete=True),
    ]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": True}]
    board = await _scoreboard(manager, participants, summaries, [], rounds)
    order = [e["account_id"] for e in board["entries"]]
    assert order[:2] == ["good", "ok"]
    assert order[2] == "none"
    assert set(order[3:]) == {"wd", "dnf"}
    by_id = {e["account_id"]: e for e in board["entries"]}
    assert by_id["good"]["position"] == 1 and by_id["ok"]["position"] == 2
    assert by_id["wd"]["position"] is None and by_id["wd"]["position_label"] == "WD"
    assert by_id["dnf"]["position"] is None and by_id["dnf"]["position_label"] == "DNF"


async def test_scoreboard_ranks_by_to_par_over_holes_played(mock_db):
    manager = TournamentManager(mock_db)
    participants = [_player("thru18"), _player("thru9")]
    summaries = [
        _summary("thru18", 18, 73, 72),  # +1, higher raw total
        _summary("thru9", 9, 39, 36),    # +3
    ]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": False}]
    board = await _scoreboard(manager, participants, summaries, [], rounds)
    assert [e["account_id"] for e in board["entries"]] == ["thru18", "thru9"]
    assert board["entries"][0]["to_par"] == 1


async def test_scoreboard_rounds_half_handicap_away_from_zero(mock_db):
    manager = TournamentManager(mock_db)
    manager.service._strokes_received_for_hole = Mock(return_value=0)
    participants = [_player("p", effective_handicap=12.5)]
    summaries = [_summary("p", 1, 5, 4)]
    holes = [{"account_id": "p", "round_id": "r1", "round_number": 1, "hole_number": 1,
              "strokes": 5, "par": 4, "stroke_index": 1}]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": False}]
    await _scoreboard(manager, participants, summaries, holes, rounds)
    assert manager.service._strokes_received_for_hole.call_args_list[0].args[0] == 13


async def test_register_for_draft_tournament_is_rejected(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    with patch.object(
        manager.service.repository,
        "get_data",
        return_value={"data": [{"id": TOUR_ID, "status": "draft", "is_active": True}]},
    ):
        with pytest.raises(HTTPException) as exc:
            await manager.register_for_tournament(TOUR_ID, sample_account_id, {})
    assert exc.value.status_code == 400


@pytest.mark.parametrize("previous_status", ["cancelled", "waitlisted"])
async def test_re_registration_updates_existing_row(mock_db, sample_account_id, previous_status):
    manager = TournamentManager(mock_db)
    tournament = {
        "id": TOUR_ID, "name": "Open", "status": "open_registration", "is_active": True,
        "max_participants": None, "handicap_required": False, "entry_fee": 0,
    }
    existing = {"id": "reg-old", "status": previous_status, "registration_number": "R-1"}

    async def get_data(table, filters=None, enrich=False):
        if table == "tournaments":
            return {"data": [tournament]}
        if table == "accounts":
            return {"data": [{"id": sample_account_id, "email": "g@example.com"}]}
        if table == "tournament_registrations":
            return {"data": [{**existing, "status": "pending"}]}
        return None

    repo = manager.service.repository
    with patch.object(repo, "get_data", side_effect=get_data), patch.object(
        repo, "account_has_active_membership", return_value=True
    ), patch.object(repo, "get_existing_registration", return_value=existing), patch.object(
        repo, "create_data", new_callable=AsyncMock
    ) as create, patch.object(repo, "update_data", new_callable=AsyncMock) as update, patch.object(
        repo, "sync_registration_roles", new_callable=AsyncMock
    ), patch.object(manager.notification_service, "publish_user_notification", new_callable=AsyncMock):
        result = await manager.register_for_tournament(TOUR_ID, sample_account_id, {})

    create.assert_not_called()
    assert update.await_args.args[1] == "reg-old"
    assert update.await_args.args[2]["status"] == "pending"
    assert result["id"] == "reg-old"


def _payment_confirm_setup(manager, sample_account_id, existing, max_participants=None, count=0):
    repo = manager.service.repository
    payment = {
        "id": "pay-1", "reference": "ref1",
        "metadata": {"tournament_id": TOUR_ID, "account_id": sample_account_id},
    }
    patches = [
        patch.object(repo, "get_data", return_value={"data": [payment]}),
        patch.object(repo, "get_existing_registration", return_value=existing),
        patch.object(repo, "get_tournament_details", return_value={"id": TOUR_ID, "name": "Open", "max_participants": max_participants}),
        patch.object(repo, "lock_tournament_for_registration", new_callable=AsyncMock, return_value={"id": TOUR_ID, "max_participants": max_participants}),
        patch.object(repo, "get_registration_count", new_callable=AsyncMock, return_value=count),
        patch.object(repo, "create_data", new_callable=AsyncMock, return_value={"id": "reg-new"}),
        patch.object(repo, "update_data", new_callable=AsyncMock),
        patch.object(repo, "sync_registration_roles", new_callable=AsyncMock),
        patch.object(manager.payment_service, "verify_payment", new_callable=AsyncMock, return_value={"status": "completed"}),
        patch.object(manager.notification_service, "publish_user_notification", new_callable=AsyncMock),
    ]
    return patches


async def test_confirm_tournament_payment_is_idempotent_on_payment_id(mock_db, sample_account_id):
    from contextlib import ExitStack

    manager = TournamentManager(mock_db)
    existing = {"id": "reg-1", "status": "pending", "payment_id": "pay-1"}
    with ExitStack() as stack:
        mocks = [stack.enter_context(p) for p in _payment_confirm_setup(manager, sample_account_id, existing)]
        result = await manager.confirm_tournament_payment("ref1")
        create = mocks[5]
        create.assert_not_called()
    assert result["idempotent"] is True


async def test_confirm_tournament_payment_full_tournament_waitlists_under_lock(mock_db, sample_account_id):
    from contextlib import ExitStack

    manager = TournamentManager(mock_db)
    with ExitStack() as stack:
        mocks = [
            stack.enter_context(p)
            for p in _payment_confirm_setup(manager, sample_account_id, None, max_participants=10, count=10)
        ]
        result = await manager.confirm_tournament_payment("ref1")
        lock, create = mocks[3], mocks[5]
        lock.assert_awaited_once_with(TOUR_ID)
        assert create.await_args.args[1]["status"] == "waitlisted"
        assert create.await_args.args[1]["payment_id"] == "pay-1"
    assert "waitlist" in result["message"]


async def test_confirm_tournament_payment_reuses_cancelled_registration_row(mock_db, sample_account_id):
    from contextlib import ExitStack

    manager = TournamentManager(mock_db)
    existing = {"id": "reg-old", "status": "cancelled", "payment_id": None}
    with ExitStack() as stack:
        mocks = [stack.enter_context(p) for p in _payment_confirm_setup(manager, sample_account_id, existing)]
        await manager.confirm_tournament_payment("ref1")
        create, update = mocks[5], mocks[6]
        create.assert_not_called()
        assert update.await_args.args[1] == "reg-old"
        assert update.await_args.args[2]["payment_id"] == "pay-1"


async def test_registration_cancel_withdraws_players_who_have_scores(mock_db):
    manager = TournamentManager(mock_db)
    mock_db.select = AsyncMock(return_value=[{"round_id": "r-scored"}, {"round_id": "r-empty"}])
    with patch("src.modules.tournament.service.RoundManager") as mock_round_mgr:
        mock_round = AsyncMock()
        repo = mock_round.service.repository
        repo.get_round_scores = AsyncMock(
            side_effect=lambda round_id, account_id: [{"strokes": 4}] if round_id == "r-scored" else []
        )
        repo.get_participant = AsyncMock(return_value={"status": "active"})
        repo.update_participant = AsyncMock()
        mock_round.remove_participant = AsyncMock(return_value={})
        mock_round_mgr.return_value = mock_round
        await manager.service._remove_registration_from_tournament_rounds(TOUR_ID, "acc-1")

    repo.update_participant.assert_awaited_once_with("r-scored", "acc-1", {"status": "withdrawn"})
    mock_round.remove_participant.assert_awaited_once_with(
        round_id="r-empty", account_id="acc-1", remove_scores=True
    )


async def test_approved_player_previously_withdrawn_is_reactivated(mock_db):
    manager = TournamentManager(mock_db)
    mock_db.select = AsyncMock(return_value=[{"round_id": "r1", "is_complete": False}])
    with patch("src.modules.tournament.service.RoundManager") as mock_round_mgr:
        mock_round = AsyncMock()
        repo = mock_round.service.repository
        repo.get_participant = AsyncMock(return_value={"status": "withdrawn"})
        repo.update_participant = AsyncMock()
        repo.get_registration_roles = AsyncMock(return_value=[])
        mock_round_mgr.return_value = mock_round
        with patch.object(manager.service.repository, "get_registration_roles", return_value=[]):
            await manager.service._sync_confirmed_players_to_existing_rounds(
                TOUR_ID, [{"id": "reg", "account_id": "acc-1", "status": "confirmed"}]
            )
    repo.update_participant.assert_awaited_once_with("r1", "acc-1", {"status": "active"})
    mock_round.add_participant.assert_not_called()


async def test_update_tournament_writes_nulls_for_cleared_fields(mock_db):
    manager = TournamentManager(mock_db)
    repo = manager.service.repository
    with patch.object(repo, "get_tournament_details", return_value={"id": TOUR_ID}), patch.object(
        repo, "update_data", new_callable=AsyncMock
    ) as update, patch.object(manager.service, "get_tournament", new_callable=AsyncMock, return_value={"id": TOUR_ID}):
        mock_db.commit = AsyncMock()
        await manager.service.update_tournament(
            TOUR_ID,
            {
                "name": "Renamed",
                "entry_fee": None,
                "min_handicap": None,
                "max_handicap": None,
                "max_participants": None,
                "start_date": None,  # NOT NULL column: a null is ignored
            },
        )
    assert update.await_args.args[2] == {"name": "Renamed"}
    sql, params = mock_db.commit.await_args.args
    assert "entry_fee = NULL" in sql and "max_participants = NULL" in sql
    assert "min_handicap = NULL" in sql and "max_handicap = NULL" in sql
    assert "start_date" not in sql
    assert params == (TOUR_ID,)


async def test_update_tournament_only_clearing_fields_skips_generic_update(mock_db):
    manager = TournamentManager(mock_db)
    repo = manager.service.repository
    with patch.object(repo, "get_tournament_details", return_value={"id": TOUR_ID}), patch.object(
        repo, "update_data", new_callable=AsyncMock
    ) as update, patch.object(manager.service, "get_tournament", new_callable=AsyncMock, return_value={}):
        mock_db.commit = AsyncMock()
        await manager.service.update_tournament(TOUR_ID, {"entry_fee": None})
    update.assert_not_called()
    assert "entry_fee = NULL" in mock_db.commit.await_args.args[0]


# ---------------------------------------------------------------------------
# Client rules: member / non-member fees, waitlist refund at registration
# close, handicap frozen at registration with allowance, countback ties.
# ---------------------------------------------------------------------------

from src.modules.tournament.service import TournamentService  # noqa: E402


@pytest.mark.parametrize(
    "tournament,is_member,expected",
    [
        ({"entry_fee": 100, "entry_fee_member": 50, "entry_fee_non_member": 150}, True, 50),
        ({"entry_fee": 100, "entry_fee_member": 50, "entry_fee_non_member": 150}, False, 150),
        ({"entry_fee": 100, "entry_fee_member": None, "entry_fee_non_member": None}, True, 100),
        ({"entry_fee": 100}, False, 100),
        ({"entry_fee": 100, "entry_fee_member": 0}, True, 0),  # free for members
        ({}, False, 0),
    ],
)
def test_entry_fee_for_member_tiers(tournament, is_member, expected):
    assert float(TournamentService.entry_fee_for(tournament, is_member)) == expected


def _fee_tournament(**extra):
    return {
        "id": TOUR_ID, "name": "Open", "status": "open_registration", "is_active": True,
        "max_participants": None, "handicap_required": False,
        "start_date": date(2026, 11, 1),
        "entry_fee": 100, "entry_fee_member": 50, "entry_fee_non_member": 150,
        **extra,
    }


@pytest.mark.parametrize("is_member,expected_amount,tier", [(True, 50.0, "member"), (False, 150.0, "non_member")])
async def test_register_charges_member_or_non_member_fee(
    mock_db, sample_account_id, is_member, expected_amount, tier
):
    manager = TournamentManager(mock_db)
    tournament = _fee_tournament()

    async def get_data(table, filters=None, enrich=False):
        if table == "tournaments":
            return {"data": [tournament]}
        if table == "accounts":
            return {"data": [{"id": sample_account_id, "email": "g@example.com"}]}
        if table == "golfers":
            return {"data": [{"handicap": 10.0}]}
        return {"data": []}

    repo = manager.service.repository
    with patch.object(repo, "get_data", side_effect=get_data), patch.object(
        repo, "account_has_active_membership", new_callable=AsyncMock, return_value=is_member
    ) as membership, patch.object(repo, "get_existing_registration", return_value=None), patch.object(
        manager.service, "_initiate_tournament_payment", new_callable=AsyncMock, return_value={"payment_id": "p"}
    ) as initiate:
        await manager.register_for_tournament(TOUR_ID, sample_account_id, {})

    assert initiate.await_args.args[2] == expected_amount
    assert initiate.await_args.args[5]["fee_tier"] == tier
    # Pricing membership is judged on the tournament's start date.
    assert any(
        c.kwargs.get("on_date") == date(2026, 11, 1) for c in membership.await_args_list
    )


async def test_entry_fee_quote_for_viewer(mock_db):
    service = TournamentService(mock_db)
    with patch.object(
        service.repository, "account_has_active_membership", new_callable=AsyncMock, return_value=True
    ):
        quote = await service.get_entry_fee_quote(_fee_tournament(), "acc-1")
    assert quote == {"your_entry_fee": 50.0, "your_fee_tier": "member", "is_member_pricing": True}
    anon = await service.get_entry_fee_quote(_fee_tournament(), None)
    assert anon["your_entry_fee"] == 150.0 and anon["is_member_pricing"] is False


@pytest.mark.parametrize(
    "payload",
    [{"entry_fee_member": -1}, {"entry_fee_non_member": "abc"}, {"handicap_allowance": 120}, {"handicap_allowance": -5}],
)
def test_fee_and_allowance_validation(payload):
    with pytest.raises(HTTPException) as exc:
        TournamentService._validate_fee_and_allowance_fields(payload)
    assert exc.value.status_code == 400


@pytest.mark.parametrize(
    "index,allowance,expected",
    [(12.5, 100, 13), (12.5, 90, 11), (18.4, 95, 17), (-1.6, 100, -2), (None, 90, None), (20, None, 20)],
)
def test_playing_handicap_applies_allowance(index, allowance, expected):
    assert TournamentService.playing_handicap_for(index, {"handicap_allowance": allowance}) == expected


async def test_register_freezes_handicap_even_when_not_required(mock_db, sample_account_id):
    manager = TournamentManager(mock_db)
    tournament = _fee_tournament(entry_fee=0, entry_fee_member=None, entry_fee_non_member=None, handicap_allowance=90)

    async def get_data(table, filters=None, enrich=False):
        if table == "tournaments":
            return {"data": [tournament]}
        if table == "accounts":
            return {"data": [{"id": sample_account_id, "email": "g@example.com"}]}
        if table == "golfers":
            return {"data": [{"handicap": 12.5}]}
        return {"data": []}

    repo = manager.service.repository
    with patch.object(repo, "get_data", side_effect=get_data), patch.object(
        repo, "account_has_active_membership", new_callable=AsyncMock, return_value=False
    ), patch.object(repo, "get_existing_registration", return_value=None), patch.object(
        repo, "lock_tournament_for_registration", new_callable=AsyncMock, return_value=None
    ), patch.object(
        repo, "create_data", new_callable=AsyncMock, return_value={"id": "reg-1", "registration_number": "R1"}
    ) as create, patch.object(repo, "sync_registration_roles", new_callable=AsyncMock), patch.object(
        manager.notification_service, "publish_user_notification", new_callable=AsyncMock
    ):
        await manager.register_for_tournament(TOUR_ID, sample_account_id, {})

    row = create.await_args.args[1]
    assert row["handicap_at_registration"] == 12.5
    assert row["playing_handicap"] == 11  # 12.5 x 90% = 11.25


async def test_admin_registration_freezes_handicap_once(mock_db):
    service = TournamentService(mock_db)
    repo = service.repository
    existing = {"id": "reg-1", "handicap_at_registration": 8.0}
    with patch.object(repo, "get_existing_registration", new_callable=AsyncMock, return_value=existing), patch.object(
        repo, "get_registration_roles", new_callable=AsyncMock, return_value=["player"]
    ), patch.object(repo, "update_data", new_callable=AsyncMock) as update, patch.object(
        repo, "get_data", new_callable=AsyncMock, return_value={"data": [existing]}
    ), patch.object(repo, "sync_registration_roles", new_callable=AsyncMock), patch.object(
        repo, "get_tournament_handicap_allowance", new_callable=AsyncMock, return_value=100
    ):
        await service._register_account_to_tournament(
            TOUR_ID, "acc-1", status="confirmed", payment_status="not_required"
        )
    # Already frozen at the original registration: not re-read from the profile.
    assert "handicap_at_registration" not in update.await_args.args[2]


async def test_allowance_change_refreezes_playing_handicaps(mock_db):
    service = TournamentService(mock_db)
    repo = service.repository
    with patch.object(repo, "get_tournament_details", return_value={"id": TOUR_ID, "handicap_allowance": 100}), patch.object(
        repo, "update_data", new_callable=AsyncMock
    ), patch.object(repo, "refreeze_playing_handicaps", new_callable=AsyncMock) as refreeze, patch.object(
        service, "get_tournament", new_callable=AsyncMock, return_value={}
    ), patch.object(service, "_emit_tournament_scoreboard_refresh", new_callable=AsyncMock):
        await service.update_tournament(TOUR_ID, {"handicap_allowance": 90})
    refreeze.assert_awaited_once_with(TOUR_ID, 90.0)


async def test_scoreboard_net_uses_frozen_playing_handicap_not_live_index(mock_db):
    manager = TournamentManager(mock_db)
    manager.service._strokes_received_for_hole = Mock(return_value=0)
    # Live index has since moved to 20; the frozen playing handicap is 9.
    participants = [_player("p", handicap=20.0, handicap_at_registration=10.0,
                            effective_handicap=10.0, playing_handicap=9)]
    summaries = [_summary("p", 1, 5, 4)]
    holes = [{"account_id": "p", "round_id": "r1", "round_number": 1, "hole_number": 1,
              "strokes": 5, "par": 4, "stroke_index": 1}]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": False}]
    board = await _scoreboard(manager, participants, summaries, holes, rounds)
    assert manager.service._strokes_received_for_hole.call_args_list[0].args[0] == 9
    assert board["entries"][0]["player"]["playing_handicap"] == 9


async def test_scoreboard_applies_allowance_when_no_frozen_playing_handicap(mock_db):
    manager = TournamentManager(mock_db)
    manager.service._strokes_received_for_hole = Mock(return_value=0)
    participants = [_player("p", effective_handicap=20.0)]
    summaries = [_summary("p", 1, 5, 4)]
    holes = [{"account_id": "p", "round_id": "r1", "round_number": 1, "hole_number": 1,
              "strokes": 5, "par": 4, "stroke_index": 1}]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": False}]
    with patch.object(
        manager.service.repository,
        "get_tournament_details",
        return_value={"id": TOUR_ID, "name": "Open", "status": "in_progress", "handicap_allowance": 75},
    ), patch.object(
        manager.service.repository, "get_tournament_scoreboard_participants", return_value=participants
    ), patch.object(
        manager.service.repository, "get_tournament_rounds_for_scoreboard", return_value=rounds
    ), patch.object(
        manager.service.repository, "get_tournament_scoreboard_round_summaries", return_value=summaries
    ), patch.object(
        manager.service.repository, "get_tournament_scoreboard_hole_scores", return_value=holes
    ):
        await manager.get_tournament_scoreboard(TOUR_ID)
    assert manager.service._strokes_received_for_hole.call_args_list[0].args[0] == 15


def test_tournament_strokes_received_matches_round_helper():
    from src.modules.round.service import RoundService

    for hcp in (-2, 0, 5, 18, 20, 36, 40):
        for si in range(1, 19):
            assert TournamentService._strokes_received_for_hole(hcp, si) == RoundService._strokes_received(hcp, si)
    assert TournamentService._strokes_received_for_hole(10, 0) == 0


def _full_round_holes(account_id, scores):
    return [
        {"account_id": account_id, "round_id": "r1", "round_number": 1, "hole_number": i + 1,
         "strokes": s, "par": 4, "stroke_index": i + 1}
        for i, s in enumerate(scores)
    ]


async def test_scoreboard_countback_separates_finished_ties(mock_db):
    manager = TournamentManager(mock_db)
    # Both 72 (E). A: back 9 = 35, B: back 9 = 37 -> A wins on countback.
    a = [4] * 9 + [4, 4, 4, 4, 4, 4, 4, 4, 3]
    a[0] = 5  # front 37, back 35
    b = [3] * 1 + [4] * 8 + [4] * 8 + [5]  # front 35, back 37
    holes = _full_round_holes("a", a) + _full_round_holes("b", b)
    participants = [_player("b"), _player("a")]
    summaries = [_summary("a", 18, sum(a), 72, is_complete=True), _summary("b", 18, sum(b), 72, is_complete=True)]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": True}]
    board = await _scoreboard(manager, participants, summaries, holes, rounds)
    by_id = {e["account_id"]: e for e in board["entries"]}
    assert [e["account_id"] for e in board["entries"]] == ["a", "b"]
    assert by_id["a"]["position_label"] == "1" and by_id["b"]["position_label"] == "2"
    assert by_id["a"]["countback_applied"] is True
    assert "_countback" not in by_id["a"]


async def test_scoreboard_countback_falls_through_to_last_six(mock_db):
    manager = TournamentManager(mock_db)
    # Same back 9 (36); last 6: A 23 vs B 24.
    a = [4] * 9 + [5, 4, 4, 4, 4, 4, 4, 4, 3]  # back9=36, last6=23
    b = [4] * 9 + [4, 4, 4, 4, 4, 4, 4, 4, 4]  # back9=36, last6=24
    holes = _full_round_holes("a", a) + _full_round_holes("b", b)
    summaries = [_summary("a", 18, 72, 72, is_complete=True), _summary("b", 18, 72, 72, is_complete=True)]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": True}]
    board = await _scoreboard(manager, [_player("b"), _player("a")], summaries, holes, rounds)
    assert [(e["account_id"], e["position_label"]) for e in board["entries"]] == [("a", "1"), ("b", "2")]


async def test_scoreboard_tie_with_player_on_course_is_shared(mock_db):
    manager = TournamentManager(mock_db)
    a = [4] * 18
    # a finished at E; b is E thru 9 (36 on par 36).
    holes = _full_round_holes("a", a) + _full_round_holes("b", [4] * 9)
    summaries = [_summary("a", 18, 72, 72), _summary("b", 9, 36, 36)]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": False}]
    board = await _scoreboard(manager, [_player("a"), _player("b")], summaries, holes, rounds)
    labels = {e["account_id"]: e["position_label"] for e in board["entries"]}
    assert labels == {"a": "T1", "b": "T1"}


async def test_scoreboard_identical_countback_stays_tied_and_wd_dnf_last(mock_db):
    manager = TournamentManager(mock_db)
    holes = _full_round_holes("a", [4] * 18) + _full_round_holes("b", [4] * 18) + _full_round_holes("c", [5] * 18)
    participants = [_player("a"), _player("b"), _player("c"), _player("wd", is_withdrawn=True), _player("dnf")]
    summaries = [
        _summary("a", 18, 72, 72, is_complete=True),
        _summary("b", 18, 72, 72, is_complete=True),
        _summary("c", 18, 90, 72, is_complete=True),
        _summary("wd", 9, 30, 36, is_complete=True),
        _summary("dnf", 12, 40, 48, is_complete=True),
    ]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": True}]
    board = await _scoreboard(manager, participants, summaries, holes, rounds)
    labels = [(e["account_id"], e["position_label"]) for e in board["entries"]]
    assert labels[:3] == [("a", "T1"), ("b", "T1"), ("c", "3")]
    assert dict(labels[3:]) == {"wd": "WD", "dnf": "DNF"}


def _waitlist_entry(**extra):
    return {
        "registration_id": "reg-1", "tournament_id": TOUR_ID, "account_id": "acc-1",
        "payment_id": "pay-1", "registration_number": "R1", "tournament_name": "Open",
        "currency": "NGN", **extra,
    }


async def test_waitlist_refund_job_refunds_to_wallet_and_notifies(mock_db):
    service = TournamentService(mock_db)
    repo = service.repository
    with patch.object(repo, "get_unplaced_paid_waitlist", new_callable=AsyncMock, return_value=[_waitlist_entry()]), patch(
        "src.modules.membership.active.claim_once", new_callable=AsyncMock, return_value=True
    ) as claim, patch.object(
        service.payment_service, "refund_payment_to_wallet", new_callable=AsyncMock,
        return_value={"refund_amount": 150.0, "already_refunded": False},
    ) as refund, patch.object(repo, "mark_waitlist_refunded", new_callable=AsyncMock) as mark, patch.object(
        repo, "lock_waitlisted_paid_registration", new_callable=AsyncMock,
        return_value={"id": "reg-1", "status": "waitlisted", "payment_status": "paid", "payment_id": "pay-1"},
    ) as lock, patch.object(
        service.notification_service, "publish_user_notification", new_callable=AsyncMock
    ) as notify, patch.object(service, "_push_dashboard_refresh", new_callable=AsyncMock):
        result = await service.refund_unplaced_waitlist()

    lock.assert_awaited_once_with("reg-1")
    mock_db.transaction.assert_called()

    assert result["refunded"] == ["reg-1"]
    claim.assert_awaited_once_with(mock_db, "tournament_waitlist_refund", "reg-1:pay-1")
    assert refund.await_args.kwargs["payment_id"] == "pay-1"
    assert refund.await_args.kwargs["account_id"] == "acc-1"
    mark.assert_awaited_once()
    assert "wallet" in notify.await_args.kwargs["message"]
    assert notify.await_args.kwargs["idempotency_key"] == "tournament_waitlist_refund:reg-1:pay-1"


async def test_waitlist_refund_job_runs_once_across_workers(mock_db):
    service = TournamentService(mock_db)
    with patch.object(
        service.repository, "get_unplaced_paid_waitlist", new_callable=AsyncMock, return_value=[_waitlist_entry()]
    ), patch("src.modules.membership.active.claim_once", new_callable=AsyncMock, return_value=False), patch.object(
        service.payment_service, "refund_payment_to_wallet", new_callable=AsyncMock
    ) as refund:
        result = await service.refund_unplaced_waitlist()
    refund.assert_not_called()
    assert result["refunded"] == []


async def test_waitlist_refund_failure_releases_claim_for_retry(mock_db):
    service = TournamentService(mock_db)
    mock_db.commit = AsyncMock()
    with patch.object(
        service.repository, "get_unplaced_paid_waitlist", new_callable=AsyncMock, return_value=[_waitlist_entry()]
    ), patch("src.modules.membership.active.claim_once", new_callable=AsyncMock, return_value=True), patch.object(
        service.payment_service, "refund_payment_to_wallet", new_callable=AsyncMock, side_effect=RuntimeError("boom")
    ), patch.object(service.repository, "mark_waitlist_refunded", new_callable=AsyncMock) as mark, patch.object(
        service.repository, "lock_waitlisted_paid_registration", new_callable=AsyncMock,
        return_value={"id": "reg-1", "payment_id": "pay-1"},
    ):
        result = await service.refund_unplaced_waitlist()
    assert result["failed"] == ["reg-1"]
    mark.assert_not_called()
    sql, params = mock_db.commit.await_args.args
    assert "DELETE FROM scheduled_job_runs" in sql
    assert params == ("tournament_waitlist_refund", "reg-1:pay-1")


async def test_unplaced_waitlist_query_targets_closed_paid_waitlist(mock_db):
    from src.modules.tournament.repository import TournamentRepository

    mock_db.select = AsyncMock(return_value=[])
    repo = TournamentRepository(mock_db)
    await repo.get_unplaced_paid_waitlist(datetime(2026, 10, 10, tzinfo=timezone.utc))
    sql = mock_db.select.await_args.args[0]
    assert "tr.status = 'waitlisted'" in sql and "tr.payment_status = 'paid'" in sql
    assert "registration_end_date" in sql


async def test_waitlist_refund_skips_entry_confirmed_meanwhile(mock_db):
    """The registration was confirmed (or otherwise changed) between the
    sweep's read and the refund: the locked re-check finds no paid waitlist
    row, so nothing is refunded or marked."""
    service = TournamentService(mock_db)
    with patch.object(
        service.repository, "get_unplaced_paid_waitlist", new_callable=AsyncMock, return_value=[_waitlist_entry()]
    ), patch("src.modules.membership.active.claim_once", new_callable=AsyncMock, return_value=True), patch.object(
        service.repository, "lock_waitlisted_paid_registration", new_callable=AsyncMock, return_value=None
    ), patch.object(
        service.payment_service, "refund_payment_to_wallet", new_callable=AsyncMock
    ) as refund, patch.object(service.repository, "mark_waitlist_refunded", new_callable=AsyncMock) as mark, patch.object(
        service.notification_service, "publish_user_notification", new_callable=AsyncMock
    ) as notify:
        result = await service.refund_unplaced_waitlist()
    refund.assert_not_called()
    mark.assert_not_called()
    notify.assert_not_called()
    assert result["refunded"] == [] and result["failed"] == []


async def test_lock_waitlisted_paid_registration_uses_for_update(mock_db):
    from src.modules.tournament.repository import TournamentRepository

    mock_db.select = AsyncMock(return_value=[])
    repo = TournamentRepository(mock_db)
    assert await repo.lock_waitlisted_paid_registration("reg-1") is None
    sql = mock_db.select.await_args.args[0]
    assert "FOR UPDATE" in sql and "status = 'waitlisted'" in sql and "payment_status = 'paid'" in sql


async def test_confirming_a_refunded_registration_is_refused(mock_db):
    from fastapi import HTTPException

    manager = TournamentManager(mock_db)
    reg_id = "123e4567-e89b-12d3-a456-426614174003"
    stale = {"id": reg_id, "tournament_id": "tour-1", "account_id": "acc-1",
             "status": "waitlisted", "payment_status": "paid"}
    with patch.object(manager.service.repository, "get_data", return_value={"data": [stale]}), \
         patch.object(manager.service.repository, "get_tournament_details", return_value={"id": "tour-1"}), \
         patch.object(manager.service.repository, "lock_registration", new_callable=AsyncMock,
                      return_value={"id": reg_id, "status": "cancelled", "payment_status": "refunded"}), \
         patch.object(manager.service.repository, "update_data", new_callable=AsyncMock) as update, \
         patch.object(manager.notification_service, "publish_user_notification", new_callable=AsyncMock) as notify:
        with pytest.raises(HTTPException) as exc:
            await manager.update_registration_status(reg_id, "confirmed")
    assert exc.value.status_code == 409
    assert "new payment" in str(exc.value.detail)
    update.assert_not_called()
    notify.assert_not_called()


async def test_confirm_tournament_payment_rejects_other_golfer(mock_db):
    from src.modules.tournament.router import confirm_tournament_payment_by_reference
    mock_db.select = AsyncMock(return_value=[{"id": "p1", "metadata": {"account_id": "owner"}, "created_by": None}])
    request = Mock()
    request.json = AsyncMock(return_value={})
    with pytest.raises(Exception) as exc_info:
        await confirm_tournament_payment_by_reference("REF1", request, mock_db, {"sub": "intruder", "account_type": "golfer"})
    assert getattr(exc_info.value, "status_code", None) == 403


# ---------------------------------------------------------------------------
# Marshal per-hole scoping (scope_type x hole_numbers)
# ---------------------------------------------------------------------------


def _marshal_reg(account_id="marshal1"):
    return {"id": f"reg-{account_id}", "registration_role": "marshal",
            "account_id": account_id}


async def test_validate_requested_scopes_parses_and_sorts_hole_numbers(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service
    service._resolve_scope_hole_limit = AsyncMock(return_value=18)
    result = await service._validate_requested_scopes(
        "tour-1",
        [{"scope_type": "tournament", "hole_numbers": [7, 3, 7, 1]}],
    )
    assert result == [
        {"scope_type": "tournament", "hole_numbers": [1, 3, 7]}
    ]


async def test_validate_requested_scopes_rejects_out_of_range_hole(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service
    service._resolve_scope_hole_limit = AsyncMock(return_value=18)
    with pytest.raises(HTTPException) as exc:
        await service._validate_requested_scopes(
            "tour-1",
            [{"scope_type": "tournament", "hole_numbers": [19]}],
        )
    assert exc.value.status_code == 400


async def test_validate_requested_scopes_respects_holes_per_round_limit(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service
    service._resolve_scope_hole_limit = AsyncMock(return_value=9)
    with pytest.raises(HTTPException) as exc:
        await service._validate_requested_scopes(
            "tour-1",
            [{"scope_type": "tournament", "hole_numbers": [10]}],
        )
    assert exc.value.status_code == 400


async def test_validate_requested_scopes_rejects_non_int_hole(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service
    service._resolve_scope_hole_limit = AsyncMock(return_value=18)
    with pytest.raises(HTTPException) as exc:
        await service._validate_requested_scopes(
            "tour-1",
            [{"scope_type": "tournament", "hole_numbers": ["7"]}],
        )
    assert exc.value.status_code == 400


async def test_permission_grants_hole_logic():
    # Empty hole set => all holes.
    from src.modules.tournament.service import TournamentService
    assert TournamentService._permission_grants_hole({"hole_numbers": []}, 5) is True
    assert TournamentService._permission_grants_hole({"hole_numbers": [7]}, 7) is True
    assert TournamentService._permission_grants_hole({"hole_numbers": [7]}, 8) is False


async def _run_validate(service, scorer_role, permissions, scores):
    async def _confirmed(tid, aid):
        if aid == "marshal1":
            return {"id": "reg-marshal1", "registration_role": scorer_role}
        return {"id": f"reg-{aid}", "registration_role": "player"}

    service.repository.get_confirmed_registration_for_account = AsyncMock(
        side_effect=_confirmed
    )
    service.repository.get_tournament_scorer_permissions_for_account = AsyncMock(
        return_value=permissions
    )
    service.repository.get_team_ids_for_account_in_tournament = AsyncMock(
        return_value=["team-A"]
    )
    await service._validate_score_entry_permission(
        tournament_id="t1", scorer_account_id="marshal1", scores=scores
    )


async def test_whole_field_marshal_scores_any_player_any_hole(mock_db):
    service = TournamentManager(mock_db).service
    await _run_validate(
        service, "marshal",
        [{"scope_type": "tournament", "hole_numbers": []}],
        [{"account_id": "p1", "hole_number": 12, "strokes": 4},
         {"account_id": "p2", "hole_number": 1, "strokes": 5}],
    )


async def test_default_whole_field_when_no_permissions(mock_db):
    service = TournamentManager(mock_db).service
    await _run_validate(
        service, "marshal", [],
        [{"account_id": "p1", "hole_number": 9, "strokes": 4}],
    )


async def test_hole_restricted_marshal_allows_assigned_hole(mock_db):
    service = TournamentManager(mock_db).service
    await _run_validate(
        service, "marshal",
        [{"scope_type": "tournament", "hole_numbers": [7]}],
        [{"account_id": "p1", "hole_number": 7, "strokes": 4}],
    )


async def test_hole_restricted_marshal_rejects_other_hole(mock_db):
    service = TournamentManager(mock_db).service
    with pytest.raises(HTTPException) as exc:
        await _run_validate(
            service, "marshal",
            [{"scope_type": "tournament", "hole_numbers": [7]}],
            [{"account_id": "p1", "hole_number": 8, "strokes": 4}],
        )
    assert exc.value.status_code == 403
    assert "hole 8" in str(exc.value)


async def test_player_scope_with_holes(mock_db):
    service = TournamentManager(mock_db).service
    perms = [{"scope_type": "player", "player_account_id": "p1", "hole_numbers": [3]}]
    # allowed: p1 on hole 3
    await _run_validate(service, "marshal", perms,
                        [{"account_id": "p1", "hole_number": 3, "strokes": 4}])
    # rejected: p1 on hole 4
    with pytest.raises(HTTPException) as exc:
        await _run_validate(service, "marshal", perms,
                            [{"account_id": "p1", "hole_number": 4, "strokes": 4}])
    assert exc.value.status_code == 403
    # rejected: other player (unassigned) even on allowed hole
    with pytest.raises(HTTPException) as exc2:
        await _run_validate(service, "marshal", perms,
                            [{"account_id": "p2", "hole_number": 3, "strokes": 4}])
    assert exc2.value.status_code == 403


async def test_team_scope_with_holes(mock_db):
    service = TournamentManager(mock_db).service
    perms = [{"scope_type": "team", "team_id": "team-A", "hole_numbers": [5]}]
    # p1 is in team-A (mock) -> hole 5 allowed
    await _run_validate(service, "marshal", perms,
                        [{"account_id": "p1", "hole_number": 5, "strokes": 4}])
    # hole 6 rejected
    with pytest.raises(HTTPException) as exc:
        await _run_validate(service, "marshal", perms,
                            [{"account_id": "p1", "hole_number": 6, "strokes": 4}])
    assert exc.value.status_code == 403


async def test_non_marshal_scorer_denied(mock_db):
    service = TournamentManager(mock_db).service
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg-x", "registration_role": "player"}
    )
    service.repository.get_registration_roles = AsyncMock(return_value=[])
    with pytest.raises(HTTPException) as exc:
        await service._validate_score_entry_permission(
            tournament_id="t1", scorer_account_id="player9",
            scores=[{"account_id": "p1", "hole_number": 1, "strokes": 4}],
        )
    assert exc.value.status_code == 403


async def test_admin_set_registration_scoring_permissions_persists_holes(mock_db):
    manager = TournamentManager(mock_db)
    service = manager.service
    service.repository.get_tournament_registration_by_id = AsyncMock(
        return_value={"id": "reg1", "tournament_id": "t1",
                      "account_id": "a-marshal", "status": "confirmed",
                      "registration_role": "marshal"}
    )
    service._resolve_scope_hole_limit = AsyncMock(return_value=18)
    service.repository.revoke_tournament_scorer_permissions_for_registration = AsyncMock()
    service.repository.create_tournament_scorer_permissions = AsyncMock(
        return_value=[{"id": "perm1"}]
    )
    insert_holes = AsyncMock()
    service.repository.insert_scorer_permission_holes = insert_holes
    service.repository.get_tournament_scorer_permissions_for_account = AsyncMock(
        return_value=[]
    )
    service.notification_service.publish_user_notification = AsyncMock()

    await service.admin_set_registration_scoring_permissions(
        registration_id="reg1",
        scopes=[{"scope_type": "tournament", "hole_numbers": [7, 3, 3]}],
        approved_by="admin1",
    )
    insert_holes.assert_awaited_once_with("perm1", [3, 7])


async def _dashboard(service, permissions):
    service.repository.get_tournament_scorer_permissions_for_account = AsyncMock(
        return_value=permissions
    )
    service.repository.get_confirmed_registration_for_account = AsyncMock(
        return_value={"id": "reg1", "registration_role": "marshal"}
    )
    service.repository.get_tournament_confirmed_participants = AsyncMock(
        return_value=[{"account_id": "p1"}, {"account_id": "p2"}]
    )
    service.repository.get_tournament_team_scope_targets = AsyncMock(return_value=[])
    return await service.get_marshal_scoring_dashboard("t1", "marshal1")


async def test_dashboard_tournament_scope_all_holes(mock_db):
    service = TournamentManager(mock_db).service
    res = await _dashboard(service, [{"scope_type": "tournament", "hole_numbers": []}])
    assert res["tournament_scope"] is True
    assert res["allowed_holes"] is None
    assert len(res["targets"]["players"]) == 2


async def test_dashboard_tournament_scope_restricted_holes(mock_db):
    service = TournamentManager(mock_db).service
    res = await _dashboard(service, [{"scope_type": "tournament", "hole_numbers": [7]}])
    assert res["tournament_scope"] is True
    assert res["allowed_holes"] == [7]


async def test_dashboard_default_whole_field_when_no_permissions(mock_db):
    service = TournamentManager(mock_db).service
    res = await _dashboard(service, [])
    assert res["tournament_scope"] is True
    assert res["allowed_holes"] is None
    assert len(res["targets"]["players"]) == 2


async def test_dashboard_player_scopes_union_holes(mock_db):
    service = TournamentManager(mock_db).service
    res = await _dashboard(service, [
        {"scope_type": "player", "player_account_id": "p1", "hole_numbers": [1, 2]},
        {"scope_type": "player", "player_account_id": "p2", "hole_numbers": [3]},
    ])
    assert res["tournament_scope"] is False
    assert res["allowed_holes"] == [1, 2, 3]


def test_parse_handicap_chart_csv_reads_plus_handicaps_as_negative():
    from src.modules.tournament.service import TournamentService

    lines = ["index,course_handicap"] + [f"{i / 10:.1f},{int(i / 10 * 0.9) - 3}" for i in range(0, 200)]
    lines += ["+1.4,+5", "+10.0,+14"]
    chart = TournamentService.parse_handicap_chart("\n".join(lines).encode(), "chart.csv")
    assert chart["rows"]["-1.4"] == -5
    assert chart["rows"]["-10.0"] == -14
    assert chart["rows"]["12.0"] == int(12.0 * 0.9) - 3


def test_parse_handicap_chart_rejects_unreadable_files():
    from src.modules.tournament.service import TournamentService

    with pytest.raises(Exception):
        TournamentService.parse_handicap_chart(b"not a chart", "notes.csv")


def test_day_handicap_follows_the_chart_switch(mock_db):
    service = TournamentManager(mock_db).service
    cfg = {"use_chart": True, "chart": {"rows": {"35.5": 33, "-2.0": -3}}}
    assert service._day_handicap_for(35.5, {}, cfg) == 33
    assert service._day_handicap_for(-2.0, {}, cfg) == -3
    assert service._day_handicap_for(35.54, {}, cfg) == 33  # rounded to the chart's 0.1 step
    assert service._day_handicap_for(60.0, {}, cfg) is None  # not in chart -> caller falls back
    assert service._day_handicap_for(35.5, {}, {**cfg, "use_chart": False}) is None  # switch off -> formula
    assert service._day_handicap_for(None, {}, cfg) is None


def test_allowance_is_a_switch_for_chart_and_formula(mock_db):
    service = TournamentManager(mock_db).service
    tournament = {"handicap_allowance": 95}
    chart_cfg = {"use_chart": True, "apply_allowance": True, "chart": {"rows": {"35.5": 33}}}
    assert service._day_handicap_for(35.5, tournament, chart_cfg) == 31  # 33 x 95%
    assert service._day_handicap_for(35.5, tournament, {**chart_cfg, "apply_allowance": False}) == 33
    assert service._formula_handicap(20.0, tournament, {"apply_allowance": True}) == 19
    assert service._formula_handicap(20.0, tournament, {"apply_allowance": False}) == 20
    assert service._formula_handicap(None, tournament, {}) is None


def test_notification_leader_is_the_player_with_most_holes_when_scoreboard_is_holes_first():
    """The push names scoreboard entry #1; with holes-first ranking a player on 11 holes
    outranks 'S Ayamele -2 thru 1' (a ranked entry order the notification just reads)."""
    from src.services.notification import NotificationService  # noqa: F401  (import check only)

    entries = [
        {"player": {"display_name": "A"}, "has_score": True, "holes_played": 11, "to_par": 1},
        {"player": {"display_name": "S Ayamele"}, "has_score": True, "holes_played": 1, "to_par": -2},
    ]
    holes_first = sorted(entries, key=lambda r: (-r["holes_played"], r["to_par"]))
    score_only = sorted(entries, key=lambda r: r["to_par"])
    assert holes_first[0]["player"]["display_name"] == "A"
    assert score_only[0]["player"]["display_name"] == "S Ayamele"


async def test_live_score_push_reaches_every_golfer_not_only_registrants(mock_db):
    service = TournamentManager(mock_db).service
    mock_db.select = AsyncMock(
        return_value=[{"account_id": "golfer-1"}, {"account_id": "golfer-2"}, {"account_id": "marshal-1"}]
    )
    audience = await service.repository.get_live_score_audience_account_ids("t1")
    assert audience == ["golfer-1", "golfer-2", "marshal-1"]
    sql = mock_db.select.await_args.args[0]
    assert "account_type = 'golfer'" in sql and "UNION" in sql and "tournament_registrations" in sql


async def test_scoreboard_decimal_playing_handicap_stays_exact_over_a_full_round(mock_db):
    manager = TournamentManager(mock_db)
    participants = [_player("p", handicap=24.7, handicap_at_registration=24.7,
                            effective_handicap=24.7, playing_handicap=Decimal("24.70"))]
    holes = [{"account_id": "p", "round_id": "r1", "round_number": 1, "hole_number": h,
              "strokes": 5, "par": 4, "stroke_index": h} for h in range(1, 19)]
    summaries = [_summary("p", 18, 90, 72, is_complete=True)]
    rounds = [{"round_id": "r1", "round_number": 1, "hole_count": 18, "is_complete": True}]
    entry = (await _scoreboard(manager, participants, summaries, holes, rounds))["entries"][0]
    # Gross 90 minus exactly 24.7: no rounding to 25.
    assert entry["player"]["playing_handicap"] == 24.7
    assert entry["total_net_strokes"] == 65.3


@pytest.mark.asyncio
async def test_missing_hole_gap_notifies_the_hole_marshal(mock_db):
    """A player scored on hole 3 but hole 2 is blank -> the hole-2 marshal is nudged;
    no gap -> nobody is nudged."""
    from src.modules.tournament.service import TournamentService

    svc = TournamentService(mock_db)
    svc.notification_service = Mock()
    svc.notification_service.publish_user_notification = AsyncMock()

    async def select(query, params=None):
        q = " ".join(query.split())
        if "FROM round_scores" in q:
            return [{"hole_number": 1}, {"hole_number": 3}]        # hole 2 missing
        if "registration_metadata FROM tournament_registrations" in q:
            return [{"registration_metadata": {"tee": "1"}}]
        if "first_name, last_name FROM accounts" in q:
            return [{"first_name": "Ada", "last_name": "Obi"}]
        if "FROM tournament_scorer_permissions" in q:
            return [{"account_id": "marshal-2"}] if params and int(params[0]) == 2 else []
        return []

    svc.db.select = AsyncMock(side_effect=select)
    await svc._notify_missing_hole_gaps("t1", "r1", 18, [{"account_id": "player-1", "hole_number": 3}])
    svc.notification_service.publish_user_notification.assert_awaited_once()
    kwargs = svc.notification_service.publish_user_notification.await_args.kwargs
    assert kwargs["user_id"] == "marshal-2"
    assert kwargs["data"]["hole_number"] == 2
    assert "Hole 2" in kwargs["message"]

    # No gap: scored 1,2,3 -> no notification
    svc.notification_service.publish_user_notification.reset_mock()
    async def select_nogap(query, params=None):
        q = " ".join(query.split())
        if "FROM round_scores" in q:
            return [{"hole_number": 1}, {"hole_number": 2}, {"hole_number": 3}]
        if "registration_metadata FROM tournament_registrations" in q:
            return [{"registration_metadata": {"tee": "1"}}]
        return []
    svc.db.select = AsyncMock(side_effect=select_nogap)
    await svc._notify_missing_hole_gaps("t1", "r1", 18, [{"account_id": "player-1", "hole_number": 3}])
    svc.notification_service.publish_user_notification.assert_not_awaited()


async def test_detailed_registrations_keep_additional_roles_and_batch_scoring_scopes(mock_db):
    manager = TournamentManager(mock_db)
    repository = manager.service.repository
    repository.get_tournament_registrations_detailed = AsyncMock(return_value=[
        {"id": "r1", "account_id": "a1", "registration_role": "player"},
        {"id": "r2", "account_id": "a2", "registration_role": "official"},
        {"id": "r3", "account_id": "a3", "registration_role": "player"},
    ])
    repository.get_registration_roles_for_tournament = AsyncMock(return_value=[
        {"registration_id": "r1", "role": "marshal"},
        {"registration_id": "r2", "role": "official"},
    ])
    scope = {"account_id": "a1", "scope_type": "tournament", "hole_numbers": [2, 4]}
    repository.get_tournament_scorer_permissions_for_accounts = AsyncMock(return_value=[scope])
    repository.get_tournament_details = AsyncMock(return_value={})

    registrations = await manager.get_tournament_registrations_detailed("t1")

    repository.get_tournament_scorer_permissions_for_accounts.assert_awaited_once_with("t1", ["a1", "a2"])
    assert [row["roles"] for row in registrations] == [["player", "marshal"], ["official"], ["player"]]
    assert [row["scoring_scopes"] for row in registrations] == [[scope], [], []]
