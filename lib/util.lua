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

local function is_list(value)
    if type(value) ~= "table" then return false end
    local count = 0
    for key in pairs(value) do
        if type(key) ~= "number" or key < 1 or key % 1 ~= 0 then return false end
        count = count + 1
    end
    return count == #value
end

function util:fetch_versions()
    local filename = release_asset_name()
    if filename == nil then return {} end
    local resp, err = http.get({
        url = "https://api.github.com/repos/ninja-build/ninja/releases"
    })
    local status = type(resp) == "table" and resp.status_code or nil
    local request_failure = "Ninja release-list request failed (HTTP status " .. tostring(status or "unavailable") .. ")"
    if err ~= nil then
        error(request_failure .. ": " .. tostring(err))
    end
    if status ~= 200 then
        error(request_failure)
    end

    -- vfox decodes both an empty JSON array and an empty object into a
    -- Lua table. Insist on a release array, not an API error object.
    local function invalid_response()
        error(request_failure .. ": invalid release-list response")
    end
    if type(resp.body) ~= "string" or not resp.body:match("^%s*%[") then
        invalid_response()
    end
    local ok, body, decode_err = pcall(json.decode, resp.body)
    if not ok or decode_err ~= nil or not is_list(body) then
        invalid_response()
    end
    -- A decoded empty table is valid only for an actual empty JSON array.
    if #body == 0 and not resp.body:match("^%s*%[%s*%]%s*$") then
        invalid_response()
    end
    local versions = {}
    local digests = {}
    for _, release in ipairs(body) do
        if type(release) ~= "table" or type(release.tag_name) ~= "string" or not is_list(release.assets) then
            invalid_response()
        end
        local tag = release["tag_name"]
        local assets = release["assets"]
        for _, asset in ipairs(assets) do
            if type(asset) ~= "table" or type(asset.name) ~= "string" then
                invalid_response()
            end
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
