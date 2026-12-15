from typing import Any, Dict, List

from src import Database, database
from src.core.manager import BaseManager
from .service import TeeBoxService


class TeeBoxManager(BaseManager):

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.service = TeeBoxService(db)

    async def create_tee_box(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new tee box with holes.
        """
        return await self.service.create_tee_box(data)

    async def update_tee_box(
        self, tee_box_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Update tee box details and holes.
        """
        return await self.service.update_tee_box(tee_box_id, data)

    async def get_tee_box_with_holes(
        self, tee_box_id: str
    ) -> Dict[str, Any]:
        """
        Get a tee box with all its holes.
        """
        return await self.service.get_tee_box_with_holes(tee_box_id)

    async def get_tee_boxes(self, filters: dict = None) -> Dict[str, Any]:
        """
        Get all tee boxes with optional filtering.
        """
        return await self.service.get_tee_boxes(filters)

    async def delete_tee_box(self, tee_box_id: str) -> Dict[str, Any]:
        """
        Delete a tee box and its holes.
        """
        return await self.service.delete_tee_box(tee_box_id)

    async def add_hole_to_tee_box(
        self, tee_box_id: str, hole_id: str, meters: int
    ) -> Dict[str, Any]:
        """
        Add a single hole to a tee box with meters.
        """
        return await self.service.add_hole_to_tee_box(tee_box_id, hole_id, meters)

    async def update_tee_box_hole(
        self, tee_box_id: str, hole_id: str, meters: int
    ) -> Dict[str, Any]:
        """
        Update meters for a specific hole in a tee box.
        """
        return await self.service.update_tee_box_hole(tee_box_id, hole_id, meters)

    async def remove_hole_from_tee_box(
        self, tee_box_id: str, hole_id: str
    ) -> Dict[str, Any]:
        """
        Remove a hole from a tee box.
        """
        return await self.service.remove_hole_from_tee_box(tee_box_id, hole_id)
