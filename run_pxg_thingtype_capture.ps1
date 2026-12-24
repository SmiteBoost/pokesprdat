[CmdletBinding()]
param(
    [string]$ExePath = "C:\Users\iago_\AppData\Local\Programs\PokeXGames\pxgme.exe",
    [int]$DurationSeconds = 300,
    [switch]$SkipCrosswalks
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
$CapturePath = Join-Path $RepoRoot "Saidas\pxg_thingtype_frame_reference_capture_20261224.jsonl"
$AnalysisDir = Join-Path $RepoRoot "Saidas\pxg_thingtype_frame_reference_analysis_20261224"

Set-Location $RepoRoot

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python launcher 'py' was not found in PATH."
}

if (-not (Test-Path -LiteralPath $ExePath -PathType Leaf)) {
    throw "PXG executable not found: $ExePath"
}

$Existing = Get-Process -Name "pxgme" -ErrorAction SilentlyContinue
if ($Existing) {
    throw "Close the running pxgme.exe process before starting this capture."
}

Write-Host "Starting native ThingType capture..."
$CaptureArgs = @(
    "pxg_capture_thingtype_runtime.py",
    "--spawn",
    "--exe", $ExePath,
    "--duration", "$DurationSeconds",
    "--max-events", "10000",
    "--dump-bytes", "0x100",
    "--capture-vector-insertions",
    "--max-vector-events", "10000",
    "--capture-frame-references",
    "--capture-animation-metadata",
    "--output", $CapturePath
)
& py @CaptureArgs
if ($LASTEXITCODE -ne 0) {
    throw "Frida capture failed with exit code $LASTEXITCODE."
}
if (-not (Test-Path -LiteralPath $CapturePath -PathType Leaf)) {
    throw "Capture completed without creating the expected JSONL file: $CapturePath"
}

Write-Host "Analyzing captured ThingTypes..."
& py "pxg_analyze_thingtype_parser_capture.py" --input $CapturePath --output-dir $AnalysisDir
if ($LASTEXITCODE -ne 0) {
    throw "Parser capture analysis failed with exit code $LASTEXITCODE."
}

if (-not $SkipCrosswalks) {
    $KdatPath = Join-Path $RepoRoot "Saidas\pxg_kdat_decrypted\things.kdat"
    $SegmentPath = Join-Path $RepoRoot "Saidas\pxg_kdat_object_segments.csv"
    if ((Test-Path -LiteralPath $KdatPath -PathType Leaf) -and
        (Test-Path -LiteralPath $SegmentPath -PathType Leaf)) {
        Write-Host "Rebuilding KDAT gap and A4 audit inputs..."
        & py "pxg_audit_kdat_true_intergroup_gaps.py"
        if ($LASTEXITCODE -ne 0) {
            throw "KDAT gap audit failed with exit code $LASTEXITCODE."
        }
        & py "pxg_audit_kdat_a4_animation_tail.py"
        if ($LASTEXITCODE -ne 0) {
            throw "KDAT A4 audit failed with exit code $LASTEXITCODE."
        }

        Write-Host "Running native ThingType/KDAT crosswalks..."
        $CrosswalkScripts = @(
            "pxg_crosswalk_native_thingtypes_to_kdat_groups.py",
            "pxg_crosswalk_native_animation_to_kdat_a4.py",
            "pxg_crosswalk_native_thing_animation_types_to_kdat.py"
        )
        foreach ($Script in $CrosswalkScripts) {
            & py $Script
            if ($LASTEXITCODE -ne 0) {
                throw "$Script failed with exit code $LASTEXITCODE."
            }
        }
    }
    else {
        Write-Warning "Decrypted KDAT or object-segment CSV is missing; crosswalks were skipped."
    }
}

Write-Host ""
Write-Host "Capture and analysis completed."
Write-Host "Raw capture: $CapturePath"
Write-Host "Analysis folder: $AnalysisDir"
Write-Host "Main ThingType CSV: $(Join-Path $AnalysisDir 'parser_thingtype_candidates.csv')"
Write-Host "Commit or upload the raw JSONL and analysis folder so the repository CI can verify the mappings."
