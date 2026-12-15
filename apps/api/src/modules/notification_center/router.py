"""
Notification center routes, mounted under /notifications (after the account
module's notification router) and /club-news.

Order matters: every fixed path here is declared before the catch-all
GET /notifications/{notification_id}/.
"""
import asyncio
import io
import os
from types import SimpleNamespace
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile, status
from oguild.response import Error, Ok

from src import Database, get_db
from src.core.auth import auth
from src.modules.media.router import validate_media_upload
from src.services.media import media_service
from src.utils.response import OkList
from src.utils.serializer import serialize_request, serialize_response
from src.core.access import MANAGE, VIEW, require_access, require_admin

from .images import ImageProcessingError, build_variants
from .news import ClubNewsService
from .service import NotificationCenterService

NEWS_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "gif"}

notification_center = APIRouter()
club_news = APIRouter()


def _current_user(request: Request) -> dict:
    user = serialize_request(request.state.current_user)
    if not user or not user.get("sub"):
        raise Error("Authentication required", 401)
    return user


def _require_staff(user: dict, resource: str = "club_news", level: str = MANAGE) -> None:
    require_access(user, resource, level)


# --------------------------------------------------------------------------
# Templates (admin/staff)
# --------------------------------------------------------------------------


@notification_center.get("/templates/")
async def list_notification_templates(request: Request, db: Database = Depends(get_db)):
    """Every notification template (saved ones plus untouched defaults)."""
    _require_staff(_current_user(request), "notification_templates", VIEW)
    templates = await NotificationCenterService(db).list_templates()
    return OkList(data=serialize_response(templates))


@notification_center.get("/templates/{key}/")
async def get_notification_template(key: str, request: Request, db: Database = Depends(get_db)):
    _require_staff(_current_user(request), "notification_templates", VIEW)
    return Ok(data=serialize_response(await NotificationCenterService(db).get_template(key)))


@notification_center.put("/templates/{key}/")
async def update_notification_template(key: str, request: Request, db: Database = Depends(get_db)):
    """Create or replace a template. Body: {category, name, variants:[{tone,title,body}], channels, is_active}."""
    user = _current_user(request)
    _require_staff(user, "notification_templates", MANAGE)
    payload = serialize_request(await request.json())
    result = await NotificationCenterService(db).upsert_template(key, payload, user.get("sub"))
    return Ok(message="Template saved", data=serialize_response(result))


@notification_center.post("/templates/{key}/preview/")
async def preview_notification_template(key: str, request: Request, db: Database = Depends(get_db)):
    """Render each variant with sample data. Body (optional): {variants, values}."""
    _require_staff(_current_user(request), "notification_templates", MANAGE)
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}
    previews = await NotificationCenterService(db).preview_template(key, payload or {})
    return OkList(data=previews)


# --------------------------------------------------------------------------
# Preferences
# --------------------------------------------------------------------------


@notification_center.get("/preferences/")
async def get_notification_preferences(request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    return Ok(data=serialize_response(await NotificationCenterService(db).get_preferences(user["sub"])))


@notification_center.put("/preferences/")
async def update_notification_preferences(request: Request, db: Database = Depends(get_db)):
    """Body: {categories:[{key, push?, in_app?}], booking_nudge:{enabled?, time?}} — partial is fine."""
    user = _current_user(request)
    payload = serialize_request(await request.json())
    result = await NotificationCenterService(db).update_preferences(user["sub"], payload or {})
    return Ok(message="Preferences saved", data=serialize_response(result))


# --------------------------------------------------------------------------
# Book-later reminders
# --------------------------------------------------------------------------


@notification_center.get("/booking-reminders/")
async def list_booking_reminders(request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    reminders = await NotificationCenterService(db).list_reminders(user["sub"])
    return OkList(data=serialize_response(reminders))


@notification_center.post("/booking-reminders/", status_code=status.HTTP_201_CREATED)
async def create_booking_reminder(request: Request, db: Database = Depends(get_db)):
    """Body: {remind_at: ISO 8601, target_date: "YYYY-MM-DD" | null, note: string | null}."""
    user = _current_user(request)
    payload = serialize_request(await request.json())
    reminder = await NotificationCenterService(db).create_reminder(user["sub"], payload or {})
    return Ok(message="Reminder scheduled", data=serialize_response(reminder))


@notification_center.delete("/booking-reminders/{reminder_id}/")
async def cancel_booking_reminder(reminder_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    await NotificationCenterService(db).cancel_reminder(user["sub"], reminder_id)
    return Ok(message="Reminder cancelled", data={"id": reminder_id})


# --------------------------------------------------------------------------
# Inbox
# --------------------------------------------------------------------------


@notification_center.post("/read-all/")
async def mark_all_notifications_read(request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    return Ok(data=await NotificationCenterService(db).mark_all_read(user["sub"]))


@notification_center.get("/{notification_id}/")
async def get_notification_detail(notification_id: str, request: Request, db: Database = Depends(get_db)):
    """One notification (owner only; 404 otherwise)."""
    user = _current_user(request)
    result = await NotificationCenterService(db).get_notification(user["sub"], notification_id)
    return Ok(data=serialize_response(result))


# --------------------------------------------------------------------------
# Club news (service: news.py). Fixed paths (/urgent/, /media/) are declared
# before /{news_id}/.
# --------------------------------------------------------------------------


async def _body(request: Request) -> dict:
    try:
        payload = serialize_request(await request.json())
    except Exception:
        payload = {}
    return payload if isinstance(payload, dict) else {}


@club_news.get("/")
async def list_club_news(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    include_drafts: bool = Query(default=False),
    post_type: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Database = Depends(get_db),
):
    """Golfers: published, unexpired posts, pinned first then newest.
    Staff with include_drafts=true: every post (filter by status/post_type)."""
    user = _current_user(request)
    if include_drafts:
        _require_staff(user, "club_news", VIEW)
    result = await ClubNewsService(db).list_news(
        page,
        page_size,
        staff_view=include_drafts,
        viewer_id=user.get("sub"),
        post_type=post_type,
        status=status if include_drafts else None,
    )
    return OkList(data=serialize_response(result["data"]), meta=result["meta"])


@club_news.post("/", status_code=status.HTTP_201_CREATED)
async def create_club_news(request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    news = await ClubNewsService(db).create_news(await _body(request), user)
    return Ok(message="News saved as draft", data=serialize_response(news))


@club_news.get("/urgent/")
async def list_urgent_club_news(request: Request, db: Database = Depends(get_db)):
    """Live urgent posts (the app's Home banner)."""
    _current_user(request)
    return OkList(data=serialize_response(await ClubNewsService(db).list_urgent()))


@club_news.post("/media/", status_code=status.HTTP_201_CREATED)
async def upload_club_news_media(
    request: Request,
    file: UploadFile = File(...),
    db: Database = Depends(get_db),
):
    """Staff photo upload: stored as 1600px and 600px JPEGs.
    Returns {url, thumb_url, width, height}."""
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    ext = os.path.splitext(file.filename or "")[1].lower().lstrip(".")
    if ext not in NEWS_IMAGE_EXTENSIONS:
        raise Error("Only jpg, png, webp or gif images are allowed", 400)
    validate_media_upload(file)
    file.file.seek(0)
    data = file.file.read()
    try:
        variants = await asyncio.to_thread(build_variants, data)
    except ImageProcessingError as e:
        raise Error(str(e), 400)
    stored = []
    for variant in variants:
        upload = SimpleNamespace(file=io.BytesIO(variant["bytes"]), filename=f"club-news-{variant['width']}.jpg")
        saved = await media_service.save_upload(
            upload,
            original_name=upload.filename,
            alt_text="Club news photo",
            save_to_db=True,
            db=db,
            uploaded_by=user.get("sub"),
            skip_settings_validation=True,
        )
        stored.append((variant, saved.get("file_url")))
    (large, large_url), (_, thumb_url) = stored[0], stored[-1]
    return Ok(
        message="Photo uploaded",
        data={"url": large_url, "thumb_url": thumb_url, "width": large["width"], "height": large["height"]},
    )


@club_news.get("/{news_id}/")
async def get_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    return Ok(data=serialize_response(await ClubNewsService(db).get_news(news_id, user)))


@club_news.put("/{news_id}/")
async def update_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    news = await ClubNewsService(db).update_news(news_id, await _body(request), user)
    return Ok(message="News updated", data=serialize_response(news))


@club_news.delete("/{news_id}/")
async def delete_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    await ClubNewsService(db).delete_news(news_id, user)
    return Ok(message="News deleted", data={"id": news_id})


@club_news.post("/{news_id}/publish/")
async def publish_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    """Admin only: publish now and announce once. Body: {send_push: bool}."""
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    payload = await _body(request)
    news = await ClubNewsService(db).publish_now(news_id, user, bool(payload.get("send_push", True)))
    return Ok(message="News published", data=serialize_response(news))


@club_news.post("/{news_id}/schedule/")
async def schedule_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    """Body: {publish_at}. Staff -> pending_approval; admin -> scheduled."""
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    news = await ClubNewsService(db).schedule(news_id, await _body(request), user)
    message = "Scheduled" if news.get("status") == "scheduled" else "Sent for admin approval"
    return Ok(message=message, data=serialize_response(news))


@club_news.post("/{news_id}/approve/")
async def approve_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    news = await ClubNewsService(db).approve(news_id, user)
    return Ok(message="Schedule approved", data=serialize_response(news))


@club_news.post("/{news_id}/unschedule/")
async def unschedule_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    """Back to draft (also how an admin rejects a pending post)."""
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    news = await ClubNewsService(db).unschedule(news_id, user)
    return Ok(message="Moved back to drafts", data=serialize_response(news))


@club_news.post("/{news_id}/unpublish/")
async def unpublish_club_news(news_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    news = await ClubNewsService(db).unpublish(news_id, user)
    return Ok(message="Unpublished", data=serialize_response(news))


@club_news.post("/{news_id}/cancel-event/")
async def cancel_club_news_event(news_id: str, request: Request, db: Database = Depends(get_db)):
    """Body: {reason?}. Notifies everyone going."""
    user = _current_user(request)
    _require_staff(user, "club_news", MANAGE)
    news = await ClubNewsService(db).cancel_event(news_id, await _body(request), user)
    return Ok(message="Event cancelled", data=serialize_response(news))


def _require_golfer(user: dict) -> None:
    if str(user.get("account_type") or "").lower() != "golfer":
        raise Error("Only golfers can RSVP to club events", 403)


@club_news.post("/{news_id}/rsvp/")
async def rsvp_club_news_event(news_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    _require_golfer(user)
    summary = await ClubNewsService(db).rsvp(news_id, user["sub"])
    return Ok(message="You're going", data=serialize_response(summary))


@club_news.delete("/{news_id}/rsvp/")
async def cancel_rsvp_club_news_event(news_id: str, request: Request, db: Database = Depends(get_db)):
    user = _current_user(request)
    _require_golfer(user)
    summary = await ClubNewsService(db).cancel_rsvp(news_id, user["sub"])
    return Ok(message="RSVP cancelled", data=serialize_response(summary))


@club_news.get("/{news_id}/attendees/")
async def club_news_event_attendees(
    news_id: str,
    request: Request,
    format: Optional[str] = Query(default=None),
    db: Database = Depends(get_db),
):
    """Staff: everyone going, with contact details. ?format=csv downloads a CSV."""
    _require_staff(_current_user(request), "club_news", VIEW)
    service = ClubNewsService(db)
    people = await service.attendees(news_id)
    if (format or "").lower() == "csv":
        return Response(
            content=service.attendees_csv(people),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="event-{news_id}-attendees.csv"'},
        )
    return OkList(data=serialize_response(people))
