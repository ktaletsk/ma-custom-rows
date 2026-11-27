# Handoff: custom rows v0.1.0

## What was built
- `custom_rows/`: a Music Assistant `plugin` (single instance, `RECOMMENDATIONS`) that holds any
  number of Discover rows. Each row has a stable random id (its Discover uri is
  `<instance_id>://folder/<id>`), a name, a subtitle, shuffle, and an ordered list of MA uris.
- `store.py`: the rows and an inbox, kept as one JSON value in a hidden config entry and
  checked on every write (limits on rows, items, lengths; uris only).
- `page.py` + `editor.html`: an editor page in MA's main menu (Extras → Custom rows). Make,
  rename, delete and drag-reorder rows; search the user's sources, paste a uri, reorder and
  remove items, each shown with artwork, name, kind and uri; an Inbox to sort into rows. It
  saves as you type. The page is self-contained: no outside scripts, styles or fonts.
- One menu action, "Add to Custom rows inbox" (`library.write`). A plugin's menu can't list the
  rows by name, so items collected while browsing wait in the Inbox.
- Tools for AI assistants: `list_rows`, `create_row`, `add_to_row`, `remove_from_row`.
- Items are looked up four at a time within 20 s, the library copy preferred, cached for an
  hour; a uri that fails is skipped with one warning.

All five checks pass: `uv run pytest` (13 tests), `ruff check`, `ruff format --check`, `mypy` and
`codespell`.

## Findings
- MA's Discover page shows the plugin's logo on a row, never the row's own icon, so rows have
  no icon setting. An emoji in the name is the logo.
- MA's settings page only sends changed values, so saving the plugin's settings never
  overwrites the hidden rows.
- The server imports the plugin as `music_assistant.providers.custom_rows`, so `isinstance`
  against the test's own import of the class is False. The tests check the class name instead.

## Checked by hand
- On the local dev server (2026-11-26): the editor opens from the sidebar; making a row, naming
  it with an emoji, a subtitle, searching RadioBrowser and adding three stations with artwork
  works; the row shows on Discover and survives a server restart; the ⋮ menu shows "Custom
  rows → Add to Custom rows inbox".
- Earlier, with one plugin per row on the HA Dev Server app: the row played in the web player
  and "View all" opened it.

## Not verified yet
- The Inbox flow end to end in the UI (tests cover it), drag-reordering by mouse, and the
  agent tools from a real assistant (tests cover them).
- Apple Music / SiriusXM uris, which need those accounts in the dev app.

## Proposed upstream
A menu action whose choices the plugin supplies when the menu opens, so "Add to row…" could
list the rows by name. Draft in `docs/upstream-proposal.md`, for you to post.

## Publishing (yours to do)
1. Done: the public repository is https://github.com/ktaletsk/ma-custom-rows.
2. Done: `codeowners` is `@ktaletsk` and `documentation` points at the README.
3. Tag `v0.1.0` and publish a GitHub release (not a pre-release).
4. Submit it with the community catalog's "Submit a provider" form.
5. Decide whether `PLAN.md` belongs in the public repository. It's left uncommitted.

## Trying it on your own server before admission
The catalog serves MA 2.11, beta and nightly only. The options and their trade-offs for your
setup are in `LOCAL_CONTEXT.md` (private). The local dev server (`scripts/run.sh`) needs no
changes to your server.
