from typing import Optional, Type

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from oguild.log import Logger
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.identity_policy import email_problem, name_problem
from src.utils.serializer import serialize_request, serialize_response

from src.core import rate_limit
from src.core.web_session import clear_session_cookie, same_origin, set_session_cookie

from .manager import AuthenticationManager
from src.modules.round.manager import RoundManager

auth = APIRouter()
logger = Logger("auth").get_logger()


def _session_response(result: dict, **ok_kwargs):
    """Login response; a web sign-in's session goes in an HttpOnly cookie,
    never in the body."""
    cookie = result.pop("web_session_cookie", None)
    expires_at = result.pop("session_expires_at", None)
    response = Ok(data=serialize_response(result), **ok_kwargs)
    response.headers["Cache-Control"] = "no-store"
    if cookie:
        set_session_cookie(response, cookie, expires_at)
    return response


@auth.post("/login/")
async def login(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    await rate_limit.enforce_identifier(
        "login", payload.get("email") or payload.get("identifier"), 20, 900
    )
    platform_type = (
        request.headers.get("x-platform-type")
        or request.headers.get("platform-type")
        or request.headers.get("x-client-platform")
    )
    payload["platform_type"] = platform_type or payload.get("platform_type")
    if str(payload.get("platform_type") or "").strip().lower() == "web" and not same_origin(request):
        raise HTTPException(403, "Cross-site sign-in refused.")
    payload["user_agent"] = request.headers.get("user-agent")
    payload["ip_address"] = request.client.host if request.client else None
    payload.update({k: v for k, v in _device_context(request).items() if v})
    result = await auth_manager.login(payload)

    return _session_response(result)


class WebLoginVerification(BaseModel):
    challenge_id: str = Field(min_length=36, max_length=36)
    code: str = Field(min_length=8, max_length=8)


@auth.post("/login/verify/")
async def verify_web_login(body: WebLoginVerification, request: Request, db: Database = Depends(get_db)):
    if not same_origin(request):
        raise HTTPException(403, "Cross-site sign-in refused.")
    result = await AuthenticationManager(db).complete_web_login(
        body.challenge_id, body.code, _client_context(request),
    )
    return _session_response(result)


def _device_context(request: Request) -> dict:
    """Phone identity sent by the app with every request."""
    return {
        "device_id": request.headers.get("x-device-id"),
        "device_name": request.headers.get("x-device-name"),
        "app_version": request.headers.get("x-app-version"),
    }


def _client_context(request: Request) -> dict:
    return {
        **_device_context(request),
        "platform_type": (
            request.headers.get("x-platform-type")
            or request.headers.get("platform-type")
            or request.headers.get("x-client-platform")
        ),
        "user_agent": request.headers.get("user-agent"),
        "ip_address": request.client.host if request.client else None,
    }


@auth.post("/activate/start/")
async def start_activation(
    request: Request,
    db: Database = Depends(get_db),
):
    """First time here? Send a 6-digit code to the contact on file for a
    TYBID that has no password yet. Always answers the same way."""
    payload = serialize_request(await request.json())
    ctx = _client_context(request)
    result = await AuthenticationManager(db).start_activation(
        payload.get("tybid"),
        ctx["ip_address"],
        payload.get("device_id") or request.headers.get("x-device-id"),
    )
    return Ok(message=result.get("message"), data=serialize_response(result))


@auth.post("/activate/verify/")
async def verify_activation(
    request: Request,
    db: Database = Depends(get_db),
):
    payload = serialize_request(await request.json())
    result = await AuthenticationManager(db).verify_activation(
        payload.get("activation_id"), payload.get("code"), payload.get("tybid")
    )
    return Ok(data=serialize_response(result))


@auth.post("/activate/complete/")
async def complete_activation(
    request: Request,
    db: Database = Depends(get_db),
):
    payload = serialize_request(await request.json())
    result = await AuthenticationManager(db).complete_activation(
        payload.get("activation_token"),
        payload.get("password"),
        _client_context(request),
    )
    return _session_response(result, message="Account activated")


@auth.post("/google/login/")
async def login_with_google(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    platform_type = (
        request.headers.get("x-platform-type")
        or request.headers.get("platform-type")
        or request.headers.get("x-client-platform")
    )
    payload["platform_type"] = platform_type or payload.get("platform_type")
    payload["user_agent"] = request.headers.get("user-agent")
    payload["ip_address"] = request.client.host if request.client else None
    payload.update({k: v for k, v in _device_context(request).items() if v})
    result = await auth_manager.login_with_google(payload)

    return _session_response(result)


@auth.post("/apple/login/")
async def login_with_apple(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    platform_type = (
        request.headers.get("x-platform-type")
        or request.headers.get("platform-type")
        or request.headers.get("x-client-platform")
    )
    payload["platform_type"] = platform_type or payload.get("platform_type")
    payload["user_agent"] = request.headers.get("user-agent")
    payload["ip_address"] = request.client.host if request.client else None
    payload.update({k: v for k, v in _device_context(request).items() if v})
    result = await auth_manager.login_with_apple(payload)

    return _session_response(result)


@auth.post("/register/")
async def register(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())

    result = await auth_manager.register(payload)

    return Ok(data=serialize_response(result))


@auth.post("/refresh/")
async def refresh_token(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    refresh_token = payload.get("refresh_token")

    result = await auth_manager.refresh_token(refresh_token)

    return Ok(data=serialize_response(result))


@auth.post("/logout/")
async def logout(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    current_user = serialize_request(request.state.current_user)
    session_id = current_user.get("session_id")

    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No active session found",
        )

    success = await auth_manager.logout(session_id)

    response = Ok(data={"message": "Logged out successfully"})
    clear_session_cookie(response)
    return response


@auth.post("/change-password/")
async def change_password(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)
    current_user = serialize_request(request.state.current_user)

    payload = serialize_request(await request.json())
    current_password = payload.get("current_password")
    new_password = payload.get("new_password")
    confirm_new_password = payload.get("confirm_new_password")

    success = await auth_manager.change_password(
        current_user["sub"],
        current_password,
        new_password,
        confirm_new_password,
    )

    return Ok(message="Password changed successfully")


@auth.post("/forgot-password/")
async def forgot_password(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    email = payload.get("email")
    await rate_limit.enforce_identifier("forgot-password", email, 5, 3600)

    result = await auth_manager.reset_password_request(email)

    return Ok(
        message=result.get("message", "Password reset email sent"),
    )


@auth.post("/reset-password/")
async def reset_password(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    otp = payload.get("otp")
    email = payload.get("email")
    new_password = payload.get("new_password")
    confirm_new_password = payload.get("confirm_new_password")
    await rate_limit.enforce_identifier("reset-password", email, 10, 900)

    success = await auth_manager.reset_password(
        otp, new_password, confirm_new_password, email
    )

    return Ok(message="Password reset successfully")


@auth.post("/send-verification-email/")
async def send_verification_email(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    email = payload.get("email")
    await rate_limit.enforce_identifier("send-verification-email", email, 5, 3600)

    result = await auth_manager.send_email_verification_otp(email)

    return Ok(
        message=result.get("message", "Verification email sent"),
    )


@auth.post("/verify-email/")
async def verify_email(
    request: Request,
    db: Database = Depends(get_db),
):
    auth_manager = AuthenticationManager(db)

    payload = serialize_request(await request.json())
    otp = payload.get("otp")
    email = payload.get("email")
    await rate_limit.enforce_identifier("verify-email", email, 10, 900)

    success = await auth_manager.verify_email(otp, email)

    return Ok(message="Email verified successfully")


@auth.post("/validate-invitation-code/", status_code=status.HTTP_200_OK)
async def validate_invitation_code(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Validate an invitation code and return round details.
    Guest enters invitation code, and this endpoint returns round information.
    """
    round_service = RoundManager(db)
    payload = serialize_request(await request.json())
    
    invitation_code = str(payload.get("invitation_code") or "").strip().upper()
    
    if not invitation_code:
        raise Error("Invitation code is required", 400)
    
    if len(invitation_code) not in {6, 8}:
        raise Error("Invitation code must be 6 or 8 characters", 400)
    
    result = await round_service.validate_invitation_code(invitation_code)
    
    return Ok(
        message="Invitation code validated successfully",
        data=serialize_response(result),
    )


@auth.post("/complete-guest-registration/", status_code=status.HTTP_201_CREATED)
async def complete_guest_registration(
    request: Request,
    db: Database = Depends(get_db),
):
    """
    Complete guest registration by creating account with provided details.
    Most fields are optional - email is extracted from invitation if not provided.
    
    Guest provides:
    - invitation_code (required)
    - email (optional - extracted from invitation if not provided)
    - password (optional - auto-generated if not provided)
    - username (optional - defaults to "Guest" if not provided)
    - first_name (optional)
    - last_name (optional)
    - phone_number (optional)
    """
    round_service = RoundManager(db)
    payload = serialize_request(await request.json())
    
    invitation_code = str(payload.get("invitation_code") or "").strip().upper()
    
    if not invitation_code:
        raise Error("Invitation code is required", 400)
    
    guest_data = {
        "email": str(payload.get("email") or "").strip(),
        "password": str(payload.get("password") or "").strip(),
        "username": str(payload.get("username") or "").strip(),
        "first_name": str(payload.get("first_name") or "").strip(),
        "last_name": str(payload.get("last_name") or "").strip(),
        "phone_number": str(payload.get("phone_number") or "").strip(),
    }
    
    issue = (email_problem(guest_data["email"]) if guest_data["email"] else None) or name_problem(
        *(n for n in (guest_data["first_name"], guest_data["last_name"]) if n)
    )
    if issue:
        raise Error(issue, 400)

    # Get user agent and IP address from request
    user_agent = request.headers.get("user-agent")
    ip_address = request.client.host if request.client else None
    
    result = await round_service.complete_guest_registration(
        invitation_code=invitation_code,
        guest_data=guest_data,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    
    return Ok(
        message="Guest registration completed successfully",
        data=serialize_response(result),
    )
