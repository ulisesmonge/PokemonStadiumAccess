-- Pokémon Stadium Access — BizHawk Lua client.
--
-- Load from BizHawk: Tools > Lua Console > Open Script.
-- Sends events over UDP to the Python daemon (bridge/daemon.py).
--
-- For now: hello-world only. We will grow this as we discover memory addresses.

local HOST = "127.0.0.1"
local PORT = 27800

local socket = require("socket")
local udp = socket.udp()
udp:setpeername(HOST, PORT)

local function send_event(tbl)
    -- Hand-rolled tiny JSON encoder; keeps us free of external deps.
    -- Only handles the small set of types we need: string keys, string/number values.
    local parts = {}
    for k, v in pairs(tbl) do
        local key = string.format('"%s"', k)
        local value
        if type(v) == "number" then
            value = tostring(v)
        else
            -- Escape backslashes and quotes for JSON safety.
            local s = tostring(v):gsub('\\', '\\\\'):gsub('"', '\\"')
            value = string.format('"%s"', s)
        end
        table.insert(parts, key .. ":" .. value)
    end
    local payload = "{" .. table.concat(parts, ",") .. "}"
    udp:send(payload)
end

console.log("[stadium_access] Lua client loaded — sending hello.")
send_event({type = "hello", text = "BizHawk bridge connected"})

-- Main loop: nothing yet. The script must keep running so the UDP socket
-- stays alive and so we can register memory hooks here in later milestones.
while true do
    emu.frameadvance()
end
