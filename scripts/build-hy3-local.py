#!/usr/bin/env python3
"""Build/install the hy3 local-movement extension (no root or auto reload).

Builds for whichever Hyprland is running, using the hy3 commit that upstream's
hyprpm.toml pins for it. Re-run after every Hyprland upgrade, then
`hyprctl reload`. Until then the config falls back to dwindle and says so.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib

# Last combination the full live suite was run against. Other versions build
# with a warning; run scripts/test-directional-tiling.py before trusting them.
TESTED = {"hyprland": "11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947",
          "hy3": "8922749ff033d30d7b67b8adb4f073fa851960b2"}
UPSTREAM = "https://github.com/outfoxxed/hy3.git"
ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / "plugins/hy3"


def run(*args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


def output(*args):
    return run(*args, capture_output=True).stdout.strip()


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


def hy3_pin(source, hyprland):
    """The hy3 commit upstream pins for this Hyprland commit, else upstream HEAD."""
    pins = tomllib.loads(output("git", "-C", str(source), "show", "origin/HEAD:hyprpm.toml"))
    for compositor, plugin in pins["repository"]["commit_pins"]:
        if compositor == hyprland:
            return plugin
    head = output("git", "-C", str(source), "rev-parse", "origin/HEAD")
    warn(f"upstream hy3 has no pin for Hyprland {hyprland[:12]} yet; trying its HEAD {head[:12]}. "
         "If the build or the plugin's load-time ABI check fails, wait for upstream and re-run.")
    return head


def main():
    version = json.loads(output("hyprctl", "-j", "version"))
    hyprland = version["commit"]
    # This release's .pc uses prefix for its header root, not includedir.
    include = output("pkg-config", "--variable=prefix", "hyprland")
    header = Path(include) / "hyprland/src/version.h"
    if hyprland not in header.read_text():
        raise SystemExit(f"Installed headers ({header}) do not match the running compositor. "
                         "After a Hyprland upgrade, log out and back in first, then re-run.")

    cache = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "hypr/hy3-local"
    source = cache / "source"
    if not source.exists():
        cache.mkdir(parents=True, exist_ok=True)
        run("git", "clone", "--no-checkout", UPSTREAM, str(source))
    elif subprocess.run(["git", "-C", str(source), "fetch", "--quiet", "origin"]).returncode:
        warn("could not fetch upstream hy3; using the cached clone's pins")
    hy3 = hy3_pin(source, hyprland)
    if (hyprland, hy3) != (TESTED["hyprland"], TESTED["hy3"]):
        warn("this Hyprland/hy3 combination has not had the live suite run against it; after "
             "reloading run: python3 scripts/test-directional-tiling.py --local --root --into --use-loaded --bindings")

    # Only touch this script's build cache, never the user's configuration tree.
    # A forced checkout drops any previously applied copy of the patch.
    run("git", "-C", str(source), "checkout", "--quiet", "--force", "--detach", hy3)
    patch = str(EXTENSION / "upstream.patch")
    applied = subprocess.run(["git", "-C", str(source), "apply", patch])
    if applied.returncode:
        raise SystemExit(f"plugins/hy3/upstream.patch no longer applies to hy3 {hy3[:12]}; "
                         "rebase its three small hunks (CMakeLists.txt, Hy3Layout.hpp, dispatchers.cpp).")
    shutil.copyfile(EXTENSION / "LocalMove.cpp", source / "src/LocalMove.cpp")
    build = cache / "build"
    run("cmake", "-S", str(source), "-B", str(build),
        "-DCMAKE_BUILD_TYPE=RelWithDebInfo", "-DCMAKE_CXX_FLAGS=-fno-gnu-unique")
    run("cmake", "--build", str(build), f"-j{max(1, (os.cpu_count() or 2) // 2)}")
    built = build / "libhy3.so"

    # Immutable binary paths avoid dlopen returning a stale, already-mapped build.
    binary_hash = hashlib.sha256(built.read_bytes()).hexdigest()[:16]
    data = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share"))) / "hypr/hy3-local"
    data.mkdir(parents=True, exist_ok=True)
    destination = data / f"libhy3-local-{binary_hash}.so"
    if not destination.exists():
        shutil.copyfile(built, destination)
    manifest = {"version": version["version"], "hyprland": hyprland, "hy3": hy3,
                "abi": version["abiHash"], "library": str(destination)}
    # JSON quoted strings are also valid Lua strings for these fixed ASCII values.
    if any(not re.fullmatch(r"[ -~]+", value) for value in manifest.values()):
        raise SystemExit("Install paths must contain printable ASCII")
    installed = data / "install.lua"
    previous = re.search(r'library = "([^"]+)"', installed.read_text()) if installed.exists() else None
    temporary = data / "install.lua.tmp"
    temporary.write_text("-- Generated by scripts/build-hy3-local.py\nreturn {\n" + "".join(
        f"    {key} = {json.dumps(value)},\n" for key, value in manifest.items()) + "}\n")
    temporary.replace(installed)

    # Keep the new binary and the one it replaces (which may still be mapped by
    # the running compositor); drop older ones and pre-shared-cache build trees.
    keep = {destination, Path(previous.group(1))} if previous else {destination}
    for stale in data.glob("libhy3-local-*.so"):
        if stale not in keep:
            stale.unlink()
    for stale in cache.iterdir():
        if stale.is_dir() and re.fullmatch(r"[0-9a-f]{16}", stale.name):
            shutil.rmtree(stale)

    print(f"\nInstalled {destination}\nManifest: {installed}")
    print("Run `hyprctl reload` to activate. No running layouts were changed by this build.")


if __name__ == "__main__":
    main()
