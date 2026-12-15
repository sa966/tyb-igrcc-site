from typing import Any, Dict, List, Optional, Set

from src import Database
from src.core.manager import BaseManager


class ScorecardRepository(BaseManager):
    """
    Handles database operations for Scorecards, ScorecardHoles, and TeeBoxes.
    """

    def __init__(self, db: Database):
        super().__init__(db)

    async def fetch_scorecard_holes(
        self, scorecard_id: str
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                sh.id,
                sh.scorecard_id,
                sh.hole_id,
                h.hole_number,
                h.par,
                h.stroke_index
            FROM scorecard_holes sh
            JOIN holes h ON h.id = sh.hole_id
            WHERE sh.scorecard_id = $1
            ORDER BY h.hole_number
        """
        rows = await self.db.select(query, (scorecard_id,))
        return [dict(row) for row in (rows or [])]

    async def fetch_scorecard_tee_boxes_with_details(
        self, scorecard_id: str
    ) -> List[Dict[str, Any]]:
        query = """
            SELECT 
                shtb.scorecard_hole_id,
                shtb.tee_box_id,
                tb.name AS tee_box_name,
                tb.color,
                tb.is_default,
                tbh.meters
            FROM scorecard_hole_tee_boxes shtb
            JOIN scorecard_holes sh ON sh.id = shtb.scorecard_hole_id
            JOIN tee_boxes tb ON tb.id = shtb.tee_box_id
            LEFT JOIN tee_box_holes tbh 
                ON tbh.tee_box_id = shtb.tee_box_id 
                AND tbh.hole_id = sh.hole_id
            WHERE sh.scorecard_id = $1
        """
        rows = await self.db.select(query, (scorecard_id,))
        return [dict(row) for row in (rows or [])]

    async def verify_holes_exist(self, hole_ids: List[str]) -> Set[str]:
        """
        Returns a set of existing hole IDs from the provided list.
        """
        if not hole_ids:
            return set()
        
        query = """
            SELECT id
            FROM holes
            WHERE id = ANY($1::uuid[])
        """
        rows = await self.db.select(query, (hole_ids,))
        return {str(row["id"]) for row in (rows or [])}

    async def verify_tee_boxes_exist(self, tee_box_ids: List[str]) -> Set[str]:
        """
        Returns a set of existing tee box IDs from the provided list.
        """
        if not tee_box_ids:
            return set()

        query = """
            SELECT id FROM tee_boxes WHERE id = ANY($1::uuid[])
        """
        rows = await self.db.select(query, (tee_box_ids,))
        return {str(row["id"]) for row in (rows or [])}

    async def check_rounds_using_scorecard(self, scorecard_id: str) -> bool:
        """
        Check if any rounds are using this scorecard.
        """
        rounds = await self.get_data(
            "rounds", filters={"scorecard_id": scorecard_id}
        )
        if rounds and isinstance(rounds, dict):
             if rounds.get("data"):
                 return True
        return False

    async def get_filtered_scorecards(
        self, filters: Dict[str, Any], page: int, page_size: int
    ) -> Dict[str, Any]:
        """
        Fetch paginated scorecards with filtering.
        """
        offset = (page - 1) * page_size
        
        base_query = "SELECT * FROM scorecards WHERE 1=1"
        params = []
        param_idx = 1

        allowed_filters = {
            "hole_type": "hole_type",
            "is_active": "is_active",
            "is_default": "is_default",
        }

        for key, value in filters.items():
            if key in allowed_filters:
                base_query += f" AND {allowed_filters[key]} = ${param_idx}"
                params.append(value)
                param_idx += 1

        count_query = f"SELECT COUNT(*) as total FROM ({base_query}) as filtered_scorecards"
        count_result = await self.db.select(count_query, tuple(params))
        total = count_result[0]["total"] if count_result else 0

        query = f"""
            {base_query}
            ORDER BY is_default DESC, created_at DESC
            LIMIT ${param_idx} OFFSET ${param_idx + 1}
        """
        params.extend([page_size, offset])

        scorecards_result = await self.db.select(query, tuple(params))
        
        return {
            "data": [dict(row) for row in scorecards_result],
            "total": total
        }

    async def delete_scorecard_cascade(self, scorecard_id: str) -> None:
        """
        Delete scorecard holes and the scorecard itself in a transaction.
        """
        async with self.db.transaction():
             await self.db.commit(
                "DELETE FROM scorecard_holes WHERE scorecard_id = $1",
                (scorecard_id,),
            )
             await self.db.commit(
                "DELETE FROM scorecards WHERE id = $1", (scorecard_id,)
            )

    async def clear_scorecard_holes(self, scorecard_id: str) -> None:
         await self.db.commit(
            "DELETE FROM scorecard_holes WHERE scorecard_id = $1",
            (scorecard_id,),
        )
