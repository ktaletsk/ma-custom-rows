"""
The editor page of the plugin and the JSON API it talks to.

The server serves the page sandboxed in an origin of its own, so the page reaches the plugin only
through relative urls below its root:

- ``GET /``: the editor;
- ``GET api/state``: the rows and the inbox, with a name for each item;
- ``PUT api/state``: store the rows and the inbox the editor sends, after checking them;
- ``GET api/search?q=``: search the user's music sources;
- ``GET api/item?uri=``: look up one uri, to add a pasted one;
- ``GET img?uri=``: the artwork of an item.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import web
from music_assistant_models.enums import MediaType
from music_assistant_models.errors import MediaNotFoundError, MusicAssistantError

from . import store

if TYPE_CHECKING:
    from music_assistant_models.media_items import ItemMapping, MediaItemType

    from . import CustomRowsProvider

EDITOR = Path(__file__).parent / "editor.html"
STATE_TIMEOUT = 15
SEARCH_TYPES = [
    MediaType.PLAYLIST,
    MediaType.RADIO,
    MediaType.ALBUM,
    MediaType.ARTIST,
    MediaType.TRACK,
    MediaType.PODCAST,
    MediaType.AUDIOBOOK,
]
SEARCH_LIMIT = 6
IMAGE_SIZE = 160
_editor_html: str | None = None


async def handle(provider: CustomRowsProvider, request: web.Request, path: str) -> web.Response:
    """
    Answer one request to the page.

    :param provider: The plugin.
    :param request: The request.
    :param path: The part of the address after the page's root.
    """
    route = ROUTES.get((request.method, path.strip("/")))
    if route is None:
        return web.json_response({"error": "Not found"}, status=404)
    try:
        return await route(provider, request)
    except MediaNotFoundError as err:
        return web.json_response({"error": str(err)}, status=404)
    except MusicAssistantError as err:
        return web.json_response({"error": str(err)}, status=400)


async def _get_editor(_provider: CustomRowsProvider, _request: web.Request) -> web.Response:
    """Return the editor page."""
    return web.Response(text=await _editor(), content_type="text/html")


async def _get_state(provider: CustomRowsProvider, _request: web.Request) -> web.Response:
    """Return the rows and the inbox."""
    return web.json_response(await state(provider))


async def _put_state(provider: CustomRowsProvider, request: web.Request) -> web.Response:
    """Store the rows and the inbox the editor sends, and return them as stored."""
    try:
        body = await request.json()
    except ValueError as err:
        raise MusicAssistantError("The editor sent no valid JSON") from err
    provider.save(store.parse(body))
    return web.json_response(await state(provider))


async def _get_search(provider: CustomRowsProvider, request: web.Request) -> web.Response:
    """Return the search results for the query in q."""
    return web.json_response(await search(provider, request.query.get("q", "")))


async def _get_item(provider: CustomRowsProvider, request: web.Request) -> web.Response:
    """Return the item of the uri in uri, as it would be stored."""
    item, stored, _ = await provider.lookup_for_storing(request.query.get("uri", "").strip())
    return web.json_response(provider.describe(stored, item))


async def _get_image(provider: CustomRowsProvider, request: web.Request) -> web.Response:
    """Return the artwork of the item of the uri in uri."""
    return await _image(provider, request.query.get("uri", ""))


ROUTES: dict[
    tuple[str, str],
    Callable[[CustomRowsProvider, web.Request], Awaitable[web.Response]],
] = {
    ("GET", ""): _get_editor,
    ("GET", "index.html"): _get_editor,
    ("GET", "api/state"): _get_state,
    ("PUT", "api/state"): _put_state,
    ("GET", "api/search"): _get_search,
    ("GET", "api/item"): _get_item,
    ("GET", "img"): _get_image,
}


async def state(provider: CustomRowsProvider) -> dict[str, Any]:
    """
    Return the rows and the inbox, with what the editor shows of each item.

    :param provider: The plugin.
    """
    document = provider.load()
    uris = list(
        dict.fromkeys([*document.inbox, *(uri for row in document.rows for uri in row.items)])
    )
    items = dict(zip(uris, await provider.resolve_all(uris, STATE_TIMEOUT), strict=True))
    data = document.to_dict()
    for row in data["rows"]:
        row["items"] = [provider.describe(uri, items[uri]) for uri in row["items"]]
    data["inbox"] = [provider.describe(uri, items[uri]) for uri in data["inbox"]]
    return data


async def search(provider: CustomRowsProvider, query: str) -> list[dict[str, Any]]:
    """
    Return items of the user's music sources that match a search, a few of each kind.

    :param provider: The plugin.
    :param query: What the user typed.
    """
    if len(query.strip()) < 2:
        return []
    results = await provider.mass.music.search(query.strip(), SEARCH_TYPES, limit=SEARCH_LIMIT)
    found: list[MediaItemType | ItemMapping] = [
        *results.playlists,
        *results.radio,
        *results.albums,
        *results.artists,
        *results.tracks,
        *results.podcasts,
        *results.audiobooks,
    ]
    return [provider.describe(item.uri, item) for item in found if item.uri]


async def _image(provider: CustomRowsProvider, uri: str) -> web.Response:
    """
    Return the artwork of an item, or 404 when it has none.

    :param provider: The plugin.
    :param uri: The uri of the item.
    """
    item = await provider.resolve(uri)
    data = None
    if item is not None:
        data = await provider.mass.metadata.get_image_data_for_item(item, size=IMAGE_SIZE)
    if not data:
        return web.Response(status=404)
    return web.Response(
        body=data,
        content_type=_image_type(data),
        headers={"Cache-Control": "private, max-age=3600"},
    )


def _image_type(data: bytes) -> str:
    """
    Return the media type of image data from its first bytes.

    :param data: The image.
    """
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data[8:12] == b"WEBP":
        return "image/webp"
    if data.lstrip().startswith((b"<svg", b"<?xml")):
        return "image/svg+xml"
    return "image/jpeg"


async def _editor() -> str:
    """Return the editor page, read from the package once."""
    global _editor_html  # noqa: PLW0603 - read once, then kept for every request
    if _editor_html is None:
        _editor_html = await asyncio.to_thread(EDITOR.read_text, encoding="utf-8")
    return _editor_html
