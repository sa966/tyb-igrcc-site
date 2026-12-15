from typing import Any, Dict, List, Optional, Set

from src import Database
from src.core.manager import BaseManager


class TeeBoxRepository(BaseManager):
    """
    Handles database operations for TeeBoxes and TeeBoxHoles.
    """

    def __init__(self, db: Database):
        super().__init__(db)

    async def fetch_tee_box_holes_sorted(
        self, tee_box_id: str
    ) -> List[Dict[str, Any]]:
        """
        Fetch tee box holes with hole details, sorted by updated_at (as per original logic, 
        though usually standard is hole number). Original used sort_by="updated_at".
        We will stick to original behavior but we might want to ensure we get hole details.
        Original code calls get_data on "tee_box_holes" which presumably joins "holes" if 
        relationships are set up in BaseManager or if it does a separate fetch. 
        Looking at original manager:
        holes_response = await self.get_data("tee_box_holes", filters={...})
        row.get("hole") or {} -> implies automatic relationship fetching in BaseManager or simply not shown in snippet.
        
        Let's write a explicit join query to be safe and robust, mimicking the data needed.
        """
        query = """
            SELECT 
                tbh.id,
                tbh.tee_box_id,
                tbh.hole_id,
                tbh.meters,
                h.hole_number,
                h.name as hole_name,
                h.par,
                h.stroke_index
            FROM tee_box_holes tbh
            LEFT JOIN holes h ON h.id = tbh.hole_id
            WHERE tbh.tee_box_id = $1
            ORDER BY tbh.updated_at ASC
        """
        rows = await self.db.select(query, (tee_box_id,))
        return [dict(row) for row in (rows or [])]

    async def verify_holes_exist(self, hole_ids: List[str]) -> Set[str]:
        if not hole_ids:
            return set()
        query = """
            SELECT id FROM holes WHERE id = ANY($1::uuid[])
        """
        rows = await self.db.select(query, (hole_ids,))
        return {str(row["id"]) for row in (rows or [])}

    async def check_usage(self, tee_box_id: str) -> List[str]:
        """
        Check if tee box is used in rounds, scores, or scorecards.
        Returns a list of usage descriptions if any found.
        """
        usages = []
        
        # Check round_participants
        rp_query = "SELECT 1 FROM round_participants WHERE tee_box_id = $1 LIMIT 1"
        if await self.db.select(rp_query, (tee_box_id,)):
            usages.append("round participants")

        # Check round_scores
        rs_query = "SELECT 1 FROM round_scores WHERE tee_box_id = $1 LIMIT 1"
        if await self.db.select(rs_query, (tee_box_id,)):
            usages.append("round scores")

        # Check scorecards
        sc_query = "SELECT 1 FROM scorecard_hole_tee_boxes WHERE tee_box_id = $1 LIMIT 1"
        if await self.db.select(sc_query, (tee_box_id,)):
             usages.append("scorecards")
             
        return usages

    async def get_filtered_tee_boxes(
        self, filters: Dict[str, Any], page: int, page_size: int
    ) -> Dict[str, Any]:
        offset = (page - 1) * page_size
        
        base_query = "SELECT * FROM tee_boxes WHERE 1=1"
        params = []
        param_idx = 1

        allowed_filters = {
            "is_active": "is_active",
            "is_default": "is_default",
        }

        for key, value in filters.items():
            if key in allowed_filters:
                base_query += f" AND {allowed_filters[key]} = ${param_idx}"
                params.append(value)
                param_idx += 1

        count_query = f"SELECT COUNT(*) as total FROM ({base_query}) as filtered_tee_boxes"
        count_result = await self.db.select(count_query, tuple(params))
        total = count_result[0]["total"] if count_result else 0

        query = f"""
            {base_query}
            ORDER BY is_default DESC, name ASC
            LIMIT ${param_idx} OFFSET ${param_idx + 1}
        """
        params.extend([page_size, offset])
        
        rows = await self.db.select(query, tuple(params))
        return {
            "data": [dict(row) for row in (rows or [])],
            "total": total
        }

    async def delete_tee_box_cascade(self, tee_box_id: str) -> None:
        async with self.db.transaction():
            await self.db.commit(
                "DELETE FROM tee_box_holes WHERE tee_box_id = $1",
                (tee_box_id,),
            )
            await self.db.commit(
                "DELETE FROM tee_boxes WHERE id = $1", (tee_box_id,)
            )

    async def clear_tee_box_holes(self, tee_box_id: str) -> None:
        await self.db.commit(
            "DELETE FROM tee_box_holes WHERE tee_box_id = $1",
            (tee_box_id,),
        )
