#!/usr/bin/env python3
"""Live hy3 acceptance probe; uses disposable foot windows, never existing windows.

Run with --plugin /absolute/path/to/libhy3.so, or --use-loaded for installed
hy3. Temporarily visits an unused workspace, installs a runtime-only workspace
rule, and restores focus/layout configuration on exit. Does not change keybinds
or the default layout. --bindings exercises the configured movement callback.
Without --local, probes upstream movement (known acceptance failures). With
--local, probes the patched dispatcher. Do not interact during a run.
"""

import argparse
import json
from pathlib import Path
import subprocess
import time
import signal

APP_ID = "directional-tiling-prototype"


def ctl(*args):
    result = subprocess.run(["hyprctl", *args], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f'hyprctl {args}: {result.stdout} {result.stderr}')
    return result.stdout.strip()


def evaluate(code):
    result = ctl("eval", code)
    if result != "ok":
        raise RuntimeError(result)


def dispatch(expression):
    evaluate(f"hl.dispatch({expression})")
    time.sleep(0.12)


def clients():
    return json.loads(ctl("-j", "clients"))


def ours():
    return [c for c in clients() if c["class"] == APP_ID]


def focus(window):
    dispatch(f'hl.dsp.focus({{window="address:{window["address"]}"}})')


def close_trials():
    for window in ours():
        # Address-targeted close, so no real window can be closed on focus failure.
        dispatch(f'hl.dsp.window.close({{window="address:{window["address"]}"}})')
    for _ in range(50):
        if not ours():
            return
        time.sleep(0.1)
    raise RuntimeError("Disposable windows did not close")


def spawn(name):
    process = subprocess.Popen(
        ["foot", f"--app-id={APP_ID}", f"--title=tiling-{name}", "sleep", "600"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        found = [c for c in ours() if c["title"] == f"tiling-{name}"]
        if found:
            time.sleep(0.15)
            return found[0]
        if process.poll() is not None:
            raise RuntimeError("foot exited before mapping")
        time.sleep(0.05)
    process.terminate()
    raise RuntimeError("foot did not map")


def snapshot():
    return {c["title"].removeprefix("tiling-"): {
        key: c[key] for key in ("address", "at", "size", "workspace", "monitor", "floating")
    } for c in ours()}


def geometry(state):
    return {name: (c["at"], c["size"]) for name, c in state.items()}


def separated(state, direction, peers, cover=False):
    axis = 1 if direction in ("up", "down") else 0
    other = 1 - axis
    b = state["B"]
    forward = direction in ("right", "down")
    for name in peers:
        c = state[name]
        if forward:
            if b["at"][axis] < c["at"][axis] + c["size"][axis]:
                return False
        elif b["at"][axis] + b["size"][axis] > c["at"][axis]:
            return False
    # Moved leaf spans the remaining group's perpendicular extent.
    start = min(state[n]["at"][other] for n in peers)
    end = max(state[n]["at"][other] + state[n]["size"][other] for n in peers)
    if cover:  # A tab bar occupies space outside the visible window rectangle.
        return b["at"][other] <= start + 4 and b["at"][other] + b["size"][other] >= end - 4
    return abs(b["at"][other] - start) <= 4 and abs(b["at"][other] + b["size"][other] - end) <= 4


def extended_local_tests(results):
    def record(case, before, checks):
        results.append({"case": case, "checks": checks, "before": before, "after": snapshot()})
        failures = [k for k, passed in checks.items() if not passed]
        print(f'{case:24} {"FAIL: " + ", ".join(failures) if failures else "PASS"}', flush=True)

    for count in (4, 5, 6):
        for direction in ("down", "up", "left", "right"):
            close_trials()
            windows = [spawn("A")]
            axis = "h" if direction in ("up", "down") else "v"
            dispatch(f'hl.plugin.hy3.change_group("{axis}")')
            windows.extend(spawn(chr(65 + i)) for i in range(1, count))
            focus(windows[1])
            # Unequal sizes must not determine grouping, and sibling proportions
            # should survive regrouping (ratios in hy3 sum to child count).
            dispatch('hl.dsp.window.resize({x=120,y=80,relative=true})')
            before = snapshot()
            dispatch(f'hl.plugin.hy3.move_window_local("{direction}")')
            after = snapshot()
            peers = [n for n in after if n != "B"]
            dim = 0 if axis == "h" else 1
            proportions = [before[n]["size"][dim] / before[peers[0]]["size"][dim] for n in peers]
            new_proportions = [after[n]["size"][dim] / after[peers[0]]["size"][dim] for n in peers]
            record(f"{count}-peers-{direction}", before, {
                "placement": separated(after, direction, peers),
                "proportions-preserved": all(abs(a - b) < 0.03 for a, b in zip(proportions, new_proportions)),
                "all-windows-present": len(after) == count,
            })

    for count in (4, 5, 6):
        for direction in ("down", "up", "left", "right"):
            close_trials()
            spawn("A")
            axis = "h" if direction in ("up", "down") else "v"
            dispatch(f'hl.plugin.hy3.change_group("{axis}")')
            b = spawn("B")
            dispatch(f'hl.plugin.hy3.make_group("{axis}")')
            for i in range(2, count):
                spawn(chr(65 + i))
            focus(b)
            before = snapshot()
            dispatch(f'hl.plugin.hy3.move_window_local("{direction}")')
            after = snapshot()
            record(f"{count}-nested-{direction}", before, {
                "placement": separated(after, direction, [n for n in after if n not in ("A", "B")]),
                "large-region-preserved": geometry(before)["A"] == geometry(after)["A"],
                "all-windows-present": len(after) == count,
            })

    setups = {
        "floating": 'hl.dsp.window.float({action="toggle"})',
        "fullscreen": 'hl.dsp.window.fullscreen({mode="fullscreen"})',
        "maximized": 'hl.dsp.window.fullscreen({mode="maximized"})',
        "native-group": 'hl.dsp.group.toggle()',
        "tabbed": 'hl.plugin.hy3.change_group("tab")',
        "selected-group": 'hl.plugin.hy3.change_focus("raise")',
        "expanded": 'hl.plugin.hy3.expand("expand")',
        "singleton-group": 'hl.plugin.hy3.make_group("v")',
    }
    for kind, setup in setups.items():
        close_trials()
        spawn("A")
        b = spawn("B")
        spawn("C")
        focus(b)
        dispatch(setup)
        before = snapshot()
        active = json.loads(ctl("-j", "activewindow")).get("address")
        for direction in ("down", "up", "left", "right"):
            dispatch(f'hl.plugin.hy3.move_window_local("{direction}")')
        record(kind + "-safe-noop", before, {
            "unchanged": before == snapshot(),
            "focus-unchanged": json.loads(ctl("-j", "activewindow")).get("address") == active,
        })

    close_trials()
    a = spawn("A")
    b = spawn("B")
    dispatch('hl.plugin.hy3.make_group("h")')
    c = spawn("C")
    focus(a)
    dispatch('hl.dsp.window.resize({x=-250,y=0,relative=true})')
    focus(b)
    before = snapshot()
    dispatch('hl.plugin.hy3.move_window_local("down")')
    moved = snapshot()
    d = spawn("D")
    opened = snapshot()
    focus(c)
    dispatch(f'hl.dsp.window.close({{window="address:{c["address"]}"}})')
    time.sleep(0.3)
    closed = snapshot()
    focus(b)
    dispatch('hl.dsp.window.resize({x=0,y=60,relative=true})')
    resized = snapshot()
    dispatch('hl.plugin.hy3.move_window_local("down")')
    record("resize-open-close", before, {
        "initial-placement": separated(moved, "down", ["C"]),
        "outer-region-always-preserved": all(geometry(s)["A"] == geometry(before)["A"] for s in (moved, opened, closed, resized, snapshot())),
        "new-window-in-local-group": opened["D"]["at"][0] == moved["B"]["at"][0],
        "close-only-target": set(closed) == {"A", "B", "D"},
        "resizing-effective": geometry(resized) != geometry(closed),
        "local-reorder-after-close": separated(snapshot(), "down", ["D"]),
    })


def root_tests(results, bindings):
    def move(direction):
        factory = 'require("lib.directional-tiling").move_root' if bindings else 'hl.plugin.hy3.move_window_root'
        dispatch(f'{factory}("{direction}")')

    def record(case, direction, before, checks):
        results.append({"case": case, "direction": direction, "checks": checks,
                        "before": before, "after": snapshot()})
        failures = [k for k, passed in checks.items() if not passed]
        print(f'{case:24} {direction:5} {"FAIL: " + ", ".join(failures) if failures else "PASS"}', flush=True)

    for kind in ("peers", "nested", "deep", "singleton", "mirrored"):
        for axis in ("h", "v"):
            for direction in ("down", "up", "left", "right"):
                close_trials()
                spawn("A")
                dispatch(f'hl.plugin.hy3.change_group("{axis}")')
                b = spawn("B")
                other = "v" if axis == "h" else "h"
                if kind == "mirrored":
                    dispatch(f'hl.plugin.hy3.move_window("{"left" if axis == "h" else "up"}")')
                if kind != "peers":
                    dispatch(f'hl.plugin.hy3.make_group("{other}")')
                if kind != "singleton":
                    c = spawn("C")
                    if kind == "deep":
                        focus(b)
                        dispatch(f'hl.plugin.hy3.make_group("{axis}")')
                    d = spawn("D")
                else:
                    dispatch(f'hl.plugin.hy3.make_group("{axis}")')
                if kind in ("nested", "mirrored"):
                    focus(c)
                    dispatch('hl.dsp.window.resize({x=100,y=80,relative=true})')
                focus(b)
                before = snapshot()
                move(direction)
                after = snapshot()
                active = json.loads(ctl("-j", "activewindow")).get("address")
                for _ in range(3):
                    move(direction)
                repeated = snapshot()
                checks = {
                    "workspace-edge-placement": separated(after, direction, [n for n in after if n != "B"]),
                    "all-windows-present": set(before) == set(after) == set(repeated),
                    "focus-retained": active == b["address"] == json.loads(ctl("-j", "activewindow")).get("address"),
                    "repeat-noop": geometry(after) == geometry(repeated),
                    "tiled-workspace-monitor-local": all(
                        not s[n]["floating"] and s[n]["workspace"] == before[n]["workspace"]
                        and s[n]["monitor"] == before[n]["monitor"]
                        for s in (after, repeated) for n in before),
                }
                if kind in ("nested", "mirrored"):
                    dim = 0 if other == "h" else 1
                    old_ratio = before["C"]["size"][dim] / before["D"]["size"][dim]
                    new_ratio = after["C"]["size"][dim] / after["D"]["size"][dim]
                    checks["remaining-proportions-preserved"] = abs(old_ratio - new_ratio) < 0.03
                record(f"root-{kind}-{axis}", direction, before, checks)

    # A tabbed sibling is not an ancestor of B and may remain an atomic region.
    # Removing B's empty wrapper must not promote that tab group and insert B
    # into it; cleanup must stop at the workspace split.
    for direction in ("down", "up", "left", "right"):
        close_trials()
        a = spawn("A")
        b = spawn("B")
        focus(a)
        dispatch('hl.plugin.hy3.make_group("tab")')
        spawn("C")
        focus(b)
        dispatch('hl.plugin.hy3.make_group("h")')
        before = snapshot()
        visibility = {c["title"]: c["hidden"] for c in ours()}
        move(direction)
        after = snapshot()
        new_visibility = {c["title"]: c["hidden"] for c in ours()}
        record("root-tabbed-sibling", direction, before, {
            "workspace-edge-placement": separated(after, direction, ["A", "C"], cover=True),
            "tab-visibility-preserved": all(visibility[n] == new_visibility[n] for n in ("tiling-A", "tiling-C")),
            "focus-retained": json.loads(ctl("-j", "activewindow")).get("address") == b["address"],
        })

    setups = {
        "floating": 'hl.dsp.window.float({action="toggle"})',
        "fullscreen": 'hl.dsp.window.fullscreen({mode="fullscreen"})',
        "maximized": 'hl.dsp.window.fullscreen({mode="maximized"})',
        "native-group": 'hl.dsp.group.toggle()',
        "tabbed": 'hl.plugin.hy3.change_group("tab")',
        "selected-group": 'hl.plugin.hy3.change_focus("raise")',
        "expanded": 'hl.plugin.hy3.expand("expand")',
    }
    for kind, setup in setups.items():
        close_trials()
        spawn("A")
        b = spawn("B")
        spawn("C")
        focus(b)
        dispatch(setup)
        before = snapshot()
        active = json.loads(ctl("-j", "activewindow")).get("address")
        for direction in ("down", "up", "left", "right"):
            move(direction)
        record("root-" + kind + "-noop", "all", before, {
            "unchanged": before == snapshot(),
            "focus-unchanged": active == json.loads(ctl("-j", "activewindow")).get("address"),
        })

    close_trials()
    spawn("B")
    dispatch('hl.plugin.hy3.make_group("h")')
    dispatch('hl.plugin.hy3.make_group("v")')
    before = snapshot()
    for direction in ("down", "up", "left", "right"):
        move(direction)
    record("root-single-window", "all", before, {"unchanged": before == snapshot()})


def into_tests(results, bindings):
    def move(direction):
        factory = 'require("lib.directional-tiling").move_into' if bindings else 'hl.plugin.hy3.move_window_into'
        dispatch(f'{factory}("{direction}")')

    def record(case, direction, before, checks):
        results.append({"case": case, "direction": direction, "checks": checks,
                        "before": before, "after": snapshot()})
        failures = [k for k, passed in checks.items() if not passed]
        print(f'{case:24} {direction:5} {"FAIL: " + ", ".join(failures) if failures else "PASS"}', flush=True)

    def same_span(state, names, dim):
        first = state[names[0]]
        return all(abs(state[n]["at"][dim] - first["at"][dim]) <= 4
                   and abs(state[n]["size"][dim] - first["size"][dim]) <= 4 for n in names)

    def focused():
        return json.loads(ctl("-j", "activewindow")).get("address")

    for direction in ("down", "up", "left", "right"):
        along = 1 if direction in ("up", "down") else 0
        across = 1 - along
        axis = "v" if along else "h"
        other = "h" if along else "v"
        forward = direction in ("right", "down")

        # Three peers; the middle one joins the neighbouring window's region and
        # the pair is stacked across the direction of travel: H[A,B,C] -> H[A,V[C,B]].
        close_trials()
        spawn("A")
        dispatch(f'hl.plugin.hy3.change_group("{axis}")')
        b = spawn("B")
        spawn("C")
        focus(b)
        before = snapshot()
        move(direction)
        after = snapshot()
        for _ in range(3):
            move(direction)
        repeated = snapshot()
        joined, left_alone = ("C", "A") if forward else ("A", "C")
        record("into-window", direction, before, {
            "shares-neighbour-region": same_span(after, ["B", joined], along),
            "stacked-after-neighbour": after["B"]["at"][across] >= after[joined]["at"][across] + after[joined]["size"][across],
            "other-window-separate": not same_span(after, ["B", left_alone], along)
                and after[left_alone]["size"][across] == before[left_alone]["size"][across],
            "focus-retained": focused() == b["address"],
            "repeat-noop": geometry(after) == geometry(repeated),
            "all-tiled-same-workspace": set(after) == set(before) and all(
                not after[n]["floating"] and after[n]["workspace"] == before[n]["workspace"] for n in after),
        })

        # A window joins a neighbouring container without disturbing its split.
        close_trials()
        a = spawn("A")
        dispatch(f'hl.plugin.hy3.change_group("{axis}")')
        spawn("B")
        dispatch(f'hl.plugin.hy3.make_group("{other}")')
        spawn("C")
        focus(a)
        if not forward:  # put the container before A
            dispatch(f'hl.plugin.hy3.move_window_root("{"right" if axis == "h" else "down"}")')
        before = snapshot()
        move(direction)
        after = snapshot()
        record("into-container", direction, before, {
            "inside-container": same_span(after, ["A", "B", "C"], along),
            "container-axis-kept": len({after[n]["at"][across] for n in after}) == 3,
            "focus-retained": focused() == a["address"],
            "all-tiled-same-workspace": set(after) == set(before) and all(
                not after[n]["floating"] and after[n]["workspace"] == before[n]["workspace"] for n in after),
        })

        # Two windows alone: restack the pair; nothing further to join afterwards.
        close_trials()
        a = spawn("A")
        dispatch(f'hl.plugin.hy3.change_group("{axis}")')
        b = spawn("B")
        mover, target = (a, "B") if forward else (b, "A")
        name = "A" if forward else "B"
        focus(mover)
        before = snapshot()
        move(direction)
        after = snapshot()
        for _ in range(3):
            move(direction)
        record("into-pair", direction, before, {
            "restacked": same_span(after, ["A", "B"], along)
                and after[name]["at"][across] >= after[target]["at"][across] + after[target]["size"][across],
            "focus-retained": focused() == mover["address"],
            "repeat-noop": geometry(after) == geometry(snapshot()),
        })

        # No neighbour in that direction on this workspace: nothing happens.
        close_trials()
        a = spawn("A")
        dispatch(f'hl.plugin.hy3.change_group("{axis}")')
        b = spawn("B")
        focus(b if forward else a)
        before = snapshot()
        move(direction)
        record("into-edge-noop", direction, before, {"unchanged": before == snapshot()})

    # A tabbed neighbour is left alone.
    close_trials()
    a = spawn("A")
    b = spawn("B")
    focus(a)
    dispatch('hl.plugin.hy3.make_group("tab")')
    spawn("C")
    focus(b)
    before = snapshot()
    move("left")
    record("into-tabbed-noop", "left", before, {"unchanged": before == snapshot()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", type=Path, help="Build to load temporarily (omit with --use-loaded)")
    parser.add_argument("--use-loaded", action="store_true", help="Use installed hy3 without loading/unloading it")
    parser.add_argument("--bindings", action="store_true", help="Exercise the configured Lua movement callback")
    parser.add_argument("--workspace", type=int, default=9902)
    parser.add_argument("--collapse-policy", type=int, choices=(0, 1, 2), default=2)
    parser.add_argument("--once", action="store_true", help="Probe hy3's once movement option")
    parser.add_argument("--local", action="store_true", help="Test the container-local extension")
    parser.add_argument("--root", action="store_true", help="Also test explicit workspace-root breakout")
    parser.add_argument("--into", action="store_true", help="Also test moving into a neighbouring region")
    parser.add_argument("--only-into", action="store_true", help="Run just the --into cases (needs --use-loaded)")
    parser.add_argument("--report", type=Path, default=Path("/tmp/directional-tiling-results.json"))
    args = parser.parse_args()
    if not args.use_loaded and not args.plugin:
        parser.error("--plugin is required unless --use-loaded")
    if args.bindings and not (args.use_loaded and args.local):
        parser.error("--bindings requires --use-loaded --local")
    plugin = args.plugin.resolve(strict=True) if args.plugin else None
    if ours():
        parser.error("Prototype windows already exist; close them first")
    if any(w["id"] == args.workspace for w in json.loads(ctl("-j", "workspaces"))):
        parser.error("Test workspace must not exist")
    if not args.use_loaded and ctl("plugin", "list") != "no plugins loaded":
        parser.error("Use --use-loaded to test an already loaded plugin without unloading it")
    original_workspace = json.loads(ctl("-j", "activeworkspace"))["id"]
    original_window = json.loads(ctl("-j", "activewindow"))
    results = []
    loaded = False
    rule = False
    try:
        if not args.use_loaded:
            response = ctl("plugin", "load", str(plugin))
            if response != "ok":
                raise RuntimeError(response)
            loaded = True
            # Disable the decorative single-child inset for geometry assertions.
            evaluate('hl.config({plugin={hy3={group_inset=0, node_collapse_policy='
                     + str(args.collapse_policy) + '}}})')
        else:
            # Do not change the user's running plugin configuration.
            evaluate('assert(hl.plugin.hy3, "hy3 must already be loaded")')
        if args.local and args.once:
            raise ValueError("--once applies only to upstream movement")
        movement_options = ", {once=true}" if args.once else ""
        movement = "move_window_local" if args.local else "move_window"

        def move_expression(direction):
            if args.bindings:
                return f'require("lib.directional-tiling").move("{direction}")'
            return f'hl.plugin.hy3.{movement}("{direction}"{movement_options})'
        evaluate(f'__directional_trial_rule = hl.workspace_rule({{workspace="{args.workspace}",layout="hy3"}})')
        rule = True
        dispatch(f"hl.dsp.focus({{workspace={args.workspace}}})")
        kinds = ("two", "three-peers", "nested", "nested-mirrored", "nested-aligned", "nested-aligned-mirrored")
        for kind in (() if args.only_into else kinds):
            for direction in ("down", "up", "left", "right"):
                close_trials()
                dispatch(f"hl.dsp.focus({{workspace={args.workspace}}})")
                a = spawn("A")
                axis = "h" if direction in ("up", "down") else "v"
                dispatch(f'hl.plugin.hy3.change_group("{axis}")')
                b = spawn("B")
                if kind.endswith("mirrored"):
                    # Put the large sibling after the pair instead of before it.
                    d = "left" if axis == "h" else "up"
                    dispatch(f'hl.plugin.hy3.move_window("{d}")')
                if kind.startswith("nested"):
                    group_axis = ("v" if axis == "h" else "h") if "aligned" in kind else axis
                    dispatch(f'hl.plugin.hy3.make_group("{group_axis}")')
                if kind != "two":
                    spawn("C")
                focus(b)
                before = snapshot()
                dispatch(move_expression(direction))
                after = snapshot()
                active = json.loads(ctl("-j", "activewindow"))
                peers = ["C"] if kind.startswith("nested") else [n for n in before if n != "B"]
                boundary_noop = "aligned" in kind and direction in ("up", "left")
                checks = {
                    "directional-placement": geometry(before) == geometry(after) if boundary_noop else separated(after, direction, peers),
                    "large-region-preserved": not kind.startswith("nested") or geometry(before)["A"] == geometry(after)["A"],
                    "focus-retained": active.get("address") == b["address"],
                    "tiled-and-workspace-local": all(
                        not c["floating"] and c["workspace"]["id"] == args.workspace
                        and c["monitor"] == before[n]["monitor"] for n, c in after.items()
                    ),
                }
                for _ in range(3):
                    dispatch(move_expression(direction))
                repeated = snapshot()
                checks["repeat-no-op"] = geometry(after) == geometry(repeated)
                checks["repeat-tiled-and-workspace-local"] = all(
                    not c["floating"] and c["workspace"]["id"] == args.workspace
                    and c["monitor"] == before[n]["monitor"] for n, c in repeated.items()
                )
                checks["repeat-focus-retained"] = json.loads(ctl("-j", "activewindow")).get("address") == b["address"]
                result = {"case": kind, "direction": direction, "checks": checks,
                          "before": before, "after": after, "repeated": repeated}
                results.append(result)
                failures = [k for k, passed in checks.items() if not passed]
                print(f'{kind:16} {direction:5} {"FAIL: " + ", ".join(failures) if failures else "PASS"}', flush=True)
        close_trials()
        spawn("B")
        before = snapshot()
        for direction in ("down", "up", "left", "right"):
            dispatch(move_expression(direction))
            if args.into or args.only_into:
                dispatch(f'hl.plugin.hy3.move_window_into("{direction}")')
        after = snapshot()
        results.append({"case": "single", "checks": {"geometry-unchanged": geometry(before) == geometry(after)},
                        "before": before, "after": after})
        if args.local and not args.only_into:
            extended_local_tests(results)
        if args.root and not args.only_into:
            root_tests(results, args.bindings)
        if args.into or args.only_into:
            into_tests(results, args.bindings)
        if args.bindings:
            before = snapshot()
            active = json.loads(ctl("-j", "activewindow")).get("address")
            ctl("reload")
            time.sleep(1)
            after = snapshot()
            checks = {
                "geometry-preserved": geometry(before) == geometry(after),
                "focus-retained": json.loads(ctl("-j", "activewindow")).get("address") == active,
                "no-config-errors": ctl("configerrors") == "",
            }
            evaluate('assert(require("lib.directional-tiling").enabled)')
            results.append({"case": "reload", "checks": checks, "before": before, "after": after})
            print("reload " + ("PASS" if all(checks.values()) else "FAIL"), flush=True)
    finally:
        try:
            close_trials()
        finally:
            dispatch(f"hl.dsp.focus({{workspace={original_workspace}}})")
            if original_window.get("address"):
                focus(original_window)
            if rule:
                evaluate("if __directional_trial_rule then __directional_trial_rule:set_enabled(false); __directional_trial_rule = nil end")
            if loaded:
                ctl("plugin", "unload", str(plugin))
            args.report.write_text(json.dumps(results, indent=2) + "\n")
            print(f"Report: {args.report}")
    return 1 if any(not all(r["checks"].values()) for r in results) else 0


if __name__ == "__main__":
    def interrupted(signum, frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, interrupted)
    raise SystemExit(main())
