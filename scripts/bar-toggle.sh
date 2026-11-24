#!/bin/bash
# Toggle the Noctalia bar between pinned-visible and auto-hide (show on hover).
# Pinned also reserves the bar's space so windows tile below it; auto-hide
# overlays windows (bar.toml has reserve_space = false).
# Both are set with config-set, which persists to ~/.local/state/noctalia/settings.toml,
# rather than with bar-auto-hide-set / bar-reserve-toggle: those are runtime-only and
# are lost whenever the bar is rebuilt (config reload, monitor sleep), after which a
# separately tracked "pinned" flag no longer matched and the toggle came out inverted.
# Each config-set rebuilds the bar, and the rebuilt bar keeps the "hidden" state
# auto-hide left it in even once auto_hide is off, so pinning ends with bar-show.
# smart_auto_hide keeps hiding the bar on hover/workspace changes even with
# auto_hide off, so it is switched off while pinned and back on when unpinned.

# Every config-set reloads the whole config and rebuilds the bar, which flashes it
# for a frame if it is hidden. So unpinning fades the bar out with the runtime
# command, then writes all three settings to Noctalia's (watched) state file in
# one go, for a single reload as the windows grow into the space.
state=~/.local/state/noctalia/settings.toml
bar_main='/^\[bar\.main\]/,/^\[/'

# Order the steps so the bar never overlaps a window mid-resize: when pinning,
# open the gap first and let the bar appear in it; when unpinning, hide the bar
# before the windows grow into its space.
if [[ $(noctalia msg config-get bar.main.auto_hide) == false ]]; then
	noctalia msg bar-auto-hide-set on && sleep 0.1 || exit
	if [[ $(sed -n "$bar_main p" "$state" | grep -cE '^(auto_hide|reserve_space|smart_auto_hide) = ') == 3 ]]; then
		sed -i "$bar_main { s/^auto_hide = .*/auto_hide = true/; s/^reserve_space = .*/reserve_space = false/; s/^smart_auto_hide = .*/smart_auto_hide = true/ }" "$state"
	else
		noctalia msg config-set bar.main.auto_hide true &&
			noctalia msg config-set bar.main.smart_auto_hide true &&
			noctalia msg config-set bar.main.reserve_space false
	fi
else
	noctalia msg config-set bar.main.reserve_space true &&
		noctalia msg config-set bar.main.smart_auto_hide false &&
		noctalia msg config-set bar.main.auto_hide false &&
		noctalia msg bar-show
fi
