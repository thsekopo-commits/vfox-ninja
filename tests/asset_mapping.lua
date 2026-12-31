-- Synthetic-only regression harness; run from the repository root with Lua 5.4.
-- No network, executable download, registry, or account access.
local fixture = {{tag_name="v1.13.2", assets={
    {name="ninja-linux.zip"}, {name="ninja-linux-aarch64.zip",digest="sha256:"..string.rep("A",64)},
    {name="ninja-win.zip"}, {name="ninja-winarm64.zip",digest="sha256:"..string.rep("b",64)},
    {name="ninja-mac.zip"}, {name="other-ninja-linux-aarch64.zip"}
}}}
local response, calls = fixture, 0
package.preload.http=function() return { get=function(request)
    assert(request.url=="https://api.github.com/repos/ninja-build/ninja/releases")
    calls=calls+1
    return {status_code=200,body="synthetic"},nil
end } end
package.preload.json=function() return { decode=function(value) assert(value=="synthetic"); return response end } end
local util=dofile("lib/util.lua")
local cases={
    {"linux","amd64","ninja-linux.zip"},{"linux","arm64","ninja-linux-aarch64.zip",string.rep("a",64)},
    {"windows","amd64","ninja-win.zip"},{"windows","arm64","ninja-winarm64.zip",string.rep("b",64)},
    {"darwin","amd64","ninja-mac.zip"},{"darwin","arm64","ninja-mac.zip"}
}
for _,c in ipairs(cases) do
    RUNTIME={osType=c[1],archType=c[2]}
    local versions=util:fetch_versions()
    assert(#versions==1 and versions[1]=="1.13.2")
    local info=util:get_info("latest")
    assert(info.version=="1.13.2" and info.url=="https://github.com/ninja-build/ninja/releases/download/v1.13.2/"..c[3])
    assert(info.sha256==c[4])
    print("PASS: "..c[1].."/"..c[2].." exact filename and checksum compatibility")
end
RUNTIME={osType="linux",archType="arm64"}
response={{tag_name="v1.12.1",assets={{name="ninja-linux-aarch64.zip"}}}}
assert(util:get_info("latest").sha256==nil,"older release without digest must remain available")
for _,d in ipairs({"sha256:1234","sha256:"..string.rep("g",64),"sha512:"..string.rep("c",64),false}) do
    response={{tag_name="v1.13.2",assets={{name="ninja-linux-aarch64.zip",digest=d}}}}
    assert(not pcall(function() util:get_info("1.13.2") end),"invalid digest did not fail closed")
end
response={{tag_name="v0.0.1",assets={{name="other-ninja-linux-aarch64.zip"},{name="ninja-linux-aarch64.zip.bak"}}}}
assert(#util:fetch_versions()==0 and not pcall(function() util:get_info("latest") end))
RUNTIME={osType="linux",archType="386"}; local before=calls
assert(#util:fetch_versions()==0 and not pcall(function() util:get_info("latest") end))
assert(calls==before)
print("PASS: missing digest compatibility, malformed digests rejected, exact matching and unsupported platform")
