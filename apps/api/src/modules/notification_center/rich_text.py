"""
Club news rich body: an allow-list sanitizer for a small TipTap/ProseMirror
JSON subset.

The admin editor (TipTap) saves its JSON document as-is; this module is the
only thing between that input and every renderer (the admin preview and the
mobile app's native renderer), so it never trusts the client:

  * Only these nodes survive: doc, paragraph, heading (level 2/3), bulletList,
    orderedList, listItem, blockquote, text, hardBreak. Anything else
    (images, code, tables, iframes, raw HTML nodes...) is dropped with its
    content.
  * Only these marks survive on text: bold, italic, link. Unknown marks and
    every attribute except the ones listed are stripped.
  * Link hrefs must be absolute http/https/mailto URLs. Anything else
    (javascript:, data:, vbscript:, relative or protocol-relative URLs,
    obfuscated schemes with control characters/whitespace) removes the link
    mark but keeps the text.
  * Nesting depth, node count and text size are capped.

Pure functions only (no DB), so it is cheap to test.
"""
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

MAX_NODES = 3000
MAX_TEXT_CHARS = 50_000
MAX_DEPTH = 12
MAX_HREF_LENGTH = 2000
ALLOWED_LINK_SCHEMES = ("http", "https", "mailto")

BLOCK_TYPES = {"paragraph", "heading", "bulletList", "orderedList", "blockquote"}
INLINE_CONTAINERS = {"paragraph", "heading"}
LIST_TYPES = {"bulletList", "orderedList"}

# Strip C0/C1 controls (keeps nothing that could smuggle a scheme like
# "java\tscript:"), zero-width characters and bidi overrides.
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f​-‏‪-‮⁠-⁤﻿]")
_TEXT_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f‪-‮]")


class RichTextError(ValueError):
    """The document is unusable (wrong shape or over the size limits)."""


def safe_href(value: Any) -> Optional[str]:
    """A link target that is safe to open, or None.

    Accepts absolute http(s) URLs with a host, and mailto: addresses.
    """
    if not isinstance(value, str):
        return None
    href = value.strip()
    if not href or len(href) > MAX_HREF_LENGTH:
        return None
    # A scheme hidden behind control/zero-width characters is an attack, not
    # a typo: reject rather than "repair" it.
    if _CONTROL_CHARS.search(href) or any(c.isspace() for c in href):
        return None
    try:
        parts = urlsplit(href)
    except ValueError:
        return None
    scheme = (parts.scheme or "").lower()
    if scheme not in ALLOWED_LINK_SCHEMES:
        return None
    if scheme in ("http", "https"):
        if not parts.netloc or not parts.hostname:
            return None
        if "\\" in href:
            return None
    else:  # mailto
        address = href.split(":", 1)[1]
        if not address or "@" not in address.split("?", 1)[0]:
            return None
    if "<" in href or ">" in href or '"' in href or "'" in href or "`" in href:
        return None
    return href


class _Budget:
    def __init__(self) -> None:
        self.nodes = 0
        self.chars = 0

    def take_node(self) -> None:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise RichTextError(f"The article is too long (more than {MAX_NODES} elements)")

    def take_chars(self, n: int) -> None:
        self.chars += n
        if self.chars > MAX_TEXT_CHARS:
            raise RichTextError(f"The article is too long (more than {MAX_TEXT_CHARS} characters)")


def _clean_marks(marks: Any) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    seen = set()
    if not isinstance(marks, list):
        return cleaned
    for mark in marks:
        if not isinstance(mark, dict):
            continue
        kind = mark.get("type")
        if kind in seen:
            continue
        if kind in ("bold", "italic"):
            cleaned.append({"type": kind})
            seen.add(kind)
        elif kind == "link":
            href = safe_href((mark.get("attrs") or {}).get("href") if isinstance(mark.get("attrs"), dict) else None)
            if href:
                cleaned.append({"type": "link", "attrs": {"href": href}})
                seen.add(kind)
    return cleaned


def _clean_inline(nodes: Any, budget: _Budget) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not isinstance(nodes, list):
        return out
    for node in nodes:
        if not isinstance(node, dict):
            continue
        kind = node.get("type")
        if kind == "text":
            text = node.get("text")
            if not isinstance(text, str):
                continue
            text = _TEXT_CONTROL_CHARS.sub("", text).replace("\r", "").replace("\n", " ")
            if not text:
                continue
            budget.take_node()
            budget.take_chars(len(text))
            item: Dict[str, Any] = {"type": "text", "text": text}
            marks = _clean_marks(node.get("marks"))
            if marks:
                item["marks"] = marks
            out.append(item)
        elif kind == "hardBreak":
            budget.take_node()
            out.append({"type": "hardBreak"})
    # A trailing line break renders as an empty line; drop it.
    while out and out[-1]["type"] == "hardBreak":
        out.pop()
    return out


def _int_attr(value: Any, default: int) -> int:
    """Numeric node attr from untrusted JSON: 1e999 (inf) raises
    OverflowError and NaN raises ValueError in int(), so both fall back."""
    try:
        return int(value or default)
    except (TypeError, ValueError, OverflowError):
        return default


def _clean_blocks(nodes: Any, budget: _Budget, depth: int, allowed: set) -> List[Dict[str, Any]]:
    if depth > MAX_DEPTH:
        raise RichTextError("The article is nested too deeply")
    out: List[Dict[str, Any]] = []
    if not isinstance(nodes, list):
        return out
    for node in nodes:
        if not isinstance(node, dict):
            continue
        kind = node.get("type")
        if kind not in allowed:
            continue
        budget.take_node()
        attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else {}
        if kind in INLINE_CONTAINERS:
            content = _clean_inline(node.get("content"), budget)
            if kind == "heading":
                level = _int_attr(attrs.get("level"), 2)
                if not content:
                    continue
                out.append({"type": "heading", "attrs": {"level": 2 if level <= 2 else 3}, "content": content})
            else:
                block: Dict[str, Any] = {"type": "paragraph"}
                if content:
                    block["content"] = content
                out.append(block)
        elif kind in LIST_TYPES:
            items = []
            for item in node.get("content") or []:
                if not isinstance(item, dict) or item.get("type") != "listItem":
                    continue
                budget.take_node()
                children = _clean_blocks(item.get("content"), budget, depth + 1, {"paragraph", *LIST_TYPES})
                if children:
                    items.append({"type": "listItem", "content": children})
            if not items:
                continue
            block = {"type": kind, "content": items}
            if kind == "orderedList":
                start = _int_attr(attrs.get("start"), 1)
                if start != 1:
                    block["attrs"] = {"start": max(1, min(start, 10_000))}
            out.append(block)
        elif kind == "blockquote":
            children = _clean_blocks(node.get("content"), budget, depth + 1, {"paragraph", *LIST_TYPES})
            if children:
                out.append({"type": "blockquote", "content": children})
    return out


def sanitize_doc(doc: Any) -> Optional[Dict[str, Any]]:
    """Clean a submitted document. Returns None when nothing readable is left.

    Raises RichTextError for a value that isn't a document at all or that is
    over the size limits.
    """
    if doc is None:
        return None
    if not isinstance(doc, dict) or doc.get("type") != "doc":
        raise RichTextError("body_doc must be a rich-text document ({type: 'doc', content: [...]})")
    budget = _Budget()
    blocks = _clean_blocks(doc.get("content"), budget, 0, BLOCK_TYPES)
    # Drop leading/trailing empty paragraphs.
    while blocks and blocks[0] == {"type": "paragraph"}:
        blocks.pop(0)
    while blocks and blocks[-1] == {"type": "paragraph"}:
        blocks.pop()
    if not blocks:
        return None
    return {"type": "doc", "content": blocks}


def doc_from_plain_text(text: Optional[str]) -> Optional[Dict[str, Any]]:
    """Legacy plain-text body -> paragraphs (blank lines separate them)."""
    if not text or not str(text).strip():
        return None
    paragraphs = []
    for chunk in re.split(r"\n\s*\n", str(text).replace("\r\n", "\n").strip()):
        lines = [line for line in chunk.split("\n")]
        content: List[Dict[str, Any]] = []
        for i, line in enumerate(lines):
            if i:
                content.append({"type": "hardBreak"})
            if line:
                content.append({"type": "text", "text": line})
        paragraphs.append({"type": "paragraph", "content": content})
    return sanitize_doc({"type": "doc", "content": paragraphs})


def _inline_text(nodes: List[Dict[str, Any]]) -> str:
    return "".join(n.get("text", "") if n.get("type") == "text" else "\n" for n in nodes or [])


def doc_to_plain_text(doc: Optional[Dict[str, Any]]) -> str:
    """Readable plain text for older clients, notifications and search."""
    if not doc:
        return ""
    lines: List[str] = []

    def walk(blocks: List[Dict[str, Any]], prefix: str = "") -> None:
        for block in blocks or []:
            kind = block.get("type")
            if kind in INLINE_CONTAINERS:
                text = _inline_text(block.get("content") or [])
                lines.append(f"{prefix}{text}" if text else "")
            elif kind in LIST_TYPES:
                start = max(1, min(_int_attr((block.get("attrs") or {}).get("start"), 1), 10_000))
                for i, item in enumerate(block.get("content") or []):
                    bullet = f"{start + i}. " if kind == "orderedList" else "• "
                    before = len(lines)
                    walk(item.get("content") or [], prefix)
                    if len(lines) > before:
                        lines[before] = f"{prefix}{bullet}{lines[before][len(prefix):]}"
            elif kind == "blockquote":
                walk(block.get("content") or [], prefix + "> ")

    for block in doc.get("content") or []:
        walk([block])
        lines.append("")  # blank line between top-level blocks
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
