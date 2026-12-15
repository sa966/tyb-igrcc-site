from typing import Any, Dict, List

from src import Database
from src.core.manager import BaseManager


class CollectionRepository(BaseManager):
    def __init__(self, db: Database):
        super().__init__(db)

    async def get_collections(self) -> List[Dict[str, Any]]:
        """
        Fetch all table names (collections) in the database.
        """
        excluded_tables = {
            "databasechangelog",
            "databasechangeloglock",
            "roles",
            "accounts",
        }

        excluded_tables_str = ", ".join(
            f"'{table}'" for table in excluded_tables
        )

        query = f"""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_name NOT IN ({excluded_tables_str});
        """

        return await self.db.select(query)
