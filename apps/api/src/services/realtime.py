import json
import hashlib
from datetime import datetime
from typing import Any, Dict, Iterable, Optional, Sequence, Set

from oguild.log import Logger

from src import Database, database
from src.core.websocket import manager as websocket_manager
from src.modules.dashboard.manager import DashboardManager
from src.services.pubsub import redis_pubsub
from src.utils.serializer import serialize_response

logger = Logger("dashboard_realtime").get_logger()


class DashboardRealtimeService:
    """
    Orchestrates dashboard data refreshes and publishes updates to WebSocket clients.
    """

    DEFAULT_SECTIONS: Sequence[str] = (
        "overview",
        "tournaments",
        "rounds",
        "leaderboards",
    )

    def __init__(self, db: Database = database):
        self.db = db
        self.dashboard_manager = DashboardManager(db)
        self._last_channel_signature: Dict[str, str] = {}

    async def fetch_sections(
        self,
        sections: Optional[Iterable[str]] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Fetch dashboard data for specific sections.
        """
        section_list = self._normalize_sections(sections)
        dashboard_options = dict(options or {})

        if section_list:
            dashboard_options["filters"] = section_list

        data = await self.dashboard_manager.get_dashboard_data(
            dashboard_options
        )
        return data or {}

    async def publish_update(
        self,
        sections: Optional[Iterable[str]] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Fetch dashboard data and broadcast to subscribed WebSocket clients.

        Args:
            sections: Optional iterable of sections to refresh. Defaults to the
                      realtime defaults (overview, tournaments, rounds, leaderboards).
            options:  Optional dashboard manager options (e.g. limits, filters).

        Returns:
            The payload that was broadcast (useful for testing or chaining).
        """
        section_list = self._normalize_sections(sections) or list(
            self.DEFAULT_SECTIONS
        )
        data = await self.fetch_sections(section_list, options)

        payload = {
            "type": "dashboard_update",
            "timestamp": datetime.utcnow().isoformat(),
            "sections": list(data.keys()),
            "data": data,
        }

        await self._broadcast_payload("dashboard:overview", payload)
        await self._broadcast_section_payloads(data)

        return payload

    async def publish_round_scores(
        self,
        round_id: str,
        *,
        include_participants: bool = True,
    ) -> Optional[Dict[str, Any]]:
        """
        Broadcast the latest round scores payload for a specific round.
        """
        from src.modules.round.manager import RoundManager

        round_manager = RoundManager(self.db)

        try:
            round_data = await round_manager.get_round_with_scores(round_id)
        except Exception as exc:
            logger.error(
                "Failed to fetch round scores for round_id=%s error=%s",
                round_id,
                exc,
            )
            return None

        if not round_data:
            logger.debug("No round data found for round_id=%s", round_id)
            return None

        if not include_participants:
            round_data = dict(round_data)
            round_data.pop("participants", None)

        serialized_round = serialize_response(round_data)

        payload = {
            "type": "round_scores_update",
            "timestamp": datetime.utcnow().isoformat(),
            "roundId": serialized_round.get("id"),
            "round": serialized_round,
        }

        await self._broadcast_payload("dashboard:round_scores", payload)
        if serialized_round.get("id"):
            # Anyone can join this channel: send it without players' contact/ID/payment details.
            from src.modules.round.router import _scrub_other_players

            await self._broadcast_payload(
                f"round:{serialized_round['id']}:scores",
                {**payload, "round": _scrub_other_players(serialized_round, {})},
            )

        return payload

    async def publish_round_location(
        self, round_id: str, location: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Broadcast a throttled per-player location update for an active round.

        The watch (via the phone relay) reports a coarse location every 15-30s
        while a round is active. The WS layer already throttles to one update
        per player per ~10s; this service fans the accepted update out to
        subscribers of `round:<round_id>:location` (TV overlay, marshal console,
        other player scoreboards).
        """
        if not round_id:
            return None

        payload = {
            "type": "location:update",
            "timestamp": datetime.utcnow().isoformat(),
            "roundId": str(round_id),
            **location,
        }

        await self._broadcast_payload(
            f"round:{round_id}:location", payload
        )
        return payload

    async def _broadcast_payload(self, channel: str, payload: Dict[str, Any]):
        """
        Broadcast payload to a channel locally and via Redis.
        """
        payload_signature = hashlib.sha256(
            json.dumps(payload, default=str, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if self._last_channel_signature.get(channel) == payload_signature:
            logger.debug(
                "Skipping unchanged realtime payload for channel=%s", channel
            )
            return

        self._last_channel_signature[channel] = payload_signature
        message = json.dumps(payload, default=str)

        try:
            await websocket_manager.broadcast_to_channel(message, channel)
        except Exception as exc:
            logger.error(
                "Failed to broadcast dashboard payload to WebSocket channel=%s error=%s",
                channel,
                exc,
            )

        try:
            await redis_pubsub.publish_message(channel, payload)
        except Exception as exc:
            logger.error(
                "Failed to publish dashboard payload to Redis channel=%s error=%s",
                channel,
                exc,
            )

    async def _broadcast_section_payloads(self, data: Dict[str, Any]):
        """
        Broadcast individual section payloads for fine-grained subscriptions.
        """
        for section, section_data in data.items():
            section_payload = {
                "type": "dashboard_section_update",
                "timestamp": datetime.utcnow().isoformat(),
                "section": section,
                "data": section_data,
            }
            await self._broadcast_payload(
                f"dashboard:{section}", section_payload
            )

    def _normalize_sections(
        self, sections: Optional[Iterable[str]]
    ) -> Optional[Sequence[str]]:
        if not sections:
            return None

        normalized: Set[str] = set()
        ordered: list[str] = []

        for section in sections:
            if not section:
                continue
            key = str(section).strip().lower().replace("-", "_")
            if key and key not in normalized:
                normalized.add(key)
                ordered.append(key)

        return ordered


dashboard_realtime_service = DashboardRealtimeService()
