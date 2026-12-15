"""The structured staff email: validated once, rendered by staff_message.html."""
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from oguild.response import Error

SUBJECT_MAX = 150
HEADING_MAX = 120
SECTION_TITLE_MAX = 100
SECTION_BODY_MAX = 2000
SECTIONS_MAX = 8
BUTTON_LABEL_MAX = 40
URL_MAX = 500
NOTE_MAX = 300


def _text(value: Any, label: str, limit: int, required: bool = False) -> str:
    text = str(value or "").strip()
    if required and not text:
        raise Error(f"{label} is required", 400)
    if len(text) > limit:
        raise Error(f"{label} must be {limit} characters or fewer", 400)
    return text


def clean_message(raw: Any) -> Dict[str, Any]:
    """Return a safe copy of the message or raise a 400. Nothing is trusted:
    the template autoescapes, and the button may only point at https."""
    if not isinstance(raw, dict):
        raise Error("message is required", 400)
    subject = _text(raw.get("subject"), "Subject", SUBJECT_MAX, required=True)
    if "\n" in subject or "\r" in subject:
        raise Error("Subject must be a single line", 400)

    raw_sections = raw.get("sections")
    if not isinstance(raw_sections, list) or not raw_sections:
        raise Error("Add at least one section", 400)
    if len(raw_sections) > SECTIONS_MAX:
        raise Error(f"At most {SECTIONS_MAX} sections", 400)
    sections: List[Dict[str, str]] = []
    for item in raw_sections:
        if not isinstance(item, dict):
            raise Error("Each section needs a body", 400)
        sections.append(
            {
                "title": _text(item.get("title"), "Section title", SECTION_TITLE_MAX),
                "body": _text(item.get("body"), "Section text", SECTION_BODY_MAX, required=True),
            }
        )

    button: Optional[Dict[str, str]] = None
    raw_button = raw.get("button")
    if raw_button:
        if not isinstance(raw_button, dict):
            raise Error("Button needs a label and a link", 400)
        label = _text(raw_button.get("label"), "Button label", BUTTON_LABEL_MAX, required=True)
        url = _text(raw_button.get("url"), "Button link", URL_MAX, required=True)
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise Error("The button link must start with https://", 400)
        button = {"label": label, "url": url}

    return {
        "subject": subject,
        "heading": _text(raw.get("heading"), "Heading", HEADING_MAX),
        "greeting": bool(raw.get("greeting", True)),
        "sections": sections,
        "button": button,
        "note": _text(raw.get("note"), "Note", NOTE_MAX),
    }
