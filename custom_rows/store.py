"""
The rows of the plugin and its inbox, kept as one JSON document in the plugin's config.

A row has a stable id, which names it on the Discover page (the user's choices of hidden rows and
their order are kept per row), a name, an optional subtitle, a shuffle flag and its items as an
ordered list of Music Assistant uris. The inbox holds uris added from the menu of an item, until
the user puts them in a row in the editor.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass, field
from typing import Any

from music_assistant_models.errors import InvalidDataError

MAX_ROWS = 50
MAX_ITEMS = 200
MAX_INBOX = 200
MAX_NAME = 80
MAX_SUBTITLE = 120
MAX_URI = 500


@dataclass
class Row:
    """One Discover row."""

    id: str
    name: str
    subtitle: str = ""
    shuffle: bool = False
    items: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return the row as JSON values."""
        return {
            "id": self.id,
            "name": self.name,
            "subtitle": self.subtitle,
            "shuffle": self.shuffle,
            "items": list(self.items),
        }


@dataclass
class Document:
    """All rows, in order, and the inbox."""

    rows: list[Row] = field(default_factory=list)
    inbox: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return the document as JSON values."""
        return {"rows": [row.to_dict() for row in self.rows], "inbox": list(self.inbox)}

    def to_json(self) -> str:
        """Return the document as the JSON text kept in the config."""
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))

    def row(self, key: str) -> Row:
        """
        Return the row with an id, or else the one with a name, ignoring case.

        :param key: The id or the name of the row.
        """
        for row in self.rows:
            if row.id == key:
                return row
        folded = key.strip().casefold()
        for row in self.rows:
            if row.name.casefold() == folded:
                return row
        msg = f"There is no row named {key}"
        raise InvalidDataError(msg)


def new_row_id() -> str:
    """Return a fresh, random row id."""
    return secrets.token_hex(4)


def load(text: object) -> Document:
    """
    Return the document kept in the config, or an empty one when there is none or it is broken.

    :param text: The raw config value.
    """
    if not isinstance(text, str) or not text:
        return Document()
    try:
        return parse(json.loads(text))
    except ValueError, InvalidDataError:
        return Document()


def parse(data: object) -> Document:
    """
    Return a document from JSON values, as the editor sends it, after checking every field.

    :param data: The decoded JSON.
    """
    if not isinstance(data, dict):
        raise InvalidDataError("Expected an object with rows and inbox")
    raw_rows = data.get("rows", [])
    if not isinstance(raw_rows, list) or len(raw_rows) > MAX_ROWS:
        raise InvalidDataError(f"Expected a list of at most {MAX_ROWS} rows")
    rows: list[Row] = []
    ids: set[str] = set()
    for raw in raw_rows:
        row = _parse_row(raw)
        if row.id in ids:
            raise InvalidDataError(f"Two rows have the id {row.id}")
        ids.add(row.id)
        rows.append(row)
    inbox = _uris(data.get("inbox", []), MAX_INBOX, "the inbox")
    return Document(rows=rows, inbox=inbox)


def _parse_row(raw: object) -> Row:
    """
    Return one row from JSON values.

    :param raw: The decoded JSON of the row.
    """
    if not isinstance(raw, dict):
        raise InvalidDataError("Expected a row as an object")
    row_id = raw.get("id") or new_row_id()
    if not isinstance(row_id, str) or not row_id.isalnum() or len(row_id) > 32:
        raise InvalidDataError("A row id is up to 32 letters and digits")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME:
        raise InvalidDataError(f"A row needs a name of at most {MAX_NAME} characters")
    subtitle = raw.get("subtitle") or ""
    if not isinstance(subtitle, str) or len(subtitle) > MAX_SUBTITLE:
        raise InvalidDataError(f"A subtitle is at most {MAX_SUBTITLE} characters")
    shuffle = raw.get("shuffle", False)
    if not isinstance(shuffle, bool):
        raise InvalidDataError("Shuffle is true or false")
    items = _uris(raw.get("items", []), MAX_ITEMS, f"row {name}")
    return Row(row_id, name.strip(), subtitle.strip(), shuffle, items)


def _uris(raw: object, limit: int, where: str) -> list[str]:
    """
    Return a list of uris without blanks or repeats, in order.

    :param raw: The decoded JSON list.
    :param limit: The most uris allowed.
    :param where: What holds the list, for the error message.
    """
    if not isinstance(raw, list):
        raise InvalidDataError(f"Expected a list of uris in {where}")
    uris: list[str] = []
    for entry in raw:
        if not isinstance(entry, str) or len(entry) > MAX_URI or "://" not in entry:
            raise InvalidDataError(f"{entry!r} in {where} is not a Music Assistant uri")
        uri = entry.strip()
        if uri not in uris:
            uris.append(uri)
    if len(uris) > limit:
        raise InvalidDataError(f"{where} holds more than {limit} items")
    return uris
