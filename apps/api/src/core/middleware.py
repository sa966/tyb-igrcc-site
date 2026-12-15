import re
from typing import Optional, Set

from fastapi import Request, status
from fastapi.responses import JSONResponse
from oguild.response import Error
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from src import database
from src.core import web_session
from src.core.access import load_access
from src.core.auth import auth
from src.core.bearer_session import resolve_bearer_session


class AuthMiddleware(BaseHTTPMiddleware):
    """
    Authentication middleware that protects all routes by default unless explicitly marked as public.
    Handles both HTTP and WebSocket authentication.
    """

    def __init__(
        self,
        app: ASGIApp,
        public_routes: Optional[Set[str]] = None,
        bypass_auth: bool = False,
    ):
        super().__init__(app)
        self.bypass_auth = bypass_auth
        self.public_routes = public_routes or {
            "/api/v1/ping/",
            "/docs",
            "/redoc",
            "/openapi.json",
            "/favicon.ico",
            "/health",
            "/api/v1/auth/login/",
            "/api/v1/auth/login/verify/",
            "/api/v1/auth/google/login/",
            "/api/v1/auth/apple/login/",
            "/api/v1/auth/register/",
            "/api/v1/auth/refresh/",
            "/api/v1/auth/forgot-password/",
            "/api/v1/auth/reset-password/",
            "/api/v1/auth/verify-email/",
            "/api/v1/auth/validate-invitation-code/",
            "/api/v1/auth/complete-guest-registration/",
        }

    def is_public_route(self, path: str) -> bool:
        """
        Check if a route is marked as public.
        Supports exact matches and regex patterns.
        """
        candidates = {path}
        if path.endswith("/"):
            candidates.add(path.rstrip("/"))
        else:
            candidates.add(f"{path}/")

        for candidate in candidates:
            if candidate in self.public_routes:
                return True

        for route in self.public_routes:
            if route.startswith("^") and route.endswith("$"):
                if any(re.match(route, c) for c in candidates):
                    return True
            elif route.endswith("*"):
                pattern = route.rstrip("*")
                if any(c.startswith(pattern) for c in candidates):
                    return True

        return False

    async def _dispatch_web_session(self, request: Request, call_next):
        """Admin web: the HttpOnly session cookie stands in for a token."""
        user = await web_session.resolve_session_cookie(database, request.cookies.get(web_session.COOKIE_NAME))
        user_access = await load_access(database, user["sub"]) if user else None
        if user and user_access:
            user = {**user, **user_access}
        if not user or not user_access:
            response = JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"message": "Session expired. Please sign in again.", "code": "SESSION_EXPIRED"},
            )
            web_session.clear_session_cookie(response)
            return response
        # Cookies ride along on cross-site requests too; writes must come from our own pages.
        if request.method.upper() in web_session.UNSAFE_METHODS and not web_session.same_origin(request):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"message": "Cross-site request refused", "code": "CSRF_REJECTED"},
            )
        request.state.current_user = user
        return await call_next(request)

    async def dispatch(self, request: Request, call_next):
        """
        Main middleware logic to check authentication for HTTP requests.
        """
        path = request.url.path

        if self.is_public_route(path):
            request.state.current_user = {}
            return await call_next(request)

        authorization = request.headers.get("Authorization")

        if not authorization and request.cookies.get(web_session.COOKIE_NAME):
            return await self._dispatch_web_session(request, call_next)

        if not authorization:
            if self.bypass_auth:
                request.state.current_user = {}
                return await call_next(request)
            else:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={
                        "message": "Authentication required",
                        "code": "AUTHENTICATION_REQUIRED",
                    },
                    headers={"WWW-Authenticate": "Bearer"},
                )

        if not authorization.startswith("Bearer "):
            if self.bypass_auth:
                request.state.current_user = {}
                return await call_next(request)
            else:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={
                        "message": "Invalid authentication format. Use 'Bearer <token>'",
                        "code": "INVALID_AUTH_FORMAT",
                    },
                    headers={"WWW-Authenticate": "Bearer"},
                )

        try:
            token_data = auth.validate_token(authorization[7:], required_type="access")
            user = await resolve_bearer_session(database, token_data, load_account=load_access, touch=True)
        except Exception:
            user = None

        if user is None and not self.bypass_auth:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"message": "Invalid or expired session", "code": "INVALID_SESSION"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        request.state.current_user = user or {}

        return await call_next(request)


def public_route(path: str):
    """
    Decorator to mark a route as public (no authentication required).
    """

    def decorator(func):
        func._public_route = path
        return func

    return decorator


def get_current_user(request: Request) -> dict:
    """
    Helper function to get the current authenticated user from request state.
    """
    if not hasattr(request.state, "current_user"):
        raise Error(message="User not authenticated", code=401)
    return request.state.current_user
