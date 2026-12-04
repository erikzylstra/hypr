#!/bin/bash
# Toggle the Noctalia bar between pinned-visible and auto-hide (show on hover).
# Pinned also reserves the bar's space so windows tile below it; auto-hide
# overlays windows and lets them fill the screen.
# The shell starts pinned (bar.toml has auto_hide = false, reserve_space = true).
# Noctalia has no auto-hide or reserve getters, so track the state here, keyed
# to the shell's PID: the flag marks the bar as hidden, and a restarted shell
# is back to pinned, which makes a stale flag read as "not hidden".
flag="${XDG_RUNTIME_DIR:-/tmp}/noctalia-bar-hidden"
pid=$(pgrep -x noctalia | head -n1)

# Order the steps so the bar never overlaps a window mid-resize: when pinning,
# open the gap first and let the bar appear in it; when unpinning, let the bar
# finish its slide-out animation before the windows grow into its space.
if [[ -n $pid && $(cat "$flag" 2>/dev/null) == "$pid" ]]; then
	noctalia msg bar-reserve-toggle && noctalia msg bar-auto-hide-set off && rm -f "$flag"
else
	noctalia msg bar-auto-hide-set on && sleep 0.2 && noctalia msg bar-reserve-toggle && echo "$pid" > "$flag"
fi
