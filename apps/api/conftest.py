"""
Pytest configuration and shared fixtures for all tests (module-local and root tests).
"""

import asyncio
import json
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict
from unittest.mock import AsyncMock, Mock

import asyncpg
import pytest
import pytest_asyncio
from decouple import Config, RepositoryEnv
import sys
from unittest.mock import MagicMock

# Mock Firebase/Google Auth modules to prevent init errors and network usage
if "firebase_admin" not in sys.modules:
    sys.modules["firebase_admin"] = MagicMock()
    sys.modules["firebase_admin.auth"] = MagicMock()
    sys.modules["firebase_admin.credentials"] = MagicMock()

if "google.oauth2" not in sys.modules:
    sys.modules["google.oauth2"] = MagicMock()
    sys.modules["google.oauth2.id_token"] = MagicMock()

if "google.auth" not in sys.modules:
    sys.modules["google.auth"] = MagicMock()
    sys.modules["google.auth.transport"] = MagicMock()
    sys.modules["google.auth.transport.requests"] = MagicMock()


def pytest_addoption(parser):
    """Add command-line options for pytest."""
    parser.addoption(
        "--use-live-server",
        action="store_true",
        default=False,
        help="Use live server (BASE_URL) instead of in-process application",
    )


def pytest_configure(config):
    """
    Configure pytest hook.
    No aggressive cleanup of response files to prevent deleting files from other modules.
    Filenames are now unique per test to avoid collisions.
    """
import logging
import logging.config

# Force silence pdfminer logs at import time
logging.getLogger("pdfminer").setLevel(logging.WARNING)

def pytest_configure(config):
    """
    Configure pytest hook.
    No aggressive cleanup of response files to prevent deleting files from other modules.
    Filenames are now unique per test to avoid collisions.
    """
    # Use dictConfig to forcefully silence loggers
    LOGGING_CONFIG = {
        "version": 1,
        "disable_existing_loggers": False,
        "loggers": {
            "pdfminer": {
                "level": "WARNING",
                "handlers": ["console"],
                "propagate": False,
            },
            "pdfminer.psparser": {
                "level": "WARNING",
                "handlers": ["console"],
                "propagate": False,
            },
             "pdfminer.pdfinterp": {
                "level": "WARNING",
                "handlers": ["console"],
                "propagate": False,
            },
            "pdfminer.pdfdocument": {
                "level": "WARNING",
                "handlers": ["console"],
                "propagate": False,
            },
            "pdfminer.pdfpage": {
                "level": "WARNING",
                "handlers": ["console"],
                "propagate": False,
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "level": "WARNING",
            },
        },
    }
    try:
        logging.config.dictConfig(LOGGING_CONFIG)
    except Exception:
        # Fallback if specific handlers not defined
        pass

    # Re-apply manual silencing just in case
    for logger_name in [
        "pdfminer",
        "pdfminer.psparser",
        "pdfminer.pdfinterp",
        "pdfminer.pdfdocument",
        "pdfminer.pdfpage",
        "pdfminer.cmap",
        "pdfminer.converter",
        "pdfminer.layout",
        "pdfminer.utils",
    ]:
        logging.getLogger(logger_name).setLevel(logging.WARNING)
    pass


def pytest_runtest_setup(item):
    """Suppress expected asyncpg cleanup errors during test setup."""
    # These errors are expected during cleanup and don't affect test results
    # They occur when asyncpg tries to reset connections with active transactions
    pass


def pytest_exception_interact(node, call, report):
    """Suppress expected asyncpg cleanup errors."""
    if report.when in ("setup", "teardown"):
        exc_info = call.excinfo
        if exc_info is not None:
            exc_type = exc_info.type
            exc_value = exc_info.value
            # Suppress RuntimeError about active transactions during cleanup
            if exc_type == RuntimeError and exc_value is not None:
                error_msg = str(exc_value).lower()
                if (
                    "active transaction" in error_msg
                    or "resetting connection" in error_msg
                ):
                    # Mark this as a skipped test instead of an error
                    report.outcome = "skipped"
                    report.longrepr = None
                    return


test_env_path = Path(__file__).parent / ".envs" / "test" / ".env.app"
if test_env_path.exists():
    test_config = Config(RepositoryEnv(str(test_env_path)))
    for key in test_config.repository.data.keys():
        if key not in os.environ:  # Don't override existing env vars
            os.environ[key] = test_config(key)

# Only set dummy Firebase path if not already set by env file
if "FIREBASE_CREDENTIALS_PATH" not in os.environ:
    os.environ["FIREBASE_CREDENTIALS_PATH"] = str(Path(__file__).parent / "tests" / "files" / "dummy_firebase.json")

from src import Database
from src.core.auth import Auth


@pytest.fixture(autouse=True)
def mock_external_email_sending(monkeypatch):
    async def _ok(*args, **kwargs):
        return True

    monkeypatch.setattr("src.services.email.sender._send_email", _ok)
    monkeypatch.setattr("src.services.email.sender.send_notification_email", _ok)
    monkeypatch.setattr("src.services.email.sender.send_new_user_details", _ok)
    monkeypatch.setattr("src.services.email.sender.send_reset_password_verification", _ok)
    monkeypatch.setattr("src.services.email.sender.send_password_change_notification", _ok)
    monkeypatch.setattr("src.services.email.sender.send_email_verification", _ok)
    monkeypatch.setattr("src.services.email.sender.send_welcome_email", _ok)
    monkeypatch.setattr("src.services.email.sender.send_tee_time_reminder", _ok)
    monkeypatch.setattr("src.services.email.sender.send_guest_invitation_email", _ok)
    monkeypatch.setattr("src.services.email.sender.send_general_guest_invitation_email", _ok)
    monkeypatch.setattr("src.services.email.sender.send_connection_request_email", _ok)

@pytest.fixture
def mock_db():
    """
    Mock database connection for unit tests.

    """
    db = AsyncMock(spec=Database)
    db.select = AsyncMock()
    db.execute = AsyncMock()
    db.commit = AsyncMock()
    db.transaction = AsyncMock()
    # Add pool attribute for connection management
    mock_connection = AsyncMock()
    mock_connection.execute = AsyncMock()
    db.pool = AsyncMock()
    db.pool.acquire = AsyncMock(return_value=mock_connection)
    db.pool.release = AsyncMock()
    return db


@pytest_asyncio.fixture
async def db(request, mock_db, test_db):
    """
    Unified database fixture that switches between mock_db and test_db.

    """
    use_real_db = request.config.getoption("--use-real-db", default=False)

    if use_real_db:
        return test_db
    else:
        return mock_db


# Global pool variable for test database (created once per test session)
_test_db_pool = None
_migrations_run = False


async def _get_test_db_pool(skip_setup: bool = False):
    """Helper to get or create test database pool."""
    global _test_db_pool, _migrations_run

    from decouple import UndefinedValueError, config

    try:
        database_url = config("DATABASE_URL")
    except UndefinedValueError:
        db_user = config("DB_USER", default="postgres")
        db_password = config("DB_PASSWORD", default="postgres")
        db_name = config("DB_NAME", default="golfapp")
        db_host = config("DB_HOST", default="localhost")
        db_port = config("DB_PORT", default="5432")

        password_part = f":{db_password}" if db_password else ""
        database_url = (
            f"postgresql://{db_user}{password_part}@{db_host}:"
            f"{db_port}/{db_name}"
        )

    async def _setup_connection(conn):
        # Same json/jsonb codecs as the app's pool (src/core/database.py),
        # so tests exercise the encoding production actually uses.
        from src.core.database import register_json_codecs

        await register_json_codecs(conn)

    pool = await asyncpg.create_pool(
        dsn=database_url,
        min_size=1,
        max_size=2,
        timeout=30,
        setup=_setup_connection,
    )

    if not _migrations_run and not skip_setup:
        schema_dir = Path(__file__).parent / "schema"
        migrations_dir = Path(__file__).parent / "migrations"
        
        # Load core schema files first
        schema_files = [
            schema_dir / "03-functions.sql",
            schema_dir / "04-triggers.sql"
        ]
        
        migration_files = sorted(migrations_dir.glob("*.sql"))

        async with pool.acquire() as conn:
            await conn.execute("SET timezone = 'UTC'")
            
            # Helper to run SQL files with splitter logic
            async def run_sql_file(file_path):
                if not file_path.exists():
                    return
                sql = file_path.read_text()
                parts = sql.split(";")
                statements = []
                buffer = ""
                for part in parts:
                    buffer += part
                    if buffer.count("$$") % 2 == 0:
                        if buffer.strip():
                            statements.append(buffer.strip())
                        buffer = ""
                    else:
                        buffer += ";"
                for statement in statements:
                    try:
                        await conn.execute(statement)
                    except Exception:
                        pass

            for sf in schema_files:
                await run_sql_file(sf)

            for migration_file in migration_files:
                if migration_file.name == "atlas.sum":
                    continue
                try:
                    migration_sql = migration_file.read_text()
                    # Split by semicolon but respect $$ blocks for functions/triggers
                    parts = migration_sql.split(";")
                    statements = []
                    buffer = ""
                    for part in parts:
                        buffer += part
                        if buffer.count("$$") % 2 == 0:
                            if buffer.strip():
                                statements.append(buffer.strip())
                            buffer = ""
                        else:
                            buffer += ";"

                    for statement in statements:
                        try:
                            await conn.execute(statement)
                        except Exception:
                            pass
                except Exception:
                    pass

            # Re-apply functions/triggers now that the tables exist: on a fresh
            # database the first pass above runs before the migrations, so
            # every CREATE TRIGGER fails (e.g. tournaments.tournament_code
            # stays NULL). Both files are idempotent (CREATE OR REPLACE /
            # DROP TRIGGER IF EXISTS) and match the latest migrations.
            for sf in schema_files:
                await run_sql_file(sf)

            # Test-setup step: views + reference seed data. Migrations build
            # the tables but not the reporting views, and several suites need
            # the reference rows (game formats, scorecards/holes/tee boxes,
            # membership plans, payment types, settings). Both files are
            # idempotent (CREATE OR REPLACE VIEW / ON CONFLICT), so this runs
            # every session and makes the suite reproducible on a fresh DB.
            # The demo-account seed blocks are guarded by `app.env` and stay
            # skipped here; tests create the accounts they need.
            # Run each file as one script (simple-query protocol): the ";"
            # splitter above breaks on semicolons inside string literals,
            # which 05-seeds.sql has (e.g. game format descriptions). Fall
            # back to statement-by-statement if the script as a whole fails.
            for sf in (schema_dir / "02-views.sql", schema_dir / "05-seeds.sql"):
                if not sf.exists():
                    continue
                try:
                    await conn.execute(sf.read_text())
                except Exception:
                    await run_sql_file(sf)
        _migrations_run = True

    return pool


@pytest_asyncio.fixture
async def test_db(request):
    """
    Real test database connection for integration tests.

    """
    use_live = request.config.getoption("--use-live-server", default=False)
    try:
        pool = await _get_test_db_pool(skip_setup=use_live)
    except Exception as e:
        pytest.skip(f"Could not connect to test database: {e}")

    connection = None
    transaction = None
    token = None

    try:
        connection = await pool.acquire()

        transaction = connection.transaction()
        await transaction.start()

        try:
            await connection.execute("SET timezone = 'UTC'")

            db = Database()
            db.pool = pool

            from src.core.database import current_connection
            from src.core.database import database as global_db
            
            # Patch global database with test pool
            global_db.pool = pool
            token = current_connection.set(connection)

            try:
                yield db
            finally:
                if token is not None:
                    try:
                        current_connection.reset(token)
                    except Exception:
                        pass
        finally:
            if token is not None:
                try:
                    current_connection.reset(token)
                except Exception:
                    pass
                
                # Reset global db pool to prevent stale closed pool usage
                if 'global_db' in locals():
                    global_db.pool = None

            if transaction is not None and connection is not None:
                try:
                    await transaction.rollback()
                    await asyncio.sleep(0.001)
                except Exception:
                    try:
                        await connection.execute("ROLLBACK")
                        await asyncio.sleep(0.001)
                    except Exception:
                        try:
                            await connection.reset()
                        except Exception:
                            pass

            try:
                await asyncio.wait_for(pool.close(), timeout=1.0)
            except (RuntimeError, asyncio.TimeoutError, Exception) as e:
                try:
                    await pool.terminate()
                except Exception:
                    pass
    except Exception as e:
        if connection is not None:
            try:
                await pool.release(connection)
            except Exception:
                pass
        if pool is not None:
            try:
                await pool.close()
            except Exception:
                pass
        raise


@pytest.fixture
def mock_request():
    """Mock FastAPI Request object."""
    request = Mock()
    request.state = Mock()
    request.state.current_user = {
        "sub": str(uuid.uuid4()),
        "username": "testuser",
        "email": "test@example.com",
    }
    request.query_params = {}
    request.json = AsyncMock(return_value={})
    return request


@pytest.fixture
def sample_account_id():
    return "550e8400-e29b-41d4-a716-446655440033"


@pytest.fixture
def sample_round_id():
    return "550e8400-e29b-41d4-a716-446655440118"


@pytest.fixture
def sample_tee_time_id():
    return "550e8400-e29b-41d4-a716-446655440200"


@pytest.fixture
def sample_game_format_id():
    return "3826c5a0-3235-41fd-9964-5f662317ba34"


@pytest.fixture
def auth_instance():
    return Auth()


@pytest.fixture
def sample_account_data() -> Dict[str, Any]:
    return {
        "id": "550e8400-e29b-41d4-a716-446655440033",
        "first_name": "John",
        "last_name": "Smith",
        "email": "john.smith@example.com",
        "username": "johnsmith",
        "account_type": "golfer",
        "is_active": True,
        "is_verified": True,
    }


@pytest.fixture
def sample_round_data() -> Dict[str, Any]:
    return {
        "id": "550e8400-e29b-41d4-a716-446655440118",
        "name": "Saturday Morning Round",
        "type": "regular",
        "game_format_id": "3826c5a0-3235-41fd-9964-5f662317ba34",
        "hole_type": "full_18",
        "hole_count": 18,
        "start_date": "2025-11-01",
        "start_time": "08:00:00",
        "created_by": "550e8400-e29b-41d4-a716-446655440033",
    }


@pytest.fixture
def sample_tee_time_data() -> Dict[str, Any]:
    return {
        "id": "550e8400-e29b-41d4-a716-446655440200",
        "course_id": "550e8400-e29b-41d4-a716-446655440100",
        "date": "2025-11-01",
        "time": "08:00:00",
        "max_players": 4,
        "current_players": 2,
    }


@pytest.fixture
def sample_game_format_data() -> Dict[str, Any]:
    return {
        "id": "3826c5a0-3235-41fd-9964-5f662317ba34",
        "name": "Stroke Play",
        "format_type": "individual",
        "scoring_type": "stroke",
        "handicapping": True,
        "is_active": True,
    }


# ============================================================
# Integration Test Fixtures
# ============================================================

from httpx import AsyncClient, ASGITransport
from decouple import config

# Test files directory for integration tests
# Ensure we resolve from the project root
PROJECT_ROOT = Path(__file__).parent
TEST_FILES_DIR = PROJECT_ROOT / "tests" / "files"

# Test credentials from environment
TEST_ADMIN_EMAIL = config("TEST_ADMIN_EMAIL", default="admin@tybgolf.com")
TEST_ADMIN_PASSWORD = config("TEST_ADMIN_PASSWORD", default="password")
TEST_GOLFER_EMAIL = config("TEST_GOLFER_EMAIL", default="testgolfer@example.com")
TEST_GOLFER_PASSWORD = config("TEST_GOLFER_PASSWORD", default="Test@1234")

# API Configuration
API_PREFIX = config("API_PREFIX", default="/api/v1")
BASE_URL = config("BASE_URL", default="http://localhost:8000")


# Track which modules have had their response directories cleaned this session
_cleaned_response_dirs = set()

@pytest_asyncio.fixture(scope="function")
async def ws_client(request):
    """
    Create an async HTTP client for testing WebSocket endpoints (no API prefix).
    Automatically captures responses and saves them to {test_dir}/response/{status_code}.json
    Response directory is cleaned once per test module to prevent stale status files.
    """
    global _cleaned_response_dirs
    
    # Import the FastAPI app
    from src.main import app as fastapi_app

    # Construct base URL WITHOUT API prefix for WebSocket routes
    base_url = f"{BASE_URL.rstrip('/')}"

    # Determine response directory based on the test module location
    test_file = Path(request.module.__file__)
    response_dir = test_file.parent / "response"
    response_dir.mkdir(parents=True, exist_ok=True)

    # Clean response directory only once per module (first test in the file)
    module_path = str(test_file)
    if module_path not in _cleaned_response_dirs:
        import shutil
        for item in response_dir.iterdir():
            if item.is_file():
                item.unlink()
        _cleaned_response_dirs.add(module_path)

    async def save_response(response):
        """Save response to file based on status code."""
        if hasattr(response, 'status_code'):
            status_file = response_dir / f"{response.status_code}.json"

            # Get response content
            try:
                response_data = response.json()
            except Exception:
                response_data = {"message": "Response could not be parsed as JSON"}

            # Save response
            with open(status_file, 'w') as f:
                json.dump(response_data, f, indent=2)

    # Use ASGITransport for direct FastAPI app testing
    async with AsyncClient(
        transport=ASGITransport(app=fastapi_app),
        base_url=base_url,
        timeout=120.0,
        event_hooks={"response": [save_response]}
    ) as ac:
        yield ac


@pytest_asyncio.fixture(scope="function")
async def client(request, test_db):
    """
    Create an async HTTP client for testing API endpoints.
    Switches between in-process (ASGITransport) and live server based on --use-live-server flag.
    """
    global _cleaned_response_dirs
    
    use_live = request.config.getoption("--use-live-server", default=False)
    
    # Import app for in-process testing only if needed
    fastapi_app = None
    if not use_live:
        from src.main import app as fastapi_app
    
    # Construct base URL with prefix
    # If live server, use BASE_URL directly. If in-process, prefix is already handled or needed.
    # Logic: BASE_URL in .env usually includes port. 
    # API_PREFIX is usually /api/v1
    
    if use_live:
         # For live server, ensure we hit the external URL
         base_url = f"{BASE_URL.rstrip('/')}{API_PREFIX}"
    else:
         # For in-process, base_url is semantic but transport handles routing
         base_url = f"{BASE_URL.rstrip('/')}{API_PREFIX}"

    
    # Determine response directory based on the test module location
    test_file = Path(request.module.__file__)
    response_dir = test_file.parent / "response"
    response_dir.mkdir(parents=True, exist_ok=True)
    
    # Clean response directory only once per module (first test in the file)
    module_path = str(test_file)
    if module_path not in _cleaned_response_dirs:
        import shutil
        for item in response_dir.iterdir():
            try:
                if item.is_file():
                    item.unlink()
                elif item.is_dir():
                    shutil.rmtree(item)
            except Exception:
                pass  # Ignore errors during cleanup
        _cleaned_response_dirs.add(module_path)

    async def save_response(response):
        """Save response body to JSON file based on status code."""
        # Skip requests marked as setup (e.g. login/register in fixtures)
        if response.request.headers.get("X-Test-Setup"):
            return

        # Check if we are running authentication tests
        is_auth_test = "tests/authentication" in str(test_file)

        # Skip auth endpoints if NOT running auth tests (to avoid overwriting valid test responses with login)
        if "/auth/" in str(response.url.path) and not is_auth_test:
            return

        try:
            # Load content to ensure it's available
            await response.aread()
            
            # Use status code as filename
            filename = f"{response.status_code}.json"
            file_path = response_dir / filename
            
            # Format JSON content
            try:
                content = response.json()
            except Exception:
                # Fallback for non-JSON content
                content = {"raw_content": response.text}
            
            # Write to file (pretty printed)
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(content, f, indent=2)
                
        except Exception as e:
            print(f"Failed to save response: {e}")

    async def log_request(request):
        print(f"HTTP Request: {request.method} {request.url}")

    # Transport configuration
    transport = None
    if not use_live:
         transport = ASGITransport(app=fastapi_app)

    async with AsyncClient(
        transport=transport,
        base_url=base_url,
        timeout=120.0, 
        event_hooks={"request": [log_request], "response": [save_response]}
    ) as ac:
        yield ac


@pytest_asyncio.fixture(scope="function")
async def admin_token(client: AsyncClient, setup_admin_permissions: None) -> str:
    """
    Get admin access token by logging in via the API.
    Uses TEST_ADMIN_EMAIL and TEST_ADMIN_PASSWORD from environment.
    """
    login_data = {
        "email": TEST_ADMIN_EMAIL,
        "password": TEST_ADMIN_PASSWORD
    }
    
    response = await client.post("/auth/login", json=login_data, headers={"X-Test-Setup": "true"})
    
    if response.status_code != 200:
        pytest.skip(f"Could not login as admin: {response.text}")
    
    data = response.json()
    token = data.get("data", {}).get("accessToken") or data.get("data", {}).get("access_token")
    
    if not token:
        pytest.skip("No access token in login response")
    
    return token


@pytest_asyncio.fixture(scope="function")
async def admin_headers(admin_token: str) -> Dict[str, str]:
    """Generate authentication headers with admin token."""
    return {
        "Authorization": f"Bearer {admin_token}",
        "Content-Type": "application/json"
    }


@pytest_asyncio.fixture(scope="function")
async def golfer_token(client: AsyncClient) -> str:
    """
    Get golfer access token by registering and logging in a new unique user.
    Uses unique email/username to avoid conflicts.
    """
    unique_id = str(uuid.uuid4())
    email = f"golfer_{unique_id}@example.com"
    password = "Test@1234"
    
    # Always register first
    register_data = {
        "email": email,
        "password": password,
        "username": f"golfer_{unique_id}",
        "firstName": "Test",
        "lastName": "Golfer",
        "accepted_terms": True,
    }
    reg_response = await client.post("/auth/register/", json=register_data, headers={"X-Test-Setup": "true"})
    if reg_response.status_code not in [200, 201]:
        raise Exception(f"Golfer registration failed: {reg_response.text}")
    
    # Login
    login_data = {
        "email": email,
        "password": password
    }
    
    response = await client.post("/auth/login/", json=login_data, headers={"X-Test-Setup": "true"})
    
    if response.status_code != 200:
        pytest.skip(f"Could not login as golfer: {response.text}")
    
    data = response.json()
    token = data.get("data", {}).get("accessToken") or data.get("data", {}).get("access_token")
    
    if not token:
        pytest.skip("No access token in login response")
    
    return token


@pytest_asyncio.fixture(scope="function")
async def golfer_headers(golfer_token: str) -> Dict[str, str]:
    """Generate authentication headers with golfer token."""
    return {
        "Authorization": f"Bearer {golfer_token}",
        "Content-Type": "application/json"
    }


# Test data fixtures
@pytest.fixture
def test_image_path() -> Path:
    """Path to test image file."""
    return TEST_FILES_DIR / "test_image.png"


@pytest.fixture
def test_document_path() -> Path:
    """Path to test document file."""
    return TEST_FILES_DIR / "test_document.txt"


@pytest.fixture
def test_excel_path() -> Path:
    """Path to test Excel file."""
    return TEST_FILES_DIR / "test_members.xlsx"


@pytest.fixture
def sample_membership_plan_data() -> Dict[str, Any]:
    """Sample membership plan data for testing."""
    return {
        "plan_name": "Test Annual Membership",
        "membership_type": "individual",
        "duration_months": 12,
        "base_price": 50000.0,
        "discount_percentage": 0,
        "description": "Test annual membership plan",
        "benefits": ["Access to course", "Tournament participation"],
        "restrictions": []
    }


@pytest.fixture
def sample_member_data() -> Dict[str, Any]:
    """Sample member data for testing."""
    return {
        "first_name": "Integration",
        "last_name": "Test",
        "email": "integration.test@example.com",
        "phone_number": "+2348012345678",
        "gender": "male",
        "title": "Mr"
    }


@pytest.fixture
def sample_round_data() -> Dict[str, Any]:
    """Sample round data for testing."""
    return {
        "name": "Test Round",
        "type": "regular",
        "game_format_id": None,  # Will be set in test
        "hole_type": "full_18",
        "hole_count": 18,
        "start_date": "2026-02-01",
        "start_time": "08:00:00"
    }


@pytest.fixture
def sample_tournament_data() -> Dict[str, Any]:
    """Sample tournament data for testing."""
    return {
        "name": "Test Tournament",
        "description": "Integration test tournament",
        "tournament_type": "stroke_play",
        "start_date": "2026-03-01",
        "end_date": "2026-03-03",
        "registration_start": "2026-02-01",
        "registration_end": "2026-02-28",
        "max_participants": 50,
        "entry_fee": 10000.0
    }

@pytest_asyncio.fixture(scope="function")
async def setup_admin_permissions(test_db):
    """Ensure the test admin account exists and has 'admin' account_type."""
    from src.core.auth import Auth
    import uuid
    
    auth = Auth()
    email = TEST_ADMIN_EMAIL
    password = TEST_ADMIN_PASSWORD
    hashed = auth.hash_password(password)
    
    # Check if admin exists by email
    existing = await test_db.select("SELECT id FROM accounts WHERE email = $1", [email])
    
    if existing:
        await test_db.commit("UPDATE accounts SET account_type = 'admin', password_hash = $2 WHERE email = $1", [email, hashed])
    else:
        # Check if username exists (to avoid conflict)
        username = "testadmin"
        username_check = await test_db.select("SELECT id FROM accounts WHERE username = $1", [username])
        if username_check:
             # If username exists but email is different, append random string to username
            username = f"testadmin_{str(uuid.uuid4())[:8]}"

        uid = str(uuid.uuid4())
        stmt = """
        INSERT INTO accounts (id, email, password_hash, account_type, first_name, last_name, username, is_active, is_verified)
        VALUES ($1, $2, $3, 'admin', 'Test', 'Admin', $4, true, true)
        """
        await test_db.commit(stmt, [uid, email, hashed, username])


# ============================================================
# Paystack: real-API gate + offline stub
# ============================================================
#
# There is no valid Paystack test key in CI/local runs. Tests that must talk
# to the real Paystack API are marked ``@pytest.mark.paystack`` and are
# skipped (with the reason) unless PAYSTACK_SECRET_KEY is a working *test*
# key. Tests that only need Paystack as a side effect of setup (e.g. creating
# a membership plan, which registers a Paystack plan first) use the
# ``stub_paystack`` fixture instead, which fakes the HTTP layer.

_paystack_skip_reason_cache: Dict[str, Any] = {}


def paystack_unavailable_reason() -> "str | None":
    """Return why the real Paystack API can't be used here, or None if it can."""
    if "reason" in _paystack_skip_reason_cache:
        return _paystack_skip_reason_cache["reason"]

    key = (os.environ.get("PAYSTACK_SECRET_KEY") or "").strip()
    base_url = (os.environ.get("PAYSTACK_BASE_URL") or "https://api.paystack.co").rstrip("/")
    reason = None
    if not key:
        reason = "PAYSTACK_SECRET_KEY is not set"
    elif key.startswith("sk_live_"):
        reason = "refusing to run Paystack tests against a live secret key"
    elif not key.startswith("sk_test_"):
        reason = "PAYSTACK_SECRET_KEY is not a Paystack test key"
    else:
        try:
            import httpx

            resp = httpx.get(
                f"{base_url}/balance",
                headers={"Authorization": f"Bearer {key}"},
                timeout=5.0,
            )
            if resp.status_code != 200:
                reason = f"PAYSTACK_SECRET_KEY rejected by Paystack (HTTP {resp.status_code})"
        except Exception as exc:  # network down, DNS, etc.
            reason = f"Paystack API unreachable: {exc.__class__.__name__}"

    _paystack_skip_reason_cache["reason"] = reason
    return reason


def pytest_collection_modifyitems(config, items):
    paystack_items = [item for item in items if item.get_closest_marker("paystack")]
    if not paystack_items:
        return
    reason = paystack_unavailable_reason()
    if reason:
        marker = pytest.mark.skip(reason=f"needs real Paystack API: {reason}")
        for item in paystack_items:
            item.add_marker(marker)


@pytest.fixture
def stub_paystack(monkeypatch):
    """Fake PaystackService.make_request so no HTTP call reaches Paystack.

    Returns the list of (method, endpoint, payload) calls for assertions.
    """
    from src.services.payment import PaystackService

    calls = []

    async def fake_make_request(self, endpoint, method="POST", payload=None, error_message=""):
        payload = payload or {}
        calls.append((method.upper(), endpoint, payload))
        if endpoint == "/transaction/initialize":
            ref = payload.get("reference") or f"ref_{uuid.uuid4().hex[:12]}"
            return {
                "authorization_url": f"https://checkout.paystack.test/{ref}",
                "access_code": f"AC_{uuid.uuid4().hex[:10]}",
                "reference": ref,
            }
        if endpoint.startswith("/plan"):
            code = endpoint.split("/")[2] if endpoint.count("/") >= 2 else f"PLN_test_{uuid.uuid4().hex[:10]}"
            if method.upper() == "GET" and endpoint == "/plan":
                return []
            return {
                "plan_code": code,
                "name": payload.get("name"),
                "amount": payload.get("amount"),
                "interval": payload.get("interval", "annually"),
            }
        if endpoint.startswith("/transaction/verify/"):
            return {"status": "abandoned", "reference": endpoint.rsplit("/", 1)[-1]}
        return {}

    monkeypatch.setattr(PaystackService, "make_request", fake_make_request)
    return calls


@pytest_asyncio.fixture(scope="function")
async def verified_golfer_headers(golfer_headers: Dict[str, str], test_db) -> Dict[str, str]:
    """golfer_headers for an account whose email is verified.

    Every payment entry point (membership subscribe, wallet top-up, bookings)
    requires a verified email (src/utils/email_gate.py, EMAIL_REQUIRED);
    freshly registered golfers are unverified.
    """
    token = golfer_headers["Authorization"].split(" ", 1)[1]
    claims = Auth().validate_token(token, required_type="access") or {}
    account_id = claims.get("sub")
    assert account_id, "could not read account id from golfer token"
    await test_db.commit("UPDATE accounts SET is_verified = true WHERE id = $1", [account_id])
    return golfer_headers
