"""
Custom rows for the Discover page of Music Assistant.

One instance of this plugin holds any number of Discover rows. Each row has a name, an optional
subtitle and an ordered list of items from any music source: the library, a streaming service, a
radio directory or a podcast. The rows are made and edited on the plugin's own page in the main
menu of the app. The menu of a media item adds it to the plugin's inbox, from where the editor
places it in a row, and AI assistants can manage rows through the plugin's tools. The plugin only
arranges items the user already has access to; it fetches nothing itself beyond looking those
items up through the server.
"""

from __future__ import annotations

import asyncio
import random
import time
from typing import TYPE_CHECKING, Any

from music_assistant_models.config_entries import ConfigActionResult, ConfigEntry
from music_assistant_models.enums import ConfigEntryType, MediaType, ProviderFeature
from music_assistant_models.errors import InvalidDataError, MusicAssistantError
from music_assistant_models.helpers import create_uri
from music_assistant_models.media_items import (
    BrowseFolder,
    ItemMapping,
    MediaItemType,
    RecommendationFolder,
    UniqueList,
)

from music_assistant.models.plugin import PluginProvider

from . import page, store

if TYPE_CHECKING:
    from aiohttp import web
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.provider import ProviderManifest

    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType

SUPPORTED_FEATURES = {ProviderFeature.RECOMMENDATIONS}

CONF_HELP = "help"
# the rows and the inbox, as one JSON document; the editor page changes it, not the settings
CONF_DATA = "data"

ACTION_ADD_TO_INBOX = "add_to_inbox"

# how long a looked up item is reused, so opening Discover does not ask a service every time
CACHE_TTL = 3600
# the server gives up on a row after 30 s; answer with what is resolved well before that
RESOLVE_TIMEOUT = 20
RESOLVE_CONCURRENCY = 4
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


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize the plugin."""
    return CustomRowsProvider(mass, manifest, config, SUPPORTED_FEATURES)


class CustomRowsProvider(PluginProvider):
    """Discover rows with items from any music source, made on the plugin's page."""

    def __init__(
        self,
        mass: MusicAssistant,
        manifest: ProviderManifest,
        config: ProviderConfig,
        supported_features: set[ProviderFeature] | None = None,
    ) -> None:
        """
        Initialize the plugin with an empty cache of looked up items.

        :param mass: The server.
        :param manifest: The manifest of the plugin.
        :param config: The config of this instance.
        :param supported_features: The features this instance provides.
        """
        super().__init__(mass, manifest, config, supported_features)
        self._cache: dict[str, tuple[float, MediaItemType]] = {}
        self._warned: set[str] = set()

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return the settings: a pointer to the editor, and the hidden rows."""
        return (
            ConfigEntry(key=CONF_HELP, type=ConfigEntryType.LABEL, required=False),
            ConfigEntry(
                key=CONF_DATA,
                type=ConfigEntryType.STRING,
                required=False,
                default_value="",
                hidden=True,
            ),
        )

    def load(self) -> store.Document:
        """Return the rows and the inbox as stored now."""
        return store.load(self.config.get_value(CONF_DATA))

    def save(self, document: store.Document) -> None:
        """
        Store the rows and the inbox.

        :param document: The rows and the inbox to keep.
        """
        self.mass.config.set_raw_provider_config_value(
            self.instance_id, CONF_DATA, document.to_json()
        )

    async def get_recommendations(self) -> list[RecommendationFolder]:
        """Return a row for each row with items, from the stored rows only."""
        return [
            RecommendationFolder(
                item_id=row.id,
                provider=self.instance_id,
                name=row.name,
                subtitle=row.subtitle or None,
                enabled_by_default=True,
            )
            for row in self.load().rows
            if row.items
        ]

    async def get_recommendation_items(
        self, item_id: str
    ) -> UniqueList[MediaItemType | ItemMapping | BrowseFolder]:
        """
        Return the items of a row, in their order.

        An item that can not be looked up is left out, so one bad uri never empties the row.

        :param item_id: The id of the row, as returned by get_recommendations.
        """
        row = next((row for row in self.load().rows if row.id == item_id), None)
        if row is None:
            return UniqueList()
        items: list[MediaItemType] = []
        seen: set[str] = set()
        for item in await self.resolve_all(row.items, RESOLVE_TIMEOUT):
            # a library uri and a provider uri can point at the same item
            if item is None or not item.uri or item.uri in seen:
                continue
            seen.add(item.uri)
            items.append(item)
        if row.shuffle:
            random.shuffle(items)
        return UniqueList(items)

    async def handle_menu_action(
        self, action_id: str, uri: str, player_id: str | None
    ) -> ConfigActionResult | None:
        """
        Add an item to the inbox, from where the editor puts it in a row.

        :param action_id: The id of the menu action in the manifest.
        :param uri: The uri of the item the menu belongs to.
        :param player_id: Not used: this action needs no player.
        """
        if action_id != ACTION_ADD_TO_INBOX:
            return await super().handle_menu_action(action_id, uri, player_id)
        item, stored, aliases = await self.lookup_for_storing(uri)
        document = self.load()
        if aliases & set(document.inbox):
            key = "already_in_inbox"
        else:
            document.inbox.append(stored)
            self.save(document)
            key = "added_to_inbox"
        messages = {
            "added_to_inbox": "Added “{0}” to the inbox. Open Custom rows to put it in a row.",
            "already_in_inbox": "“{0}” is already in the inbox of Custom rows.",
        }
        return ConfigActionResult(
            message=messages[key].format(item.name),
            translation_key=key,
            translation_args=[item.name],
        )

    async def handle_mcp_tool(
        self, tool_id: str, arguments: dict[str, Any], player_id: str | None
    ) -> dict[str, Any]:
        """
        Run a tool for AI assistants: list rows, make a row, or add or remove an item.

        :param tool_id: The id of the tool in the manifest.
        :param arguments: The arguments, checked against the tool's input schema.
        :param player_id: Not used: these tools need no player.
        """
        if tool_id == "list_rows":
            return {"rows": await self._describe_rows(names_only=not arguments.get("with_items"))}
        document = self.load()
        if tool_id == "create_row":
            name = str(arguments["name"]).strip()
            if any(row.name.casefold() == name.casefold() for row in document.rows):
                raise InvalidDataError(f"A row named {name} already exists")
            data = document.to_dict()
            data["rows"].append({"name": name, "subtitle": arguments.get("subtitle") or ""})
            document = store.parse(data)
            self.save(document)
            return {"created": document.rows[-1].to_dict()}
        if tool_id in ("add_to_row", "remove_from_row"):
            row = document.row(str(arguments["row"]))
            uri = str(arguments["uri"]).strip()
            item, stored, aliases = await self.lookup_for_storing(uri)
            if tool_id == "add_to_row":
                done = not aliases & set(row.items)
                if done:
                    row.items.append(stored)
            else:
                before = len(row.items)
                row.items = [entry for entry in row.items if entry not in aliases]
                done = len(row.items) < before
            if done:
                self.save(store.parse(document.to_dict()))
            return {"row": row.name, "item": item.name, "uri": stored, "changed": done}
        return await super().handle_mcp_tool(tool_id, arguments, player_id)

    async def handle_page_request(self, request: web.Request, path: str) -> web.StreamResponse:
        """
        Serve the editor of the rows and its JSON API.

        :param request: The request to the page.
        :param path: The part of the address after the page's root.
        """
        return await page.handle(self, request, path)

    def describe(self, uri: str, item: MediaItemType | ItemMapping | None) -> dict[str, Any]:
        """
        Return what the editor shows of an item.

        :param uri: The uri the item is kept under.
        :param item: The item, None when it could not be looked up.
        """
        if item is None:
            return {"uri": uri, "name": uri, "kind": "", "detail": "", "available": False}
        detail = ""
        artists = getattr(item, "artists", None)
        if artists:
            detail = ", ".join(artist.name for artist in artists)
        elif item.provider != "library" and (prov := self.mass.get_provider(item.provider)):
            detail = prov.name
        return {
            "uri": uri,
            "name": item.name,
            "kind": item.media_type.value,
            "detail": detail,
            "available": True,
        }

    async def _describe_rows(self, *, names_only: bool) -> list[dict[str, Any]]:
        """
        Return the rows for an assistant, with their items by name and uri unless asked not to.

        :param names_only: Leave out the items.
        """
        rows: list[dict[str, Any]] = []
        for row in self.load().rows:
            entry: dict[str, Any] = {"id": row.id, "name": row.name, "count": len(row.items)}
            if not names_only:
                items = await self.resolve_all(row.items, RESOLVE_TIMEOUT)
                entry["items"] = [
                    {"uri": uri, "name": item.name if item else None}
                    for uri, item in zip(row.items, items, strict=True)
                ]
            rows.append(entry)
        return rows

    async def lookup_for_storing(self, uri: str) -> tuple[MediaItemType, str, set[str]]:
        """
        Return the item of a uri, the uri to keep it under and every uri it may be kept under.

        An item is kept under its library uri when it has one, so the same item from the menu
        of a provider's page and of the library is found once.

        :param uri: A Music Assistant uri of a media item.
        """
        item = await self.lookup(uri)
        library_item = await self._library_item(item)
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
        if library_item and library_item.uri:
            return item, library_item.uri, aliases
        return item, item.uri or uri, aliases

    async def resolve_all(self, uris: list[str], timeout: float) -> list[MediaItemType | None]:
        """
        Look up uris a few at a time, in order, with None for each one not found in time.

        :param uris: The uris to look up.
        :param timeout: Seconds to wait before answering with what is resolved so far.
        """
        slots: list[MediaItemType | None] = [None] * len(uris)
        semaphore = asyncio.Semaphore(RESOLVE_CONCURRENCY)

        async def fill(index: int, uri: str) -> None:
            async with semaphore:
                slots[index] = await self.resolve(uri)

        try:
            async with asyncio.timeout(timeout):
                await asyncio.gather(*(fill(index, uri) for index, uri in enumerate(uris)))
        except TimeoutError:
            self.logger.warning("Looking up %s items took too long; using part", len(uris))
        return slots

    async def resolve(self, uri: str) -> MediaItemType | None:
        """
        Return the item a uri points at, preferring its library copy, or None when it fails.

        :param uri: A Music Assistant uri of a media item.
        """
        cached = self._cache.get(uri)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        try:
            item = await self.lookup(uri)
            result = await self._library_item(item) or item
        except (MusicAssistantError, KeyError, ValueError) as err:
            if uri not in self._warned:
                self._warned.add(uri)
                self.logger.warning("Leaving %s out: %s", uri, err)
            return None
        self._warned.discard(uri)
        self._cache[uri] = (time.monotonic() + CACHE_TTL, result)
        return result

    async def lookup(self, uri: str) -> MediaItemType:
        """
        Return the media item a uri points at, raising when it is not one a row can hold.

        :param uri: A Music Assistant uri of a media item.
        """
        # raises MediaNotFoundError for an unknown item
        item = await self.mass.music.get_item_by_uri(uri)
        if isinstance(item, BrowseFolder) or item.media_type not in ALLOWED_TYPES:
            msg = f"{item.name} can not be added to a row"
            raise InvalidDataError(msg)
        return item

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
