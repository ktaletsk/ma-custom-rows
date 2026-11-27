# Custom rows for Music Assistant

Make your own rows on the **Discover** page of [Music Assistant](https://music-assistant.io),
such as "🧸 Kids" or "🍷 Dinner". A row can mix items from any of your music sources: a playlist
of a streaming service, a radio station, a podcast and a playlist of your library can sit side by
side. Tapping an item plays it from its own source.

![A custom "☕ Chill" row with two radio stations on the Discover page](docs/discover.png)

The plugin only arranges items that are already in your library or on your music sources. It
fetches nothing on its own and sends nothing anywhere.

## Adding a row

1. Go to **Settings → Plugins → Add plugin → Custom rows**.
2. Name the new instance after the row, such as `🧸 Kids`. The name is the title of the row.
3. Optionally pick an icon, set a subtitle, or switch on **Shuffle** to show the items in a
   random order each time Discover loads.

Each instance of the plugin is one row. Add the plugin again for each new row. Disable an
instance to hide its row without losing its items, or remove it to delete the row.

## Adding items

Open the **⋮** menu of any track, album, artist, playlist, radio station, podcast, episode or
audiobook, choose the row's name, then **Add to this row**. **Remove from this row** takes it out
again.

You can also edit the list in the instance's settings. **Items** holds one Music Assistant uri per
entry, such as `library://playlist/12` or `radiobrowser://radio/<id>`, in the order they show.

A row with no items doesn't show up on Discover.

## Ordering and hiding rows

On the Discover page, use the edit button (pencil) to reorder or hide rows, custom ones included.
Music Assistant remembers this per user.

## Limits

- One row per instance, so seven rows mean seven entries under Settings → Plugins.
- Rows are the same for every user of the server. Items from music sources a user can't see are
  left out for that user.
- An item that can no longer be found, such as a removed playlist, is skipped with a warning in
  the log. The rest of the row still shows.
- Items looked up on a streaming service are kept in memory for an hour, so Discover doesn't ask
  the service again on every visit.

## How this relates to Tags

Music Assistant plans a Tags feature
([backlog#393](https://github.com/music-assistant/backlog/issues/393)) with tag pages and sidebar
shortcuts, but without Discover rows. Custom rows fills that gap today. Once tags exist, a row
built from a tag would be a natural next step (see Ideas).

## Ideas

1. **An editor page**: one instance holds many rows, with drag-to-order items and a search over
   the library, on a provider page in Music Assistant's menu.
2. **Per-user rows**, so each member of the household gets their own.
3. **Tag rows**: "items tagged X", once Music Assistant ships tags.
4. **A row of a podcast's newest episodes.**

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
| `custom_rows/__init__.py` | The plugin. |
| `custom_rows/manifest.json` | Its type, domain, name, menu actions and code owners. |
| `custom_rows/strings.json` | Its texts in English. |
| `tests/` | Tests against a real server (`music_assistant.testing`). |

The server version it's developed against is the `music-assistant` line in `pyproject.toml`.
Move it with `uv run python scripts/server_pin.py <version>` and then `uv lock`. The
[community catalog rules](https://github.com/music-assistant/.github/blob/main/COMMUNITY_CATALOG_RULES.md)
and the [developer documentation](https://developers.music-assistant.io/building-a-provider/)
cover the rest.

## Licence

Apache-2.0, like Music Assistant.
