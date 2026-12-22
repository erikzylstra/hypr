# Container-aware directional window movement

Status: **implemented, built, installed, and active** with focused hy3 extensions. Alt+Shift+H/J/K/L and arrow aliases use container-local movement; **Alt+Ctrl+Shift+H/J/K/L** and arrows explicitly break out to the workspace edge. Dwindle is the automatic fallback. Upstream-only prototype findings below are historical.

## Goal

Make Alt+Shift+H/J/K/L rearrange tiled windows intuitively using their container tree, including changing from side-by-side to top/bottom placement. Keep movement within the current workspace.

“Stacked vertically” means simultaneously visible windows above/below each other, not tabbed or overlapping windows.

## Confirmed behavior

- **J:** move the focused window down; create a top/bottom arrangement when necessary.
- **K:** move the focused window up.
- **H/L:** symmetrical left/right operations.
- With two side-by-side windows, J places the focused window below the other; K places it above.
- With three equally sized windows in one horizontal row, moving B down places B below both A and C, spanning their combined width.
- With one large window occupying half the workspace and two smaller windows sharing the other half, rearrangement should act within the smaller pair when appropriate, leaving the large window's region intact.
- Do not move windows to another workspace or monitor, including on repeated key presses at an edge.
- A layout plugin is acceptable.

The important distinction is **local container structure**, not simply the nearest window or a global “turn everything vertical” operation. Window sizes illustrate the intended grouping; exact pixel equality should not determine behavior.

### Example 1: two windows

Focused B, press J:

```text
Before                 After
+-------+-------+      +---------------+
|       |       |      |       A       |
|   A   |   B   |      +---------------+
|       |       |      |       B       |
+-------+-------+      +---------------+
```

K should put B above A instead.

### Example 2: three peers

Focused B, press J:

```text
Before                 After
+-----+-----+-----+    +--------+--------+
|     |     |     |    |   A    |   C    |
|  A  |  B  |  C  |    +--------+--------+
|     |     |     |    |        B        |
+-----+-----+-----+    +-----------------+
```

Tree notation, with H = side-by-side and V = top/bottom:

```text
H[A, B, C] -> V[H[A, C], B]
```

### Example 3: preserve the larger sibling region

Focused B, press J in the smaller side-by-side pair:

```text
Before                 After
+--------+----+----+   +--------+---------+
|        |    |    |   |        |    C    |
|   A    | B  | C  |   |   A    +---------+
|        |    |    |   |        |    B    |
+--------+----+----+   +--------+---------+
```

```text
H[A, H[B, C]] -> H[A, V[C, B]]
```

If the smaller pair is already top/bottom, movement should operate within that pair when possible. At its boundary, avoid unexpectedly rearranging the larger sibling. The exact repeated-press boundary policy should be validated during the prototype; use a no-op rather than a workspace/monitor transfer.

Mirror these examples for K/H/L and for a large window on the right.

## Baseline configuration (before implementation)

Inspected installation: Hyprland 0.57.2, native Lua configuration.

- `hyprland/general.lua`: `general.layout = "dwindle"`, `preserve_split = true`, `smart_split = false`.
- `hyprland/keybinds.lua`: Alt+Shift+H/J/K/L and arrow equivalents already call `hl.dsp.window.move({ direction = dir })`.
- Alt+H/J/K/L currently changes focus.

This is a layout-semantics problem, not a missing keybind. Dwindle uses a binary split tree and normally chooses new split orientation from available dimensions. Its existing directional movement does not guarantee the container-restructuring behavior specified here.

Existing uncommitted changes in `hyprland/keybinds.lua`, `variables.lua`, and `scripts/dismiss-notification.sh` are unrelated and must be preserved.

## Research and candidate solutions

### Native dwindle controls

Dwindle exposes `togglesplit`, `rotatesplit`, `swapsplit`, `movetoroot`, and `preselect` through layout messages. Lua example:

```lua
hl.dsp.layout("togglesplit")
```

These can rearrange a local split, but a blind toggle is not directional or idempotent: pressing J twice must not simply alternate horizontal/vertical orientation. A split's other child may also contain several windows. `preselect` controls future window insertion rather than rearranging existing windows.

Native controls remain a useful fallback for a limited local-split solution, not an assumed implementation of all requirements.

### GlazeWM's reference algorithm

Its directional movement implementation:

1. Moves/swaps within an appropriately oriented parent.
2. Can insert into a neighboring split container.
3. Searches ancestors when movement cannot be handled locally.
4. Changes workspace orientation and wraps remaining windows when no suitable ancestor exists.
5. Flattens redundant containers.

This is a useful reference for tree operations, but not a specification to copy verbatim. Our local-pair preservation and workspace-only requirements take priority. In particular, flattening same-axis containers indiscriminately would erase the distinction between Examples 2 and 3.

### Recommended first candidate: hy3

hy3 provides an i3/Sway-like container layout, directional movement, explicit horizontal/vertical groups, optional autotiling, and Lua dispatcher factories in its current documentation.

Relevant documented factories include:

```lua
hl.plugin.hy3.move_window("down")
hl.plugin.hy3.move_focus("down")
hl.plugin.hy3.make_group("v")
hl.plugin.hy3.change_group("v")
```

These are candidates to verify against a compatible release, not configuration to install blindly.

**Important:** hy3's exact directional movement and group-collapse behavior have not yet been tested against our examples. A container-based layout is a strong fit, but does not automatically guarantee the desired semantics. Verify compatibility with the installed Hyprland version before loading a plugin.

## Implementation plan

### 1. Establish a compatible, reversible test setup

- Verify the installed Hyprland version and a matching hy3 revision/build.
- Consult that revision's documentation, including Lua bindings and loading requirements.
- Preserve unrelated working-tree changes; do not reset or overwrite configuration files wholesale.
- Use disposable terminal windows on a test workspace. Prefer a workspace-scoped layout trial if supported; otherwise arrange an explicit temporary switch and rollback.
- Keep the existing dwindle configuration as the fallback.

### 2. Prototype the acceptance examples before integration

- Construct explicit trees for Examples 1–3.
- Test hy3's built-in directional movement in all four directions.
- Inspect whether same-axis nested groups are retained or flattened.
- Determine whether built-in movement respects the smaller pair or escapes to an ancestor.
- Verify edge behavior and disable monitor/workspace transfer for these actions.
- Check focus remains on the moved window.

Do not infer success just from the two-window case.

### 3. Choose the smallest implementation that passes

**Preferred:** use hy3's built-in movement and appropriate container policies if they satisfy the examples.

**If a small gap remains:** check whether supported Lua/container APIs can implement a narrow wrapper. Do not assume the public API exposes the full layout tree.

**If built-in operations cannot express the behavior:** document the mismatch before writing custom code. Consider a focused hy3 extension/upstream contribution rather than reconstructing a tree from window coordinates or repeatedly floating/retiling windows.

Required conceptual operation:

1. Resolve the focused tiled leaf and its meaningful local container.
2. Move/swap within that container when the requested axis and neighbor permit it.
3. When an orientation change is needed, detach the focused leaf, preserve the remaining siblings' grouping, and place the leaf before/after them on the requested axis.
4. Preserve explicit enclosing regions, especially the large sibling in Example 3.
5. Remove empty/redundant containers only when doing so does not destroy meaningful grouping.
6. Retain focus, keep all windows tiled, and stay on the same workspace.

This is a behavioral outline, not a claim that existing dispatchers expose every operation.

### 4. Integrate with the existing Lua configuration

Likely files:

- `hyprland/general.lua`: select/configure the chosen layout if adopting hy3.
- `hyprland/keybinds.lua`: update the directional focus/movement bindings to the layout's supported dispatchers; retain arrow aliases.
- A dedicated helper module only if necessary for custom behavior.
- Plugin loading/startup configuration as required by the compatible release.

Keep ordinary focus shortcuts distinct from movement. Preserve existing floating-window behavior where feasible; exclude fullscreen windows from structural rearrangement unless explicitly supported and tested. Review interactions with existing window groups and workspace movement bindings.

Start without key-repeat for structural movement to avoid accidental multiple rearrangements.

### 5. Validate

Acceptance checklist:

- [x] Two-window above/below and left/right placement.
- [x] Three-peer case places the focused window alongside the entire remaining group on the requested axis.
- [x] Smaller-pair case preserves the large window's region.
- [x] Mirrored layouts behave symmetrically.
- [x] Already-correct placement and repeated presses do not blindly toggle orientation.
- [x] No cross-workspace or cross-monitor structural movement (also tested with a virtual output to the right).
- [x] Single tiled window is a safe no-op.
- [x] Focus remains on the moved window.
- [x] Nested layouts with 4–6 windows remain predictable in the tested cases.
- [x] Floating, fullscreen, and grouped/tabbed windows are handled safely (policies below).
- [x] Opening/closing windows after rearrangement preserves sensible groups.
- [x] Resizing preserves intentional container boundaries.
- [x] Reload and plugin-load cycle work; fresh-process config verification passes with and without an install. A complete fresh desktop login remains a manual check.
- [x] Rollback restores dwindle and native movement/focus dispatchers.

### 6. Document the result

Update this document with the selected versions, final movement rules, any boundary-policy limitations, affected files, and rollback steps. Explain any explicit grouping shortcuts needed to create or preserve the local-pair structure.

## Upstream-only prototype result (2026-12-11; historical)

This section records why a custom extension was necessary. It does **not** describe the now-active implementation; see the implementation result below.

### Versions and reversible setup

- Running Hyprland: **0.57.2**, commit `11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947`.
- hy3: **`8922749ff033d30d7b67b8adb4f073fa851960b2`**, the explicit pin for that exact Hyprland commit in upstream `hyprpm.toml`. The `hl0.57.0` tag is not the pin used here.
- Read the pinned revision's README and dispatcher/movement implementation. Its documented Lua factories are present.
- Built successfully against the installed 0.57.2 headers using CMake, GCC 16.2.1, `RelWithDebInfo`, and two build jobs. Upstream emitted generator allocation warnings; no build failures. The plugin's normal ABI/version check remained enabled and loading succeeded.
- Loaded the plugin temporarily, with a **runtime-only workspace layout rule** on unused workspace 9902. The global layout, keybinds, existing workspaces, and existing windows were not converted.
- Used disposable `foot` windows with a dedicated app ID. Restored the original workspace and focused window, disabled the temporary rule, closed the test windows, and unloaded hy3 after every run.
- Final checks: no plugin loaded, no configuration errors, original workspace still using dwindle.

### Reproducible acceptance probe

Added `scripts/test-directional-tiling.py`. It constructs actual container trees using hy3's documented group dispatchers; coordinates are used **only to assert test outcomes**, not to drive a movement implementation.

Each run covers 24 directional cases plus a single-window case:

| Case (all four directions) | Result |
| --- | --- |
| Two windows, initially perpendicular to movement | Pass |
| Three peers, focused middle leaf moves alongside all remaining peers | Pass |
| Nested same-axis smaller pair, including mirrored enclosing layouts | **Fail:** leaf escapes the pair and rearranges the large sibling |
| Already-oriented smaller pair, including mirrored enclosing layouts | **Fail:** an outward move escapes the pair; an inward move works once, but repeated presses escape |
| Single tiled window, all four directions | Geometry unchanged |

All observed moves retained focus, kept windows tiled, and remained on the test workspace/monitor, including repeated presses. **Only one physical monitor was available**; cross-monitor safety is not certified. `shiftOrGetFocus` wraps at the root rather than calling `shiftMonitor` in the inspected source, but that is not a substitute for a multi-monitor test.

Ran four variants: `node_collapse_policy = 0`, `1`, and `2`, plus policy `2` with `move_window(..., {once=true})`. **All four variants produce the same pass/fail matrix.** Set `group_inset=0` for the probes: the default decorative 10px inset on single-child groups otherwise makes equivalent boundaries look unequal in geometry assertions. Autotiling stayed disabled. Same-axis nested groups were retained during construction, so the failure is ancestor traversal, not an inability to express Example 3's input tree.

Concrete default-policy down example (logical pixels):

```text
Before H[A, H[B, C]]:
A: x=6,    y=30, width=1709, height=1404
B: x=1725, y=30, width=850,  height=1404
C: x=2585, y=30, width=849,  height=1404

After built-in move_window("down"):
A: x=6,    y=30,  width=1709, height=697
C: x=1725, y=30,  width=1709, height=697
B: x=6,    y=737, width=3428, height=697
```

This is a workspace-wide extraction, **not** the required `H[A, V[C, B]]`. A smaller pair that already has the requested orientation also escapes to an ancestor at its boundary instead of no-oping.

The probe refuses an existing test workspace, existing prototype windows, or loaded plugins. It returns exit status **1 when a candidate fails acceptance**, intentionally. It temporarily changes focus; do not interact with the compositor while it runs. Full per-run JSON reports were written under `/tmp/directional-tiling/` (not durable project artifacts).

To reproduce from this config directory (fish-compatible commands; needs network, installed Hyprland development headers, CMake, a C++ compiler, Python, and foot):

```fish
set trial (mktemp -d /tmp/directional-tiling-repro.XXXXXX)
git clone https://github.com/outfoxxed/hy3.git $trial/hy3
and git -C $trial/hy3 checkout --detach 8922749ff033d30d7b67b8adb4f073fa851960b2
and cmake -S $trial/hy3 -B $trial/hy3/build -DCMAKE_BUILD_TYPE=RelWithDebInfo
and cmake --build $trial/hy3/build -j2
and python3 scripts/test-directional-tiling.py --plugin $trial/hy3/build/libhy3.so --report $trial/results.json
```

Repeat the Python invocation with `--collapse-policy 0`, `--collapse-policy 1`, or `--once` to probe the other variants. The pinned build is for Hyprland 0.57.2 only; re-evaluate compatibility after any compositor upgrade.

### Prototype-stage implementation decision

**Do not integrate upstream hy3's built-in movement as if it satisfies this plan.** At this prototype stage no production Lua config was changed. Existing unrelated working-tree edits were preserved.

The pinned public Lua API exposes dispatcher factories, not a traversable container tree or an atomic leaf-extraction/reparenting operation. `debug_nodes()` prints diagnostic text, not a supported tree API. A narrow Lua wrapper cannot reliably choose the meaningful local parent or enforce its boundary with these APIs; parsing logs or inferring the tree from pixels would violate the implementation constraints.

The next implementation stage needs a focused hy3 extension/upstream contribution: an opt-in local-container move dispatcher (or equivalent option) that:

1. Operates on the focused tiled leaf's immediate meaningful group, without ancestor escape.
2. Reorders within that group when its orientation matches the requested direction; no-ops at its boundary.
3. Otherwise extracts the leaf, wraps the remaining siblings on their original axis, and changes **that local group only** to the requested axis, placing the leaf at the requested end.
4. Preserves the enclosing group's size ratio and sibling regions, and preserves meaningful same-axis group boundaries.
5. Safely rejects floating/fullscreen/group-selected nodes unless their behavior has been explicitly implemented and tested.

This mismatch was documented **before writing custom movement code**, as required by step 3. Integration was paused here until the user authorized the focused hy3 extension. The implementation and validation below supersede that block.

Rollback of the completed prototype is automatic on normal exit and Python exceptions: close only disposable windows, restore workspace/focus, disable the runtime test rule, unload the plugin. There is nothing to revert in production configuration. An externally killed process cannot guarantee cleanup; if interrupted, close only the windows titled `tiling-A/B/C`, return to your original workspace, reload configuration, then unload the exact test plugin path with `hyprctl plugin unload /absolute/path/to/libhy3.so` (after ensuring no workspace still uses hy3).

## Implementation result (2026-12-11)

### Selected implementation

The same compatible hy3 revision now has a small, opt-in C++ extension:

```lua
hl.dispatch(hl.plugin.hy3.move_window_local("down"))
hl.dispatch(hl.plugin.hy3.move_window_root("down")) -- explicit workspace-edge breakout
```

`plugins/hy3/LocalMove.cpp` operates on hy3's real tree; `plugins/hy3/upstream.patch` registers the Lua factory/legacy dispatcher, declares the method, and adds the source to the build. Existing upstream movement dispatchers are untouched.

**Local movement rules:**

- Work within the focused tiled leaf's **immediate split group** only. Never ascend for movement or insert into a neighboring group.
- Matching axis: move past the adjacent sibling (including a whole sibling container). At the group's boundary, no-op.
- Different axis: preserve that group's enclosing region and ratio, wrap remaining siblings on their original axis when there are multiple, and place the leaf before/after them on the requested axis. The new-axis split starts at 50/50; remaining siblings retain their relative sizes.
- No general parent-collapse call follows movement, so explicit same-axis nested groups survive. A singleton group is a no-op, not permission to escape to a larger ancestor.
- Structural movement contains no workspace/monitor transfer or monitor-focus operations and retains focus on the same window.
- Native grouped windows, selected groups, fullscreen/maximized workspaces, and tabbed/locked/contained/expanded ancestors safely no-op in the extension. It also no-ops for floating windows; the config wrapper deliberately preserves the **existing native floating-window movement**, outside the structural-tiling guarantee.

### Active configuration and explicit grouping

`lib/directional-tiling.lua` loads the installed plugin through `hl.plugin.load` and guards the first deferred-loading pass until its factory exists. Missing install/binary, a different Hyprland version, or the disable flag select dwindle. The plugin's own ABI check remains enabled. The config never calls absent plugin factories or sets unavailable plugin options during fallback.

`hyprland/general.lua` selects the module's layout and, when available, configures hy3 with `node_collapse_policy=1`, `group_inset=0`, and autotiling disabled. New windows are peers of the focused window until explicitly grouped. Switching the default layout converted existing workspaces to hy3; windows remained open, but dwindle geometry/tree structure was not migrated.

`hyprland/keybinds.lua` now uses the module for:

- **Alt+H/J/K/L or arrows:** hy3 focus for tiled hy3 windows; native focus otherwise.
- **Alt+Shift+H/J/K/L or arrows:** local movement; no repeat flag.
- **Alt+Ctrl+Shift+H/J/K/L or arrows:** explicit breakout to the workspace's outer edge; no repeat flag.
- **Alt+Ctrl+H/J/K/L or arrows:** join the neighbouring window's region or container (`move_window_into`; added in review, see `plugins/hy3/README.md`).
- **Alt+Ctrl+Backslash:** create a side-by-side insertion group around the focused window.
- **Alt+Ctrl+Minus:** create a top/bottom insertion group around the focused window. (First bound to Alt+Ctrl+H/V; V collided with the existing pavucontrol bind.)

To construct Example 3: open A and B as peers, focus B, press **Alt+Ctrl+Backslash**, then open C. This produces `H[A,H[B,C]]`. Moving B down now produces `H[A,V[C,B]]`; repeated down presses stop at that pair's boundary. Repeated local moves still do not implicitly escape. Use **Alt+Ctrl+Shift+J** instead to deliberately move B below the entire rest of the workspace: `H[A,H[B,C]] -> V[H[A,C],B]`.

Ordinary native window-group and workspace-transfer bindings are unchanged. After closing windows, upstream hy3 may remove redundant singleton split containers; create a new explicit insertion group when a new boundary is needed.

### Explicit workspace-root breakout (follow-up)

User feedback established that preserving local boundaries must not make cross-container rearrangement impossible. Rather than weakening the local-key guarantee, added an explicit **Alt+Ctrl+Shift+direction** action, `move_window_root` / `hy3:movewindowroot`.

It extracts the focused leaf from nested splits in one action, removes empty/redundant singleton containers only along its former path, and inserts it at the workspace's outer edge. On the workspace's current axis, it goes directly to the requested end (not one adjacent sibling). On the perpendicular axis, it wraps all remaining windows and places the leaf alongside them. Same-axis multi-child boundaries, remaining sibling groups, and relative sizes are retained; focus/workspace/monitor do not change. Repeating at the requested outer edge is a no-op.

Both C++ actions share the same eligibility guards. Root breakout can escape a singleton insertion group, but a lone window and selected/native-grouped/fullscreen/floating/tabbed/locked/contained/expanded ancestors are safe no-ops. A tabbed group elsewhere in the workspace may remain an atomic sibling; extraction cleanup explicitly stops before the workspace split so it cannot accidentally promote that tab group and insert the focused leaf into it.

The added live cases cover peers, nested/deep/mirrored layouts, singleton extraction, both starting axes, all directions, preserved unequal sibling proportions, repeated presses, tabbed siblings, and unsupported-state no-ops. The current combined suite has 111 cases / 509 assertions, all passing.

### Build, loading, and rollback

`python3 scripts/build-hy3-local.py` reads the running Hyprland commit, checks the installed headers match it, looks up the hy3 commit upstream pins for it (later change: no longer hard-coded, so the script survives Hyprland upgrades), checks that out in a dedicated user cache, applies the patch, copies `LocalMove.cpp`, builds, and writes an install manifest plus immutable binary under `$XDG_DATA_HOME/hypr/hy3-local` (default `~/.local/share`). No system packages or root permissions are involved.

The build uses `-fno-gnu-unique` and content-named library paths. During prototyping an older GNU-unique library remained mapped after unload, and reusing its pathname returned stale code; immutable filenames and the compiler flag avoid that development trap. Never replace a currently mapped plugin binary in place. Do not use `HY3_NO_VERSION_CHECK`.

For default XDG paths, rollback and re-enable (fish-compatible):

```fish
# Roll back: native dwindle dispatchers/layout, plugin unloaded by config reload.
touch ~/.local/share/hypr/hy3-local/disabled
hyprctl reload

# Re-enable the installed extension.
rm ~/.local/share/hypr/hy3-local/disabled
hyprctl reload
```

Use `$XDG_DATA_HOME/hypr/hy3-local/disabled` instead if that variable is overridden. Rollback/re-enable were tested live. They retile windows; they do not reconstruct the old dwindle geometry. Rebuild/rebase and rerun acceptance before upgrading Hyprland. Startup loading is configuration-owned; no `hyprpm` service or shell startup command is needed.

### Validation performed

- Initial local implementation: **59/59 live cases; 266 assertions passed**. After adding explicit root breakout: **111/111 cases; 509 assertions passed** on the installed build, including configured local/root Lua callbacks and a reload with geometry/focus preservation.
- Two/three-window examples, local/mirrored pairs and repeated edges in all four directions; single window; 4–6 peers with unequal sizes and preserved proportions; 4–6-window nested groups with preserved larger sibling regions.
- Safe no-ops for floating/fullscreen/maximized/native-grouped/tabbed/group-selected/expanded/singleton selections in the C++ dispatcher.
- Opening/closing windows after a local orientation change, effective resizing within the region, and reordering afterward without changing the larger sibling's geometry.
- An additional **58-case/263-assertion run** passed with a temporary `HEADLESS-1` output to the right of the physical output; repeated right-edge moves stayed on the original monitor/workspace. The virtual output was removed afterward. Other physical multi-monitor arrangements and all possible nested trees are not exhaustively tested.
- **46 pure-Lua configuration checks** cover the stale-build notification, deferred loading, absent manifest/library, disabled install, different compositor version, local/root focus/move routing, fullscreen protection, grouping safeguards, and safe no-op of the root shortcut on an older build without the new factory.
- `Hyprland --verify-config` reports `config ok` in a fresh process, both with the install and with an empty data-home fallback. Live disable/re-enable unloads/reloads the plugin without config errors. A full fresh graphical login is not yet manually tested.
- Confirmed all eight local and eight root movement bindings exist with repeat disabled; the root bindings have no same-key/modifier conflicts. All original workspaces now use hy3, there are no config errors, and no disposable windows remain. Unrelated notification/keybinding/variables edits are preserved.

Re-run from this config directory:

```fish
lua scripts/test-directional-tiling-config.lua
python3 scripts/test-directional-tiling.py --local --root --into --use-loaded --bindings
```

The live suite temporarily visits an unused workspace and opens disposable foot windows. Do not interact during a run. It restores focus and closes only its own windows, leaving the installed plugin loaded. Isolated candidate tests still support `--plugin`, and upstream-only probes intentionally fail the local-container cases. Reports are written to `/tmp` by default and are not kept in the repository.

### Affected files

- `hyprland/general.lua`, `hyprland/keybinds.lua`
- `lib/directional-tiling.lua`
- `plugins/hy3/LocalMove.cpp`, `plugins/hy3/upstream.patch`, `plugins/hy3/README.md`
- `scripts/build-hy3-local.py`, `scripts/test-directional-tiling.py`, `scripts/test-directional-tiling-config.lua`
- This plan

## Sources

- Dwindle documentation: https://github.com/hyprwm/hyprland-wiki/blob/main/content/configuring/layouts/dwindle-layout.md
- Installed-version dwindle implementation: https://github.com/hyprwm/Hyprland/blob/v0.57.2/src/layout/algorithm/tiled/dwindle/DwindleAlgorithm.cpp
- GlazeWM directional movement: https://github.com/glzr-io/glazewm/blob/main/packages/wm/src/commands/window/move_window_in_direction.rs
- hy3 documentation, dispatchers, and compatibility guidance: https://github.com/outfoxxed/hy3

Online main/master documentation can change; implementation must use documentation matching the chosen release.
