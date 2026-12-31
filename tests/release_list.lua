-- Offline regression harness for the actual Available and PreInstall hooks.
-- The mock follows vfox's HTTP and JSON return-value contracts.
package.path = "./lib/?.lua;" .. package.path
local response, transport_error, decoded, decode_error, decode_throws
local requests, decodes = 0, 0
package.preload.http = function()
    return {get = function(request)
        assert(request.url == "https://api.github.com/repos/ninja-build/ninja/releases")
        requests = requests + 1
        return response, transport_error
    end}
end
package.preload.json = function()
    return {decode = function(body)
        assert(type(body) == "string")
        decodes = decodes + 1
        if decode_throws then error("parse failure") end
        return decoded, decode_error
    end}
end
RUNTIME = {osType = "linux", archType = "amd64"}
dofile("metadata.lua")
dofile("hooks/available.lua")
dofile("hooks/pre_install.lua")

local function both_fail(expected, no_decode)
    for _, hook in ipairs({
        function() PLUGIN:Available({}) end,
        function() PLUGIN:PreInstall({version = "1.11.1"}) end
    }) do
        local before = decodes
        local ok, err = pcall(hook)
        assert(not ok, "request unexpectedly succeeded")
        assert(tostring(err):find(expected, 1, true), tostring(err))
        assert(not tostring(err):find("Unsupported version", 1, true), tostring(err))
        if no_decode then assert(decodes == before, "unexpected JSON decode") end
    end
end

response, transport_error = nil, "connection reset"
both_fail("Ninja release-list request failed (HTTP status unavailable): connection reset", true)
transport_error = nil
both_fail("Ninja release-list request failed (HTTP status unavailable)", true)
for _, status in ipairs({403, 404, 429, 500, 503, 301, 204}) do
    response = {status_code = status, body = "not a release list"}
    both_fail("Ninja release-list request failed (HTTP status " .. status .. ")", true)
end
response = {status_code = 429}
transport_error = "rate limited"
both_fail("Ninja release-list request failed (HTTP status 429): rate limited", true)
transport_error = nil
response = {body = "[]"}
both_fail("Ninja release-list request failed (HTTP status unavailable)", true)
response = false
both_fail("Ninja release-list request failed (HTTP status unavailable)", true)
response = {status_code = 200}
local invalid = "Ninja release-list request failed (HTTP status 200): invalid release-list response"
both_fail(invalid, true)
for _, body in ipairs({"", "{}", '{"message":"rate limit"}', '"bad"', "null"}) do
    response.body = body
    both_fail(invalid, true)
end
response.body = "[broken"
decoded, decode_error = nil, "invalid JSON"
both_fail(invalid, false)
decode_error, decode_throws = nil, true
both_fail(invalid, false)
decode_throws = false
response.body = "[]"
for _, bad in ipairs({false, 7, {message = "bad"}, {false}, {{tag_name = "v1.11.1"}}, {{tag_name = 17, assets = {}}}, {{tag_name = "v1.11.1", assets = {false}}}, {{tag_name = "v1.11.1", assets = {{name = 2}}}}}) do
    decoded = bad
    both_fail(invalid, false)
end
decoded = nil
both_fail(invalid, false)
response.body = "[null]"
decoded = {}
both_fail(invalid, false)
print("PASS: transport, HTTP status and malformed release responses propagate through both hooks")

response.body = " \n[ ]"
decoded = {}
assert(#PLUGIN:Available({}) == 0, "valid empty list should remain empty")
local ok, err = pcall(function() PLUGIN:PreInstall({version = "1.11.1"}) end)
assert(not ok and tostring(err):find("Unsupported version: 1.11.1", 1, true))
response.body = "[]"
decoded = {
    {tag_name = "v1.13.2", assets = {{name = "ninja-linux-aarch64.zip"}}},
    {tag_name = "v1.12.1", assets = {{name = "ninja-linux.zip", digest = "sha256:" .. string.rep("A", 64)}}},
    {tag_name = "v1.11.1", assets = {{name = "ninja-linux.zip"}}}
}
local before = requests
local available = PLUGIN:Available({})
assert(#available == 2 and available[1].version == "1.12.1" and available[1].note == "latest")
assert(available[2].version == "1.11.1" and available[2].note == "")
assert(requests == before + 1, "existing single-page request behavior changed")
local latest = PLUGIN:PreInstall({version = "latest"})
assert(latest.version == "1.12.1" and latest.sha256 == string.rep("a", 64))
local old = PLUGIN:PreInstall({version = "1.11.1"})
assert(old.version == "1.11.1" and old.sha256 == nil)
assert(old.url == "https://github.com/ninja-build/ninja/releases/download/v1.11.1/ninja-linux.zip")
print("PASS: legitimate empty result, release order, asset selection, latest and legacy checksum behavior")

RUNTIME.archType = "386"
before = requests
assert(#PLUGIN:Available({}) == 0)
ok, err = pcall(function() PLUGIN:PreInstall({version = "latest"}) end)
assert(not ok and tostring(err):find("Unsupported platform: linux/386", 1, true))
assert(requests == before, "unsupported platform unexpectedly queried API")
print("PASS: unsupported platform behavior unchanged")
