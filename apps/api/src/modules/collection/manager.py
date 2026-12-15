from typing import Any, Dict, List

from src import Database, database
from src.core.manager import BaseManager
from .repository import CollectionRepository
from .service import CollectionService


class CollectionManager(BaseManager):

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.repository = CollectionRepository(db)
        self.service = CollectionService(db)

    async def get_collections(self) -> List[Dict[str, Any]]:
        """
        Fetch all table names (collections) in the database.
        """
        return await self.service.get_collections()
