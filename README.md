# Custom rows for Music Assistant

Make your own rows on the **Discover** page of [Music Assistant](https://music-assistant.io),
such as "🧸 Kids" or "🍷 Dinner". A row can mix items from any of your music sources: a playlist
of a streaming service, a radio station, a podcast and a playlist of your library can sit side by
side. Tapping an item plays it from its own source.

![A custom "☕ Chill" row with two radio stations on the Discover page](docs/discover.png)

The plugin only arranges items that are already in your library or on your music sources. It
fetches nothing on its own and sends nothing anywhere.

## Setting it up

Add the plugin once: **Settings → Plugins → Add plugin → Custom rows**. Then open **Custom rows**
in Music Assistant's main menu. That's the editor, where all your rows live.

## The editor

- **New row** makes a row. Give it a name, which is its title on Discover, and optionally a
  subtitle. An emoji at the start of the name, such as "🧸 Kids", works as the row's logo.
- **Add items** by searching your music sources, or by pasting a Music Assistant uri.
- Each item shows its artwork, name, kind and uri. Reorder items by dragging them or with ↑ ↓,
  and remove one with ✕.
- **Shuffle** shows a row's items in a random order each time Discover loads.
- Drag rows in the list to set their default order. **Delete row** removes one.
- Changes save as you go. A row with no items stays off Discover.

## Collecting items while you browse

Open the **⋮** menu of any track, album, artist, playlist, radio station, podcast, episode or
audiobook, then **Custom rows → Add to Custom rows inbox**. The item waits in the editor's
**Inbox** until you put it in a row.

## Ordering and hiding rows on Discover

On the Discover page, use the edit button (pencil) to reorder or hide rows, custom ones included.
Music Assistant remembers this per user.

## For AI assistants

Assistants that use Music Assistant's MCP server, such as Home Assistant Assist, get four tools:
`list_rows`, `create_row`, `add_to_row` and `remove_from_row`. They take a row by name or id
and items by uri, for example "add library://playlist/12 to 🧸 Kids".

## Limits

- Rows are the same for every user of the server. Items from music sources a user can't see are
  left out for that user.
- Discover shows the plugin's logo next to every custom row. Music Assistant has no per-row
  image, so use an emoji in the name instead.
- The editor and the inbox need the `library.write` permission.
- An item that can no longer be found, such as a removed playlist, is skipped with a warning in
  the log and marked in the editor. The rest of the row still shows.
- Looked-up items are kept in memory for an hour, so Discover doesn't ask a streaming service
  again on every visit.

## How this differs from Smart Playlists

Music Assistant's Smart Playlists plugin builds track playlists from rules, and shows them all in
one "Smart Playlists" row. Custom rows lets you hand-pick anything, including radio stations,
podcasts and playlists from any service, into as many named rows as you like. A smart playlist
can be an item in a custom row.

## How this relates to Tags

Music Assistant plans a Tags feature
([backlog#393](https://github.com/music-assistant/backlog/issues/393)) with tag pages and sidebar
shortcuts, but without Discover rows. Custom rows fills that gap today. Once tags exist, a row
built from a tag would be a natural next step (see Ideas).

## Ideas

1. **Per-user rows**, so each member of the household gets their own.
2. **Tag rows**: "items tagged X", once Music Assistant ships tags.
3. **A row of a podcast's newest episodes.**

## Development

Requires [uv](https://docs.astral.sh/uv/) and, for the dev server, ffmpeg 8 or newer.

```sh
uv sync
scripts/run.sh          # a dev server at http://localhost:8095 that loads this repository
uv run pytest           # boots a real server and tests the plugin
uv run ruff check . && uv run ruff format . && uv run mypy && uv run codespell
```

| Path | What it is |
|---|---|
| `custom_rows/__init__.py` | The plugin: Discover rows, the inbox menu action and the tools for assistants. |
| `custom_rows/store.py` | The rows and the inbox, kept as one JSON value in the plugin's config. |
| `custom_rows/page.py` | The editor page's JSON API. |
| `custom_rows/editor.html` | The editor itself, with no outside scripts or styles. |
| `custom_rows/manifest.json` | Its type, domain, name, page, menu action, tools and code owners. |
| `custom_rows/strings.json` | Its texts in English. |
| `tests/` | Tests against a real server (`music_assistant.testing`). |

The server version it's developed against is the `music-assistant` line in `pyproject.toml`.
Move it with `uv run python scripts/server_pin.py <version>` and then `uv lock`. The
[community catalog rules](https://github.com/music-assistant/.github/blob/main/COMMUNITY_CATALOG_RULES.md)
and the [developer documentation](https://developers.music-assistant.io/building-a-provider/)
cover the rest.

## Licence

Apache-2.0, like Music Assistant.
