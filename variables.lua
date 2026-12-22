-- User settings + keybind aliases. Returns a table; consumers do
-- `local v = require("variables")` (each require() is its own scope, so plain
-- `local`s do NOT cross files).

local colors = require("lib.colors")

return {
    colors = colors, -- re-exported so other modules need only one require

    apps = {
        terminal     = "foot",
        browser      = "firefox",
        editor       = "nvim",
        fileExplorer = "dolphin",
        notes        = "foot -D /home/erik/notes nvim",
        chrome       = "google-chrome-stable",
    },

    touchpad = {
        disableTyping        = true,
        scrollFactor         = 0.3,
        workspaceSwipeFingers = 4,
        gestureFingers       = 3,
        gestureFingersMore   = 4,
    },

    blur = {
        enabled      = true,
        specialWs    = false,
        popups       = true,
        inputMethods = true,
        size         = 8,
        passes       = 2,
        xray         = false,
    },

    shadow = {
        enabled     = true,
        range       = 20,
        renderPower = 3,
        colour      = colors.rgba("surface", "d4"),
    },

    gaps = {
        workspace       = 4,
        windowIn        = 3,
        windowOut       = 4,
        singleWindowOut = 4,
    },

    window = {
        opacity       = 0.95,
        rounding      = 6,
        borderSize    = 2,
        activeBorder   = colors.rgba("primary", "e6"),
        inactiveBorder = colors.rgba("onSurfaceVariant", "11"),
    },

    cursor = {
        theme = "sweet-cursors",
        size  = 24,
    },

    volumeStep = 5, -- percent
    resizeStep = 60, -- pixels per CTRL + SUPER + H/J/K/L press

    -- Mod-only aliases: combined with a key at the call site, e.g.
    -- `hl.bind(mods.goToWs .. " + 1", ...)`. Mirrors hyprlang `bind = $kbGoToWs, 1`.
    mods = {
        goToWs       = "ALT",
        goToWsGroup  = "CTRL + SUPER",
        moveToWs     = "ALT + SHIFT",
        moveToWsGroup = "CTRL + SUPER + ALT",
    },

    -- Full-combo aliases: complete bind strings, passed straight to hl.bind().
    keys = {
        nextWs           = "CTRL + SUPER + right",
        prevWs           = "CTRL + SUPER + left",
        toggleSpecialWs  = "SUPER + S",

        windowGroupCycleNext = "ALT + Tab",
        windowGroupCyclePrev = "SHIFT + ALT + Tab",
        ungroup              = "SUPER + U",
        toggleGroup          = "SUPER + Comma",

        moveWindow               = "ALT + G",
        resizeWindow             = "ALT + X",
        windowPip                = "SUPER + ALT + Backslash",
        pinWindow                = "SUPER + P",
        windowFullscreen         = "ALT + F",
        windowBorderedFullscreen = "SUPER + ALT + F",
        toggleWindowFloating     = "SUPER + ALT + Space",
        closeWindow              = "ALT + Q",

        systemMonitor = "CTRL + SHIFT + Escape",
        music         = "SUPER + M",
        communication = "SUPER + D",

        terminal     = "ALT + Return",
        browser      = "ALT + B",
        editor       = "ALT + E",
        chrome       = "ALT + C",
        fileExplorer = "ALT + T",
        notes        = "ALT + N",

        -- Was CTRL + ALT + Delete: on the Corne, Delete is on the _ACT layer,
        -- away from the home-row Ctrl/Alt, so the chord was hard to reach.
        session     = "SUPER + X",
        clearNotifs = "CTRL + ALT + C",
        dismissNotifs = "ALT + SHIFT + C",
        dismissOneNotif = "SUPER + J",
        notifHistory = "SUPER + N",
        showPanels  = "SUPER + K",

        -- Voice commands (~/voicecmd): hold to talk; the second toggles the
        -- hands-free "computer, ..." wake word.
        -- code:193 is F15, sent while the chocofi's right outer thumb key is held
        -- (ESC_PTT on _BASE: tap = Esc, hold 300 ms = F15). Bound by keycode because XKB names that key
        -- XF86Launch6, not F15.
        voiceCommand      = "code:193",
        voiceListenToggle = "SHIFT + code:193",
    },
}
