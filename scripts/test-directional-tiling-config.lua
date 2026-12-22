-- Pure-Lua startup/fallback/dispatcher tests. Run from the config directory:
-- lua scripts/test-directional-tiling-config.lua
local real_loadfile = loadfile
local cases = 0
local function setup(options)
    options = options or {}
    local calls, notices = {}, {}
    local function action(name)
        return function(arg)
            return function() calls[#calls + 1] = { name, arg } end
        end
    end
    local hy3 = options.ready and {
        move_window_local = action("local"),
        move_window_root = not options.old_build and action("root") or nil,
        move_window_into = not options.old_build and action("into") or nil,
        move_focus = action("focus"),
        make_group = action("group"),
    } or nil
    local window = { floating = false, fullscreen = 0, workspace = { tiled_layout = "hy3" } }
    local env = setmetatable({
        os = { getenv = function(key) return key == "HOME" and "/test" or nil end },
        io = { open = function(path)
            local disabled = path:match("/disabled$")
            if (disabled and options.disabled) or (not disabled and not options.missing_library) then
                return { close = function() end }
            end
        end },
        loadfile = function()
            if options.missing_manifest then return nil end
            if options.broken_manifest then return function() error("bad manifest") end end
            return function() return { version = "0.57.2", library = "/test/library.so" } end
        end,
        hl = {
            version = function() return options.wrong_version and "0.58.0" or "0.57.2" end,
            plugin = { hy3 = hy3, load = function(path) calls[#calls + 1] = { "load", path } end },
            notification = { create = function(opts) notices[#notices + 1] = opts.text end },
            get_active_window = function() return window end,
            dispatch = function(fn) fn() end,
            dsp = { focus = action("native-focus"), window = { move = action("native-move") } },
        },
    }, { __index = _G })
    local module = assert(real_loadfile("lib/directional-tiling.lua", "t", env))()
    return module, calls, window, notices
end

local function check(condition)
    assert(condition)
    cases = cases + 1
end

-- stale: an install exists but cannot be used, so the user must be told.
for _, options in ipairs({
    { missing_manifest = true }, { broken_manifest = true },
    { missing_library = true, stale = true }, { wrong_version = true, stale = true },
    { disabled = true, ready = true }, { disabled = true, wrong_version = true },
}) do
    local m, calls, _, notices = setup(options)
    check(not m.enabled and m.layout == "dwindle" and #calls == 0)
    check(#notices == (options.stale and 1 or 0))
    check(not options.wrong_version or not options.stale or notices[1]:find("0.57.2", 1, true))
    m.move("down")()
    check(calls[1][1] == "native-move")
    local before = #calls
    m.move_root("down")()
    m.move_into("down")()
    check(#calls == before)
end

local m, calls, _, notices = setup()
check(not m.enabled and m.layout == "dwindle" and calls[1][1] == "load" and #notices == 0)
local m, calls, window, notices = setup({ ready = true })
check(m.enabled and m.layout == "hy3" and calls[1][1] == "load" and #notices == 0)
m.move("down")()
check(calls[#calls][1] == "local" and calls[#calls][2] == "down")
m.move_root("right")()
check(calls[#calls][1] == "root" and calls[#calls][2] == "right")
m.move_into("left")()
check(calls[#calls][1] == "into" and calls[#calls][2] == "left")
m.focus("up")()
check(calls[#calls][1] == "focus")
m.make_group("h")()
check(calls[#calls][1] == "group")
window.fullscreen = 2
local before = #calls
m.move("down")()
m.move_root("down")()
m.move_into("down")()
m.make_group("v")()
check(#calls == before)
window.fullscreen = 0
window.floating = true
before = #calls
m.move_root("left")()
m.move_into("left")()
check(#calls == before)
m.move("left")()
check(calls[#calls][1] == "native-move")
m.focus("left")()
check(calls[#calls][1] == "native-focus")
window.floating = false
window.group = {}
before = #calls
m.make_group("v")()
check(#calls == before)
window.group = nil
window.workspace.tiled_layout = "dwindle"
m.move("right")()
check(calls[#calls][1] == "native-move")
before = #calls
m.move_root("right")()
m.move_into("right")()
check(#calls == before)
local old, old_calls = setup({ ready = true, old_build = true })
check(old.enabled)
before = #old_calls
old.move_root("down")()
old.move_into("down")()
check(#old_calls == before)
print(cases .. " config checks passed")
