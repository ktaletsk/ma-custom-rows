# Proposal: menu actions whose choices the provider supplies

*A draft for a Music Assistant feature request. Post it as a discussion in the Feature Requests
category, or adapt it.*

## The problem

A provider can add up to ten entries to the ⋮ menu of a media item (`menu_actions` in the
manifest). Their labels are fixed when the provider is released, so an action can't offer the
user's own things to choose from.

Custom rows ([ktaletsk/ma-custom-rows](https://github.com/ktaletsk/ma-custom-rows)) is a
community plugin that lets you make your own Discover rows ("🧸 Kids", "☕ Chill") with items from
any source. The natural action is **"Add to row → ☕ Chill"**, exactly like the built-in
**"Add to playlist…"**. Today the plugin can only offer "Add to Custom rows inbox", and the user
sorts the item into a row later on the plugin's page. The alternative, one plugin instance per
row, puts the row name in the submenu heading, but fills Settings → Plugins with near-identical
entries.

Other providers would run into the same wall: "Send to picture frame → Kitchen / Hallway", "Add
to my service's playlist → …", "Queue on → …".

## What I'd propose

An optional `choices` flag on a menu action:

```json
{
  "id": "add_to_row",
  "label": "Add to row",
  "media_types": ["track", "album", "playlist", "radio"],
  "scope": "library.write",
  "choices": true
}
```

- When the user opens that entry, the app asks the provider for the choices of that item:
  `get_menu_action_choices(action_id, uri) -> list[ConfigValueOption]` (value, title, optional
  icon, `disabled`).
- The app shows them as a submenu, like "Add to playlist…" does.
- Picking one calls `handle_menu_action(action_id, uri, player_id, choice=value)`. The server
  checks that the choice was among those offered.
- An action without `choices` works as it does now.

## Why it fits

- The provider still ships no code for the app, and the server keeps checking scope and media
  types the same way.
- The labels of the choices are the user's own data, like playlist names, so they need no
  translations.
- It turns the "inbox, then sort later" workaround into a single tap.

Related: [discussion #6771](https://github.com/orgs/music-assistant/discussions/6771), where custom
Discover rows were asked for.
