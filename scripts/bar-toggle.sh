#!/bin/bash
# Toggle the Noctalia bar between pinned-visible and auto-hide (show on hover).
# Pinned also reserves the bar's space so windows tile below it; auto-hide
# overlays windows and lets them fill the screen.
# Noctalia has no auto-hide or reserve getters and only offers a reserve-space
# *toggle*, so read the state from Hyprland: space reserved at the screen edge
# means the bar is pinned. That holds whatever state the shell starts in
# (bar.toml vs a settings.toml override) and survives shell restarts.
reserved=$(hyprctl monitors | awk '/reserved:/ { print $2 + $3 + $4 + $5; exit }')

# Order the steps so the bar never overlaps a window mid-resize: when pinning,
# open the gap first and let the bar appear in it; when unpinning, let the bar
# finish its slide-out animation before the windows grow into its space.
if (( reserved > 0 )); then
	noctalia msg bar-auto-hide-set on && sleep 0.2 && noctalia msg bar-reserve-toggle
else
	noctalia msg bar-reserve-toggle && noctalia msg bar-auto-hide-set off
fi
