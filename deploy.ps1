<#
.SYNOPSIS
  Deploys the questbook from this repo into a Minecraft game folder.
.DESCRIPTION
  Copies the quests/ folder into <GameFolder>\config\ftbquests\quests\.
  The game folder is the directory that contains config\, mods\, saves\, etc.
  The path is launcher-agnostic: it is read from the gitignored .local\config.ps1
  or passed with -GameFolder, so no launcher-specific location is hard-coded.
.PARAMETER GameFolder
  Path to your Minecraft game folder. If omitted, it is read from the gitignored
  .local\config.ps1 (which should define $GameFolder).
.EXAMPLE
  ./deploy.ps1
  ./deploy.ps1 -GameFolder "C:\Path\To\Your\GameFolder"
#>
param(
    [string]$GameFolder
)

$ErrorActionPreference = "Stop"
$repoQuests = Join-Path $PSScriptRoot "quests"

# If no -GameFolder was given, load it from the gitignored local config.
if (-not $GameFolder) {
    $localConfig = Join-Path $PSScriptRoot ".local\config.ps1"
    if (Test-Path $localConfig) {
        . $localConfig   # dot-source; expected to define $GameFolder
    }
}

if (-not $GameFolder) {
    throw @'
No game folder specified.

Either pass it explicitly:
  ./deploy.ps1 -GameFolder "C:\Path\To\Your\GameFolder"

Or create the gitignored local config .local\config.ps1 containing:
  $GameFolder = "C:\Path\To\Your\GameFolder"

(The game folder is the directory that contains config\, mods\, saves\, etc.)
'@
}

$gameQuests = Join-Path $GameFolder "config\ftbquests\quests"

if (-not (Test-Path $repoQuests)) { throw "Repo quests folder missing: $repoQuests" }
if (-not (Test-Path $gameQuests)) { throw "Game quest folder not found: $gameQuests - check that the game folder path is correct." }

Copy-Item -Path (Join-Path $repoQuests "*") -Destination $gameQuests -Recurse -Force

Write-Host "Questbook deployed to:" -ForegroundColor Green
Write-Host "  $gameQuests"
Write-Host "Restart Minecraft for the changes to take effect."
Write-Host "Note: this copies repo -> game. In-game editor tweaks are NOT pulled back."