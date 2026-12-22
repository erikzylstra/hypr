-- General settings; patched hy3 when installed, otherwise dwindle.

local v = require("variables")
local directional = require("lib.directional-tiling")

hl.config({
    general = {
        layout = directional.layout,

        allow_tearing = false, -- lets the `immediate` window rule work

        gaps_workspaces = v.gaps.workspace,
        gaps_in         = v.gaps.windowIn,
        gaps_out        = v.gaps.windowOut,
        border_size     = v.window.borderSize,

        col = {
            active_border   = v.window.activeBorder,
            inactive_border = v.window.inactiveBorder,
        },
    },

    dwindle = {
        preserve_split = true,
        smart_split    = false,
        smart_resizing = true,
    },
})

if directional.enabled then
    hl.config({ plugin = { hy3 = {
        node_collapse_policy = 1,
        group_inset = 0,
        autotile = { enable = false }, -- new windows are peers until explicitly grouped
    } } })
end
