from typing import Any, Dict, List

from src import Database, database
from src.core.manager import BaseManager
from .service import ScorecardService


class ScorecardManager(BaseManager):

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.service = ScorecardService(db)

    async def create_scorecard(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new scorecard with holes.
        """
        return await self.service.create_scorecard(data)

    async def update_scorecard(
        self, scorecard_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Update scorecard details and holes.
        """
        return await self.service.update_scorecard(scorecard_id, data)

    async def get_scorecard_with_holes(
        self, scorecard_id: str
    ) -> Dict[str, Any]:
        """
        Get a scorecard with all its holes.
        """
        return await self.service.get_scorecard_with_holes(scorecard_id)

    async def get_scorecards(self, filters: dict = None) -> Dict[str, Any]:
        """
        Get all scorecards with optional filtering.
        """
        return await self.service.get_scorecards(filters)

    async def delete_scorecard(self, scorecard_id: str) -> Dict[str, Any]:
        """
        Delete a scorecard and its holes.
        """
        return await self.service.delete_scorecard(scorecard_id)

    async def add_hole_to_scorecard(
        self, scorecard_id: str, hole_id: str, tee_boxes: List[str]
    ) -> Dict[str, Any]:
        """
        Add a single hole to a scorecard with tee boxes.
        """
        return await self.service.add_hole_to_scorecard(scorecard_id, hole_id, tee_boxes)

    async def update_scorecard_hole(
        self, scorecard_id: str, hole_id: str, tee_boxes: List[str]
    ) -> Dict[str, Any]:
        """
        Update tee boxes for a specific hole in a scorecard.
        """
        return await self.service.update_scorecard_hole(scorecard_id, hole_id, tee_boxes)

    async def remove_hole_from_scorecard(
        self, scorecard_id: str, hole_id: str
    ) -> Dict[str, Any]:
        """
        Remove a hole from a scorecard.
        """
        return await self.service.remove_hole_from_scorecard(scorecard_id, hole_id)
