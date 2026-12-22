# Container-aware hy3 movement

A local extension, not an upstream hy3 release. The build script targets the
running Hyprland and the hy3 commit upstream's `hyprpm.toml` pins for it. Last
fully tested on Hyprland **0.57.2** (`11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947`)
with hy3 **`8922749ff033d30d7b67b8adb4f073fa851960b2`**.

`upstream.patch` registers the additional dispatchers and adds `LocalMove.cpp`
to hy3's build. Existing hy3 dispatchers are unchanged.

## API

```lua
hl.dispatch(hl.plugin.hy3.move_window_local("down")) -- stay in the local group
hl.dispatch(hl.plugin.hy3.move_window_root("down"))  -- break out to the workspace edge
hl.dispatch(hl.plugin.hy3.move_window_into("left"))  -- join the neighbouring region
```

All three factories accept `left/right/up/down` and `l/r/u/d`. The legacy dispatchers
are `hy3:movewindowlocal`, `hy3:movewindowroot` and `hy3:movewindowinto`. There are no options or
tree-query APIs.

### Local movement: Alt+Shift+H/J/K/L (or arrows)

- Matching axis: reorder with the adjacent sibling as a whole; boundary = no-op.
- Different axis: preserve the immediate parent's enclosing region, wrap its
  remaining siblings on their old axis, and put the leaf before/after that group
  on the new axis. Two children need no extra remaining-sibling wrapper.
- Preserve remaining siblings' relative size ratios; new axis starts at 50/50.
- Never traverse ancestors for movement, enter neighboring groups, or transfer
  to another workspace/monitor. Never flatten meaningful same-axis groups.
- Single-child groups, selected groups, floating/native-grouped/fullscreen
  windows, and tabbed/locked/contained/expanded ancestors are safe no-ops.

### Join a neighbour: Alt+Ctrl+H/J/K/L (or arrows)

The neighbour is the sibling next to this window's branch in the nearest
enclosing split on the requested axis (so it can lie outside the local group).

- Neighbour is a container: the window becomes one of its children. Along the
  container's own axis it enters at the near end; otherwise it lands next to the
  window last focused in there.
- Neighbour is a window: the two share that window's region, stacked across
  the direction of travel. `H[A,B,C]`, C left -> `H[A,V[B,C]]`.
- Nothing else is regrouped; remaining siblings keep their relative sizes.
  Empty or single-child containers left behind are removed.
- No neighbour on this workspace is a no-op (never another workspace/monitor).
  Tabbed/locked/contained/expanded neighbours and the same unsupported states
  as local movement are no-ops.

### Break out: Alt+Ctrl+Shift+H/J/K/L (or arrows)

The explicit root action extracts the focused leaf through any depth of splits
and places it at the left/bottom/top/right **outer edge of this workspace**.
It does not just swap with the nearest window or move one level at a time.

- Matching workspace axis: insert directly at the requested end.
- Perpendicular workspace axis: wrap all remaining windows on their existing
  axis and put the leaf alongside that entire group on the requested axis.
- Preserve the remaining nested groups and their relative size ratios. Remove
  only empty/redundant singleton containers along the extraction path; do not
  flatten multi-child groups or insert into a remaining tabbed sibling.
- A singleton insertion group does not block explicit breakout. A lone window,
  or a window already at the requested workspace edge, is a no-op.
- Keep focus and stay tiled on the same workspace/monitor. Selected groups,
  floating/native-grouped/fullscreen windows and tabbed/locked/contained/expanded
  ancestors safely no-op. Unlike local movement's native floating fallback, the
  new root binding intentionally does nothing to floating windows.

Example: focus B in `H[A,H[B,C]]`. **Alt+Ctrl+Shift+J** produces
`V[H[A,C],B]`, whereas ordinary **Alt+Shift+J** produces `H[A,V[C,B]]`.

## Build and activate

From the Hyprland config directory (fish-compatible commands):

```fish
python3 scripts/build-hy3-local.py
and hyprctl reload
```

Requires installed Hyprland development headers matching the running compositor,
CMake, a C++23 compiler, git, and hy3's pkg-config dependencies. Builds as your
user under `$XDG_CACHE_HOME/hypr/hy3-local` (default `~/.cache`). Installs immutable,
content-named binaries and `install.lua` under `$XDG_DATA_HOME/hypr/hy3-local`
(default `~/.local/share`). No root, hyprpm, or system package changes.

The Lua module registers the installed plugin for Hyprland's deferred loading.
It uses dwindle until the extension's factories are registered. Missing builds,
a different Hyprland version, or the disable flag select dwindle instead.
The plugin retains its ABI check; never disable it or load an incompatible binary.

### After a Hyprland upgrade

The old build no longer matches, so the config falls back to dwindle and shows
a notification on each reload. Log in to the new Hyprland, re-run the build
command above, and reload. The script looks up the new hy3 pin itself (or tries
upstream HEAD if there is no pin yet) and warns that the combination is
untested; run the live suite below once. If `upstream.patch` stops applying,
its three hunks only register the two dispatchers and need a manual rebase.

### Creating containers: Alt+Ctrl+Backslash / Alt+Ctrl+Minus

New windows open as peers of the focused window. **Alt+Ctrl+Backslash**
wraps the focused window in a side-by-side container and **Alt+Ctrl+Minus** in
a top/bottom one, so the next window opens beside/below it inside that region.
For windows that are already open, use the join keys above instead.

## Validation

```fish
lua scripts/test-directional-tiling-config.lua
python3 scripts/test-directional-tiling.py --local --root --into --use-loaded --bindings
```

The live suite temporarily visits an unused workspace and opens disposable foot
windows. Do not interact during the run. It keeps the installed plugin loaded,
restores focus, and closes only its test windows. For an isolated candidate
before activation, use `--local --root --plugin /absolute/path/to/libhy3.so` instead of
`--use-loaded --bindings`, with no other plugins loaded. Omit `--local` to
reproduce upstream's known acceptance failures. `--collapse-policy`/`--once`
apply to isolated candidate probes; installed probes retain your settings.

## Rollback

For default XDG paths:

```fish
touch ~/.local/share/hypr/hy3-local/disabled
hyprctl reload
```

This selects dwindle, restores native focus/movement, and lets Hyprland unload
the plugin. Existing windows remain open but are retiled; prior geometry is not
restored. To re-enable, remove that flag and reload. When overriding
`XDG_DATA_HOME`, put the flag under that directory instead.

Full behavior, test outcomes, and limitations: `docs/directional-tiling-plan.md`.
