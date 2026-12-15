from typing import Any, Dict, Optional

from src import Database, database
from src.core.manager import BaseManager
from .service import DashboardService


class DashboardManager(BaseManager):
    """
    Provides aggregated analytics data for the admin dashboard.
    Refactored to delegate to DashboardService.
    """

    def __init__(self, db: Database = database):
        super().__init__(db)
        self.service = DashboardService(db)

    async def get_dashboard_data(
        self, options: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Fetch aggregated dashboard data across multiple analytics views.
        Delegates to DashboardService.
        """
        return await self.service.get_dashboard_data(options)

    async def get_round_scores(
        self, round_id: str, roles: Optional[list[str]] = None
    ) -> Dict[str, Any]:
        """
        Public helper to expose round standings in camelCase for API consumers.
        Delegates to DashboardService.
        """
        return await self.service.get_round_scores(round_id, roles=roles)

    async def get_app_usage(self, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return await self.service.get_app_usage(options)

    async def export_app_usage(self, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return await self.service.export_app_usage(options)
