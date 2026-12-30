"""A small, safe MCP server built with the official `mcp` Python SDK (v2).

It exposes:
- tools:    add_note, list_notes, search_notes, delete_note, text_stats, convert_units
- resource: notes://all (every note as JSON) and notes://{note_id} (one note)
- prompt:   review_notes (a reusable prompt template for summarizing notes)

Notes live in a single JSON file inside a sandbox directory (``NOTES_DIR``,
default ``./sandbox``). No tool accepts a file path, so the model can never
read or write anything outside that file.

Run it over stdio (what most MCP hosts expect):

    uv run python server.py

Note: in `mcp` 1.x this class was called ``FastMCP`` and lived in
``mcp.server.fastmcp``. In 2.x it is ``MCPServer``.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.types import ToolAnnotations

MAX_TITLE_CHARS = 200
MAX_BODY_CHARS = 10_000

# #region server
mcp = MCPServer(
    "notes-and-utils",
    instructions=(
        "Personal notes plus two small utilities. "
        "Use search_notes before add_note to avoid duplicates."
    ),
)
# #endregion server


# --------------------------------------------------------------------------
# Note storage: a tiny JSON file in a sandbox directory
# --------------------------------------------------------------------------


# #region store
@dataclass
class Note:
    id: int
    title: str
    body: str
    tags: list[str]


def notes_file() -> Path:
    """Return the notes file path, creating the sandbox directory if needed.

    The location is read from the NOTES_DIR environment variable on every call,
    so tests can point it at a temporary directory.
    """
    sandbox = Path(os.environ.get("NOTES_DIR", "sandbox")).resolve()
    sandbox.mkdir(parents=True, exist_ok=True)
    return sandbox / "notes.json"


def load_notes() -> list[Note]:
    path = notes_file()
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Note(**item) for item in raw]


def save_notes(notes: list[Note]) -> None:
    path = notes_file()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps([asdict(n) for n in notes], indent=2), encoding="utf-8")
    tmp.replace(path)  # atomic on the same filesystem
# #endregion store


# --------------------------------------------------------------------------
# Tools: model-controlled functions
# --------------------------------------------------------------------------


# #region tools
@mcp.tool(annotations=ToolAnnotations(destructive_hint=False, idempotent_hint=False))
def add_note(title: str, body: str, tags: list[str] | None = None) -> dict:
    """Save a new note. Returns the stored note including its numeric id.

    Args:
        title: Short title, at most 200 characters.
        body: The note text, at most 10,000 characters.
        tags: Optional list of lowercase tags, e.g. ["mcp", "reading"].
    """
    title, body = title.strip(), body.strip()
    if not title:
        # ToolError marks an expected failure, so its message reaches the model.
        # Any other exception counts as a crash and the SDK hides its text.
        raise ToolError("title must not be empty")
    if len(title) > MAX_TITLE_CHARS or len(body) > MAX_BODY_CHARS:
        raise ToolError(
            f"title or body is too long (max {MAX_TITLE_CHARS} and {MAX_BODY_CHARS} characters)"
        )
    notes = load_notes()
    note = Note(
        id=max((n.id for n in notes), default=0) + 1,
        title=title,
        body=body,
        tags=sorted({t.strip().lower() for t in (tags or []) if t.strip()}),
    )
    notes.append(note)
    save_notes(notes)
    return asdict(note)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def search_notes(query: str, limit: int = 5) -> list[dict]:
    """Find notes whose title, body, or tags contain every word in `query`
    (case-insensitive). Returns at most `limit` notes, newest first."""
    words = [w for w in query.lower().split() if w]
    hits = []
    for note in reversed(load_notes()):
        haystack = " ".join([note.title, note.body, *note.tags]).lower()
        if all(w in haystack for w in words):
            hits.append(asdict(note))
        if len(hits) >= max(1, min(limit, 50)):
            break
    return hits


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def list_notes() -> list[dict]:
    """List all notes as {id, title, tags} without bodies (cheap overview)."""
    return [{"id": n.id, "title": n.title, "tags": n.tags} for n in load_notes()]


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True, idempotent_hint=True))
def delete_note(note_id: int) -> str:
    """Permanently delete the note with this id. Hosts should ask the user first."""
    notes = load_notes()
    remaining = [n for n in notes if n.id != note_id]
    if len(remaining) == len(notes):
        return f"No note with id {note_id}."
    save_notes(remaining)
    return f"Deleted note {note_id}."


class TextStats(TypedDict):
    characters: int
    words: int
    lines: int
    sentences: int
    reading_minutes: float


# A typed return value (TypedDict, dataclass, Pydantic model) also gives the
# tool an output schema, so clients receive `structuredContent` they can parse.
@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def text_stats(text: str) -> TextStats:
    """Count characters, words, lines, and sentences in `text`, and estimate
    reading time at 200 words per minute."""
    words = re.findall(r"\b\w+\b", text)
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    return TextStats(
        characters=len(text),
        words=len(words),
        lines=len(text.splitlines()) if text else 0,
        sentences=len(sentences),
        reading_minutes=round(len(words) / 200, 2),
    )
# #endregion tools


# #region convert
# Factors to a base unit per dimension (metre, kilogram).
LENGTH = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
          "in": 0.0254, "ft": 0.3048, "yd": 0.9144, "mi": 1609.344}
MASS = {"g": 0.001, "kg": 1.0, "oz": 0.028349523125, "lb": 0.45359237}
TEMPERATURE = {"c", "f", "k"}


def _to_celsius(value: float, unit: str) -> float:
    return {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[unit]


def _from_celsius(value: float, unit: str) -> float:
    return {"c": value, "f": value * 9 / 5 + 32, "k": value + 273.15}[unit]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def convert_units(value: float, from_unit: str, to_unit: str) -> float:
    """Convert a value between units of the same dimension.

    Supported units: length mm, cm, m, km, in, ft, yd, mi; mass g, kg, oz, lb;
    temperature c, f, k. Result is rounded to 6 decimal places.
    """
    src, dst = from_unit.strip().lower(), to_unit.strip().lower()
    for table in (LENGTH, MASS):
        if src in table and dst in table:
            return round(value * table[src] / table[dst], 6)
    if src in TEMPERATURE and dst in TEMPERATURE:
        return round(_from_celsius(_to_celsius(value, src), dst), 6)
    raise ToolError(f"Cannot convert {from_unit!r} to {to_unit!r}")
# #endregion convert


# --------------------------------------------------------------------------
# Resources: application-controlled context, addressed by URI
# --------------------------------------------------------------------------


# #region resources
@mcp.resource("notes://all", mime_type="application/json")
def all_notes() -> str:
    """Every note, as a JSON array."""
    return json.dumps([asdict(n) for n in load_notes()], indent=2)


@mcp.resource("notes://{note_id}", mime_type="application/json")
def one_note(note_id: str) -> str:
    """A single note by id."""
    for note in load_notes():
        if str(note.id) == note_id:
            return json.dumps(asdict(note), indent=2)
    raise ResourceNotFoundError(f"No note with id {note_id}")
# #endregion resources


# --------------------------------------------------------------------------
# Prompts: user-controlled templates (often shown as slash commands)
# --------------------------------------------------------------------------


# #region prompts
@mcp.prompt()
def review_notes(topic: str) -> str:
    """Ask the model to review everything you've noted about a topic."""
    return (
        f"Search my notes for '{topic}' with the search_notes tool. "
        "Summarize what I know in at most five bullet points, "
        "then list open questions I haven't answered yet."
    )
# #endregion prompts


if __name__ == "__main__":
    mcp.run()  # stdio by default; logs must go to stderr, never stdout
