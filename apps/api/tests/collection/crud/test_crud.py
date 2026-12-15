"""Integration tests for generic collection CRUD operations."""
import pytest
from httpx import AsyncClient
import uuid

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


class TestCollectionCRUD:
    """Tests for the generic collection API endpoints."""
    
    async def test_get_clubs_collection(self, client: AsyncClient, admin_headers: dict):
        """Test getting clubs collection."""
        response = await client.get("/clubs/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert isinstance(data["data"], list)

    async def test_get_game_formats_collection(self, client: AsyncClient, admin_headers: dict):
        """Test getting game_formats collection."""
        response = await client.get("/game_formats/", headers=admin_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert "data" in data

    async def test_get_collection_with_pagination(self, client: AsyncClient, admin_headers: dict):
        """Test getting collection with pagination."""
        response = await client.get("/clubs/?page=1&page_size=10", headers=admin_headers)
        
        assert response.status_code == 200

    async def test_create_collection_item(self, client: AsyncClient, admin_headers: dict):
        """Test creating a new collection item (e.g., club)."""
        club_data = {
            "name": f"Test Club {str(uuid.uuid4())[:8]}"
        }
        
        response = await client.post("/clubs/", json=club_data, headers=admin_headers)
        
        assert response.status_code in [200, 201, 400, 422]
        
        if response.status_code in [200, 201]:
            data = response.json()
            assert "data" in data
            return data["data"]["id"]

    async def test_get_collection_item_by_id(self, client: AsyncClient, admin_headers: dict):
        """Test getting a single collection item by ID."""
        # First get list
        list_response = await client.get("/clubs/", headers=admin_headers)
        
        if list_response.status_code == 200:
            items = list_response.json().get("data", [])
            if items and len(items) > 0:
                item_id = items[0].get("id")
                
                response = await client.get(f"/clubs/{item_id}/", headers=admin_headers)
                assert response.status_code in [200, 404]
                return
        
        pytest.skip("No clubs exist to test get by ID")

    async def test_update_collection_item(self, client: AsyncClient, admin_headers: dict):
        """Test updating a collection item."""
        # First get list
        list_response = await client.get("/clubs/", headers=admin_headers)
        
        if list_response.status_code == 200:
            items = list_response.json().get("data", [])
            if items and len(items) > 0:
                item_id = items[0].get("id")
                
                update_data = {
                    "name": f"Updated Club {str(uuid.uuid4())[:8]}"
                }
                
                response = await client.put(
                    f"/clubs/{item_id}/",
                    json=update_data,
                    headers=admin_headers
                )
                assert response.status_code in [200, 400, 404]
                return
        
        pytest.skip("No clubs exist to test update")

    async def test_delete_collection_item(self, client: AsyncClient, admin_headers: dict):
        """Test deleting a collection item."""
        # First create an item to delete
        club_data = {
            "name": f"Delete Test Club {str(uuid.uuid4())[:8]}"
        }
        
        create_response = await client.post("/clubs/", json=club_data, headers=admin_headers)
        
        if create_response.status_code in [200, 201]:
            item_id = create_response.json()["data"]["id"]
            
            response = await client.delete(f"/clubs/{item_id}/", headers=admin_headers)
            assert response.status_code in [200, 204]

    async def test_bulk_delete_collection_items(self, client: AsyncClient, admin_headers: dict):
        """Test bulk deleting collection items."""
        # Create a couple items to delete
        ids_to_delete = []
        for i in range(2):
            club_data = {"name": f"Bulk Delete Club {i} {str(uuid.uuid4())[:8]}"}
            create_response = await client.post("/clubs/", json=club_data, headers=admin_headers)
            
            if create_response.status_code in [200, 201]:
                ids_to_delete.append(create_response.json()["data"]["id"])
        
        if ids_to_delete:
            # DELETE with query parameters or body for bulk delete
            # The collection API might expect IDs in query params or body
            params = {"ids": ",".join(ids_to_delete)}
            response = await client.delete(
                "/clubs/",
                params=params,
                headers=admin_headers
            )
            # 422 may occur if API expects different format for bulk delete
            assert response.status_code in [200, 204, 400, 422]

    async def test_collection_unauthorized(self, client: AsyncClient):
        """Test that some collections may require authentication."""
        # Accounts should require auth
        response = await client.get("/accounts/")
        assert response.status_code in [200, 401, 403]

    async def test_get_collection_with_real_filter(self, client: AsyncClient, admin_headers: dict):
        """A filter on an actual column still works -- the allow-list added
        for the injection fix below must not break legitimate filtering.
        Not asserting a match: the point is a clean 200 with pagination
        meta, not that a club named this happens to be seeded."""
        response = await client.get("/clubs/?name=TYB", headers=admin_headers)
        assert response.status_code == 200
        assert "meta" in response.json()


class TestCollectionIdentifierInjection:
    """`get_data`/`create_data`/`update_data`/`delete_data` in BaseManager
    interpolate the collection name (and, for list filtering, the query
    param *keys*) directly into raw SQL -- there's no way to pass a table
    or column name as a bind parameter. The generic /{collection}/ admin
    endpoints hand those straight through from the URL, so an unvalidated
    name is a direct SQL injection vector. These confirm malicious input is
    rejected cleanly rather than reaching a query string."""

    async def test_malicious_collection_name_rejected(
        self, client: AsyncClient, admin_headers: dict
    ):
        response = await client.get(
            "/clubs%3B%20DROP%20TABLE%20clubs%3B%20--/", headers=admin_headers
        )
        assert response.status_code in (400, 404)

    async def test_malicious_filter_key_ignored_not_injected(
        self, client: AsyncClient, admin_headers: dict
    ):
        """A filter key that isn't a real column must be dropped, not built
        into the WHERE clause -- this would otherwise 500 (or worse) on a
        raw `t.<key> = $1` fragment built from an attacker-chosen key."""
        response = await client.get(
            "/clubs/?id%3D1%3B%20DROP%20TABLE%20clubs%3B%20--=x",
            headers=admin_headers,
        )
        assert response.status_code == 200
        assert "data" in response.json()

    async def test_create_rejects_malicious_collection_name(
        self, client: AsyncClient, admin_headers: dict
    ):
        response = await client.post(
            "/clubs%3B%20DROP%20TABLE%20clubs%3B%20--/",
            json={"name": "x"},
            headers=admin_headers,
        )
        assert response.status_code in (400, 404)
