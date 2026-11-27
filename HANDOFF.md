# Handoff: custom rows v0.1.0

## What was built
- `custom_rows/`: a Music Assistant `plugin` (`multi_instance`, `RECOMMENDATIONS`). Each
  instance is one Discover row: its title is the instance name, and it has `items` (a list of MA
  uris), `icon`, `subtitle` and `shuffle` settings.
- Row items are looked up through `mass.music.get_item_by_uri`, four at a time, in the configured
  order, within 20 s. The library copy of an item is preferred, and lookups are cached in memory
  for an hour. A uri that fails is skipped, with one warning per uri.
- Two menu actions, "Add to this row" and "Remove from this row" (`library.write`). Each stores
  the library uri when the item has one, and recognises the provider uris of the same item.
- Tests in `tests/test_provider.py` run against a real server: empty row, row fields, order,
  dedupe, unknown uri, shuffle, through the recommendations controller, menu actions with a
  Cyrillic/emoji row name, and two rows.
- `README.md` (user-facing), `CHANGELOG.md`. `scripts/rename.py` was removed as the template asks.

All five checks pass: `uv run pytest` (14 tests), `ruff check`, `ruff format --check`, `mypy` and
`codespell`.

## Checked in code (it was open in PLAN.md)
- `Scope.LIBRARY_WRITE == "library.write"`.
- The library lookup is `mass.music.get_controller(media_type).get_library_item_by_prov_id(item_id, provider)`.
- The row uri doesn't need to be set: `RecommendationFolder` derives `<instance_id>://folder/row`
  itself, and a test asserts it.
- `set_raw_provider_config_value` also updates the loaded provider's config in place, so a menu
  action shows up on the row without a reload (tested).
- The server imports the plugin as `music_assistant.providers.custom_rows`, so `isinstance` against
  the test's own import of the class is False. The tests check the class name instead.

## Not verified yet
- **Menu-action submenu naming**: whether the app shows the actions under the instance name
  ("🧸 Kids → Add to this row") or only the plugin name. DEVELOPMENT.md says instance name. This
  needs a look in the web UI.
- **Discover in the UI**: rows render, reorder/hide survives a reload, the row title opens
  `discover://…`, and an item plays in the web player.
- **Items from streaming services and radio**: tests use library playlists only, which need no
  network. Provider uris (RadioBrowser, Apple Music, SiriusXM) go through the same code path but
  haven't been run.
- The README screenshot `docs/discover.png` doesn't exist yet.

## Publishing (yours to do)
1. Create a public GitHub repository (suggested name `ma-custom-rows`) and push `main`.
2. In `custom_rows/manifest.json`, set `codeowners` to your handle and `documentation` to the
   repository's README url. Commit.
3. Tag `v0.1.0` and publish a GitHub release (not a pre-release).
4. Submit it with the community catalog's "Submit a provider" form.
5. Decide whether `PLAN.md` belongs in the public repository. It's left uncommitted.

## Trying it on your own server before admission
The catalog serves MA 2.11, beta and nightly only. The options and their trade-offs for your
setup are in `LOCAL_CONTEXT.md` (private). The local dev server (`scripts/run.sh`) needs no
changes to your server.
