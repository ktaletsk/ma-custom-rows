"""Tests of the plugin, loaded by a real server."""

import json
import logging
from typing import Any, cast

import pytest
from music_assistant_models.config_entries import ConfigActionResult
from music_assistant_models.enums import ProviderTier
from music_assistant_models.errors import InvalidDataError, MusicAssistantError

from custom_rows import CustomRowsProvider, store
from music_assistant.mass import MusicAssistant
from music_assistant.models.plugin import PluginProvider
from tests import DOMAIN

MISSING = "library://playlist/999999"


class FakeRequest:
    """The parts of an aiohttp request the page reads."""

    def __init__(self, method: str, query: dict[str, str] | None = None, body: Any = None) -> None:
        """
        Make a request.

        :param method: The HTTP method.
        :param query: The query of the address.
        :param body: The JSON body, if any.
        """
        self.method = method
        self.query = query or {}
        self._body = body

    async def json(self) -> Any:
        """Return the JSON body."""
        if isinstance(self._body, str):
            return json.loads(self._body)
        return self._body


async def _plugin(mass: MusicAssistant) -> CustomRowsProvider:
    """
    Add the plugin and return it once loaded.

    :param mass: The server.
    """
    step = await mass.config.setup_provider(DOMAIN)
    assert step.result is not None
    provider = mass.get_provider(step.result["instance_id"])
    # the server imports the plugin as a module of its own, so the class is another object
    assert isinstance(provider, PluginProvider)
    assert type(provider).__name__ == CustomRowsProvider.__name__
    return cast("CustomRowsProvider", provider)


async def _playlist_uris(mass: MusicAssistant, *names: str) -> list[str]:
    """
    Create library playlists, which needs no network, and return their uris.

    :param mass: The server.
    :param names: The names of the playlists.
    """
    uris = []
    for name in names:
        playlist = await mass.music.playlists.create_playlist(name)
        assert playlist.uri
        uris.append(playlist.uri)
    return uris


async def _page(
    provider: CustomRowsProvider, method: str, path: str, query: Any = None, body: Any = None
) -> tuple[int, Any]:
    """
    Send a request to the editor page and return its status and its JSON or text.

    :param provider: The plugin.
    :param method: The HTTP method.
    :param path: The path after the page's root.
    :param query: The query of the address.
    :param body: The JSON body.
    """
    response = await provider.handle_page_request(
        cast("Any", FakeRequest(method, query, body)), path
    )
    text = cast("Any", response).text
    if response.content_type == "application/json":
        return response.status, json.loads(text)
    return response.status, text


async def _names(provider: CustomRowsProvider, row_id: str) -> list[str]:
    """
    Return the names of the items of a row.

    :param provider: The plugin.
    :param row_id: The id of the row.
    """
    return [item.name for item in await provider.get_recommendation_items(row_id)]


def test_store_checks_what_it_keeps() -> None:
    """A document gets ids for new rows, drops repeated uris, and refuses bad values."""
    document = store.parse(
        {"rows": [{"name": " ☕ Chill ", "items": ["a://radio/1", "a://radio/1"]}], "inbox": []}
    )
    (row,) = document.rows
    assert row.name == "☕ Chill"
    assert row.id.isalnum()
    assert row.items == ["a://radio/1"]
    assert store.load(document.to_json()).to_dict() == document.to_dict()
    assert store.load("not json").rows == []
    bad: object
    for bad in (
        {"rows": [{"name": ""}]},
        {"rows": [{"name": "x", "items": ["no uri"]}]},
        {"rows": [{"id": "a", "name": "x"}, {"id": "a", "name": "y"}]},
        {"rows": [{"name": "x", "shuffle": "yes"}]},
        [],
    ):
        with pytest.raises(InvalidDataError):
            store.parse(bad)


async def test_provider_loads(mass: MusicAssistant) -> None:
    """The server loads the plugin from this repository as a community provider."""
    manifest = mass.get_provider_manifest(DOMAIN)
    assert manifest.tier == ProviderTier.COMMUNITY
    assert not manifest.multi_instance


async def test_rows_on_discover(mass: MusicAssistant, caplog: pytest.LogCaptureFixture) -> None:
    """Each row with items is a Discover row; its items keep their order, once each."""
    first, second = await _playlist_uris(mass, "First", "Second")
    provider = await _plugin(mass)
    assert await provider.get_recommendations() == []
    document = store.parse(
        {
            "rows": [
                {
                    "id": "kids",
                    "name": "🧸 Kids",
                    "subtitle": "Little ones",
                    "items": [second, MISSING, first],
                },
                {"id": "empty", "name": "Empty"},
            ]
        }
    )
    provider.save(document)
    (row,) = await provider.get_recommendations()
    assert (row.item_id, row.name, row.subtitle) == ("kids", "🧸 Kids", "Little ones")
    assert row.uri == f"{provider.instance_id}://folder/kids"

    with caplog.at_level(logging.WARNING):
        assert await _names(provider, "kids") == ["Second", "First"]
        assert await _names(provider, "kids") == ["Second", "First"]
    assert sum(MISSING in record.getMessage() for record in caplog.records) == 1
    assert await _names(provider, "unknown") == []

    rows = await mass.music.recommendations.get_recommendations()
    assert [r.name for r in rows if r.provider == provider.instance_id] == ["🧸 Kids"]
    items = await mass.music.recommendations.get_recommendation_items(
        provider=provider.instance_id, item_id="kids"
    )
    assert [item.name for item in items] == ["Second", "First"]


async def test_shuffle_keeps_the_items(mass: MusicAssistant) -> None:
    """A shuffled row holds the same items."""
    uris = await _playlist_uris(mass, "A", "B", "C", "D")
    provider = await _plugin(mass)
    provider.save(
        store.parse({"rows": [{"id": "mix", "name": "Mix", "shuffle": True, "items": uris}]})
    )
    assert sorted(await _names(provider, "mix")) == ["A", "B", "C", "D"]


async def test_menu_action_fills_the_inbox(mass: MusicAssistant) -> None:
    """The menu action adds an item to the inbox once, and refuses an unknown one."""
    (uri,) = await _playlist_uris(mass, "Later")
    provider = await _plugin(mass)
    result = await provider.handle_menu_action("add_to_inbox", uri, None)
    assert isinstance(result, ConfigActionResult)
    assert result.translation_key == "added_to_inbox"
    result = await provider.handle_menu_action("add_to_inbox", uri, None)
    assert isinstance(result, ConfigActionResult)
    assert result.translation_key == "already_in_inbox"
    assert provider.load().inbox == [uri]
    with pytest.raises(MusicAssistantError):
        await provider.handle_menu_action("add_to_inbox", MISSING, None)


async def test_editor_page(mass: MusicAssistant) -> None:
    """The page serves the editor, and its API stores rows and names their items."""
    first, second = await _playlist_uris(mass, "First", "Second")
    provider = await _plugin(mass)

    status, html = await _page(provider, "GET", "")
    assert status == 200
    assert "<title>Custom rows</title>" in html

    status, state = await _page(provider, "GET", "api/state")
    assert (status, state) == (200, {"rows": [], "inbox": []})

    body = {"rows": [{"id": "", "name": "Новый ряд", "items": [first, MISSING]}], "inbox": [second]}
    status, state = await _page(provider, "PUT", "api/state", body=body)
    assert status == 200
    (row,) = state["rows"]
    assert row["id"]
    assert row["name"] == "Новый ряд"
    assert [(i["name"], i["kind"], i["available"]) for i in row["items"]] == [
        ("First", "playlist", True),
        (MISSING, "", False),
    ]
    assert [i["name"] for i in state["inbox"]] == ["Second"]
    assert provider.load().rows[0].items == [first, MISSING]

    status, error = await _page(provider, "PUT", "api/state", body={"rows": [{"name": ""}]})
    assert status == 400
    assert error["error"]
    assert provider.load().rows[0].name == "Новый ряд"

    status, item = await _page(provider, "GET", "api/item", {"uri": second})
    assert (status, item["uri"], item["name"]) == (200, second, "Second")
    status, _ = await _page(provider, "GET", "api/item", {"uri": MISSING})
    assert status == 404

    status, found = await _page(provider, "GET", "api/search", {"q": "x"})
    assert (status, found) == (200, [])
    status, _ = await _page(provider, "GET", "no/such/page")
    assert status == 404


async def test_agent_tools(mass: MusicAssistant) -> None:
    """Agents make a row, add and remove an item by uri, and list the rows."""
    (uri,) = await _playlist_uris(mass, "Bluey")
    provider = await _plugin(mass)

    created = await provider.handle_mcp_tool(
        "create_row", {"name": "🧸 Kids", "subtitle": None}, None
    )
    row_id = created["created"]["id"]
    with pytest.raises(InvalidDataError):
        await provider.handle_mcp_tool("create_row", {"name": "🧸 kids", "subtitle": None}, None)

    added = await provider.handle_mcp_tool("add_to_row", {"row": "🧸 kids", "uri": uri}, None)
    assert added == {"row": "🧸 Kids", "item": "Bluey", "uri": uri, "changed": True}
    again = await provider.handle_mcp_tool("add_to_row", {"row": row_id, "uri": uri}, None)
    assert again["changed"] is False

    listed = await provider.handle_mcp_tool("list_rows", {"with_items": True}, None)
    assert listed == {
        "rows": [
            {"id": row_id, "name": "🧸 Kids", "count": 1, "items": [{"uri": uri, "name": "Bluey"}]}
        ]
    }
    assert await _names(provider, row_id) == ["Bluey"]

    removed = await provider.handle_mcp_tool(
        "remove_from_row", {"row": "🧸 Kids", "uri": uri}, None
    )
    assert removed["changed"] is True
    assert provider.load().rows[0].items == []

    with pytest.raises(InvalidDataError):
        await provider.handle_mcp_tool("add_to_row", {"row": "Nope", "uri": uri}, None)
