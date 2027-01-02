#Requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('live','timing','diagnostics')]
    [string]$Target,
    [switch]$Sbom,
    [string]$BuildDirectory = (Join-Path ([IO.Path]::GetTempPath()) "b117p3-t-$Target")
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '../../Development/system/coding/tools/firmware-common.ps1')
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($BuildDirectory)
$source = $PSScriptRoot
$options = @()
if ($Target -eq 'diagnostics') {
    $source = (Resolve-Path (Join-Path $PSScriptRoot '../production/diagnostics')).Path
} else {
    $timing = if ($Target -eq 'timing') { 'ON' } else { 'OFF' }
    $configuration = if ($Target -eq 'timing') { Join-Path $PSScriptRoot 'port/bench.conf' } else { '' }
    $python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
    $options = @("-DSOUND_PYTHON=$python", "-DEXTRA_CONF_FILE=$configuration", "-DB117_TIMING=$timing")
}
$cache = Join-Path $destination 'CMakeCache.txt'
if (Test-Path -LiteralPath $cache) {
    $entry = Get-Content -LiteralPath $cache | Where-Object { $_ -like 'CMAKE_HOME_DIRECTORY:INTERNAL=*' }
    if (-not $entry -or [IO.Path]::GetFullPath(($entry -split '=', 2)[1]) -ne $source) {
        throw 'Specify a separate build directory for this firmware.'
    }
}
if ($Sbom) {
    Invoke-FwWest @('spdx','--init','-d',$destination)
}
Invoke-FwWest (@('build','-b',$FwPins.board,$source,'-d',$destination,'--') + $options)
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $destination 'zephyr/zephyr.bin')

if ($Sbom) {
    $begin = [datetime]::UtcNow.AddSeconds(-1)
    Invoke-FwWest @('spdx','-d',$destination,'--include-sdk')
    foreach ($document in 'app','zephyr','build','sdk','modules-deps') {
        $path = Join-Path $destination "spdx/$document.spdx"
        $metadata = Get-Item -LiteralPath $path
        if ($metadata.Length -eq 0 -or $metadata.LastWriteTimeUtc -lt $begin) {
            throw "Missing or stale SPDX output $path"
        }
    }
}
