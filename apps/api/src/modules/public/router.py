from fastapi import APIRouter, Depends, Query
from oguild.response import Error, Ok

from src import Database, get_db
from src.modules.notification_center.news import ClubNewsService, display_status
from src.services.achievement import achievement_service
from src.utils.response import OkList
from src.utils.serializer import serialize_response

public = APIRouter()


@public.get("/achievements/{code}/")
async def get_public_achievement(code: str):
    """
    Verify a shared achievement by its share code (the QR code / link a
    golfer shares). No authentication: the unguessable code is the secret,
    same public-by-ID model as the follow-my-round link. Exposes only the
    achievement, the player's first name + last initial, and when.
    """
    result = await achievement_service.get_public_achievement(code)
    if not result:
        raise Error("Achievement not found", 404)
    return Ok(data=serialize_response(result))


def _public_post(post: dict) -> dict:
    """A club news post as the public website sees it: no staff, viewer or RSVP data."""
    gallery = []
    for image in post.get("gallery") or []:
        url = image.get("url") if isinstance(image, dict) else image
        if url:
            gallery.append(str(url))
    return {
        "id": post["id"],
        "title": post.get("title"),
        "summary": post.get("summary"),
        "body": post.get("body"),
        "post_type": post.get("post_type"),
        "category": post.get("category"),
        "image_url": post.get("image_url"),
        "image_thumb_url": post.get("image_thumb_url"),
        "gallery": gallery,
        "is_pinned": bool(post.get("is_pinned")),
        "published_at": post.get("published_at"),
        "event_start": post.get("event_start"),
        "event_end": post.get("event_end"),
        "location": post.get("location"),
    }


@public.get("/news/")
async def list_public_news(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Database = Depends(get_db),
):
    """Published, unexpired club news for the public website, pinned first then newest."""
    result = await ClubNewsService(db).list_news(page, page_size, staff_view=False, viewer_id=None)
    return OkList(data=serialize_response([_public_post(p) for p in result["data"]]), meta=result["meta"])


@public.get("/news/{news_id}/")
async def get_public_news(news_id: str, db: Database = Depends(get_db)):
    service = ClubNewsService(db)
    row = await service.get_row(news_id)
    if display_status(row) != "published":
        raise Error("News item not found", 404)
    return Ok(data=serialize_response(_public_post(service.news_payload(row))))
