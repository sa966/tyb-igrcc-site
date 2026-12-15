from typing import Any, Dict, List

from src import Database, database
from .repository import CollectionRepository


class CollectionService:
    def __init__(self, db: Database = database):
        self.repository = CollectionRepository(db)

    async def get_collections(self) -> List[Dict[str, Any]]:
        """
        Fetch all table names (collections) in the database.
        """
        return await self.repository.get_collections()
