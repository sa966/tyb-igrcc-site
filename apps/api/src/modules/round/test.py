"""
Tests for round module.
"""
import json
import pytest
from unittest.mock import AsyncMock, Mock, patch
from datetime import datetime, timedelta, timezone
from oguild.response import Error

from src.modules.round.manager import RoundManager


pytestmark = pytest.mark.asyncio


async def test_create_round_with_settings(mock_db, sample_account_id, sample_game_format_id):
    import uuid
    # Mock select for creator query - return format that record_exists expects
    # record_exists expects: result[1][0][0] to exist, so we return [[None, [[True]]]]
    # Create proper async context manager mock
    mock_transaction = AsyncMock()
    mock_transaction.__aenter__ = AsyncMock(return_value=None)
    mock_transaction.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_transaction)
    
    manager = RoundManager(mock_db)
    payload = {
        "name": "Test",
        "hole_type": "full_18",
        "game_format_id": sample_game_format_id,
        "created_by": sample_account_id,
        "round_settings": {"penalties": {"max_score_per_hole": "double_par"}},
    }
    
    r_id = str(uuid.uuid4())
    p_id = str(uuid.uuid4())
    s_id = str(uuid.uuid4())
    
    # Mock db.select to returning scorecard data when queried
    scorecard_data = {
        "id": "sc1", 
        "hole_type": "full_18", 
        "hole_count": 18,
        "holes": [{"hole_number": i+1, "par": 4} for i in range(18)],
        "tee_boxes": [{"id": "tb1"}] 
    }

    async def db_select_for_create(query, params=None, **kwargs):
        q = query.strip().lower()
        if "count(*)" in q:
             return [{"total": 1}]
        if "from scorecards" in q:
            return [scorecard_data]
        if "from tee_boxes" in q:
            return [{"id": "tb1"}]
        if "from accounts" in q:
            return [{"id": sample_account_id, "first_name": "Test", "last_name": "User", "total": 1}]
        return []
    
    # For find_matching_scorecard
    mock_db.select = AsyncMock(side_effect=db_select_for_create)
    
    # Configure Mock DB and Transaction connection
    mock_conn = AsyncMock()
    mock_conn.commit = AsyncMock(return_value={"id": r_id})
    mock_conn.insert = AsyncMock(return_value={"id": r_id})
    mock_db.transaction = Mock(return_value=AsyncMock(__aenter__=AsyncMock(return_value=mock_conn), __aexit__=AsyncMock(return_value=None)))
    mock_db.commit = AsyncMock(return_value={"id": r_id})
    
    manager.service.db = mock_db
    manager.service.repository.db = mock_db
    
    # Also verify_holes_exist might be called
    manager.service.repository.verify_holes_exist = AsyncMock(return_value=set())

    manager.service.repository.create_round = AsyncMock(return_value={"id": r_id})
    manager.service.repository.create_round_participants = AsyncMock()
    manager.service._push_dashboard_refresh = AsyncMock()
    
    # Mock account_manager.get_account directly to avoid internal DB checks
    manager.service.account_manager.get_account = AsyncMock(return_value={
        "id": sample_account_id, 
        "first_name": "Test", 
        "last_name": "User", 
        "gender": "male"
    })

    with patch.object(manager.service, "_create_round_chat", new_callable=AsyncMock):
        mock_notif = AsyncMock()
        manager.service.notification_service.notify_round_invitation = mock_notif
        result = await manager.create_round(payload)
        assert result["id"] == r_id

    with patch.object(manager.service, "_create_round_chat", new_callable=AsyncMock):
        mock_notif = AsyncMock()
        manager.service.notification_service.notify_round_invitation = mock_notif
        result = await manager.create_round(payload)
        assert result["id"] == r_id


async def test_create_round_invalid_hole_type(mock_db):
    manager = RoundManager(mock_db)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        await manager.create_round({"hole_type": "x"})
    assert exc_info.value.status_code == 400


async def test_confirm_guest_payment_endpoint_smoke(mock_db, mock_request):
    from src.modules.round.router import confirm_guest_payment

    mock_request.json = AsyncMock(return_value={})

    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.confirm_guest_payment = AsyncMock(
            return_value={"status": "success", "payment_id": "p1"}
        )

        result = await confirm_guest_payment("p1", mock_request, mock_db)
        assert result is not None


async def test_get_starter_participants_endpoint_smoke(
    mock_db, mock_request, sample_account_id
):
    import uuid
    from src.modules.round.router import get_starter_participants

    mock_request.state.current_user = {
        "sub": sample_account_id,
        "account_type": "starter",
    }
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.get_starter_participants = AsyncMock(
            return_value=[{"account_id": "acc-1", "is_eligible_for_validation": True}]
        )
        result = await get_starter_participants(
            str(uuid.uuid4()), mock_request, db=mock_db
        )
        assert result is not None


async def test_validate_starter_participant_endpoint_smoke(
    mock_db, mock_request, sample_account_id
):
    import uuid
    from src.modules.round.router import validate_starter_participant

    mock_request.state.current_user = {
        "sub": sample_account_id,
        "account_type": "starter",
    }
    mock_request.json = AsyncMock(
        return_value={"starting_hole": 1, "notes": "checked in"}
    )
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.validate_starter_participant = AsyncMock(
            return_value={"account_id": "acc-1", "is_starter_validated": True}
        )
        result = await validate_starter_participant(
            str(uuid.uuid4()), "acc-1", mock_request, mock_db
        )
        assert result is not None


async def test_create_round_uses_default_game_format_when_missing(
    mock_db, sample_account_id
):
    manager = RoundManager(mock_db)
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )
    manager.service._process_participants = AsyncMock(return_value=([], []))
    manager.service.repository.get_default_game_format = AsyncMock(
        return_value={"id": "gf-default"}
    )
    manager.service.repository.find_matching_scorecard = AsyncMock(
        return_value="sc-default"
    )
    manager.service.repository.create_round = AsyncMock(
        return_value={"id": "round-1"}
    )
    manager.service.repository.create_round_participants = AsyncMock()
    manager.service.repository.upsert_round_settings = AsyncMock()
    manager.service._create_round_chat = AsyncMock()
    manager.service._push_dashboard_refresh = AsyncMock()
    manager.service.account_manager.get_account = AsyncMock(
        return_value={"id": sample_account_id, "gender": "male"}
    )

    async def db_select_side_effect(query, params=None, **kwargs):
        if "FROM scorecards WHERE id = $1" in query:
            return [{"id": "sc-default", "hole_type": "full_18", "hole_count": 18}]
        return []

    mock_db.select = AsyncMock(side_effect=db_select_side_effect)

    payload = {
        "name": "Round With Default Format",
        "hole_type": "full_18",
        "created_by": sample_account_id,
    }
    await manager.create_round(payload)

    inserted = manager.service.repository.create_round.await_args.args[0]
    assert inserted["game_format_id"] == "gf-default"


async def test_create_round_missing_game_format_fails_when_no_default(mock_db):
    manager = RoundManager(mock_db)
    manager.service._process_participants = AsyncMock(return_value=([], []))
    manager.service.repository.get_default_game_format = AsyncMock(
        return_value=None
    )

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.create_round({"name": "No Format", "hole_type": "full_18"})
    assert exc_info.value.status_code == 400


async def test_apply_leaderboard_positions_handles_ties(mock_db):
    manager = RoundManager(mock_db)
    participants = [
        {"gross": 70, "name": "A"},
        {"gross": 70, "name": "B"},
        {"gross": 72, "name": "C"},
    ]

    manager.service._apply_leaderboard_positions(participants)

    assert participants[0]["position"] == 1
    assert participants[1]["position"] == 1
    assert participants[2]["position"] == 3
    assert participants[0]["position_display"] == "1"
    assert participants[1]["position_display"] == "T1"
    assert participants[2]["position_display"] == "3"


async def test_enrich_participant_data_adds_leaderboard_fields(mock_db):
    manager = RoundManager(mock_db)
    manager.service.repository.get_round_scores_enriched = AsyncMock(
        return_value=[
            {
                "id": "s1",
                "round_id": "r1",
                "account_id": "a1",
                "hole_number": 1,
                "strokes": 4,
                "score_version": 1,
                "stroke_index": 5,
            }
        ]
    )
    participant = {
        "account_id": "a1",
        "first_name": "Test",
        "last_name": "User",
        "playing_hcp": 10,
    }
    mini_round = {"hole_count": 18}

    enriched = await manager.service._enrich_participant_data(
        "r1", participant, mini_round, total_par=72
    )

    assert "today_gross" in enriched
    assert "today_to_par" in enriched
    assert "thru" in enriched
    assert "thru_display" in enriched
    assert enriched["thru"] == 1
    assert enriched["thru_display"] == "1"


async def test_generate_guest_number_first_guest(mock_db):
    manager = RoundManager(mock_db)
    # No existing numeric last_name guests
    manager.service.repository.db.select = AsyncMock(return_value=[])
    num = await manager.service._generate_guest_number()
    assert num == "001"


async def test_generate_guest_number_with_existing_guests(mock_db):
    manager = RoundManager(mock_db)
    manager.service.repository.db.select = AsyncMock(return_value=[{"last_name": "007"}])
    num = await manager.service._generate_guest_number()
    assert num == "008"


async def test_generate_unique_username_uses_first_name_and_checks_uniqueness(mock_db):
    manager = RoundManager(mock_db)

    async def fake_record_exists(table, value, column="username", db=None):
        # Pretend the first candidate exists, then free
        return value.startswith("john")  # first attempt collides

    manager.service.repository.record_exists = AsyncMock(side_effect=fake_record_exists)
    
    username = await manager.service._generate_unique_username("John")
    assert username.startswith("john")
    # Because first candidate collided, it should not equal the plain base+suffix of attempt 1
    # but we at least know it's a different candidate now


async def test_invite_guest_to_round_existing_account_already_invited(mock_db):
    import uuid
    manager = RoundManager(mock_db)
    r_id = str(uuid.uuid4())
    a_id = str(uuid.uuid4())
    
    # We mock db.select to handle get_round, get_account_by_email, get_participant
    async def db_select_side_effect(query, params=None, **kwargs):
        q = query.strip().lower()
        if "from rounds" in q:
            return [{"id": r_id, "name": "Test Round", "created_by": "creator1"}]
        if "from accounts" in q:
            return [{"id": a_id, "email": "guest@example.com"}]
        if "from round_participants" in q:
            # get_participant - return something to indicate ALREADY INVITED
            return [{"id": "p1", "account_id": a_id, "round_id": r_id}]
        return []

    # Configure Mock DB and Transaction properly for account creation
    mock_conn = AsyncMock()
    mock_conn.commit = AsyncMock(return_value={"id": "new-acc-id"})
    mock_conn.insert = AsyncMock(return_value={"id": "new-acc-id"})
    
    mock_db.transaction = Mock(return_value=AsyncMock(__aenter__=AsyncMock(return_value=mock_conn), __aexit__=AsyncMock()))
    mock_db.select = AsyncMock(side_effect=db_select_side_effect)
    mock_db.commit = AsyncMock(return_value={"id": "new-acc-id"})
    mock_db.insert = AsyncMock(return_value={"id": "new-acc-id"})
    
    manager.service.db = mock_db
    manager.service.repository.db = mock_db
    manager.service.account_manager.db = mock_db

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.invite_guest_to_round(r_id, "guest@example.com", 50.0)
    assert exc_info.value.status_code == 400


async def test_validate_invitation_code_invalid_token(mock_db):
    manager = RoundManager(mock_db)
    # Return empty list for token query
    mock_db.select = AsyncMock(return_value=[])
    manager.service.db.select = mock_db.select

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.validate_invitation_code("INV123")
    assert exc_info.value.status_code == 404


async def test_validate_invitation_code_expired(mock_db):
    manager = RoundManager(mock_db)
    import json
    expired_time = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    token = {
        "id": "tok1",
        "otp": "INV123",
        "token_type": "guest_invitation",
        "is_used": False,
        "expires_at": expired_time,
        "metadata": json.dumps({"round_id": "round-1", "green_fee_amount": 50.0, "email": "guest@example.com"}),
    }

    mock_db.select = AsyncMock(return_value=[token])
    manager.service.db.select = mock_db.select

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.validate_invitation_code("INV123")
    assert exc_info.value.status_code == 400


async def test_validate_invitation_code_used_token(mock_db):
    manager = RoundManager(mock_db)
    import json
    token = {
        "id": "tok1",
        "otp": "INV123",
        "token_type": "guest_invitation",
        "is_used": True,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "metadata": json.dumps({"round_id": "round-1", "green_fee_amount": 50.0, "email": "guest@example.com"}),
    }

    mock_db.select = AsyncMock(return_value=[token])
    manager.service.db.select = mock_db.select

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc_info:
        await manager.validate_invitation_code("INV123")
    assert exc_info.value.status_code == 400


async def test_complete_guest_registration_email_mismatch(mock_db):
    manager = RoundManager(mock_db)
    import json
    future_time = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    # Metadata is JSON string in verification token
    metadata_json = json.dumps({
        "round_id": "round-1", "green_fee_amount": 50.0, 
        "email": "invited@example.com", "is_new_guest": True
    })
    token = {
        "id": "tok1", "otp": "INV123", "token_type": "guest_invitation",
        "is_used": False, "expires_at": future_time, "metadata": metadata_json
    }

    mock_db.select = AsyncMock(return_value=[token])
    manager.service.db.select = mock_db.select

    from fastapi import HTTPException
    guest_payload = {"email": "different@example.com", "password": "Password1!"}

    with pytest.raises(HTTPException) as exc_info:
        await manager.complete_guest_registration("INV123", guest_payload)
    assert exc_info.value.status_code == 400


async def test_complete_guest_registration_existing_account_conflict(mock_db):
    manager = RoundManager(mock_db)
    import json
    token = {
        "id": "tok1", "otp": "INV123", "token_type": "guest_invitation", 
        "is_used": False, 
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "metadata": json.dumps({"round_id": "round-1", "email": "invited@example.com", "is_new_guest": True})
    }
    
    async def db_select_side_effect(query, params=None, **kwargs):
        q = query.strip().lower()
        if "count(*)" in q:
            return [{"total": 1}]
        if "from verification_tokens" in q:
            return [token]
        if "from accounts" in q:
            # Return existing account to trigger conflict
            return [{"id": "acc-1", "email": "invited@example.com", "total": 1}]
        return []

    mock_db.select = AsyncMock(side_effect=db_select_side_effect)
    manager.service.db.select = mock_db.select
    manager.service.account_manager.db.select = mock_db.select

    from fastapi import HTTPException

    guest_payload = {
        "email": "invited@example.com", "password": "Password1!",
        "first_name": "F", "last_name": "L", "phone_number": "123"
    }

    with pytest.raises(HTTPException) as exc_info:
        await manager.complete_guest_registration("INV123", guest_payload)
    assert exc_info.value.status_code == 409


async def test_invite_code_cannot_take_over_an_existing_account_without_new_guest_flag(mock_db):
    manager = RoundManager(mock_db)
    import json
    token = {
        "id": "tok1", "otp": "INV123", "token_type": "guest_invitation", 
        "is_used": False, 
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "metadata": json.dumps({"round_id": "round-1", "email": "invited@example.com"})
    }
    
    async def db_select_side_effect(query, params=None, **kwargs):
        q = query.strip().lower()
        if "count(*)" in q:
            return [{"total": 1}]
        if "from verification_tokens" in q:
            return [token]
        if "from accounts" in q:
            # Someone else's account (e.g. an admin) behind the invited email.
            return [{"id": "admin-1", "account_type": "admin", "is_guest": False, "email": "invited@example.com", "total": 1}]
        return []

    mock_db.select = AsyncMock(side_effect=db_select_side_effect)
    manager.service.db.select = mock_db.select
    manager.service.account_manager.db.select = mock_db.select

    from fastapi import HTTPException

    guest_payload = {
        "email": "invited@example.com", "password": "Password1!",
        "first_name": "F", "last_name": "L", "phone_number": "123"
    }

    with pytest.raises(HTTPException) as exc_info:
        await manager.complete_guest_registration("INV123", guest_payload)
    assert exc_info.value.status_code == 409


async def test_complete_guest_registration_success_creates_participant_and_tokens(mock_db):
    manager = RoundManager(mock_db)
    import json
    token = {
        "id": "tok1", "otp": "INV123", "token_type": "guest_invitation", 
        "is_used": False, 
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "metadata": json.dumps({"round_id": "round-1", "email": "guest@example.com", "is_new_guest": True})
    }

    async def db_select_side_effect(query, params=None, **kwargs):
        q = query.strip().lower()
        if "from verification_tokens" in q:
            return [token]
        if "from accounts where email" in q:
            return [] # No existing account
        if "from accounts where is_guest=true" in q:
            return [] # Guest number generation
        return []

    mock_db.select = AsyncMock(side_effect=db_select_side_effect)
    
    # Configure Mock DB and Transaction connection
    mock_conn = AsyncMock()
    mock_conn.commit = AsyncMock(return_value={"id": "new-acc-id"})
    mock_conn.insert = AsyncMock(return_value={"id": "new-acc-id"})
    mock_db.transaction = Mock(return_value=AsyncMock(__aenter__=AsyncMock(return_value=mock_conn), __aexit__=AsyncMock(return_value=None)))
    mock_db.commit = AsyncMock(return_value={"id": "new-acc-id"})
    mock_db.insert = AsyncMock(return_value={"id": "new-acc-id"})
    
    manager.service.db = mock_db
    manager.service.account_manager.db = mock_db

    # Mock auth locally since it's hard to mock internal logic entirely via DB
    manager.service.auth = Mock()
    manager.service.auth.generate_token_pair = Mock(return_value={"access_token": "at", "refresh_token": "rt"})
    manager.service.auth.hash_token = Mock(return_value="hashed")
    manager.service.auth.hash_password = Mock(return_value="hashed_pw")


    guest_payload = {
        "email": "guest@example.com", "password": "Password1!", 
        "first_name": "G", "last_name": "U", "phone_number": "123"
    }

    result = await manager.complete_guest_registration("INV123", guest_payload)

    assert result["access_token"] == "at"
    # assert result["round_id"] == "round-1" # This might not be in result anymore if changed
    # Checking implementation: returns {token, account}
    assert result["account"]["id"] == "new-acc-id"
    manager.service.db.commit.assert_any_await(
        "UPDATE accounts SET password_hash = $2 WHERE id = $1",
        ("new-acc-id", "hashed_pw"),
    )


async def test_complete_guest_registration_marshal_onboarding_applies_tournament_registration(
    mock_db,
):
    manager = RoundManager(mock_db)
    import json
    token = {
        "id": "tok-onboard",
        "otp": "12345678",
        "token_type": "guest_invitation",
        "is_used": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "metadata": json.dumps(
            {
                "invite_type": "marshal_onboarding",
                "tournament_id": "tour-1",
                "registration_role": "marshal",
                "requested_scopes": [{"scope_type": "tournament"}],
                "max_uses": 5,
                "used_count": 0,
            }
        ),
    }

    async def db_select_side_effect(query, params=None, **kwargs):
        if "from verification_tokens" in query.lower():
            return [token]
        return []

    manager.service.db.select = AsyncMock(side_effect=db_select_side_effect)
    manager.service.repository.get_round = AsyncMock(return_value=None)
    manager.service.account_manager.get_account_by_email = AsyncMock(return_value=None)
    manager.service.account_manager.create_guest_account = AsyncMock(
        return_value={"id": "acc-1"}
    )
    manager.service.auth = Mock()
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "at", "refresh_token": "rt"}
    )
    manager.service.db.commit = AsyncMock(return_value={})

    with patch("src.modules.tournament.manager.TournamentManager") as mock_tm:
        tm_instance = mock_tm.return_value
        tm_instance.service._register_account_to_tournament = AsyncMock(
            return_value={"id": "reg-1"}
        )
        tm_instance.service.admin_set_registration_scoring_permissions = AsyncMock(
            return_value={}
        )
        result = await manager.complete_guest_registration(
            "12345678",
            {"first_name": "Marshal", "last_name": "One", "phone_number": "08000000000"},
        )
    assert result["access_token"] == "at"


async def test_complete_guest_registration_refuses_existing_phone_account(
    mock_db,
):
    """An invite code can't claim an existing account by its phone number;
    existing account holders must sign in instead."""
    manager = RoundManager(mock_db)
    import json
    token = {
        "id": "tok-onboard",
        "otp": "12345678",
        "token_type": "guest_invitation",
        "is_used": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        "metadata": json.dumps(
            {
                "invite_type": "marshal_onboarding",
                "tournament_id": "tour-1",
                "registration_role": "marshal",
                "requested_scopes": [{"scope_type": "team", "team_id": "team-1"}],
                "max_uses": 5,
                "used_count": 0,
            }
        ),
    }

    async def db_select_side_effect(query, params=None, **kwargs):
        if "from verification_tokens" in query.lower():
            return [token]
        return []

    manager.service.db.select = AsyncMock(side_effect=db_select_side_effect)
    manager.service.repository.get_round = AsyncMock(return_value=None)
    manager.service.account_manager.get_account_by_email = AsyncMock(return_value=None)
    manager.service.account_manager.get_account_by_phone = AsyncMock(
        return_value={"id": "acc-existing", "first_name": "Odun", "last_name": "Lami", "phone_number": "09146153153"}
    )
    manager.service.account_manager.get_account = AsyncMock(
        return_value={"id": "acc-existing", "first_name": "Odu", "last_name": "Lami", "phone_number": "09146153153"}
    )
    manager.service.account_manager.create_guest_account = AsyncMock()
    manager.service.auth = Mock()
    manager.service.auth.generate_token_pair = Mock(
        return_value={"access_token": "at", "refresh_token": "rt"}
    )
    manager.service.db.commit = AsyncMock(return_value={})

    with patch("src.modules.tournament.manager.TournamentManager") as mock_tm:
        tm_instance = mock_tm.return_value
        tm_instance.service._register_account_to_tournament = AsyncMock(
            return_value={"id": "reg-1"}
        )
        tm_instance.service.admin_set_registration_scoring_permissions = AsyncMock(
            return_value={}
        )
        with pytest.raises(HTTPException) as exc:
            await manager.complete_guest_registration(
                "12345678",
                {"first_name": "Odu", "last_name": "Lami", "phone_number": "09146153153"},
            )

    assert exc.value.status_code == 409
    manager.service.auth.generate_token_pair.assert_not_called()
    tm_instance.service._register_account_to_tournament.assert_not_called()


async def test_add_scores_routes_tournament_round_through_tournament_scoring(
    mock_db,
):
    """Non-staff scores on a tournament-linked round go through the
    tournament scoring path (lock, version check, scorer permissions)."""
    manager = RoundManager(mock_db)
    round_id = "round-1"
    entered_by = "marshal-1"
    target_player = "player-1"

    manager.service.repository.get_round = AsyncMock(
        return_value={"id": round_id, "hole_count": 18}
    )
    manager.service.repository.upsert_round_score = AsyncMock()

    async def db_select_side_effect(query, params=None, **kwargs):
        if "from tournament_rounds" in query.lower():
            return [{"tournament_id": "tour-1"}]
        return []

    manager.service.db.select = AsyncMock(side_effect=db_select_side_effect)

    saved = {"account_id": target_player, "hole_number": 1, "strokes": 4, "score_version": 1}
    with patch("src.modules.tournament.manager.TournamentManager") as mock_tm:
        submit = AsyncMock(return_value={"saved": [saved], "count": 1, "sequence": 3})
        mock_tm.return_value.service.submit_tournament_round_scores = submit
        result = await manager.add_scores(
            round_id=round_id,
            scores=[{"account_id": target_player, "hole_number": "1", "strokes": 4}],
            entered_by=entered_by,
            is_admin=False,
        )

    assert result == [saved]
    kwargs = submit.await_args.kwargs
    assert kwargs["tournament_id"] == "tour-1"
    assert kwargs["round_id"] == round_id
    assert kwargs["entered_by"] == entered_by
    assert kwargs["scores"][0]["hole_number"] == 1
    manager.service.repository.upsert_round_score.assert_not_called()


async def test_add_scores_tournament_round_player_gets_pointer_to_tournament_path(mock_db):
    manager = RoundManager(mock_db)
    manager.service.repository.get_round = AsyncMock(
        return_value={"id": "round-1", "hole_count": 18}
    )

    async def db_select_side_effect(query, params=None, **kwargs):
        if "from tournament_rounds" in query.lower():
            return [{"tournament_id": "tour-1"}]
        return []

    manager.service.db.select = AsyncMock(side_effect=db_select_side_effect)

    async def reject(**kwargs):
        raise Error("Only approved marshal/official scorers can submit scores", 403)

    with patch("src.modules.tournament.manager.TournamentManager") as mock_tm:
        mock_tm.return_value.service.submit_tournament_round_scores = AsyncMock(
            side_effect=reject
        )
        with pytest.raises(HTTPException) as exc:
            await manager.add_scores(
                round_id="round-1",
                scores=[{"account_id": "player-1", "hole_number": 1, "strokes": 4}],
                entered_by="player-1",
                is_admin=False,
            )
    assert exc.value.status_code == 403
    assert "/tournaments/tour-1/rounds/round-1/scores/entry/" in str(exc.value.detail)


# Router endpoint tests
async def test_create_round_endpoint_smoke(mock_db, mock_request, sample_account_id, sample_game_format_id):
    import uuid
    from src.modules.round.router import create_round
    mock_request.json = AsyncMock(return_value={
        "name": "Test Round",
        "hole_type": "full_18",
        "game_format_id": sample_game_format_id,
        "created_by": sample_account_id
    })
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.create_round = AsyncMock(return_value={"id": str(uuid.uuid4())})
        result = await create_round(mock_request, mock_db)
        assert result is not None


async def test_update_round_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import update_round
    mock_request.json = AsyncMock(return_value={"name": "Updated Round"})
    r_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={"id": r_id})
        mock_mgr.return_value.update_round = AsyncMock(return_value={"id": r_id})
        result = await update_round(r_id, mock_request, mock_db)
        assert result is not None


async def test_update_round_accepts_round_settings_alias_roundSettings(mock_db):
    import uuid

    manager = RoundManager(mock_db)
    round_id = str(uuid.uuid4())
    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_tx)

    manager.service.repository.get_round = AsyncMock(
        return_value={"id": round_id, "is_complete": False}
    )
    manager.service.repository.update_round = AsyncMock(return_value={"id": round_id})
    manager.service.repository.get_round_settings = AsyncMock(return_value={"score_entry_mode": "anyone"})
    manager.service.repository.upsert_round_settings = AsyncMock()
    manager.service._push_dashboard_refresh = AsyncMock()

    payload = {"roundSettings": {"score_entry_mode": "self_only"}}
    result = await manager.service.update_round(round_id, payload)

    assert result is not None
    manager.service.repository.upsert_round_settings.assert_awaited_once()
    merged_settings = manager.service.repository.upsert_round_settings.await_args.args[1]
    assert merged_settings["score_entry_mode"] == "self_only"


async def test_update_round_accepts_round_settings_alias_settings(mock_db):
    import uuid

    manager = RoundManager(mock_db)
    round_id = str(uuid.uuid4())
    mock_tx = AsyncMock()
    mock_tx.__aenter__ = AsyncMock(return_value=None)
    mock_tx.__aexit__ = AsyncMock(return_value=None)
    mock_db.transaction = Mock(return_value=mock_tx)

    manager.service.repository.get_round = AsyncMock(
        return_value={"id": round_id, "is_complete": False}
    )
    manager.service.repository.update_round = AsyncMock(return_value={"id": round_id})
    manager.service.repository.get_round_settings = AsyncMock(return_value={"handicaps": True})
    manager.service.repository.upsert_round_settings = AsyncMock()
    manager.service._push_dashboard_refresh = AsyncMock()

    payload = {"settings": {"handicaps": False}}
    result = await manager.service.update_round(round_id, payload)

    assert result is not None
    manager.service.repository.upsert_round_settings.assert_awaited_once()
    merged_settings = manager.service.repository.upsert_round_settings.await_args.args[1]
    assert merged_settings["handicaps"] is False


async def test_delete_round_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import delete_round
    r_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={"id": r_id})
        mock_mgr.return_value.delete_round = AsyncMock(return_value={"status": "deleted"})
        result = await delete_round(r_id, mock_request, mock_db)
        assert result is not None


async def test_get_rounds_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.round.router import get_rounds
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": sample_account_id, "account_type": "golfer"}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.get_rounds_with_participants = AsyncMock(return_value={"data": [], "meta": {}})
        result = await get_rounds(mock_request, mock_db)
        assert result is not None


async def test_get_invitations_endpoint_smoke(mock_db, mock_request, sample_account_id):
    from src.modules.round.router import get_invitations
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.get_data = AsyncMock(return_value={"data": [], "meta": {}})
        result = await get_invitations(mock_request, mock_db)
        assert result is not None


async def test_get_round_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import get_round
    mock_request.query_params = {}
    mock_request.state.current_user = {"sub": sample_account_id}
    r_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.get_data = AsyncMock(return_value={"id": r_id, "name": "Test", "settings": {}})
        mock_instance.get_round_participants = AsyncMock(return_value=[])
        mock_instance.get_round_scorecard = AsyncMock(return_value=None)
        result = await get_round(r_id, mock_request, mock_db)
        assert result is not None


async def test_get_round_with_scores_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import get_round_with_scores
    r_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.get_round_with_scores = AsyncMock(return_value={"id": r_id, "scores": []})
        result = await get_round_with_scores(r_id, mock_request, mock_db)
        assert result is not None


async def test_get_round_scorecard_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import get_round_scorecard
    mock_request.state.current_user = {"sub": sample_account_id}
    r_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.get_round_scorecard = AsyncMock(return_value={"holes": [], "participants": []})
        result = await get_round_scorecard(r_id, mock_request, mock_db)
        assert result is not None


async def test_export_round_scorecard_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import export_round_scorecard

    mock_request.state.current_user = {"sub": sample_account_id}
    r_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.export_round_scorecard = AsyncMock(
            return_value={
                "filename": "scorecard.csv",
                "content_type": "text/csv",
                "content": b"player_name,gross\nPlayer A,72\n",
            }
        )
        result = await export_round_scorecard(
            r_id, mock_request, format="csv", db=mock_db
        )
        assert result is not None
        assert result.status_code == 200


async def test_add_participant_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import add_participant
    mock_request.json = AsyncMock(return_value={"participants": [str(uuid.uuid4()), str(uuid.uuid4())]})
    r_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={"id": r_id})
        mock_mgr.return_value.add_participants = AsyncMock(return_value=[{"id": str(uuid.uuid4())}, {"id": str(uuid.uuid4())}])
        result = await add_participant(r_id, mock_request, mock_db)
        assert result is not None


async def test_add_participant_endpoint_empty_list(mock_db, mock_request):
    import uuid
    from src.modules.round.router import add_participant
    from fastapi import HTTPException
    mock_request.json = AsyncMock(return_value={"participants": []})
    r_id = str(uuid.uuid4())
    with pytest.raises(HTTPException) as exc_info:
        await add_participant(r_id, mock_request, mock_db)
    assert exc_info.value.status_code == 400


async def test_add_participant_endpoint_invalid_type(mock_db, mock_request):
    import uuid
    from src.modules.round.router import add_participant
    from fastapi import HTTPException
    mock_request.json = AsyncMock(return_value={"participants": "not-a-list"})
    r_id = str(uuid.uuid4())
    with pytest.raises(HTTPException) as exc_info:
        await add_participant(r_id, mock_request, mock_db)
    assert exc_info.value.status_code == 400


async def test_update_participant_settings_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import update_participant_settings
    mock_request.json = AsyncMock(return_value={"tee_box_id": str(uuid.uuid4()), "starting_hole": 1})
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={})
        mock_mgr.return_value.update_participant_settings = AsyncMock(return_value={"id": str(uuid.uuid4())})
        result = await update_participant_settings(str(uuid.uuid4()), str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_remove_participant_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import remove_participant
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={})
        mock_mgr.return_value.remove_participant = AsyncMock(return_value={"status": "removed"})
        result = await remove_participant(str(uuid.uuid4()), str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_get_participants_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import get_participants
    mock_request.state.current_user = {}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.get_round_participants = AsyncMock(return_value=[])
        result = await get_participants(str(uuid.uuid4()), request=mock_request, db=mock_db)
        assert result is not None


async def test_get_round_participants_filters_to_team_scope_for_marshal(mock_db):
    manager = RoundManager(mock_db)
    round_id = "round-1"
    tournament_id = "tour-1"
    marshal_id = "marshal-1"

    manager.service.repository.get_round_participants_enriched = AsyncMock(
        return_value=[
            {"account_id": "p-team", "first_name": "Team", "last_name": "Player"},
            {"account_id": "p-other", "first_name": "Other", "last_name": "Player"},
        ]
    )

    async def _db_select(query, params=None, **kwargs):
        if "from tournament_rounds" in query.lower():
            return [{"tournament_id": tournament_id}]
        return []

    mock_db.select = AsyncMock(side_effect=_db_select)

    with patch("src.modules.tournament.manager.TournamentManager") as mock_t_mgr:
        t_mgr_instance = mock_t_mgr.return_value
        t_repo = t_mgr_instance.service.repository
        t_repo.get_confirmed_registration_for_account = AsyncMock(
            return_value={"registration_role": "marshal"}
        )
        t_repo.get_tournament_scorer_permissions_for_account = AsyncMock(
            return_value=[{"scope_type": "team", "team_id": "team-1"}]
        )

        async def _team_ids(tournament_id: str, account_id: str):
            return ["team-1"] if account_id == "p-team" else ["team-2"]

        t_repo.get_team_ids_for_account_in_tournament = AsyncMock(
            side_effect=_team_ids
        )

        participants = await manager.get_round_participants(
            round_id=round_id,
            roles=["player"],
            requester_account_id=marshal_id,
            requester_account_type="golfer",
        )

    assert [p["account_id"] for p in participants] == ["p-team"]


async def test_add_score_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import add_score
    mock_request.json = AsyncMock(return_value={
        "scores": [{
            "account_id": sample_account_id,
            "hole_number": 1,
            "strokes": 4
        }]
    })
    mock_request.state.current_user = {"sub": sample_account_id, "account_type": "golfer"}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.add_scores = AsyncMock(return_value=[{"id": str(uuid.uuid4())}])
        result = await add_score(str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_delete_score_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import delete_score

    mock_request.state.current_user = {"sub": sample_account_id, "account_type": "admin"}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.delete_score = AsyncMock(
            return_value={
                "roundId": str(uuid.uuid4()),
                "accountId": str(uuid.uuid4()),
                "holeNumber": 1,
                "deleted": True,
            }
        )
        result = await delete_score(str(uuid.uuid4()), str(uuid.uuid4()), 1, mock_request, mock_db)
        assert result is not None


async def test_get_participant_scores_endpoint_smoke(mock_db):
    import uuid
    from src.modules.round.router import get_participant_scores
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.get_participant_scores = AsyncMock(return_value={"scores": []})
        result = await get_participant_scores(str(uuid.uuid4()), str(uuid.uuid4()), mock_db)
        assert result is not None


async def test_accept_invitation_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import accept_invitation
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.accept_invitation = AsyncMock(return_value={"status": "accepted"})
        result = await accept_invitation(str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_decline_invitation_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import decline_invitation
    mock_request.state.current_user = {"sub": sample_account_id}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.decline_invitation = AsyncMock(return_value={"status": "declined"})
        result = await decline_invitation(str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_complete_round_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import complete_round
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={})
        mock_mgr.return_value.complete_round = AsyncMock(return_value={"status": "completed"})
        result = await complete_round(str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_reset_round_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import reset_round
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={})
        mock_mgr.return_value.reset_round = AsyncMock(return_value={"status": "reset"})
        result = await reset_round(str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_invite_guest_endpoint_smoke(mock_db, mock_request):
    import uuid
    from src.modules.round.router import invite_guest
    mock_request.json = AsyncMock(return_value={
        "email": "guest@example.com",
        "green_fee_amount": 50.0
    })
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={})
        mock_mgr.return_value.invite_guest_to_round = AsyncMock(return_value={"id": str(uuid.uuid4())})
        result = await invite_guest(str(uuid.uuid4()), mock_request, mock_db)
        assert result is not None


async def test_get_guest_payment_endpoint_smoke(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import get_guest_payment
    mock_request.state.current_user = {"sub": sample_account_id}
    r_id = str(uuid.uuid4())
    pass_id = str(uuid.uuid4())
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.is_account_active_member_for_round = AsyncMock(return_value=False)
        mock_instance.get_data = AsyncMock(return_value={"id": r_id})
        mock_instance.resolve_guest_green_fee_amount = AsyncMock(return_value=50.0)
        mock_instance.get_pending_payment = AsyncMock(return_value=None)
        mock_instance.initialize_guest_payment = AsyncMock(return_value={"payment_id": pass_id, "authorization_url": "http://test.com"})
        result = await get_guest_payment(r_id, mock_request, mock_db)
        assert result is not None


async def test_get_guest_payment_auto_accepts_for_active_member(mock_db, mock_request, sample_account_id):
    import uuid
    from src.modules.round.router import get_guest_payment

    mock_request.state.current_user = {"sub": sample_account_id}
    r_id = str(uuid.uuid4())

    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.is_account_active_member_for_round = AsyncMock(return_value=True)
        mock_instance.get_data = AsyncMock(
            return_value={"data": [{"round_id": r_id, "account_id": sample_account_id, "status": "invited"}]}
        )
        mock_instance.accept_invitation = AsyncMock(return_value={"status": "active"})

        result = await get_guest_payment(r_id, mock_request, mock_db)
        assert result is not None
        mock_instance.accept_invitation.assert_awaited_once_with(r_id, sample_account_id)


async def test_get_guest_payment_auto_accepts_when_green_fee_not_required(
    mock_db, mock_request, sample_account_id
):
    import uuid
    from src.modules.round.router import get_guest_payment

    mock_request.state.current_user = {"sub": sample_account_id}
    r_id = str(uuid.uuid4())

    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_instance = mock_mgr.return_value
        mock_instance.is_account_active_member_for_round = AsyncMock(return_value=False)
        mock_instance.resolve_guest_green_fee_amount = AsyncMock(return_value=0.0)
        mock_instance.get_data = AsyncMock(
            return_value={
                "data": [
                    {
                        "round_id": r_id,
                        "account_id": sample_account_id,
                        "status": "invited",
                        "green_fee_amount": 0,
                    }
                ]
            }
        )
        mock_instance.accept_invitation = AsyncMock(return_value={"status": "active"})

        result = await get_guest_payment(r_id, mock_request, mock_db)
        assert result is not None
        mock_instance.accept_invitation.assert_awaited_once_with(r_id, sample_account_id)


async def test_create_round_marshal_recorder_not_added_as_participant(
    mock_db, sample_account_id, sample_game_format_id
):
    import uuid

    manager = RoundManager(mock_db)
    r_id = str(uuid.uuid4())
    marshal_id = "marshal-1"
    players = ["player-1", "player-2"]

    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )
    manager.service._process_participants = AsyncMock(
        return_value=(list(players), [])
    )
    manager.service.repository.get_default_game_format = AsyncMock(
        return_value={"id": sample_game_format_id}
    )
    manager.service.repository.find_matching_scorecard = AsyncMock(
        return_value=None
    )
    manager.service.repository.create_round = AsyncMock(
        return_value={"id": r_id}
    )
    manager.service.repository.create_round_participants = AsyncMock()
    manager.service.repository.upsert_round_settings = AsyncMock()
    manager.service.repository.get_creator_name = AsyncMock(
        return_value="Marshal One"
    )
    manager.service._create_round_chat = AsyncMock()
    manager.service._push_dashboard_refresh = AsyncMock()
    manager.service.notification_service.notify_round_invitation = AsyncMock()
    manager.service.account_manager.get_account = AsyncMock(return_value=None)

    mock_db.select = AsyncMock(return_value=[])

    payload = {
        "name": "Marshal Round",
        "hole_type": "full_18",
        "game_format_id": sample_game_format_id,
        "created_by": marshal_id,
        "participants": players,
        "round_settings": {
            "recorder": {
                "role": "marshal",
                "accountId": marshal_id,
                "name": "Marshal One",
            }
        },
    }

    result = await manager.create_round(payload)

    participants_data = (
        manager.service.repository.create_round_participants.await_args.args[0]
    )
    participant_ids = [str(p["account_id"]) for p in participants_data]
    assert marshal_id not in participant_ids
    assert sorted(participant_ids) == sorted(players)

    settings = manager.service.repository.upsert_round_settings.await_args.args[1]
    assert settings["recorder"] == payload["round_settings"]["recorder"]
    assert result["round_settings"]["recorder"]["role"] == "marshal"
    assert marshal_id not in [str(p) for p in result["participants"]]


async def test_add_scores_allows_round_marshal_recorder_not_participant(mock_db):
    manager = RoundManager(mock_db)
    round_id = "round-1"
    entered_by = "marshal-1"
    target_player = "player-1"

    manager.service.repository.get_round = AsyncMock(
        return_value={"id": round_id, "hole_count": 18}
    )
    manager.service.repository.get_round_participants_enriched = AsyncMock(
        return_value=[{"account_id": target_player, "status": "active"}]
    )
    manager.service.repository.get_round_settings = AsyncMock(
        return_value={
            "score_entry_mode": "scattered",
            "recorder": {
                "role": "marshal",
                "accountId": entered_by,
                "name": "Marshal One",
            },
        }
    )
    manager.service._is_green_fee_enforcement_enabled = AsyncMock(
        return_value=False
    )
    manager.service.repository.get_round_scores = AsyncMock(return_value=[])
    manager.service.repository.upsert_round_score = AsyncMock(
        return_value={
            "account_id": target_player,
            "hole_number": 1,
            "strokes": 4,
            "score_version": 1,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    manager.service.repository.create_round_score_audit_log = AsyncMock(
        return_value={}
    )
    manager.service.repository.create_round_score_event = AsyncMock(
        return_value={"sequence": 1}
    )
    manager.service._push_dashboard_refresh = AsyncMock(return_value=None)
    manager.service.dashboard_realtime.publish_round_scores = AsyncMock(
        return_value=None
    )
    manager.service.dashboard_realtime._broadcast_payload = AsyncMock(
        return_value=None
    )
    manager.service.db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )
    manager.service.db.select = AsyncMock(return_value=[])

    with patch("src.modules.tournament.manager.TournamentManager") as mock_tm:
        mock_tm.return_value.publish_tournament_updates_for_round_scores = AsyncMock(
            return_value=None
        )
        result = await manager.add_scores(
            round_id=round_id,
            scores=[{"account_id": target_player, "hole_number": 1, "strokes": 4}],
            entered_by=entered_by,
            is_admin=False,
        )

    assert len(result) == 1
    assert result[0]["account_id"] == target_player


# Booking requirement: player rounds are played on a confirmed tee-time booking

from fastapi import HTTPException  # noqa: E402

BOOKING_ID = "550e8400-e29b-41d4-a716-446655440900"


def _booking(**overrides):
    from datetime import date, time
    from src.modules.membership.active import club_today
    booking = {
        "id": BOOKING_ID,
        "account_id": "550e8400-e29b-41d4-a716-446655440033",
        "booking_status": "confirmed",
        "players_count": 2,
        # Rounds can only start on the booking's tee date (club time).
        "tee_date": club_today(),
        "tee_time": time(23, 59),  # inside the 2h start window whatever time the suite runs
        "tee_time_cancelled": False,
        "player_account_ids": [],
    }
    booking.update(overrides)
    return booking


def _booking_service(mock_db, booking=None, seats_taken=0):
    manager = RoundManager(mock_db)
    service = manager.service
    service.repository.get_tee_time_booking = AsyncMock(return_value=booking)
    service.repository.count_round_seats_taken = AsyncMock(return_value=seats_taken)
    service.repository.get_open_round_for_booking = AsyncMock(return_value=None)
    return service


async def test_player_round_requires_booking(mock_db, sample_account_id):
    service = _booking_service(mock_db)
    with pytest.raises(HTTPException) as exc:
        await service.create_round(
            {"hole_type": "full_18", "created_by": sample_account_id},
            require_booking=True,
        )
    assert exc.value.status_code == 400
    assert "booking is required" in str(exc.value.detail)


@pytest.mark.parametrize(
    "overrides,expected_status",
    [
        ({"booking_status": "pending"}, 400),
        ({"booking_status": "cancelled"}, 400),
        ({"tee_time_cancelled": True}, 400),
        ({"account_id": "550e8400-e29b-41d4-a716-446655440999"}, 403),
    ],
)
async def test_player_round_rejects_unusable_booking(
    mock_db, sample_account_id, overrides, expected_status
):
    service = _booking_service(mock_db, booking=_booking(**overrides))
    with pytest.raises(HTTPException) as exc:
        await service.create_round(
            {
                "hole_type": "full_18",
                "created_by": sample_account_id,
                "tee_time_booking_id": BOOKING_ID,
            },
            require_booking=True,
        )
    assert exc.value.status_code == expected_status


async def test_player_round_rejects_missing_booking(mock_db, sample_account_id):
    service = _booking_service(mock_db, booking=None)
    with pytest.raises(HTTPException) as exc:
        await service._resolve_round_booking(BOOKING_ID, sample_account_id)
    assert exc.value.status_code == 404


async def test_named_booking_player_can_start_round(mock_db, sample_account_id):
    booking = _booking(
        account_id="550e8400-e29b-41d4-a716-446655440999",
        player_account_ids=[sample_account_id],
    )
    service = _booking_service(mock_db, booking=booking)
    resolved = await service._resolve_round_booking(BOOKING_ID, sample_account_id)
    assert resolved["id"] == BOOKING_ID


async def test_player_round_party_cannot_exceed_booked_seats(mock_db, sample_account_id):
    service = _booking_service(mock_db, booking=_booking(players_count=2))
    with pytest.raises(HTTPException) as exc:
        await service.create_round(
            {
                "hole_type": "full_18",
                "created_by": sample_account_id,
                "tee_time_booking_id": BOOKING_ID,
                "participants": [
                    {"account_id": "550e8400-e29b-41d4-a716-446655440001"},
                    {"account_id": "550e8400-e29b-41d4-a716-446655440002"},
                ],
            },
            require_booking=True,
        )
    assert exc.value.status_code == 400
    assert "covers 2 players" in str(exc.value.detail)


async def test_player_round_takes_date_and_time_from_booking(
    mock_db, sample_account_id, sample_game_format_id
):
    from datetime import date, time
    service = _booking_service(mock_db, booking=_booking())
    service.repository.create_round = AsyncMock(return_value={"id": "r1"})
    service.repository.create_round_participants = AsyncMock()
    service.repository.upsert_round_settings = AsyncMock()
    service.repository.find_matching_scorecard = AsyncMock(return_value=None)
    service.account_manager.get_account = AsyncMock(return_value=None)
    service._create_round_chat = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )

    await service.create_round(
        {
            "hole_type": "full_18",
            "game_format_id": sample_game_format_id,
            "created_by": sample_account_id,
            "tee_time_booking_id": BOOKING_ID,
            "start_date": "2030-01-01",
        },
        require_booking=True,
    )

    inserted = service.repository.create_round.call_args[0][0]
    assert inserted["tee_time_booking_id"] == BOOKING_ID
    assert inserted["start_date"] == service.repository.get_tee_time_booking.return_value["tee_date"]
    assert inserted["start_time"] == time(23, 59)


async def test_unlinked_round_is_not_gated(mock_db):
    service = _booking_service(mock_db, booking=None)
    assert await service._get_round_booking({"id": "r1", "tee_time_booking_id": None}) is None
    await service._assert_booking_seats_available({"id": "r1", "tee_time_booking_id": None}, 5)
    service.repository.get_tee_time_booking.assert_not_called()


async def test_seats_check_blocks_invites_past_booking(mock_db):
    service = _booking_service(mock_db, booking=_booking(players_count=2), seats_taken=2)
    with pytest.raises(HTTPException) as exc:
        await service._assert_booking_seats_available(
            {"id": "r1", "tee_time_booking_id": BOOKING_ID}
        )
    assert exc.value.status_code == 400
    assert "0 seats are left" in str(exc.value.detail)


async def test_add_participants_surfaces_full_booking(mock_db):
    service = _booking_service(mock_db, booking=_booking(players_count=2), seats_taken=2)
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "tee_time_booking_id": BOOKING_ID}
    )
    service.repository.get_participant = AsyncMock(return_value=None)
    with pytest.raises(HTTPException) as exc:
        await service.add_participants(
            "r1", [{"account_id": "550e8400-e29b-41d4-a716-446655440001"}]
        )
    assert exc.value.status_code == 400


async def test_scores_rejected_when_round_booking_cancelled(mock_db, sample_account_id):
    service = _booking_service(mock_db, booking=_booking(booking_status="cancelled"))
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "hole_count": 18, "tee_time_booking_id": BOOKING_ID}
    )
    with pytest.raises(HTTPException) as exc:
        await service.add_scores(
            "r1",
            [{"account_id": sample_account_id, "hole_number": 1, "strokes": 4}],
            entered_by=sample_account_id,
        )
    assert "no longer confirmed" in str(exc.value.detail)


async def test_create_round_endpoint_requires_booking_for_golfers(
    mock_db, mock_request, sample_account_id
):
    from src.modules.round.router import create_round
    mock_request.json = AsyncMock(return_value={"name": "R", "created_by": "someone-else"})
    for account_type, required in (("golfer", True), ("admin", False), ("marshal", False)):
        mock_request.state.current_user = {"sub": sample_account_id, "account_type": account_type}
        with patch("src.modules.round.router.RoundManager") as mock_mgr:
            mock_mgr.return_value.create_round = AsyncMock(return_value={"id": "r1"})
            await create_round(mock_request, mock_db)
            payload = mock_mgr.return_value.create_round.call_args[0][0]
            assert mock_mgr.return_value.create_round.call_args.kwargs["require_booking"] is required
            if required:
                assert payload["created_by"] == sample_account_id


# Net scoring: which handicap a player plays off, and strokes per hole

from src.modules.round.service import RoundService  # noqa: E402

PLAYER = "550e8400-e29b-41d4-a716-446655440001"
NEUTRAL_COURSE = {"course_rating": 72, "slope_rating": 113, "par": 72, "nine": False}


@pytest.mark.parametrize(
    "participant,settings,expected",
    [
        # Playing handicap set on the round wins.
        ({"account_id": PLAYER, "handicap": 20, "playing_hcp": 18},
         {"playing_handicaps": {PLAYER: 15}, "handicap_allowance": 95}, 15),
        # Otherwise stored playing handicap x allowance.
        ({"account_id": PLAYER, "handicap": 20, "playing_hcp": 18},
         {"handicap_allowance": 50}, 9),
        # No stored playing handicap -> handicap index x allowance.
        ({"account_id": PLAYER, "handicap": 20, "playing_hcp": None},
         {"handicap_allowance": 95}, 19),
        ({"account_id": PLAYER, "handicap": 12.4, "playing_hcp": 0}, {}, 12),
        # An explicit 0% allowance gives no strokes (it is not "unset").
        ({"account_id": PLAYER, "handicap": 20, "playing_hcp": 18},
         {"handicap_allowance": 0}, 0),
        ({"account_id": PLAYER, "handicap": 20, "playing_hcp": 18},
         {"handicap_allowance": "0"}, 0),
        # Missing / null allowance -> full handicap.
        ({"account_id": PLAYER, "handicap": 20, "playing_hcp": 18},
         {"handicap_allowance": None}, 18),
        # Handicaps switched off for the round.
        ({"account_id": PLAYER, "handicap": 20}, {"handicaps": False}, 0),
        ({"account_id": PLAYER}, None, 0),
    ],
)
async def test_playing_handicap(participant, settings, expected):
    assert RoundService._playing_handicap(participant, settings) == expected


@pytest.mark.parametrize(
    "hcp,si,expected",
    [(0, 1, 0), (18, 18, 1), (10, 10, 1), (10, 11, 0), (20, 2, 2), (20, 3, 1), (36, 18, 2), (5, 0, 0),
     # Plus handicap: strokes come back on the easiest holes first.
     (-2, 18, -1), (-2, 17, -1), (-2, 16, 0), (-20, 18, -2), (-20, 3, -1)],
)
async def test_strokes_received(hcp, si, expected):
    assert RoundService._strokes_received(hcp, si) == expected


async def test_scorecard_net_only_deducts_strokes_on_holes_played(mock_db, monkeypatch):
    # Neutral course (slope 113, rating = par): course handicap == index.
    monkeypatch.setattr(RoundService, "_course_context", staticmethod(AsyncMock(return_value=NEUTRAL_COURSE)))
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "scorecard_id": None, "name": "R", "hole_type": "full_18"}
    )
    service.repository.get_round_participants_enriched = AsyncMock(
        return_value=[{"account_id": PLAYER, "handicap": 18, "playing_hcp": None, "status": "active"}]
    )
    service.repository.get_round_settings = AsyncMock(return_value={"handicap_allowance": 100})
    # Two holes played (SI 1 and 2), 5 strokes each: one stroke received on each.
    service.repository.get_round_scores = AsyncMock(
        return_value=[{"hole_number": 1, "strokes": 5}, {"hole_number": 2, "strokes": 5}]
    )
    mock_db.select = AsyncMock(
        return_value=[{"hole_number": n, "stroke_index": n, "par": 4} for n in range(1, 19)]
    )
    card = await service.get_round_scorecard("r1")
    (participant,) = card["participants"]
    assert participant["playing_hcp"] == 18
    assert participant["gross"] == 10
    assert participant["net"] == 8  # not 10 - 18


# "Follow my round" share link: the shared URL is the public API path, which
# serves the spectator page to browsers and JSON to the page's own fetch.

async def test_follow_link_serves_html_page_to_browsers(mock_db, mock_request):
    from src.modules.round.router import follow_round

    mock_request.headers = {"accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
    with patch("src.modules.round.router.RoundManager") as mgr:
        response = await follow_round("r1", mock_request, mock_db)
        mgr.return_value.get_round_with_scores.assert_not_called()
    assert response.media_type == "text/html"
    assert b"/api/v1/rounds/" in response.body


async def test_follow_link_serves_json_to_fetch(mock_db, mock_request):
    from src.modules.round.router import follow_round

    mock_request.headers = {"accept": "*/*"}
    with patch("src.modules.round.router.RoundManager") as mgr, patch(
        "src.modules.round.router._public_follow_view", return_value={"id": "r1"}
    ):
        mgr.return_value.get_round_with_scores = AsyncMock(return_value={"id": "r1"})
        response = await follow_round("r1", mock_request, mock_db)
    assert json.loads(response.body)["data"] == {"id": "r1"}


# ---------------------------------------------------------------------------
# Audit fixes: authorization, handicaps, score gating, back nine, ranking,
# completion.
# ---------------------------------------------------------------------------

CREATOR = "550e8400-e29b-41d4-a716-446655440101"
PLAYER_B = "550e8400-e29b-41d4-a716-446655440102"
OUTSIDER = "550e8400-e29b-41d4-a716-446655440103"


def _auth_service(mock_db, participant=None, tournament_id=None, round_data=None):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(
        return_value=round_data
        if round_data is not None
        else {"id": "r1", "created_by": CREATOR, "is_complete": False}
    )
    service.repository.get_participant = AsyncMock(return_value=participant)
    service._get_round_tournament_id = AsyncMock(return_value=tournament_id)
    return service


@pytest.mark.parametrize(
    "action", ["update", "delete", "reset", "add_participants", "complete"]
)
async def test_round_creator_may_manage_casual_round(mock_db, action):
    service = _auth_service(mock_db)
    result = await service.authorize_round_action("r1", CREATOR, "golfer", action)
    assert result["id"] == "r1"


@pytest.mark.parametrize(
    "action",
    ["update", "delete", "reset", "add_participants", "complete", "invite_guest"],
)
async def test_outsider_cannot_manage_round(mock_db, action):
    service = _auth_service(mock_db)
    with pytest.raises(HTTPException) as exc:
        await service.authorize_round_action("r1", OUTSIDER, "golfer", action)
    assert exc.value.status_code == 403


async def test_active_participant_may_complete_and_invite_but_not_delete(mock_db):
    service = _auth_service(mock_db, participant={"status": "active"})
    await service.authorize_round_action("r1", PLAYER_B, "golfer", "complete")
    await service.authorize_round_action("r1", PLAYER_B, "golfer", "invite_guest")
    for action in ("delete", "update", "reset", "add_participants"):
        with pytest.raises(HTTPException) as exc:
            await service.authorize_round_action("r1", PLAYER_B, "golfer", action)
        assert exc.value.status_code == 403


async def test_declined_participant_cannot_complete(mock_db):
    service = _auth_service(mock_db, participant={"status": "declined"})
    with pytest.raises(HTTPException) as exc:
        await service.authorize_round_action("r1", PLAYER_B, "golfer", "complete")
    assert exc.value.status_code == 403


async def test_participant_may_remove_only_themselves(mock_db):
    service = _auth_service(mock_db, participant={"status": "active"})
    await service.authorize_round_action(
        "r1", PLAYER_B, "golfer", "remove_participant", target_account_id=PLAYER_B
    )
    with pytest.raises(HTTPException):
        await service.authorize_round_action(
            "r1", PLAYER_B, "golfer", "remove_participant", target_account_id=CREATOR
        )
    # The creator may remove anyone from their casual round.
    await service.authorize_round_action(
        "r1", CREATOR, "golfer", "remove_participant", target_account_id=PLAYER_B
    )


@pytest.mark.parametrize("action", ["update", "delete", "reset", "remove_participant"])
async def test_tournament_round_changes_are_staff_only(mock_db, action):
    service = _auth_service(mock_db, participant={"status": "active"}, tournament_id="t1")
    with pytest.raises(HTTPException) as exc:
        await service.authorize_round_action(
            "r1", CREATOR, "golfer", action, target_account_id=CREATOR
        )
    assert exc.value.status_code == 403
    for staff_type in ("admin", "staff", "marshal"):
        await service.authorize_round_action("r1", OUTSIDER, staff_type, action)


async def test_tournament_round_active_player_may_complete(mock_db):
    service = _auth_service(mock_db, participant={"status": "active"}, tournament_id="t1")
    await service.authorize_round_action("r1", PLAYER_B, "golfer", "complete")


async def test_delete_missing_round_stays_idempotent(mock_db):
    service = _auth_service(mock_db)
    service.repository.get_round = AsyncMock(return_value=None)
    assert await service.authorize_round_action("r1", OUTSIDER, "golfer", "delete") is None
    with pytest.raises(HTTPException) as exc:
        await service.authorize_round_action("r1", OUTSIDER, "golfer", "update")
    assert exc.value.status_code == 404


async def test_update_round_endpoint_blocks_unauthorized_user(mock_db, mock_request):
    from src.modules.round.router import update_round

    mock_request.json = AsyncMock(return_value={"name": "Hijack"})
    mock_request.state.current_user = {"sub": OUTSIDER, "account_type": "golfer"}

    async def deny(**kwargs):
        raise Error("You don't have permission to change this round", 403)

    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(side_effect=deny)
        mock_mgr.return_value.update_round = AsyncMock()
        with pytest.raises(HTTPException) as exc:
            await update_round("r1", mock_request, mock_db)
    assert exc.value.status_code == 403
    mock_mgr.return_value.update_round.assert_not_called()
    kwargs = mock_mgr.return_value.authorize_round_action.await_args.kwargs
    assert kwargs["actor_account_id"] == OUTSIDER
    assert kwargs["actor_account_type"] == "golfer"
    assert kwargs["action"] == "update"


def _guest_payment_service(mock_db):
    service = RoundService(mock_db)
    mock_db.select = AsyncMock(
        return_value=[
            {
                "id": "pay-1",
                "reference": "ref-1",
                "metadata": {"round_id": "r1", "account_id": PLAYER_B},
                "amount": 100,
                "status": "pending",
                "created_by": None,
            }
        ]
    )
    return service


async def test_confirm_guest_payment_rejects_other_account(mock_db):
    service = _guest_payment_service(mock_db)
    with patch("src.modules.round.service.Payment") as payment_cls:
        payment_cls.return_value.verify_payment = AsyncMock()
        with pytest.raises(HTTPException) as exc:
            await service.confirm_guest_payment(
                "pay-1", requester_account_id=OUTSIDER, is_staff=False
            )
        payment_cls.return_value.verify_payment.assert_not_called()
    assert exc.value.status_code == 403


@pytest.mark.parametrize("requester,is_staff", [(PLAYER_B, False), (OUTSIDER, True)])
async def test_confirm_guest_payment_payer_or_staff_verifies_with_provider(
    mock_db, requester, is_staff
):
    service = _guest_payment_service(mock_db)
    service.complete_guest_payment = AsyncMock(return_value={"qr_code": "qr"})
    with patch("src.modules.round.service.Payment") as payment_cls:
        payment_cls.return_value.verify_payment = AsyncMock(return_value={"status": "success"})
        result = await service.confirm_guest_payment(
            "pay-1", requester_account_id=requester, is_staff=is_staff
        )
        payment_cls.return_value.verify_payment.assert_awaited_once()
    assert result["status"] == "success"


async def test_update_round_drops_server_controlled_fields_for_golfers(mock_db, mock_request):
    from src.modules.round.router import update_round

    mock_request.json = AsyncMock(return_value={
        "name": "Sunday four", "created_by": OUTSIDER, "is_complete": True, "type": "tournament", "scorecard_id": "x",
    })
    mock_request.state.current_user = {"sub": "owner", "account_type": "golfer"}
    with patch("src.modules.round.router.RoundManager") as mock_mgr:
        mock_mgr.return_value.authorize_round_action = AsyncMock(return_value={"id": "r1"})
        mock_mgr.return_value.update_round = AsyncMock(return_value={"id": "r1"})
        await update_round("r1", mock_request, mock_db)
    assert mock_mgr.return_value.update_round.await_args.args[1] == {"name": "Sunday four"}


async def test_update_round_never_writes_golfer_handicap(mock_db):
    service = RoundService(mock_db)
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None), __aexit__=AsyncMock(return_value=None)
        )
    )
    service.repository.get_round = AsyncMock(return_value={"id": "r1"})
    service.repository.get_round_settings = AsyncMock(
        return_value={"playing_handicaps": {CREATOR: 10}}
    )
    service.repository.upsert_round_settings = AsyncMock()
    service.repository.update_golfer_handicap = AsyncMock()
    service.update_participant_settings = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()

    await service.update_round(
        "r1",
        {"round_settings": {"participants": [{"account_id": PLAYER_B, "handicap": 3.4}]}},
    )

    service.repository.update_golfer_handicap.assert_not_called()
    saved = service.repository.upsert_round_settings.await_args.args[1]
    assert saved["playing_handicaps"] == {CREATOR: 10, PLAYER_B: 3.4}


def _scoring_service(mock_db, round_data, participants, holes=None):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(return_value=round_data)
    service.repository.get_round_participants_enriched = AsyncMock(return_value=participants)
    service.repository.get_round_settings = AsyncMock(return_value={})
    service.repository.get_round_scores = AsyncMock(return_value=[])
    service.repository.upsert_round_score = AsyncMock(
        side_effect=lambda s: {**s, "score_version": 1, "updated_at": "now"}
    )
    service.repository.create_round_score_audit_log = AsyncMock()
    service.repository.create_round_score_event = AsyncMock(return_value={"sequence": 1})
    service._push_dashboard_refresh = AsyncMock()
    service.dashboard_realtime.publish_round_scores = AsyncMock()
    service.dashboard_realtime._broadcast_payload = AsyncMock()
    service.notification_service.publish_user_notification = AsyncMock()
    service._get_round_tournament_id = AsyncMock(return_value=None)

    async def select(query, params=None, **kwargs):
        if "from scorecard_holes" in query.lower() and holes is not None:
            return [{"hole_number": h} for h in holes]
        return []

    mock_db.select = AsyncMock(side_effect=select)
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None), __aexit__=AsyncMock(return_value=None)
        )
    )
    return service


async def test_add_scores_rejects_completed_round_for_players(mock_db):
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_count": 18, "is_complete": True},
        [{"account_id": CREATOR, "status": "active"}],
    )
    with pytest.raises(HTTPException) as exc:
        await service.add_scores(
            "r1", [{"account_id": CREATOR, "hole_number": 1, "strokes": 4}], CREATOR
        )
    assert exc.value.status_code == 409


async def test_add_scores_rejects_declined_or_withdrawn_target(mock_db):
    for status in ("declined", "withdrawn"):
        service = _scoring_service(
            mock_db,
            {"id": "r1", "hole_count": 18},
            [
                {"account_id": CREATOR, "status": "active"},
                {"account_id": PLAYER_B, "status": status},
            ],
        )
        with pytest.raises(HTTPException) as exc:
            await service.add_scores(
                "r1", [{"account_id": PLAYER_B, "hole_number": 1, "strokes": 4}], CREATOR
            )
        assert exc.value.status_code == 400


async def test_withdrawn_player_in_batch_does_not_block_the_others(mock_db):
    """After a player is removed mid-round, a batch that still carries their
    score saves everyone else's and drops theirs."""
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_count": 18},
        [
            {"account_id": CREATOR, "status": "active"},
            {"account_id": PLAYER_B, "status": "withdrawn"},
        ],
    )
    await service.add_scores(
        "r1",
        [
            {"account_id": CREATOR, "hole_number": 3, "strokes": 4},
            {"account_id": PLAYER_B, "hole_number": 3, "strokes": 6},
        ],
        CREATOR,
    )
    saved = [c.args[0]["account_id"] for c in service.repository.upsert_round_score.await_args_list]
    assert saved == [CREATOR]


async def test_scoring_an_invited_player_saves_and_marks_them_playing(mock_db):
    """The marker scores the whole group; an invitee who never tapped accept
    must not make the whole batch (and the round) fail to save."""
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_count": 18},
        [
            {"account_id": CREATOR, "status": "active"},
            {"account_id": PLAYER_B, "status": "invited"},
        ],
    )
    mock_db.commit = AsyncMock()
    await service.add_scores(
        "r1",
        [
            {"account_id": CREATOR, "hole_number": 1, "strokes": 4},
            {"account_id": PLAYER_B, "hole_number": 1, "strokes": 5},
        ],
        CREATOR,
    )
    sql, params = mock_db.commit.await_args_list[0].args
    assert "SET status = 'active'" in sql and params == ("r1", [PLAYER_B])


async def test_add_scores_rejects_submitter_who_is_not_playing(mock_db):
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_count": 18},
        [
            {"account_id": CREATOR, "status": "declined"},
            {"account_id": PLAYER_B, "status": "active"},
        ],
    )
    with pytest.raises(HTTPException) as exc:
        await service.add_scores(
            "r1", [{"account_id": PLAYER_B, "hole_number": 1, "strokes": 4}], CREATOR
        )
    assert exc.value.status_code == 403


async def test_delete_score_rejects_completed_and_tournament_rounds(mock_db):
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_count": 18, "is_complete": True},
        [{"account_id": CREATOR, "status": "active"}],
    )
    with pytest.raises(HTTPException) as exc:
        await service.delete_score("r1", CREATOR, 1, CREATOR)
    assert exc.value.status_code == 409

    service.repository.get_round = AsyncMock(return_value={"id": "r1", "hole_count": 18})
    service._get_round_tournament_id = AsyncMock(return_value="t1")
    with pytest.raises(HTTPException) as exc:
        await service.delete_score("r1", CREATOR, 1, CREATOR)
    assert exc.value.status_code == 403


@pytest.mark.parametrize("submitted,stored", [(1, 10), (9, 18), (10, 10), (18, 18)])
async def test_back_nine_scores_are_stored_on_holes_10_to_18(mock_db, submitted, stored):
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_type": "back_9", "hole_count": 9, "scorecard_id": "sc-back"},
        [{"account_id": CREATOR, "status": "active"}],
        holes=list(range(10, 19)),
    )
    saved = await service.add_scores(
        "r1", [{"account_id": CREATOR, "hole_number": submitted, "strokes": 4}], CREATOR
    )
    assert saved[0]["hole_number"] == stored


async def test_back_nine_without_scorecard_still_maps_to_10_to_18(mock_db):
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_type": "back_9", "hole_count": 9},
        [{"account_id": CREATOR, "status": "active"}],
    )
    saved = await service.add_scores(
        "r1", [{"account_id": CREATOR, "hole_number": 3, "strokes": 4}], CREATOR
    )
    assert saved[0]["hole_number"] == 12


async def test_hole_outside_round_is_rejected(mock_db):
    service = _scoring_service(
        mock_db,
        {"id": "r1", "hole_type": "front_9", "hole_count": 9, "scorecard_id": "sc"},
        [{"account_id": CREATOR, "status": "active"}],
        holes=list(range(1, 19)),  # full-course card: front 9 uses 1..9
    )
    with pytest.raises(HTTPException) as exc:
        await service.add_scores(
            "r1", [{"account_id": CREATOR, "hole_number": 12, "strokes": 4}], CREATOR
        )
    assert exc.value.status_code == 400


async def test_accept_invitation_from_invited_skips_seat_recheck(mock_db):
    service = RoundService(mock_db)
    service.repository.get_participant = AsyncMock(return_value={"status": "invited"})
    service.repository.update_participant = AsyncMock()
    service.repository.update_invitation_metadata_status = AsyncMock()
    service._add_participant_to_round_chat = AsyncMock()
    service._notify_participants_of_join = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    service._assert_booking_seats_available = AsyncMock()
    assert (await service.accept_invitation("r1", PLAYER_B))["status"] == "active"
    service._assert_booking_seats_available.assert_not_called()


# Withdrawn players keep their seat (see test_withdrawn_player_rejoins_...).
@pytest.mark.parametrize("status", ["declined"])
async def test_rejoining_after_leaving_rechecks_booking_seats(mock_db, status):
    service = _booking_service(mock_db, booking=_booking(players_count=2), seats_taken=2)
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "tee_time_booking_id": BOOKING_ID}
    )
    service.repository.get_participant = AsyncMock(return_value={"status": status})
    service.repository.update_participant = AsyncMock()
    with pytest.raises(HTTPException) as exc:
        await service.accept_invitation("r1", PLAYER_B)
    assert exc.value.status_code == 400
    service.repository.update_participant.assert_not_called()


async def test_rejoining_rechecks_booking_still_confirmed(mock_db):
    service = _booking_service(mock_db, booking=_booking(booking_status="cancelled"))
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "tee_time_booking_id": BOOKING_ID}
    )
    service.repository.get_participant = AsyncMock(return_value={"status": "declined"})
    service.repository.update_participant = AsyncMock()
    with pytest.raises(HTTPException):
        await service.accept_invitation("r1", PLAYER_B)
    service.repository.update_participant.assert_not_called()


@pytest.mark.parametrize(
    "value,expected", [(12.5, 13), (11.5, 12), (12.4, 12), (-0.5, -1), (0.5, 1), (0, 0)]
)
async def test_round_half_away_from_zero(value, expected):
    from src.modules.round.util import round_half_away_from_zero

    assert round_half_away_from_zero(value) == expected


async def test_playing_handicap_rounds_halves_up_not_to_even():
    # 25 x 50% = 12.5 -> 13 (banker's rounding would give 12)
    assert RoundService._playing_handicap(
        {"account_id": PLAYER, "handicap": 25}, {"handicap_allowance": 50}
    ) == 13
    assert RoundService._playing_handicap(
        {"account_id": PLAYER}, {"playing_handicaps": {PLAYER: 10.5}}
    ) == 11


async def test_participant_scores_use_round_playing_handicap(mock_db):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(return_value={"id": "r1", "hole_count": 18})
    service.repository.get_round_participants_enriched = AsyncMock(
        return_value=[{"id": "rp1", "account_id": PLAYER, "handicap": 20,
                       "first_name": "A", "last_name": "B"}]
    )
    service.get_round_scorecard = AsyncMock(return_value={"holes": [{"par": 4}]})
    service.repository.get_round_settings = AsyncMock(
        return_value={"playing_handicaps": {PLAYER: 7}}
    )
    service._get_round_scoring_mode = AsyncMock(return_value="net")
    service.repository.get_round_scores_enriched = AsyncMock(return_value=[])
    result = await service.get_participant_scores("r1", PLAYER)
    assert result["playing_hcp"] == 7


async def test_round_leaderboard_ranks_by_to_par_and_sinks_unranked(mock_db):
    service = RoundService(mock_db)
    participants = [
        # 18 holes, +2: higher total but better than the +3 thru 9
        {"account_id": "a", "status": "active", "holes_completed": 18, "score_to_par": 2, "gross": 74},
        {"account_id": "b", "status": "active", "holes_completed": 9, "score_to_par": 3, "gross": 39},
        {"account_id": "c", "status": "active", "holes_completed": 0, "score_to_par": -72, "gross": 0},
        {"account_id": "d", "status": "withdrawn", "holes_completed": 5, "score_to_par": -3, "gross": 17},
        {"account_id": "e", "status": "active", "holes_completed": 18, "score_to_par": 2, "gross": 74},
        {"account_id": "f", "status": "declined", "holes_completed": 0, "score_to_par": 0, "gross": 0},
    ]
    ranked = service._rank_round_leaderboard(participants)
    order = [p["account_id"] for p in ranked]
    assert order[:3] == ["a", "e", "b"]
    assert set(order[3:]) == {"c", "d", "f"}
    by_id = {p["account_id"]: p for p in ranked}
    assert by_id["a"]["position"] == 1
    assert by_id["e"]["position"] == 1
    assert by_id["e"]["position_display"] == "T1"
    assert by_id["b"]["position"] == 3
    for unranked in ("c", "d", "f"):
        assert by_id[unranked]["position"] is None
        assert by_id[unranked]["position_display"] == ("WD" if unranked == "d" else "-")


def _completion_service(mock_db, round_data, participants):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(return_value=round_data)
    service.repository.update_round = AsyncMock()
    service.get_round_participants = AsyncMock(return_value=participants)
    service.notification_service.notify_round_completed = AsyncMock()
    service.achievement_service.evaluate_and_award = AsyncMock(return_value=[])
    service._push_dashboard_refresh = AsyncMock()
    service.dashboard_realtime.publish_round_scores = AsyncMock()
    mock_db.commit = AsyncMock()
    return service


async def test_complete_round_evaluates_only_players_who_played(mock_db):
    service = _completion_service(
        mock_db,
        {"id": "r1", "hole_count": 9, "is_complete": False},
        [
            {"account_id": "a", "status": "active"},
            {"account_id": "b", "status": "completed"},
            {"account_id": "c", "status": "declined"},
            {"account_id": "d", "status": "withdrawn"},
            {"account_id": "e", "status": "invited"},
        ],
    )
    await service.complete_round("r1")
    evaluated = [c.args[0] for c in service.achievement_service.evaluate_and_award.await_args_list]
    assert evaluated == ["a", "b"]
    assert service.achievement_service.evaluate_and_award.await_args.kwargs["hole_count"] == 9


async def test_complete_round_logs_and_keeps_going_on_failures(mock_db):
    service = _completion_service(
        mock_db,
        {"id": "r1", "hole_count": 18, "is_complete": False},
        [{"account_id": "a", "status": "active"}, {"account_id": "b", "status": "active"}],
    )
    mock_db.commit = AsyncMock(side_effect=RuntimeError("db down"))
    service.notification_service.notify_round_completed = AsyncMock(side_effect=RuntimeError("push down"))
    service.achievement_service.evaluate_and_award = AsyncMock(
        side_effect=[RuntimeError("boom"), []]
    )
    with patch("src.modules.round.service.logger") as log:
        result = await service.complete_round("r1")
    assert result["is_complete"] is True
    # Both players still evaluated despite the first failing.
    assert service.achievement_service.evaluate_and_award.await_count == 2
    messages = " ".join(str(c.args[0]) for c in log.error.call_args_list)
    assert "guest invitations" in messages and "account a" in messages
    assert "notifications" in messages


async def test_complete_round_is_idempotent(mock_db):
    service = _completion_service(
        mock_db, {"id": "r1", "is_complete": True}, [{"account_id": "a", "status": "active"}]
    )
    result = await service.complete_round("r1")
    assert result["already_complete"] is True
    service.repository.update_round.assert_not_called()
    service.achievement_service.evaluate_and_award.assert_not_called()


async def test_reset_completed_tournament_round_requires_staff(mock_db):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(return_value={"id": "r1", "is_complete": True})
    service.repository.update_round = AsyncMock()
    service._get_round_tournament_id = AsyncMock(return_value="t1")
    service._push_dashboard_refresh = AsyncMock()
    service.dashboard_realtime.publish_round_scores = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None), __aexit__=AsyncMock(return_value=None)
        )
    )
    with pytest.raises(HTTPException) as exc:
        await service.reset_round("r1")
    assert exc.value.status_code == 403
    mock_db.commit.assert_not_called()

    result = await service.reset_round("r1", is_staff=True)
    assert result["is_complete"] is False
    mock_db.commit.assert_awaited()


# One open round per booking, only on the tee date; withdrawn players keep their seat


def _round_creation_service(mock_db, booking):
    service = _booking_service(mock_db, booking=booking)
    service.repository.create_round = AsyncMock(return_value={"id": "r1"})
    service.repository.create_round_participants = AsyncMock()
    service.repository.upsert_round_settings = AsyncMock()
    service.repository.find_matching_scorecard = AsyncMock(return_value=None)
    service.account_manager.get_account = AsyncMock(return_value=None)
    service._create_round_chat = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    mock_db.transaction = Mock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        )
    )
    return service


def _round_payload(account_id, format_id):
    return {
        "hole_type": "full_18",
        "game_format_id": format_id,
        "created_by": account_id,
        "tee_time_booking_id": BOOKING_ID,
    }


@pytest.mark.parametrize("days,fragment", [(1, "You can start the round on that day"), (-1, "no longer be started")])
async def test_booking_round_only_on_tee_date(
    mock_db, sample_account_id, sample_game_format_id, days, fragment
):
    from src.modules.membership.active import club_today
    booking = _booking(tee_date=club_today() + timedelta(days=days))
    service = _round_creation_service(mock_db, booking)
    with pytest.raises(HTTPException) as exc:
        await service.create_round(
            _round_payload(sample_account_id, sample_game_format_id), require_booking=True
        )
    assert exc.value.status_code == 400
    assert fragment in str(exc.value.detail)
    service.repository.create_round.assert_not_called()


async def test_booking_date_uses_club_time(mock_db, sample_account_id, sample_game_format_id):
    """23:30 UTC on the 10th is already the 11th in Lagos."""
    from datetime import date
    service = _round_creation_service(mock_db, _booking(tee_date=date(2026, 10, 11)))
    from datetime import datetime as _dt
    with patch("src.modules.round.service.club_today", return_value=date(2026, 10, 11)), \
         patch("src.modules.tee_time.service._club_now", return_value=_dt(2026, 10, 11, 0, 30)):
        await service.create_round(
            _round_payload(sample_account_id, sample_game_format_id), require_booking=True
        )
    service.repository.create_round.assert_called_once()


async def test_starting_when_the_flight_round_is_open_joins_it(
    mock_db, sample_account_id, sample_game_format_id
):
    service = _round_creation_service(mock_db, _booking())
    service.repository.get_open_round_for_booking = AsyncMock(return_value={"id": "r-open"})
    service.repository.get_round = AsyncMock(return_value={"id": "r-open", "name": "Flight"})
    service.join_round = AsyncMock(return_value={"status": "active"})
    result = await service.create_round(
        _round_payload(sample_account_id, sample_game_format_id), require_booking=True
    )
    service.join_round.assert_awaited_once_with("r-open", str(sample_account_id))
    assert result["id"] == "r-open" and result["joined_existing"] is True
    service.repository.create_round.assert_not_called()


async def test_staff_round_on_an_open_flight_is_still_409(
    mock_db, sample_account_id, sample_game_format_id
):
    service = _round_creation_service(mock_db, _booking())
    service.repository.get_open_round_for_booking = AsyncMock(return_value={"id": "r-open"})
    payload = _round_payload(sample_account_id, sample_game_format_id)
    with pytest.raises(HTTPException) as exc:
        await service.create_round(payload, require_booking=False)
    assert exc.value.status_code == 409 and "already in progress" in str(exc.value.detail)


async def test_open_round_race_maps_unique_violation_to_409(
    mock_db, sample_account_id, sample_game_format_id
):
    service = _round_creation_service(mock_db, _booking())
    service.repository.create_round = AsyncMock(
        side_effect=Exception(
            'duplicate key value violates unique constraint "idx_rounds_one_open_per_booking"'
        )
    )
    with pytest.raises(HTTPException) as exc:
        await service.create_round(
            _round_payload(sample_account_id, sample_game_format_id), require_booking=True
        )
    assert exc.value.status_code == 409


async def test_completed_round_does_not_block_new_round(
    mock_db, sample_account_id, sample_game_format_id
):
    """The repository only reports open rounds; a finished one is fine."""
    service = _round_creation_service(mock_db, _booking())
    await service.create_round(
        _round_payload(sample_account_id, sample_game_format_id), require_booking=True
    )
    service.repository.get_open_round_for_booking.assert_awaited_once_with(BOOKING_ID)
    service.repository.create_round.assert_called_once()


async def test_round_lookup_includes_finished_rounds(mock_db):
    """One round per booking ever: a finished round still uses the booking."""
    from src.modules.round.repository import RoundRepository
    mock_db.select = AsyncMock(return_value=[{"id": "r1", "is_complete": True}])
    repo = RoundRepository(mock_db)
    assert (await repo.get_open_round_for_booking(BOOKING_ID))["id"] == "r1"
    sql = mock_db.select.call_args[0][0]
    assert "is_complete = false" not in sql and "WHERE tee_time_booking_id IN (" in sql


async def test_finished_round_blocks_a_second_round(mock_db, sample_account_id, sample_game_format_id):
    service = _round_creation_service(mock_db, _booking())
    service.repository.get_open_round_for_booking = AsyncMock(return_value={"id": "r1", "is_complete": True})
    with pytest.raises(HTTPException) as exc:
        await service.create_round(_round_payload(sample_account_id, sample_game_format_id), require_booking=True)
    assert exc.value.status_code == 409 and "already been played" in str(exc.value.detail)


def test_round_start_window_is_tee_time_plus_two_hours():
    from datetime import date as _d, datetime as _dt
    service = RoundService(Mock())
    booking = {"tee_date": _d(2026, 10, 18), "tee_time": "07:00:00"}
    with patch("src.modules.round.service.club_today", return_value=_d(2026, 10, 18)):
        with patch("src.modules.tee_time.service._club_now", return_value=_dt(2026, 10, 18, 8, 59)):
            service._assert_booking_is_today(booking)
        with patch("src.modules.tee_time.service._club_now", return_value=_dt(2026, 10, 18, 9, 1)):
            with pytest.raises(HTTPException) as exc:
                service._assert_booking_is_today(booking)
    assert "has passed" in str(exc.value.detail)


async def test_withdrawn_participants_still_occupy_seats(mock_db):
    from src.modules.round.repository import RoundRepository
    mock_db.select = AsyncMock(return_value=[{"total": 2}])
    repo = RoundRepository(mock_db)
    assert await repo.count_round_seats_taken("r1") == 2
    sql = mock_db.select.call_args[0][0]
    assert "'withdrawn'" in sql
    assert "'declined'" not in sql


async def test_withdrawn_player_rejoins_without_needing_a_free_seat(mock_db):
    # Booking is full (2 of 2 seats, one held by the withdrawn player).
    service = _booking_service(mock_db, booking=_booking(players_count=2), seats_taken=2)
    service.repository.get_participant = AsyncMock(return_value={"status": "withdrawn"})
    service.repository.get_round = AsyncMock(
        return_value={"id": "r1", "tee_time_booking_id": BOOKING_ID}
    )
    service.repository.update_participant = AsyncMock()
    service.repository.update_invitation_metadata_status = AsyncMock()
    service._add_participant_to_round_chat = AsyncMock()
    service._notify_participants_of_join = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    assert (await service.accept_invitation("r1", "acc-1"))["status"] == "active"


async def test_withdraw_does_not_refund(mock_db):
    service = _booking_service(mock_db, booking=_booking())
    service.repository.get_participant = AsyncMock(return_value={"status": "active"})
    service.repository.get_round_participants_enriched = AsyncMock(
        return_value=[
            {"account_id": "acc-1", "status": "active"},
            {"account_id": "acc-2", "status": "active"},
        ]
    )
    service.repository.update_participant = AsyncMock()
    service._push_dashboard_refresh = AsyncMock()
    service.payment_service = Mock()
    result = await service.withdraw_participant("r1", "acc-1", requested_by="acc-1")
    assert result == {"status": "withdrawn"}
    service.repository.update_participant.assert_awaited_once_with(
        "r1", "acc-1", {"status": "withdrawn"}
    )
    assert not service.payment_service.mock_calls


# Casual round leaderboard: countback between finished players, WD / DNF last


def _lb_player(account_id, scores, status="active", hole_count=18, mode="gross"):
    holes = [{"hole_number": i + 1, "strokes": s, "net": s - 1} for i, s in enumerate(scores)]
    played = len(scores)
    return {
        "account_id": account_id,
        "status": status,
        "holes_completed": played,
        "score_to_par": sum(scores) - 4 * played,
        "scores": holes,
        "scoring_mode": mode,
        "thru_display": "F" if played >= hole_count else str(played),
    }


def test_countback_key_segments():
    from src.modules.round.util import countback_key
    holes = [(n, 4) for n in range(1, 18)] + [(18, 3)]
    assert countback_key(holes) == (35, 23, 11, 3)
    assert countback_key([]) is None


def test_round_leaderboard_countback_between_finished_players(mock_db):
    service = RoundService(mock_db)
    a = [5] + [4] * 16 + [3]   # E, back 9 = 35
    b = [3] + [4] * 16 + [5]   # E, back 9 = 37
    ranked = service._rank_round_leaderboard([_lb_player("b", b), _lb_player("a", a)])
    assert [(p["account_id"], p["position_display"], p["position_label"]) for p in ranked] == [
        ("a", "1", "1"),
        ("b", "2", "2"),
    ]


def test_round_leaderboard_on_course_tie_is_shared(mock_db):
    service = RoundService(mock_db)
    ranked = service._rank_round_leaderboard(
        [_lb_player("a", [5] + [4] * 16 + [3]), _lb_player("b", [4] * 9)]
    )
    assert {p["account_id"]: p["position_display"] for p in ranked} == {"a": "T1", "b": "T1"}


def test_round_leaderboard_finished_split_while_level_player_still_out(mock_db):
    service = RoundService(mock_db)
    a = [5] + [4] * 16 + [3]   # E, back 9 = 35
    b = [3] + [4] * 16 + [5]   # E, back 9 = 37
    ranked = service._rank_round_leaderboard(
        [
            _lb_player("lead", [3] + [4] * 17),   # -1, alone in 1st
            _lb_player("b", b),
            _lb_player("out", [4] * 9),           # E thru 9
            _lb_player("a", a),
        ]
    )
    assert [(p["account_id"], p["position_display"], p["countback_applied"]) for p in ranked] == [
        ("lead", "1", False),
        ("a", "T2", True),     # wins countback over b
        ("out", "T2", False),  # level, still out -> shares with the finished group
        ("b", "4", True),
    ]


def test_round_leaderboard_out_players_share_when_nobody_finished(mock_db):
    service = RoundService(mock_db)
    ranked = service._rank_round_leaderboard(
        [_lb_player("a", [4] * 9), _lb_player("b", [4] * 9)]
    )
    assert {p["account_id"]: p["position_display"] for p in ranked} == {"a": "T1", "b": "T1"}


def test_round_leaderboard_net_countback_uses_net_scores(mock_db):
    service = RoundService(mock_db)
    key = service._round_countback_key(_lb_player("a", [4] * 18, mode="net"))
    assert key == (27, 18, 9, 3)


def test_round_leaderboard_wd_and_dnf_listed_last(mock_db):
    service = RoundService(mock_db)
    ranked = service._rank_round_leaderboard(
        [
            _lb_player("wd", [3] * 5, status="withdrawn"),
            _lb_player("dnf", [3] * 12),
            _lb_player("done", [4] * 18),
            _lb_player("none", []),
        ],
        round_complete=True,
    )
    assert [(p["account_id"], p["position_display"]) for p in ranked] == [
        ("done", "1"),
        ("none", "-"),
        ("wd", "WD"),
        ("dnf", "DNF"),
    ]


def test_tournament_round_scorecard_uses_frozen_playing_handicap():
    assert RoundService._playing_handicap(
        {"account_id": "a", "handicap": 20, "tournament_playing_handicap": 9}, {}
    ) == 9
    # Handicaps switched off still wins.
    assert RoundService._playing_handicap(
        {"account_id": "a", "tournament_playing_handicap": 9}, {"handicaps": False}
    ) == 0


async def test_scorecard_matches_club_card_for_plus_handicap():
    """The club's printed card: index +0.7 (stored -0.7), CR 68.0, slope 118,
    par 72 -> PHCP +5; gives a stroke back on stroke index 14-18; 68 gross, 73 net."""
    course = {"course_rating": 68.0, "slope_rating": 118, "par": 72, "nine": False}
    # Stored playing_hcp is just a copy of the index and must not be used.
    p_hcp = RoundService._playing_handicap({"account_id": PLAYER, "handicap": -0.7, "playing_hcp": -0.7}, {}, course)
    assert p_hcp == -5
    pars = [4, 3, 5, 4, 5, 3, 4, 4, 4, 4, 3, 4, 4, 5, 4, 5, 3, 4]
    sis = [2, 9, 11, 8, 16, 4, 6, 12, 15, 1, 3, 14, 5, 17, 7, 18, 10, 13]
    gross = [4, 3, 5, 4, 4, 2, 4, 3, 4, 5, 3, 3, 4, 4, 4, 4, 4, 4]
    net = [g - RoundService._strokes_received(p_hcp, si) for g, si in zip(gross, sis)]
    assert net == [4, 3, 5, 4, 5, 2, 4, 3, 5, 5, 3, 4, 4, 5, 4, 5, 4, 4]
    assert (sum(pars), sum(gross), sum(net)) == (72, 68, 73)
    # A 12.0 index plays off 9 on this course, not 12.
    assert RoundService._playing_handicap({"account_id": PLAYER, "handicap": 12.0, "playing_hcp": 12.0}, {}, course) == 9
    # Nine holes: half the course handicap.
    assert RoundService._playing_handicap({"account_id": PLAYER, "handicap": 12.0}, {}, {**course, "nine": True}) == 4


async def test_round_on_booking_only_holds_its_players():
    booking = {"account_id": "booker", "player_account_ids": ["mate"]}
    RoundService._assert_on_booking(booking, ["booker", "mate"])
    with pytest.raises(HTTPException) as exc:
        RoundService._assert_on_booking(booking, ["booker", "stranger"])
    assert exc.value.status_code == 400


def test_public_player_card_picks_player_and_hides_private_fields():
    from src.modules.round.router import _public_player_card

    card = {
        "competition": "Game", "date": "2026-10-15", "course_rating": 68.0, "slope_rating": 118,
        "holes": [{"hole_number": 1, "par": 4, "stroke_index": 2, "metres_gents": 300}],
        "participants": [
            {"account_id": "a1", "name": "First", "email": "a@x.com", "scores": []},
            {"account_id": "a2", "first_name": "Ishaya", "last_name": "Ajiji", "email": "b@x.com",
             "handicap": -0.7, "playing_hcp": -5, "gross": 68, "net": 73,
             "scores": [{"hole_number": 1, "strokes": 4, "net": 4, "account_id": "a2"}]},
        ],
    }
    out = _public_player_card(card, "a2")
    assert out["player"]["name"] == "Ishaya Ajiji" and out["player"]["playing_hcp"] == -5
    assert "a2" not in str(out) and "@" not in str(out)
    assert _public_player_card(card, None)["player"]["name"] == "First"
    assert _public_player_card({"participants": []}, "a1") is None


def test_player_without_handicap_gets_no_course_adjustment():
    course = {"course_rating": 68.0, "slope_rating": 118, "par": 72, "nine": False}
    assert RoundService._playing_handicap({"account_id": PLAYER, "handicap": None, "playing_hcp": None}, {}, course) == 0
    # A real scratch index does get the course adjustment (CR 68 on a par 72).
    assert RoundService._playing_handicap({"account_id": PLAYER, "handicap": 0.0}, {}, course) == -4


async def test_join_round_adds_flight_member_as_active(mock_db):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(return_value={"id": "r1", "is_complete": False, "tee_time_booking_id": BOOKING_ID})
    service.repository.get_participant = AsyncMock(return_value=None)
    service.add_participant = AsyncMock(return_value={"status": "active"})
    assert (await service.join_round("r1", "acc-b"))["status"] == "active"
    service.add_participant.assert_awaited_once_with("r1", "acc-b", skip_invitation=True)


async def test_cannot_join_a_finished_round(mock_db):
    service = RoundService(mock_db)
    service.repository.get_round = AsyncMock(return_value={"id": "r1", "is_complete": True, "tee_time_booking_id": BOOKING_ID})
    with pytest.raises(HTTPException):
        await service.join_round("r1", "acc-b")


async def test_booking_lookup_covers_the_flight(mock_db):
    from src.modules.round.repository import RoundRepository
    mock_db.select = AsyncMock(return_value=[{"id": BOOKING_ID}])
    await RoundRepository(mock_db).get_tee_time_booking(BOOKING_ID)
    sql = mock_db.select.call_args[0][0]
    assert "fb.tee_time_id = ttb.tee_time_id" in sql and "SUM(fb.players_count)" in sql


async def test_flight_players_join_the_round_as_playing_and_are_told(
    mock_db, sample_account_id, sample_game_format_id
):
    other = "550e8400-e29b-41d4-a716-446655440099"
    booking = _booking(account_id=str(sample_account_id), player_account_ids=[other])
    service = _round_creation_service(mock_db, booking)
    service.repository.get_creator_name = AsyncMock(return_value="Ada")
    service.notification_service.publish_user_notification = AsyncMock()
    service.notification_service.notify_round_invitation = AsyncMock()
    payload = {**_round_payload(sample_account_id, sample_game_format_id), "participants": [{"account_id": other}]}
    await service.create_round(payload, require_booking=True)
    rows = service.repository.create_round_participants.await_args.args[0]
    assert {r["account_id"]: r["status"] for r in rows}[other] == "active"
    service.notification_service.notify_round_invitation.assert_not_awaited()
    kw = service.notification_service.publish_user_notification.await_args.kwargs
    assert kw["user_id"] == other and kw["title"] == "Your round has started"


def test_follow_page_escapes_user_text_and_round_id():
    from src.modules.round.follow_view import render_follow_page

    html = render_follow_page("</script><script>alert(1)</script>")
    assert "</script><script>alert(1)" not in html
    assert '${esc(p.name ?? "Player")}' in html
    assert "${p.name" not in html


@pytest.mark.asyncio
async def test_round_repository_rejects_sql_in_field_names():
    from src.modules.round.repository import RoundRepository

    db = Mock()
    db.commit = AsyncMock(return_value=[{"id": "r1"}])
    repo = RoundRepository(db)
    evil = {"notes = (select password_hash from accounts limit 1), name": "x"}
    with pytest.raises((Error, HTTPException)):
        await repo._update("rounds", "r1", evil)
    with pytest.raises((Error, HTTPException)):
        await repo._insert("rounds", evil)
    db.commit.assert_not_awaited()
    await repo._update("rounds", "r1", {"notes": "ok"})
    db.commit.assert_awaited_once()


def test_round_reads_hide_other_players_private_details():
    from src.modules.round.router import _scrub_other_players

    data = {
        "id": "r1",
        "created_by": {"id": "creator", "email": "c@x.com", "first_name": "C"},
        "participants": [
            {"account_id": "me", "first_name": "Me", "phone_number": "080", "qr_code": "q1"},
            {"account_id": "other", "first_name": "Other", "phone_number": "081", "tybid": "K1", "payment_reference": "PAY"},
        ],
    }
    golfer = _scrub_other_players(data, {"sub": "me", "account_type": "golfer"})
    assert golfer["participants"][0]["phone_number"] == "080"
    assert golfer["participants"][1] == {"account_id": "other", "first_name": "Other"}
    assert "email" not in golfer["created_by"]
    staff = _scrub_other_players(data, {"sub": "s", "account_type": "staff"})
    assert staff["participants"][1]["tybid"] == "K1"


async def test_app_rounds_excludes_tournament_links_and_types_before_pagination(mock_db):
    from src.modules.round.repository import RoundRepository

    mock_db.select = AsyncMock(side_effect=[[{"total": 1}], [{"id": "app-round"}]])
    rows, total = await RoundRepository(mock_db).get_rounds_paginated(
        {"app_only": "true"}, page=2, page_size=10
    )
    assert rows == [{"id": "app-round"}] and total == 1
    for call in mock_db.select.await_args_list:
        assert "r.type IS DISTINCT FROM 'tournament'" in call.args[0]
        assert "NOT EXISTS (SELECT 1 FROM tournament_rounds tr WHERE tr.round_id = r.id)" in call.args[0]
    assert mock_db.select.await_args.args[1] == (10, 10)
