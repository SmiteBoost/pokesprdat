[CmdletBinding()]
param(
    [string]$ProcessName = "pxgme.exe",
    [int]$DurationSeconds = 300,
    [string]$OutputPath = "Saidas\pxg_getthingtypes_frame_snapshot_20261224.jsonl",
    [string]$AnalysisDir = "Saidas\pxg_thingtype_frame_reference_snapshot_analysis_20261224",
    [switch]$SkipCrosswalk,
    [switch]$ResolverOnly,
    [switch]$KidxFilterOnly
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repoRoot

if ($DurationSeconds -le 20) {
    throw "DurationSeconds must exceed 20 seconds because the resolver observation window is 20 seconds."
}

$processBaseName = [System.IO.Path]::GetFileNameWithoutExtension($ProcessName)
$pxgProcesses = @(Get-Process -Name $processBaseName -ErrorAction SilentlyContinue)
if ($pxgProcesses.Count -eq 0) {
    throw "PXG is not running. Open pxgme.exe, reach the screen with preview lists, then run this script."
}
if ($pxgProcesses.Count -gt 1) {
    throw "Multiple PXG processes are running. Close extra instances and retry."
}
if (Test-Path -LiteralPath $OutputPath) {
    throw "Refusing to overwrite existing capture: $OutputPath"
}
if (-not $ResolverOnly -and -not $KidxFilterOnly -and (Test-Path -LiteralPath $AnalysisDir)) {
    throw "Refusing to overwrite existing analysis directory: $AnalysisDir"
}

Write-Host "Repository: $repoRoot"
Write-Host "PXG process: $($pxgProcesses[0].Id) ($ProcessName)"
Write-Host "Capture output: $OutputPath"
Write-Host "Analysis directory: $AnalysisDir"
Write-Host ""
Write-Host "The probe will attach now. After it attaches, use a normal client action that causes the target Item ThingType to render; no dedicated ThingType preview window is required."
if ($ResolverOnly) {
    Write-Host "Resolver-only mode records the four category vectors, correlates KIDX resolver calls, and captures KIDX table rows plus native reader seek offsets on cache misses."
    Write-Host "It does not read all 89,055 ThingType frame-reference vectors."
    Write-Host "Keep the normal game action that renders the target Item active during the capture window."
} else {
    Write-Host "The first getThingTypes call snapshots all four category vectors, each unique ThingType frame-reference vector, and the first 0xC8 bytes of every ThingType object."
    Write-Host "The native KIDX resolver hook also records image dimensions and pixel-vector validity for keys used by the frame consumer."
    Write-Host "Keep the preview list open through the 20-second resolver observation window after the frame snapshot completes."
}
Write-Host ""

Write-Host "Running capture probe self-test..."
& py pxg_capture_thingtypes_getter.py --self-test
if ($LASTEXITCODE -ne 0) {
    throw "Getter capture self-test failed with exit code $LASTEXITCODE."
}

Write-Host "Running filtered KIDX scan analyzer self-test..."
& py pxg_analyze_kidx_filtered_thingtype_scan.py --self-test
if ($LASTEXITCODE -ne 0) {
    throw "Filtered KIDX analyzer self-test failed with exit code $LASTEXITCODE."
}

Write-Host "Running frame candidate builder self-test..."
& py pxg_build_thingtype_frame_reference_candidates.py --self-test
if ($LASTEXITCODE -ne 0) {
    throw "Frame candidate builder self-test failed with exit code $LASTEXITCODE."
}

if ($KidxFilterOnly) {
    Write-Host "Starting targeted KIDX-reference scan across all native ThingType vectors..."
    Write-Host "Only objects containing one of the 45 offset-4 KIDX keys will be emitted."
    Write-Host "This is a discovery capture, not a complete snapshot for the strict crosswalk builder."
    & py pxg_capture_thingtypes_getter.py --process $ProcessName --duration $DurationSeconds --capture-frame-references --max-frame-reference-objects 100000 --frame-batch-size 128 --max-frame-references-per-object 4096 --max-frame-reference-records 5000000 --frame-reference-kidx-filter --capture-kidx-resolver --resolver-observation-seconds 20 --max-resolver-contexts 50000 --output $OutputPath
    if ($LASTEXITCODE -ne 0) {
        throw "Filtered KIDX capture failed with exit code $LASTEXITCODE. The raw JSONL was preserved."
    }
    $kidxFilterAnalysisDir = [System.IO.Path]::Combine(
        [System.IO.Path]::GetDirectoryName($OutputPath),
        ([System.IO.Path]::GetFileNameWithoutExtension($OutputPath) + "_analysis")
    )
    if (Test-Path -LiteralPath $kidxFilterAnalysisDir) {
        throw "Refusing to overwrite existing filtered analysis directory: $kidxFilterAnalysisDir"
    }
    Write-Host "Analyzing filtered KIDX capture..."
    & py pxg_analyze_kidx_filtered_thingtype_scan.py --input $OutputPath --output-dir $kidxFilterAnalysisDir
    $analysisExitCode = $LASTEXITCODE
    if ($analysisExitCode -notin @(0, 3)) {
        throw "Filtered KIDX analysis failed with exit code $analysisExitCode. Raw capture preserved."
    }
    $kidxFilterSummaryPath = Join-Path $kidxFilterAnalysisDir "kidx_filtered_scan_summary.json"
    $kidxFilterSummary = Get-Content -LiteralPath $kidxFilterSummaryPath -Raw | ConvertFrom-Json
    Write-Host ""
    Write-Host "Filtered KIDX capture: $($kidxFilterSummary.status)"
    Write-Host "Observed keys: $($kidxFilterSummary.observed_kidx_count)/$($kidxFilterSummary.target_kidx_count)"
    Write-Host "Missing keys: $($kidxFilterSummary.missing_kidx -join ', ')"
    Write-Host "Matches: $($kidxFilterSummary.match_row_count)"
    Write-Host "Analysis: $kidxFilterAnalysisDir"
    if ($analysisExitCode -eq 3) {
        Write-Warning "The scan is incomplete. Do not interpret missing keys as absent from the native ThingTypes."
    }
    Write-Host "Do not pass this filtered capture to the strict full-snapshot crosswalk builder."
    return
}

if ($ResolverOnly) {
    Write-Host "Starting resolver-only observation (no 89k-object frame snapshot)..."
    & py pxg_capture_thingtypes_getter.py --process $ProcessName --duration $DurationSeconds --capture-kidx-resolver --resolver-observation-seconds 20 --max-resolver-contexts 50000 --output $OutputPath
    if ($LASTEXITCODE -ne 0) {
        throw "Resolver-only capture failed with exit code $LASTEXITCODE. The raw JSONL was preserved."
    }
    Write-Host ""
    Write-Host "Resolver-only capture complete. Raw capture: $OutputPath"
    $kidxOffsetAnalysisDir = "Saidas\pxg_item383_kidx_offset_analysis_20261225"
    Write-Host "Analyzing Item 383 KIDX reader/offset events..."
    & py pxg_analyze_item383_kidx_offsets.py --input $OutputPath --output-dir $kidxOffsetAnalysisDir
    if ($LASTEXITCODE -ne 0) {
        throw "Item 383 KIDX offset analysis failed with exit code $LASTEXITCODE. The raw capture was preserved."
    }
    $kidxOffsetSummaryPath = Join-Path $kidxOffsetAnalysisDir "item383_kidx_reader_offsets_summary.json"
    $kidxOffsetSummary = Get-Content -LiteralPath $kidxOffsetSummaryPath -Raw | ConvertFrom-Json
    Write-Host "KIDX reader-offset status: $($kidxOffsetSummary.status)"
    Write-Host "Observed KIDX: $($kidxOffsetSummary.observed_unique_count)/$($kidxOffsetSummary.expected_count)"
    Write-Host "Missing KIDX: $($kidxOffsetSummary.missing_kidx -join ', ')"
    Write-Host "Offset analysis: $kidxOffsetAnalysisDir"
    Write-Host "Note: cache hits may bypass fallback seek events; INCOMPLETE is not evidence of an invalid KIDX."
    return
}

Write-Host "Starting full ThingType frame-reference snapshot..."
& py pxg_capture_thingtypes_getter.py --process $ProcessName --duration $DurationSeconds --capture-frame-references --max-frame-reference-objects 100000 --frame-batch-size 128 --max-frame-references-per-object 4096 --max-frame-reference-records 2000000 --capture-kidx-resolver --resolver-observation-seconds 20 --max-resolver-contexts 50000 --output $OutputPath
if ($LASTEXITCODE -ne 0) {
    throw "Frame-reference capture failed with exit code $LASTEXITCODE. The raw JSONL was preserved."
}

Write-Host "Building ThingType ID inventory and frame-reference candidate CSVs..."
& py pxg_build_thingtype_frame_reference_candidates.py --input $OutputPath --output-dir $AnalysisDir
if ($LASTEXITCODE -ne 0) {
    throw "Frame-reference analysis failed with exit code $LASTEXITCODE. Keep the raw JSONL and inspect the analysis directory."
}

$summaryPath = Join-Path $AnalysisDir "frame_snapshot_summary.json"
$snapshotSummary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
if ($snapshotSummary.status -ne "PASS") {
    throw "Frame-reference snapshot is INCOMPLETE. Raw capture and analysis were preserved at $OutputPath and $AnalysisDir. Do not use this candidate CSV as a complete mapping."
}

if (-not $SkipCrosswalk) {
    $nativeCsv = Join-Path $AnalysisDir "parser_thingtype_candidates.csv"
    $crosswalkCsv = Join-Path $AnalysisDir "native_thingtype_kdat_group_crosswalk.csv"
    $crosswalkSummary = Join-Path $AnalysisDir "native_thingtype_kdat_group_crosswalk_summary.json"

    Write-Host "Matching native ThingType vectors against KDAT groups..."
    & py pxg_crosswalk_native_thingtypes_to_kdat_groups.py --native-csv $nativeCsv --output-csv $crosswalkCsv --summary-json $crosswalkSummary
    if ($LASTEXITCODE -ne 0) {
        throw "Native ThingType/KDAT group crosswalk failed with exit code $LASTEXITCODE."
    }
}

Write-Host ""
Write-Host "Snapshot and analysis complete."
Write-Host "Raw capture: $OutputPath"
Write-Host "Analysis: $AnalysisDir"
Write-Host "Preserve and commit both paths; do not overwrite the raw capture."
