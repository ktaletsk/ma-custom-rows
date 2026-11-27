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

## Checked by hand (2026-11-26, MA Dev Server app on HA, nightly 2.11.0.dev2026112703)
The plugin was loaded through `provider_repo: ktaletsk/ma-custom-rows` (commit `bfb4fc2`).
- It appears in the Marketplace under Plugins as "Custom rows" (Community, Beta) and installs
  without a setup flow. The settings page shows the help line, the Items list, the icon picker,
  the subtitle and shuffle.
- Renaming the instance to "☕ Chill" works. **The ⋮ menu of an item shows a "☕ Chill" submenu
  (the instance name)** with "Add to this row" and "Remove from this row", as DEVELOPMENT.md
  says.
- Adding two RadioBrowser stations shows 'Added "…" to ☕ Chill'. Adding one again shows '"…" is
  already in ☕ Chill'.
- Discover shows the "☕ Chill" row with both stations, and MA's "Top Picks for You" also picks
  from it. "View all" opens the full row (Discover / ☕ Chill). A station played in the web
  player.

## Not verified yet
- Reorder/hide on Discover surviving a reload, which proves the row uri is stable. The uri
  is derived from the instance id and asserted in a test, but nobody has clicked through this.
- Remove from the UI (covered by tests only), and Apple Music / SiriusXM uris, which need those
  accounts in the dev app.
- Two rows side by side in the UI (covered by tests only).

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
