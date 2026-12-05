<#
.SYNOPSIS
    Exposes graph-engineering's SDLC skills globally without copying them to individual project repos.

.DESCRIPTION
    graph-engineering/skills/ is the single source of truth for the shared SDLC skills.
    This script mirrors each skill folder and the portable sdlc_mcp package into the global
    Antigravity plugin (~/.gemini/config/plugins/swarm-dev-core) and merges the portable
    e2e_sdlc server entry into mcp_config.json so every project and chat sees the same skills
    and MCP tools.

    IMPORTANT: Real directories are required. NTFS Directory Junctions (reparse points) must NOT
    be used because Antigravity's filesystem crawler ignores reparse points during skill discovery.

    Re-running the script is safe and idempotent.
#>
[CmdletBinding()]
param(
    [string]$PluginSkillsDir = (Join-Path $HOME ".gemini\config\plugins\swarm-dev-core\skills")
)

$ErrorActionPreference = "Stop"

$SharedSkills = @(
    "agy-architect-review",
    "architect-council-review",
    "claude-architect-review",
    "e2e-sdlc",
    "provision-story",
    "quick-fix",
    "user-story-refining"
)

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RepoSkillsDir = Join-Path $RepoRoot "skills"
if (-not (Test-Path $PluginSkillsDir)) {
    New-Item -ItemType Directory -Path $PluginSkillsDir -Force | Out-Null
}
$PluginRoot = Split-Path $PluginSkillsDir.TrimEnd('\', '/') -Parent
if ([string]::IsNullOrWhiteSpace($PluginRoot)) {
    $PluginRoot = Split-Path ([IO.Path]::GetFullPath($PluginSkillsDir)) -Parent
}

foreach ($name in $SharedSkills) {
    $source = Join-Path $RepoSkillsDir $name
    $target = Join-Path $PluginSkillsDir $name
    if (-not (Test-Path $source)) {
        throw "Source skill not found: $source"
    }

    $existing = Get-Item -LiteralPath $target -Force -ErrorAction SilentlyContinue
    if ($existing) {
        $isLink = [bool]($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)
        if ($isLink) {
            # Legacy junction pointing elsewhere: remove reparse point without touching target
            [IO.Directory]::Delete($target)
        }
    }

    # Mirror directory contents, excluding temporary cache files
    robocopy $source $target /MIR /XD __pycache__ /NJH /NJS /NDL /NC /NS | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed syncing skill '$name' with exit code $LASTEXITCODE"
    }
    $global:LASTEXITCODE = 0
    Write-Host "synced   $name -> $target"

    $legacyStandalone = Join-Path $HOME ".gemini\config\skills\$name"
    if (Test-Path -LiteralPath $legacyStandalone) {
        Write-Warning "Legacy standalone skill copy still exists at '$legacyStandalone'. Remove it so Antigravity discovers only the mirrored skill in '$target'."
    }
}

# Global, operator-editable skill configs. Stored outside skills/ so /MIR never overwrites them;
# seeded once from the shipped defaults and never replaced afterwards.
$GlobalConfigDir = Join-Path $PluginRoot "config"
$SeedConfigs = @{
    "architect-council-review.json" = (Join-Path $RepoSkillsDir "architect-council-review\council-config.default.json")
}
if (-not (Test-Path $GlobalConfigDir)) {
    New-Item -ItemType Directory -Path $GlobalConfigDir -Force | Out-Null
}
foreach ($entry in $SeedConfigs.GetEnumerator()) {
    $dest = Join-Path $GlobalConfigDir $entry.Key
    if (Test-Path $dest) {
        Write-Host "kept     $dest (existing config is never overwritten)"
    } else {
        Copy-Item -LiteralPath $entry.Value -Destination $dest
        Write-Host "seeded   $dest"
    }
}

# Mirror sdlc_mcp Python package into plugin root as a real directory (excluding caches).
$RepoSdlcSrc = Join-Path $RepoRoot "sdlc_mcp"
$PluginSdlcDest = Join-Path $PluginRoot "sdlc_mcp"
if (-not (Test-Path -LiteralPath $RepoSdlcSrc)) {
    throw "Source package not found: $RepoSdlcSrc"
}

$existingSdlc = Get-Item -LiteralPath $PluginSdlcDest -Force -ErrorAction SilentlyContinue
if ($existingSdlc) {
    $isSdlcLink = [bool]($existingSdlc.Attributes -band [IO.FileAttributes]::ReparsePoint)
    if ($isSdlcLink) {
        [IO.Directory]::Delete($PluginSdlcDest)
    }
}

robocopy $RepoSdlcSrc $PluginSdlcDest /MIR /XD __pycache__ .pytest_cache *.egg-info /NJH /NJS /NDL /NC /NS | Out-Null
if ($LASTEXITCODE -ge 8) {
    throw "robocopy failed syncing sdlc_mcp with exit code $LASTEXITCODE"
}
$global:LASTEXITCODE = 0
Write-Host "synced   sdlc_mcp -> $PluginSdlcDest"

# Resolve a usable Python interpreter and merge portable e2e_sdlc entry into mcp_config.json.
function Test-PythonCandidate {
    param(
        [string]$Executable,
        [string[]]$PrefixArgs = @()
    )
    $prevPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        & $Executable @PrefixArgs -c "import sys" 2>$null | Out-Null
        $ok = ($LASTEXITCODE -eq 0)
        $global:LASTEXITCODE = 0
        return $ok
    } catch {
        $global:LASTEXITCODE = 0
        return $false
    } finally {
        $ErrorActionPreference = $prevPreference
    }
}

$PluginSyncScript = Join-Path $RepoSdlcSrc "plugin_sync.py"
if (-not (Test-Path -LiteralPath $PluginSyncScript)) {
    throw "Plugin sync script not found: $PluginSyncScript"
}

$PythonExe = $null
$PythonPrefixArgs = @()
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (Test-Path -LiteralPath $VenvPython) {
    $PythonExe = $VenvPython
} else {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd -and (Test-PythonCandidate -Executable $pyCmd.Source)) {
        $PythonExe = $pyCmd.Source
    }
    if (-not $PythonExe) {
        $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
        if ($pyLauncher -and (Test-PythonCandidate -Executable $pyLauncher.Source -PrefixArgs @("-3"))) {
            $PythonExe = $pyLauncher.Source
            $PythonPrefixArgs = @("-3")
        }
    }
}

if (-not $PythonExe) {
    throw "No usable Python interpreter found (.venv\Scripts\python.exe, python, or py -3) to run $PluginSyncScript"
}

$McpConfigPath = Join-Path $PluginRoot "mcp_config.json"
& $PythonExe @PythonPrefixArgs "$PluginSyncScript" --mcp-config "$McpConfigPath" | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "plugin_sync.py failed with exit code $LASTEXITCODE"
}
$global:LASTEXITCODE = 0
Write-Host "synced   mcp_config -> $McpConfigPath"
