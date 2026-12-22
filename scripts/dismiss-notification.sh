#!/bin/sh
# Noctalia's GetNotifications lists active notifications, oldest first.
notification_bus() {
    busctl --user --json=short call org.freedesktop.Notifications \
        /org/freedesktop/Notifications org.freedesktop.Notifications "$@"
}

active=$(notification_bus GetNotifications) || exit 1
id=$(printf '%s\n' "$active" | jq -r '.data[0][-1].id.data // empty') || exit 1
[ -n "$id" ] || exit 0

notification_bus CloseNotification u "$id" >/dev/null
