-- Modified 2026-12-31: exact platform asset mapping (AI-assisted development).
local util = {}

local http = require("http")
local json = require("json")

local function release_asset_name()
    local osType, archType = RUNTIME.osType, RUNTIME.archType
    if osType == "windows" then
        if archType == "amd64" then return "ninja-win.zip" end
        if archType == "arm64" then return "ninja-winarm64.zip" end
    elseif osType == "linux" then
        if archType == "amd64" then return "ninja-linux.zip" end
        if archType == "arm64" then return "ninja-linux-aarch64.zip" end
    elseif osType == "darwin" then
        if archType == "amd64" or archType == "arm64" then return "ninja-mac.zip" end
    end
    return nil
end

function util:fetch_versions()
    local filename = release_asset_name()
    if filename == nil then return {} end
    local resp, err = http.get({
        url = "https://api.github.com/repos/ninja-build/ninja/releases"
    })
    if err ~= nil or resp.status_code ~= 200 then
        return {}
    end
    local body = json.decode(resp.body)
    local versions = {}
    local digests = {}
    for _, release in ipairs(body) do
        local tag = release["tag_name"]
        local assets = release["assets"]
        for _, asset in ipairs(assets) do
            local name = asset["name"]
            if name == filename then
                tag = string.gsub(tag, "^v", "")
                table.insert(versions, tag)
                digests[tag] = asset["digest"]
                break
            end
        end
    end
    return versions, digests
end

function util:fetch_available()
    local versions = self:fetch_versions()
    local result = {}
    for i, v in ipairs(versions) do
        table.insert(result, {
            version = v,
            note = i == 1 and "latest" or ""
        })
    end
    return result
end

function util:has_value(table, value)
    for _, v in ipairs(table) do
        if v == value then
            return true
        end
    end

    return false
end

function util:get_info(version)
    local versions, digests = self:fetch_versions()
    local filename = release_asset_name()
    if filename == nil then error("Unsupported platform: " .. RUNTIME.osType .. "/" .. RUNTIME.archType) end

    if version == "latest" then
        version = versions[1]
    end
    if not self:has_value(versions, version) then
        error("Unsupported version: " .. tostring(version))
    end


    local url = "https://github.com/ninja-build/ninja/releases/download/v" ..
    version .. "/" .. filename
    print("Downloading " .. url)

    local info = {
        url = url,
        version = version
    }
    -- GitHub's newer release assets advertise sha256:<hex>. vfox expects
    -- bare lowercase hex. Older releases may omit digest entirely.
    local digest = digests[version]
    if digest ~= nil then
        local checksum = type(digest) == "string" and digest:match("^sha256:([0-9A-Fa-f]+)$") or nil
        if not checksum or #checksum ~= 64 then
            error("Invalid SHA-256 digest for Ninja release asset")
        end
        info.sha256 = string.lower(checksum)
    end
    return info
end

return util
