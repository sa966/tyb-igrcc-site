from typing import Any, Dict, List, Optional, Sequence

from src import Database, database
from src.core.manager import BaseManager
from src.modules.tournament.service import TournamentService


class TournamentManager(BaseManager):

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.service = TournamentService(db)
        # Expose service properties if accessed directly by other modules (though direct access is discouraged)
        self.notification_service = self.service.notification_service
        self.payment_service = self.service.payment_service
        self.dashboard_realtime = self.service.dashboard_realtime

    # Dashboard Refresh helper (internal but often used) - delegate or simple wrap
    async def _push_dashboard_refresh(
        self, sections: Optional[Sequence[str]] = None
    ) -> None:
        await self.service._push_dashboard_refresh(sections)

    async def create_tournament(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return await self.service.create_tournament(data)

    async def register_for_tournament(
        self,
        tournament_id: str,
        account_id: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return await self.service.register_for_tournament(tournament_id, account_id, data)

    async def confirm_tournament_payment(
        self,
        payment_reference: str,
        provider: str = "paystack",
        receipt_data: Optional[str] = None,
        expected_bundle_id: Optional[str] = None,
        expected_product_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.service.confirm_tournament_payment(
            payment_reference=payment_reference,
            provider=provider,
            receipt_data=receipt_data,
            expected_bundle_id=expected_bundle_id,
            expected_product_id=expected_product_id,
        )

    async def update_registration_status(
        self,
        registration_id: str,
        status: str,
        cancellation_reason: Optional[str] = None,
        actor_account_id: Optional[str] = None,
        approval_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.service.update_registration_status(
            registration_id,
            status,
            cancellation_reason,
            actor_account_id,
            approval_note,
        )

    async def get_tournaments(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return await self.service.get_tournaments(filters)

    async def get_joinable_tournaments(
        self, account_id: str
    ) -> List[Dict[str, Any]]:
        return await self.service.get_joinable_tournaments(account_id)

    async def get_tournament_registrations_detailed(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        return await self.service.get_tournament_registrations_detailed(tournament_id)

    async def get_tournament_participants(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        return await self.service.get_tournament_participants(tournament_id)

    async def get_tournament(self, tournament_id: str) -> Dict[str, Any]:
        return await self.service.get_tournament(tournament_id)

    async def get_entry_fee_quote(
        self, tournament: Dict[str, Any], account_id: Optional[str]
    ) -> Dict[str, Any]:
        return await self.service.get_entry_fee_quote(tournament, account_id)

    async def refund_unplaced_waitlist(self) -> Dict[str, Any]:
        return await self.service.refund_unplaced_waitlist()

    async def get_tournament_leaderboard(
        self,
        tournament_id: str,
        round_number: Optional[int] = None,
        group_by: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        return await self.service.get_tournament_leaderboard(tournament_id, round_number, group_by)

    async def create_tournament_round(
        self, tournament_id: str, round_number: int, round_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        return await self.service.create_tournament_round(tournament_id, round_number, round_data)

    async def add_tournament_round(
        self,
        tournament_id: str,
        round_id: str,
        round_number: int,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return await self.service.add_tournament_round(tournament_id, round_id, round_number, data)

    async def get_tournament_teams(
        self, tournament_id: str
    ) -> List[Dict[str, Any]]:
        return await self.service.get_tournament_teams(tournament_id)

    async def create_tournament_teams(
        self, tournament_id: str, teams: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        return await self.service.create_tournament_teams(tournament_id, teams)

    async def add_team_member(
        self,
        tournament_id: str,
        team_id: str,
        account_id: str,
        role: str = "member",
    ) -> Dict[str, Any]:
        return await self.service.add_team_member(tournament_id, team_id, account_id, role)

    async def remove_team_member(
        self, tournament_id: str, team_id: str, account_id: str
    ) -> Dict[str, Any]:
        return await self.service.remove_team_member(tournament_id, team_id, account_id)

    async def admin_add_participants(
        self,
        tournament_id: str,
        participants: List[Any],
        actor_account_id: str,
        approve: bool = True,
    ) -> List[Dict[str, Any]]:
        return await self.service.admin_add_participants(
            tournament_id=tournament_id,
            participants=participants,
            actor_account_id=actor_account_id,
            approve=approve,
        )

    async def notify_registrants_schedule(
        self,
        tournament_id: str,
        actor_account_id: Optional[str] = None,
        send_email: bool = False,
    ) -> Dict[str, Any]:
        return await self.service.notify_registrants_schedule(
            tournament_id=tournament_id,
            actor_account_id=actor_account_id,
            send_email=send_email,
        )

    async def admin_import_participants_from_file(
        self,
        tournament_id: str,
        file: Any,
        actor_account_id: str,
        approve: bool = True,
    ) -> Dict[str, Any]:
        return await self.service.admin_import_participants_from_file(
            tournament_id=tournament_id,
            file=file,
            actor_account_id=actor_account_id,
            approve=approve,
        )

    async def create_tournament_invitation(
        self,
        tournament_id: str,
        actor_account_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return await self.service.create_tournament_invitation(
            tournament_id=tournament_id,
            actor_account_id=actor_account_id,
            payload=payload,
        )

    async def admin_submit_tournament_round_scores(
        self,
        tournament_id: str,
        round_id: str,
        scores: List[Dict[str, Any]],
        entered_by: str,
    ) -> Dict[str, Any]:
        return await self.service.admin_submit_tournament_round_scores(
            tournament_id=tournament_id,
            round_id=round_id,
            scores=scores,
            entered_by=entered_by,
        )

    async def submit_tournament_round_scores(
        self,
        tournament_id: str,
        round_id: str,
        scores: List[Dict[str, Any]],
        entered_by: str,
        actor_account_type: str,
        override_lock: bool = False,
        rate_limit_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        return await self.service.submit_tournament_round_scores(
            tournament_id=tournament_id,
            round_id=round_id,
            scores=scores,
            entered_by=entered_by,
            actor_account_type=actor_account_type,
            override_lock=override_lock,
            rate_limit_override=rate_limit_override,
        )

    async def get_tournament_scoreboard(
        self, tournament_id: str, anonymous_view: bool = False
    ) -> Dict[str, Any]:
        return await self.service.get_tournament_scoreboard(
            tournament_id, anonymous_view=anonymous_view
        )

    async def get_tournament_scoreboard_schema(
        self, tournament_id: str, anonymous_view: bool = False
    ) -> Dict[str, Any]:
        return await self.service.get_tournament_scoreboard_schema(
            tournament_id, anonymous_view=anonymous_view
        )

    async def get_public_scoreboards(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return await self.service.get_public_scoreboards(filters=filters)

    async def export_tournament_scoreboard(
        self,
        tournament_id: str,
        export_format: str = "csv",
        anonymous_view: bool = False,
    ) -> Dict[str, Any]:
        return await self.service.export_tournament_scoreboard(
            tournament_id=tournament_id,
            export_format=export_format,
            anonymous_view=anonymous_view,
        )

    async def admin_set_registration_scoring_permissions(
        self, registration_id: str, scopes: List[Dict[str, Any]], approved_by: str
    ) -> Dict[str, Any]:
        return await self.service.admin_set_registration_scoring_permissions(
            registration_id=registration_id,
            scopes=scopes,
            approved_by=approved_by,
        )

    async def get_my_tournament_scoring_permissions(
        self, tournament_id: str, account_id: str
    ) -> Dict[str, Any]:
        return await self.service.get_my_tournament_scoring_permissions(
            tournament_id=tournament_id, account_id=account_id
        )

    async def get_tournament_score_events(
        self, tournament_id: str, since_seq: int = 0, limit: int = 200
    ) -> Dict[str, Any]:
        return await self.service.get_tournament_score_events(
            tournament_id=tournament_id, since_seq=since_seq, limit=limit
        )

    async def publish_tournament_updates_for_round_scores(
        self, round_id: str, saved_scores: List[Dict[str, Any]], entered_by: str
    ) -> Optional[Dict[str, Any]]:
        return await self.service.publish_tournament_updates_for_round_scores(
            round_id=round_id, saved_scores=saved_scores, entered_by=entered_by
        )

    async def get_marshal_scoring_dashboard(
        self, tournament_id: str, account_id: str
    ) -> Dict[str, Any]:
        return await self.service.get_marshal_scoring_dashboard(
            tournament_id=tournament_id, account_id=account_id
        )

    async def get_marshal_scoring_sheet(
        self, tournament_id: str, round_id: str, account_id: str
    ) -> Dict[str, Any]:
        return await self.service.get_marshal_scoring_sheet(
            tournament_id=tournament_id, round_id=round_id, account_id=account_id
        )

    async def remove_registration(
        self, registration_id: str, force: bool = False
    ) -> Dict[str, Any]:
        return await self.service.remove_registration(registration_id, force=force)

    async def update_registration_roles(
        self, registration_id: str, roles: List[str]
    ) -> Dict[str, Any]:
        return await self.service.update_registration_roles(registration_id, roles)

    async def admin_update_registration_details(self, registration_id: str, data):
        return await self.service.admin_update_registration_details(registration_id, data)

    async def set_registration_playing_handicap(
        self, registration_id: str, playing_handicap: Any
    ) -> Dict[str, Any]:
        return await self.service.set_registration_playing_handicap(
            registration_id, playing_handicap
        )

    async def get_handicap_config(self, tournament_id: str) -> Dict[str, Any]:
        cfg = await self.service.get_handicap_config(tournament_id)
        chart = cfg.pop("chart", None) or {}
        return {**cfg, "chart": {k: v for k, v in chart.items() if k != "rows"} if chart else None}

    async def update_handicap_settings(self, tournament_id: str, **kwargs: Any) -> Dict[str, Any]:
        return await self.service.update_handicap_settings(tournament_id, **kwargs)

    def parse_handicap_chart(self, content: bytes, filename: str) -> Dict[str, Any]:
        return self.service.parse_handicap_chart(content, filename)

    async def get_missing_scores(self, tournament_id: str) -> Dict[str, Any]:
        return await self.service.get_missing_scores(tournament_id)

    async def remove_player_score(self, **kwargs: Any) -> Dict[str, Any]:
        return await self.service.remove_player_score(**kwargs)

    async def get_player_scorecard(
        self, tournament_id: str, account_id: str, anonymous_view: bool = False
    ) -> Dict[str, Any]:
        return await self.service.get_player_scorecard(
            tournament_id, account_id, anonymous_view=anonymous_view
        )

    async def get_my_tournament_registrations(
        self, account_id: str, roles: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        return await self.service.get_my_tournament_registrations(
            account_id=account_id, roles=roles
        )

    async def update_tournament(
        self, tournament_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        return await self.service.update_tournament(tournament_id, data)

    async def delete_tournament(self, tournament_id: str) -> Dict[str, Any]:
        return await self.service.delete_tournament(tournament_id)

    async def duplicate_tournament(
        self,
        tournament_id: str,
        actor_account_id: Optional[str] = None,
        overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return await self.service.duplicate_tournament(
            tournament_id=tournament_id,
            actor_account_id=actor_account_id,
            overrides=overrides,
        )

    async def reset_tournament_scoreboard(
        self, tournament_id: str, actor_account_id: str
    ) -> Dict[str, Any]:
        return await self.service.reset_tournament_scoreboard(
            tournament_id=tournament_id,
            actor_account_id=actor_account_id,
        )
