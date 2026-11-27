"""Tests of the plugin, loaded by a real server."""

import logging
from typing import Any, cast

import pytest
from music_assistant_models.config_entries import ConfigActionResult
from music_assistant_models.enums import ProviderTier
from music_assistant_models.errors import MusicAssistantError

from custom_rows import CustomRowsProvider
from music_assistant.mass import MusicAssistant
from music_assistant.models.plugin import PluginProvider
from tests import DOMAIN

MISSING = "library://playlist/999999"


async def _add_row(mass: MusicAssistant, name: str, **values: Any) -> CustomRowsProvider:
    """
    Add an instance of the plugin with a name and settings, and return it once loaded.

    :param mass: The server.
    :param name: The name of the instance, which is the title of its row.
    :param values: Values of its settings, by key.
    """
    step = await mass.config.setup_provider(DOMAIN)
    assert step.result is not None
    instance_id = step.result["instance_id"]
    await mass.config.save_provider_config(DOMAIN, {"name": name, **values}, instance_id)
    provider = mass.get_provider(instance_id)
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


async def _names(provider: CustomRowsProvider) -> list[str]:
    """
    Return the names of the items of the row of an instance.

    :param provider: The instance.
    """
    return [item.name for item in await provider.get_recommendation_items("row")]


async def test_provider_loads(mass: MusicAssistant) -> None:
    """The server loads the plugin from this repository as a community provider."""
    assert mass.get_provider_manifest(DOMAIN).tier == ProviderTier.COMMUNITY


async def test_empty_row_is_hidden(mass: MusicAssistant) -> None:
    """A new instance without items offers no row."""
    provider = await _add_row(mass, "Empty")
    assert await provider.get_recommendations() == []
    assert await _names(provider) == []


async def test_row_and_items(mass: MusicAssistant, caplog: pytest.LogCaptureFixture) -> None:
    """The row carries the instance name and icon; its items keep their order, once each."""
    first, second = await _playlist_uris(mass, "First", "Second")
    provider = await _add_row(
        mass,
        "🧸 Kids",
        items=[second, first, second, MISSING],
        icon="mdi-teddy-bear",
        subtitle="For the little ones",
    )
    (row,) = await provider.get_recommendations()
    assert row.name == "🧸 Kids"
    assert row.item_id == "row"
    assert row.uri == f"{provider.instance_id}://folder/row"
    assert row.icon == "mdi-teddy-bear"
    assert row.subtitle == "For the little ones"

    with caplog.at_level(logging.WARNING):
        assert await _names(provider) == ["Second", "First"]
        assert await _names(provider) == ["Second", "First"]
    assert sum(MISSING in record.getMessage() for record in caplog.records) == 1


async def test_default_icon(mass: MusicAssistant) -> None:
    """A row without an icon of its own gets the default one."""
    (uri,) = await _playlist_uris(mass, "Only")
    provider = await _add_row(mass, "Plain", items=[uri])
    (row,) = await provider.get_recommendations()
    assert row.icon == "mdi-view-carousel-outline"
    assert row.subtitle is None


async def test_settings_name_the_items(mass: MusicAssistant) -> None:
    """The settings list the items by name and kind, in order, keeping a missing one's uri."""
    first, second = await _playlist_uris(mass, "First", "Second")
    provider = await _add_row(mass, "Named", items=[second, MISSING, first])
    entries = {entry.key: entry for entry in await provider.get_config_entries()}
    options = entries["items"].options
    assert [option.value for option in options] == [second, MISSING, first]
    assert [option.title for option in options] == [
        "Second · Playlist",
        f"{MISSING} (not available)",
        "First · Playlist",
    ]


async def test_shuffle_keeps_the_items(mass: MusicAssistant) -> None:
    """A shuffled row holds the same items."""
    uris = await _playlist_uris(mass, "A", "B", "C", "D")
    provider = await _add_row(mass, "Mixed", items=uris, shuffle=True)
    assert sorted(await _names(provider)) == ["A", "B", "C", "D"]


async def test_controller_serves_the_row(mass: MusicAssistant) -> None:
    """The recommendations controller lists the row and fetches its items."""
    uris = await _playlist_uris(mass, "One", "Two")
    provider = await _add_row(mass, "☕ Chill", items=uris)
    rows = await mass.music.recommendations.get_recommendations()
    assert [row.name for row in rows if row.provider == provider.instance_id] == ["☕ Chill"]
    items = await mass.music.recommendations.get_recommendation_items(
        provider=provider.instance_id, item_id="row"
    )
    assert [item.name for item in items] == ["One", "Two"]


async def test_menu_actions(mass: MusicAssistant) -> None:
    """Adding is idempotent, removing deletes the item, and the row follows each change."""
    first, second = await _playlist_uris(mass, "First", "Second")
    provider = await _add_row(mass, "🎄 Праздники", items=[first])
    assert await _names(provider) == ["First"]

    result = await provider.handle_menu_action("add_to_row", second, None)
    assert isinstance(result, ConfigActionResult)
    assert result.translation_key == "added"
    assert result.message == "Added “Second” to 🎄 Праздники"
    assert await _names(provider) == ["First", "Second"]

    result = await provider.handle_menu_action("add_to_row", second, None)
    assert isinstance(result, ConfigActionResult)
    assert result.translation_key == "already_in_row"
    assert mass.config.get_raw_provider_config_value(provider.instance_id, "items") == [
        first,
        second,
    ]

    result = await provider.handle_menu_action("remove_from_row", first, None)
    assert isinstance(result, ConfigActionResult)
    assert result.translation_key == "removed"
    assert await _names(provider) == ["Second"]

    result = await provider.handle_menu_action("remove_from_row", first, None)
    assert isinstance(result, ConfigActionResult)
    assert result.translation_key == "not_in_row"

    with pytest.raises(MusicAssistantError):
        await provider.handle_menu_action("add_to_row", MISSING, None)


async def test_two_rows(mass: MusicAssistant) -> None:
    """Two instances give two rows with their own uris."""
    first, second = await _playlist_uris(mass, "First", "Second")
    kids = await _add_row(mass, "Kids", items=[first])
    dinner = await _add_row(mass, "Dinner", items=[second])
    rows = {row.name: row for row in await mass.music.recommendations.get_recommendations()}
    assert rows["Kids"].uri != rows["Dinner"].uri
    assert await _names(kids) == ["First"]
    assert await _names(dinner) == ["Second"]
