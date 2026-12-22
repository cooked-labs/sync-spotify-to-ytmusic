$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$DriveLetter = $RepoRoot.Substring(0, 1).ToLower()
$RestPath = $RepoRoot.Substring(2) -replace '\\', '/'
$BashRepoRoot = "/$DriveLetter$RestPath"
$GitBash = "C:\Program Files\Git\bin\bash.exe"
if (-not (Test-Path $GitBash)) {
    $GitBash = (Get-Command bash.exe -ErrorAction Stop).Source
}

$BashCmd = "cd '$BashRepoRoot' && IMAGE=ghcr.io/cooked-labs/sync-spotify-to-ytmusic:latest PULL=1 ./scripts/docker/run_docker_clear_manual_errors.sh"

& $GitBash -lc $BashCmd
exit $LASTEXITCODE