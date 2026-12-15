from typing import Any, Dict, List, Optional, Set

from oguild.logs import logger
from oguild.response import Error

from src import Database, database
from .repository import TeeBoxRepository


class TeeBoxService:
    def __init__(self, db: Database = database):
        self.db = db
        self.repository = TeeBoxRepository(db)

    async def _validate_holes_payload(
        self, holes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Validate holes payload and ensure all referenced holes exist.
        """
        if not holes:
            raise Error("At least one hole is required", 400)

        hole_ids = set()
        normalized_holes: List[Dict[str, Any]] = []

        for hole in holes:
            hole_id = hole.get("hole_id")
            if not hole_id:
                raise Error("Each hole must include a hole_id", 400)

            if hole_id in hole_ids:
                raise Error(f"Duplicate hole_id: {hole_id}", 400)
            hole_ids.add(hole_id)

            meters = hole.get("meters")
            if meters is None or meters <= 0:
                raise Error(
                    f"Hole {hole_id}: meters must be a positive integer", 400
                )

            normalized_holes.append(
                {
                    "hole_id": str(hole_id),
                    "meters": int(meters),
                }
            )

        # Validate referenced holes exist
        hole_ids_list = list(hole_ids)
        if hole_ids_list:
            existing_hole_ids = await self.repository.verify_holes_exist(hole_ids_list)
            missing_holes = set(hole_ids_list) - existing_hole_ids

            if missing_holes:
                raise Error(
                    f"Invalid hole_id(s): {', '.join(sorted(missing_holes))}",
                    400,
                )

        return normalized_holes

    async def create_tee_box(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create a new tee box with holes.
        """
        name = data.get("name")
        holes = data.get("holes", [])

        if not name:
            raise Error("Tee box name is required", 400)

        if not holes:
            raise Error("At least one hole is required", 400)

        normalized_holes = await self._validate_holes_payload(holes)

        async with self.db.transaction():
            tee_box_data = {
                "name": name,
                "color": data.get("color"),
                "is_default": data.get("is_default", False),
                "is_active": data.get("is_active", True),
            }

            result = await self.repository.create_data("tee_boxes", tee_box_data)

            if not result:
                raise Error("Failed to create tee box", 500)

            if isinstance(result, dict):
                tee_box_id = result.get("id")
            elif isinstance(result, list) and len(result) > 0:
                tee_box_id = result[0].get("id")
            else:
                raise Error("Failed to create tee box", 500)

            if not tee_box_id:
                raise Error("Failed to get tee box ID after creation", 500)

            # Create tee box holes
            holes_data = []
            for hole in normalized_holes:
                holes_data.append(
                    {
                        "tee_box_id": tee_box_id,
                        "hole_id": hole.get("hole_id"),
                        "meters": hole.get("meters"),
                    }
                )

            await self.repository.create_data("tee_box_holes", holes_data)

        return await self.get_tee_box_with_holes(tee_box_id)

    async def update_tee_box(
        self, tee_box_id: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Update tee box details and holes.
        """
        if not await self.repository.record_exists("tee_boxes", tee_box_id):
            raise Error("Tee box not found", 404)

        holes = data.pop("holes", None)
        data.pop("meters_total", None)

        async with self.db.transaction():
            if data:
                await self.repository.update_data("tee_boxes", tee_box_id, data)

            if holes is not None:
                await self.repository.clear_tee_box_holes(tee_box_id)

                normalized_holes = await self._validate_holes_payload(holes)

                holes_data = []
                for hole in normalized_holes:
                    holes_data.append(
                        {
                            "tee_box_id": tee_box_id,
                            "hole_id": hole.get("hole_id"),
                            "meters": hole.get("meters"),
                        }
                    )

                if holes_data:
                    await self.repository.create_data("tee_box_holes", holes_data)

        return await self.get_tee_box_with_holes(tee_box_id)

    async def get_tee_box_with_holes(self, tee_box_id: str) -> Dict[str, Any]:
        """
        Get a tee box with all its holes.
        """
        tee_box_data = await self.repository.get_data(
            "tee_boxes", filters={"id": tee_box_id}
        )
        if not tee_box_data:
            raise Error("Tee box not found", 404)

        holes_rows = await self.repository.fetch_tee_box_holes_sorted(tee_box_id)

        holes = []
        total_meters = 0
        for row in holes_rows:
            # Row already flat from repo query
            hole_data = {
                "id": row.get("id"),
                "hole_id": row.get("hole_id"),
                "hole_number": row.get("hole_number"),
                "hole_name": row.get("hole_name"),
                "par": row.get("par"),
                "stroke_index": row.get("stroke_index"),
                "meters": row.get("meters"),
            }
            holes.append(hole_data)
            total_meters += row.get("meters", 0)

        # Sort by hole number just in case DB sort wasn't enough or different criteria prefered
        holes.sort(key=lambda hole: hole.get("hole_number") or 0)

        tee_box_data["holes"] = holes
        tee_box_data["total_meters"] = total_meters

        return tee_box_data

    async def get_tee_boxes(self, filters: dict = None) -> Dict[str, Any]:
        """
        Get all tee boxes with optional filtering.
        """
        filters = filters or {}
        page = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 50))
        if page_size <= 0:
            page_size = 10
        if page <= 0:
            page = 1
        
        paginated = await self.repository.get_filtered_tee_boxes(filters, page, page_size)
        
        tee_boxes = []
        for row in paginated["data"]:
            tee_box_id = row["id"]
            tee_box_with_holes = await self.get_tee_box_with_holes(tee_box_id)
            tee_boxes.append(tee_box_with_holes)

        return {
            "data": tee_boxes,
            "meta": {
                "total": paginated["total"],
                "page": page,
                "page_size": page_size,
                "pages": (paginated["total"] + page_size - 1) // page_size if page_size > 0 else 0
            }
        }

    async def delete_tee_box(self, tee_box_id: str) -> Dict[str, Any]:
        """
        Delete a tee box and its holes.
        """
        if not await self.repository.record_exists("tee_boxes", tee_box_id):
            raise Error("Tee box not found", 404)

        usage_list = await self.repository.check_usage(tee_box_id)
        if usage_list:
            raise Error(
                f"Cannot delete tee box: it is being used by one or more {', '.join(usage_list)}",
                400,
            )

        await self.repository.delete_tee_box_cascade(tee_box_id)

        return {"id": tee_box_id, "status": "deleted"}

    async def add_hole_to_tee_box(
        self, tee_box_id: str, hole_id: str, meters: int
    ) -> Dict[str, Any]:
        """
        Add a single hole to a tee box with meters.
        """
        if not await self.repository.record_exists("tee_boxes", tee_box_id):
            raise Error("Tee box not found", 404)

        if not await self.repository.record_exists("holes", hole_id):
            raise Error("Hole not found", 404)

        existing_tee_box_hole = await self.repository.get_data(
            "tee_box_holes",
            filters={"tee_box_id": tee_box_id, "hole_id": hole_id},
        )
        # Simplify existence check
        exists = False
        if existing_tee_box_hole:
             if isinstance(existing_tee_box_hole, dict):
                 if existing_tee_box_hole.get("data"): exists = True
                 elif existing_tee_box_hole.get("id"): exists = True
             elif isinstance(existing_tee_box_hole, list) and len(existing_tee_box_hole) > 0:
                 exists = True
        
        if exists:
             raise Error("Hole already exists in this tee box", 400)

        if meters is None or meters <= 0:
            raise Error("meters must be a positive integer", 400)

        async with self.db.transaction():
            tee_box_hole_data = {
                "tee_box_id": tee_box_id,
                "hole_id": hole_id,
                "meters": int(meters),
            }
            await self.repository.create_data("tee_box_holes", tee_box_hole_data)

        return await self.get_tee_box_with_holes(tee_box_id)

    async def update_tee_box_hole(
        self, tee_box_id: str, hole_id: str, meters: int
    ) -> Dict[str, Any]:
        """
        Update meters for a specific hole in a tee box.
        """
        if not await self.repository.record_exists("tee_boxes", tee_box_id):
            raise Error("Tee box not found", 404)

        existing_tee_box_hole = await self.repository.get_data(
            "tee_box_holes",
            filters={"tee_box_id": tee_box_id, "hole_id": hole_id},
        )

        tee_box_hole_id = None
        if isinstance(existing_tee_box_hole, dict):
            if existing_tee_box_hole.get("data"):
                tee_box_hole_id = existing_tee_box_hole["data"][0].get("id")
            elif existing_tee_box_hole.get("id"):
                tee_box_hole_id = existing_tee_box_hole.get("id")
        elif isinstance(existing_tee_box_hole, list) and len(existing_tee_box_hole) > 0:
            tee_box_hole_id = existing_tee_box_hole[0].get("id")

        if not tee_box_hole_id:
            raise Error("Hole not found in this tee box", 404)

        if meters is None or meters <= 0:
            raise Error("meters must be a positive integer", 400)

        async with self.db.transaction():
            await self.repository.update_data(
                "tee_box_holes", tee_box_hole_id, {"meters": int(meters)}
            )

        return await self.get_tee_box_with_holes(tee_box_id)

    async def remove_hole_from_tee_box(
        self, tee_box_id: str, hole_id: str
    ) -> Dict[str, Any]:
        """
        Remove a hole from a tee box.
        """
        if not await self.repository.record_exists("tee_boxes", tee_box_id):
            raise Error("Tee box not found", 404)

        existing_tee_box_hole = await self.repository.get_data(
            "tee_box_holes",
            filters={"tee_box_id": tee_box_id, "hole_id": hole_id},
        )

        tee_box_hole_id = None
        if isinstance(existing_tee_box_hole, dict):
            if existing_tee_box_hole.get("data"):
                tee_box_hole_id = existing_tee_box_hole["data"][0].get("id")
            elif existing_tee_box_hole.get("id"):
                tee_box_hole_id = existing_tee_box_hole.get("id")
        elif isinstance(existing_tee_box_hole, list) and len(existing_tee_box_hole) > 0:
            tee_box_hole_id = existing_tee_box_hole[0].get("id")

        if not tee_box_hole_id:
            raise Error("Hole not found in this tee box", 404)

        async with self.db.transaction():
             # Delete by ID for safety, assuming helper in repo or raw sql in repo
             # Or use create_data / update_data ... but BaseManager doesn't have delete_data commonly exposed generically in this snippet?
             # Scorecard repo used create_data/update_data and raw commit for delete.
             # Service should call repo methods for delete.
             # Let's add a generic delete helper or usage specific one in Repo.
             # I added delete_tee_box_cascade in repo, but not single hole delete.
             # I should update repo to include `delete_tee_box_hole`.
             # Since I can't update repo right now without another step, let's use db.commit directly here? 
             # No, service shouldn't use db directly if possible.
             # I will modify repo later if needed? Or just use db.commit for now as it's accessible.
             # Wait, I am in Service, I have self.db.
             await self.db.commit(
                "DELETE FROM tee_box_holes WHERE id = $1",
                (tee_box_hole_id,),
            )

        return await self.get_tee_box_with_holes(tee_box_id)
