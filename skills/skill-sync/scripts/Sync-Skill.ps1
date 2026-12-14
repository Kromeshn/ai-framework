[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidatePattern('^[a-z0-9]+(-[a-z0-9]+)*$')]
    [string]$Name,

    [switch]$Apply
)

$ErrorActionPreference = 'Stop'

$source = Join-Path $env:USERPROFILE "Documents/AI/ai-framework/skills/$Name"
if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md') -PathType Leaf)) {
    throw "Skill source is missing SKILL.md: $source"
}

$skillRoots = [ordered]@{
    'Codex'             = '.codex/skills'
    'Qwen Code'         = '.qwen/skills'
    'Antigravity CLI'    = '.gemini/antigravity-cli/skills'
}

function Get-SkillFileHashes([string]$Directory) {
    $hashes = @{}
    if (Test-Path -LiteralPath $Directory) {
        foreach ($file in Get-ChildItem -LiteralPath $Directory -Recurse -Force -File) {
            $relativePath = $file.FullName.Substring($Directory.Length + 1)
            $hashes[$relativePath] = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
        }
    }
    return $hashes
}

$sourceHashes = Get-SkillFileHashes $source
$plans = foreach ($harness in $skillRoots.Keys) {
    $root = Join-Path $env:USERPROFILE $skillRoots[$harness]
    if (-not (Test-Path -LiteralPath $root -PathType Container)) {
        throw "Configured skill root is missing for '$harness' at $root"
    }

    $destination = Join-Path $root $Name
    if ((Test-Path -LiteralPath $destination) -and
        -not (Test-Path -LiteralPath $destination -PathType Container)) {
        throw "Expected a skill directory: $destination"
    }

    $targetHashes = Get-SkillFileHashes $destination
    $changes = @($sourceHashes.Keys | Sort-Object | Where-Object { $sourceHashes[$_] -cne $targetHashes[$_] })
    $extraFiles = @($targetHashes.Keys | Sort-Object | Where-Object { -not $sourceHashes.ContainsKey($_) })

    [pscustomobject]@{
        Harness = $harness
        Destination = $destination
        Changes = $changes
        ExtraFiles = $extraFiles
    }
}

foreach ($plan in $plans) {
    if ($plan.Changes.Count -eq 0 -and $plan.ExtraFiles.Count -eq 0) {
        Write-Output "[$($plan.Harness)] SHA-256 verified"
        continue
    }
    Write-Output "[$($plan.Harness)] $($plan.Destination)"
    foreach ($file in $plan.Changes) {
        Write-Output "  Copy from source: $file"
    }
    foreach ($file in $plan.ExtraFiles) {
        Write-Output "  Only in destination: $file"
    }
}

if (-not $Apply) {
    return
}
if ($plans | Where-Object { $_.ExtraFiles.Count -gt 0 }) {
    throw 'Resolve files found only in destinations before applying.'
}

foreach ($plan in $plans | Where-Object { $_.Changes.Count -gt 0 }) {
    foreach ($relativePath in $plan.Changes) {
        $targetFile = Join-Path $plan.Destination $relativePath
        New-Item -ItemType Directory -Path (Split-Path -Parent $targetFile) -Force | Out-Null
        Copy-Item -LiteralPath (Join-Path $source $relativePath) -Destination $targetFile -Force
    }

    $actualHashes = Get-SkillFileHashes $plan.Destination
    if ($actualHashes.Count -ne $sourceHashes.Count -or
        ($sourceHashes.Keys | Where-Object { $sourceHashes[$_] -cne $actualHashes[$_] })) {
        throw "SHA-256 mismatch: $($plan.Destination)"
    }
    Write-Output "[$($plan.Harness)] SHA-256 verified"
}
