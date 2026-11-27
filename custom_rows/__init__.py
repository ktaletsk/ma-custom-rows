"""
Custom rows for the Discover page of Music Assistant.

Each instance of this plugin is one Discover row. Its title is the name of the instance and its
items are a list of Music Assistant uris from any music source: the library, a streaming service
or a radio directory. Items are added and removed from the menu of an item, or in the settings of
the instance. The plugin only arranges items the user already has access to; it fetches nothing
itself beyond looking those items up through the server.
"""

from __future__ import annotations

import asyncio
import random
import time
from typing import TYPE_CHECKING

from music_assistant_models.config_entries import (
    ConfigActionResult,
    ConfigEntry,
    ConfigValueOption,
)
from music_assistant_models.enums import ConfigEntryType, MediaType, ProviderFeature
from music_assistant_models.errors import MusicAssistantError
from music_assistant_models.helpers import create_uri
from music_assistant_models.media_items import (
    BrowseFolder,
    ItemMapping,
    MediaItemType,
    RecommendationFolder,
    UniqueList,
)

from music_assistant.models.plugin import PluginProvider

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.provider import ProviderManifest

    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType

SUPPORTED_FEATURES = {ProviderFeature.RECOMMENDATIONS}

CONF_HELP = "help"
CONF_ITEMS = "items"
CONF_ICON = "icon"
CONF_SUBTITLE = "subtitle"
CONF_SHUFFLE = "shuffle"

ACTION_ADD = "add_to_row"
ACTION_REMOVE = "remove_from_row"

ROW_ID = "row"
DEFAULT_ICON = "mdi-view-carousel-outline"
# how long a looked up item is reused, so opening Discover does not ask a service every time
CACHE_TTL = 3600
# the server gives up on a row after 30 s; answer with what is resolved well before that
RESOLVE_TIMEOUT = 20
RESOLVE_CONCURRENCY = 4
# the settings page waits for the names of the items; a slow one keeps its uri as its name
OPTIONS_TIMEOUT = 5
ALLOWED_TYPES = {
    MediaType.TRACK,
    MediaType.ALBUM,
    MediaType.ARTIST,
    MediaType.PLAYLIST,
    MediaType.RADIO,
    MediaType.PODCAST,
    MediaType.PODCAST_EPISODE,
    MediaType.AUDIOBOOK,
}


def _title(uri: str, item: MediaItemType | None) -> str:
    """
    Return how the settings page names an item of the row.

    :param uri: The uri the row holds the item under.
    :param item: The item that uri points at, None when it could not be looked up.
    """
    if item is None:
        return f"{uri} (not available)"
    kind = item.media_type.value.replace("_", " ").capitalize()
    return f"{item.name} · {kind}"


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize the plugin for one row."""
    return CustomRowsProvider(mass, manifest, config, SUPPORTED_FEATURES)


class CustomRowsProvider(PluginProvider):
    """One Discover row with items from any music source."""

    def __init__(
        self,
        mass: MusicAssistant,
        manifest: ProviderManifest,
        config: ProviderConfig,
        supported_features: set[ProviderFeature] | None = None,
    ) -> None:
        """
        Initialize the row with an empty cache of looked up items.

        :param mass: The server.
        :param manifest: The manifest of the plugin.
        :param config: The config of this instance.
        :param supported_features: The features this instance provides.
        """
        super().__init__(mass, manifest, config, supported_features)
        self._cache: dict[str, tuple[float, MediaItemType]] = {}
        self._warned: set[str] = set()

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return the settings of this row, with the items listed by name."""
        uris = self._uris()
        items = await self._resolve_all(uris, OPTIONS_TIMEOUT)
        return (
            ConfigEntry(key=CONF_HELP, type=ConfigEntryType.LABEL, required=False),
            ConfigEntry(
                key=CONF_ITEMS,
                type=ConfigEntryType.STRING,
                multi_value=True,
                required=False,
                default_value=[],
                # with options the app shows a multi-select of names instead of the uris
                options=[
                    ConfigValueOption(value=uri, title=_title(uri, item))
                    for uri, item in zip(uris, items, strict=True)
                ],
            ),
            ConfigEntry(
                key=CONF_ICON,
                type=ConfigEntryType.ICON,
                required=False,
                default_value=DEFAULT_ICON,
            ),
            ConfigEntry(key=CONF_SUBTITLE, type=ConfigEntryType.STRING, required=False),
            ConfigEntry(
                key=CONF_SHUFFLE,
                type=ConfigEntryType.BOOLEAN,
                required=False,
                default_value=False,
            ),
        )

    async def get_recommendations(self) -> list[RecommendationFolder]:
        """Return the row of this instance, from its settings only."""
        if not self._uris():
            return []
        icon = self.config.get_value(CONF_ICON)
        subtitle = self.config.get_value(CONF_SUBTITLE)
        return [
            RecommendationFolder(
                item_id=ROW_ID,
                provider=self.instance_id,
                name=self.name,
                icon=icon if isinstance(icon, str) and icon else DEFAULT_ICON,
                subtitle=subtitle if isinstance(subtitle, str) and subtitle else None,
                enabled_by_default=True,
            )
        ]

    async def get_recommendation_items(
        self, item_id: str
    ) -> UniqueList[MediaItemType | ItemMapping | BrowseFolder]:
        """
        Return the items of the row, in the configured order.

        An item that can not be looked up is left out, so one bad uri never empties the row.

        :param item_id: The item_id of the row, as returned by get_recommendations.
        """
        if item_id != ROW_ID:
            return UniqueList()
        items: list[MediaItemType] = []
        seen: set[str] = set()
        for item in await self._resolve_all(self._uris(), RESOLVE_TIMEOUT):
            # a library uri and a provider uri can point at the same item
            if item is None or not item.uri or item.uri in seen:
                continue
            seen.add(item.uri)
            items.append(item)
        if self.config.get_value(CONF_SHUFFLE):
            random.shuffle(items)
        return UniqueList(items)

    async def handle_menu_action(
        self, action_id: str, uri: str, player_id: str | None
    ) -> ConfigActionResult | None:
        """
        Add an item to this row or remove it.

        :param action_id: The id of the menu action in the manifest.
        :param uri: The uri of the item the menu belongs to.
        :param player_id: Not used: these actions need no player.
        """
        if action_id not in (ACTION_ADD, ACTION_REMOVE):
            return await super().handle_menu_action(action_id, uri, player_id)
        # the app shows the error of an unknown or unsuitable item
        item = await self._lookup(uri)
        library_item = await self._library_item(item)
        aliases = self._aliases(uri, item, library_item)
        current = self._uris()
        if action_id == ACTION_ADD:
            if aliases & set(current):
                return self._result("already_in_row", item.name)
            stored = library_item.uri if library_item and library_item.uri else item.uri or uri
            new = [*current, stored]
            key = "added"
        else:
            new = [entry for entry in current if entry not in aliases]
            if len(new) == len(current):
                return self._result("not_in_row", item.name)
            key = "removed"
        self.mass.config.set_raw_provider_config_value(self.instance_id, CONF_ITEMS, new)
        for alias in aliases:
            self._cache.pop(alias, None)
        return self._result(key, item.name)

    def _uris(self) -> list[str]:
        """Return the configured uris in order, without blanks or repeats."""
        value = self.config.get_value(CONF_ITEMS)
        if not isinstance(value, list):
            return []
        return list(dict.fromkeys(entry.strip() for entry in map(str, value) if entry.strip()))

    async def _resolve_all(self, uris: list[str], timeout: float) -> list[MediaItemType | None]:
        """
        Look up uris a few at a time, in order, with None for each one not found in time.

        :param uris: The uris to look up.
        :param timeout: Seconds to wait before answering with what is resolved so far.
        """
        slots: list[MediaItemType | None] = [None] * len(uris)
        semaphore = asyncio.Semaphore(RESOLVE_CONCURRENCY)

        async def fill(index: int, uri: str) -> None:
            async with semaphore:
                slots[index] = await self._resolve(uri)

        try:
            async with asyncio.timeout(timeout):
                await asyncio.gather(*(fill(index, uri) for index, uri in enumerate(uris)))
        except TimeoutError:
            self.logger.warning("Looking up the items of %s took too long; showing part", self.name)
        return slots

    async def _resolve(self, uri: str) -> MediaItemType | None:
        """
        Return the item a uri points at, preferring its library copy, or None when it fails.

        :param uri: A Music Assistant uri of a media item.
        """
        cached = self._cache.get(uri)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        try:
            item = await self._lookup(uri)
            result = await self._library_item(item) or item
        except (MusicAssistantError, KeyError, ValueError) as err:
            if uri not in self._warned:
                self._warned.add(uri)
                self.logger.warning("Leaving %s out of %s: %s", uri, self.name, err)
            return None
        self._warned.discard(uri)
        self._cache[uri] = (time.monotonic() + CACHE_TTL, result)
        return result

    async def _library_item(self, item: MediaItemType) -> MediaItemType | None:
        """
        Return the library copy of an item, None when it is not in the library.

        :param item: The item as a provider or the library returned it.
        """
        if item.provider == "library":
            return item
        # an episode has no library row of its own
        if item.media_type == MediaType.PODCAST_EPISODE:
            return None
        try:
            controller = self.mass.music.get_controller(item.media_type)
        except NotImplementedError:
            return None
        return await controller.get_library_item_by_prov_id(item.item_id, item.provider)

    async def _lookup(self, uri: str) -> MediaItemType:
        """
        Return the media item a uri points at, raising when it is not one a row can hold.

        :param uri: A Music Assistant uri of a media item.
        """
        # raises MediaNotFoundError for an unknown item
        item = await self.mass.music.get_item_by_uri(uri)
        if isinstance(item, BrowseFolder) or item.media_type not in ALLOWED_TYPES:
            msg = f"{item.name} can not be added to a row"
            raise MusicAssistantError(msg)
        return item

    @staticmethod
    def _aliases(uri: str, item: MediaItemType, library_item: MediaItemType | None) -> set[str]:
        """
        Return every uri this row may hold the item under.

        :param uri: The uri the menu action was given.
        :param item: The item that uri points at.
        :param library_item: The library copy of the item, if any.
        """
        aliases = {uri}
        for found in (item, library_item):
            if found is None:
                continue
            if found.uri:
                aliases.add(found.uri)
            for mapping in found.provider_mappings:
                aliases.add(
                    create_uri(found.media_type, mapping.provider_instance, mapping.item_id)
                )
                aliases.add(create_uri(found.media_type, mapping.provider_domain, mapping.item_id))
        return aliases

    def _result(self, key: str, item_name: str) -> ConfigActionResult:
        """
        Return the message the app shows after a menu action.

        :param key: The key of the message in config_actions of strings.json.
        :param item_name: The name of the item the action was for.
        """
        messages = {
            "added": "Added “{0}” to {1}",
            "already_in_row": "“{0}” is already in {1}",
            "removed": "Removed “{0}” from {1}",
            "not_in_row": "“{0}” is not in {1}",
        }
        return ConfigActionResult(
            message=messages[key].format(item_name, self.name),
            translation_key=key,
            translation_args=[item_name, self.name],
        )
