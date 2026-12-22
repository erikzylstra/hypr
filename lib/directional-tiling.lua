-- Pinned hy3 extension with an automatic dwindle fallback.
-- Build: python3 scripts/build-hy3-local.py
-- Disable: create $XDG_DATA_HOME/hypr/hy3-local/disabled, then reload.
local M = { enabled = false, layout = "dwindle" }
local data = (os.getenv("XDG_DATA_HOME") or (os.getenv("HOME") .. "/.local/share")) .. "/hypr/hy3-local"

local function exists(path)
    local f = io.open(path, "r")
    if not f then return false end
    f:close()
    return true
end

if not exists(data .. "/disabled") then
    local manifest = loadfile(data .. "/install.lua")
    local ok, install = false, nil
    if manifest then ok, install = pcall(manifest) end
    if ok and type(install) == "table" then
        if install.version == hl.version()
            and type(install.library) == "string" and exists(install.library) then
            -- Loading is deferred by Hyprland until after parsing. It then reloads
            -- the config with the plugin factories registered. Never call missing
            -- factories or set unavailable plugin options on the first pass.
            hl.plugin.load(install.library)
            M.enabled = hl.plugin.hy3 ~= nil and type(hl.plugin.hy3.move_window_local) == "function"
            if M.enabled then M.layout = "hy3" end
        else
            -- A build exists but is for another Hyprland (typically right after a
            -- system upgrade). Say so, rather than silently running dwindle with
            -- dead grouping/breakout shortcuts.
            M.stale = true
            hl.notification.create({
                text = "hy3 tiling extension was built for Hyprland " .. tostring(install.version)
                    .. ", not " .. hl.version() .. "; using dwindle. Rebuild: python3 "
                    .. "~/.config/hypr/scripts/build-hy3-local.py, then hyprctl reload",
                timeout = 15000,
            })
        end
    end
end

local function tiled_hy3(window)
    return M.enabled and window and not window.floating and window.workspace
        and window.workspace.tiled_layout == "hy3"
end

function M.focus(direction)
    return function()
        local window = hl.get_active_window()
        if tiled_hy3(window) then
            hl.dispatch(hl.plugin.hy3.move_focus(direction, { visible = true }))
        else
            hl.dispatch(hl.dsp.focus({ direction = direction }))
        end
    end
end

function M.move(direction)
    return function()
        local window = hl.get_active_window()
        if not window or (window.fullscreen or 0) ~= 0 then return end
        if tiled_hy3(window) then
            -- C++ enforces local boundaries, tab/group safety and workspace-only
            -- movement. No shell calls, geometry inference, or key repeat.
            hl.dispatch(hl.plugin.hy3.move_window_local(direction))
        else
            -- Keep the existing native behavior for floating windows/dwindle.
            hl.dispatch(hl.dsp.window.move({ direction = direction }))
        end
    end
end

-- Explicit breakout: place one leaf at the workspace's outer edge, bypassing
-- all local split boundaries. Never use this implicitly on a repeated local move.
function M.move_root(direction)
    return function()
        local window = hl.get_active_window()
        if tiled_hy3(window) and (window.fullscreen or 0) == 0
            and type(hl.plugin.hy3.move_window_root) == "function" then
            hl.dispatch(hl.plugin.hy3.move_window_root(direction))
        end
    end
end

-- Join the neighbouring region: enter a neighbouring container, or share a
-- neighbouring window's space (stacked across the direction of travel).
function M.move_into(direction)
    return function()
        local window = hl.get_active_window()
        if tiled_hy3(window) and (window.fullscreen or 0) == 0
            and type(hl.plugin.hy3.move_window_into) == "function" then
            hl.dispatch(hl.plugin.hy3.move_window_into(direction))
        end
    end
end

function M.make_group(axis)
    return function()
        local window = hl.get_active_window()
        if tiled_hy3(window) and (window.fullscreen or 0) == 0 and not window.group then
            hl.dispatch(hl.plugin.hy3.make_group(axis))
        end
    end
end

return M
