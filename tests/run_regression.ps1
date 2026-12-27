# 全量测试回归 + 测试隔离自检（每跑完一个测试，核对 40 个 real 步产物是否仍逐字节一致且仍为 real）
# 用法（在 E:\research_project 下）： pwsh -NoProfile -File tests\run_regression.ps1
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$log = Join-Path $PSScriptRoot "_last_regression.log"

function Get-StepDir([int]$n) {
    Get-ChildItem -LiteralPath $Root -Directory | Where-Object { $_.Name -like ("{0:D3}_*" -f $n) } | Select-Object -First 1
}
function Get-OutputsDigest([int]$n) {
    $d = Get-StepDir $n
    $files = Get-ChildItem -LiteralPath (Join-Path $d.FullName "outputs") -Recurse -File | Sort-Object FullName
    $parts = foreach ($f in $files) { $f.FullName + "=" + (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash }
    $s = [string]::Join("`n", $parts)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($s)) | ForEach-Object { $_.ToString("x2") }) -join ""
}
function Get-Mode([int]$n) {
    $d = Get-StepDir $n
    try { (Get-Content (Join-Path $d.FullName "outputs\_result.json") -Raw -Encoding UTF8 | ConvertFrom-Json).mode } catch { "?" }
}

"=== regression $(Get-Date -Format 'HH:mm:ss') ===" | Out-File $log -Encoding UTF8
$realSteps = @()
foreach ($n in 1..100) { if ((Get-Mode $n) -eq "real") { $realSteps += $n } }
$before = @{}
foreach ($n in $realSteps) { $before[$n] = Get-OutputsDigest $n }
"real steps before: $($realSteps.Count) [$($realSteps -join ',')]" | Out-File $log -Append -Encoding UTF8

function Test-RealIntact([string]$tag) {
    $bad = @()
    foreach ($n in $realSteps) {
        $m = Get-Mode $n
        if ($m -ne "real" -or (Get-OutputsDigest $n) -ne $before[$n]) { $bad += ("{0:D3}({1})" -f $n, $m) }
    }
    if ($bad.Count -eq 0) { "  intact after $tag" | Out-File $log -Append -Encoding UTF8 }
    else { "  !! CHANGED after $tag : $($bad -join ', ')" | Out-File $log -Append -Encoding UTF8 }
}

$runs = @(
    "tests\verify_001.py",
    "tests\_acceptance_audit.py",
    "tests\_tamper_probe.py",
    "tests\_mutation_probe.py",
    "tests\inventory.py",
    "tests\verify_smart_skill.py",
    "tests\verify_api.py",
    "tests\verify_skill_layer.py",
    "tests\check_step.py 1 19 39 100"
)
foreach ($cmd in $runs) {
    $parts = $cmd -split " "
    & python @parts *>> $log
    $rc = $LASTEXITCODE
    "done: $cmd (rc=$rc)" | Out-File $log -Append -Encoding UTF8
    Test-RealIntact $cmd
}
& python scripts\next_step.py --self-test *>> $log
"done: next_step --self-test (rc=$LASTEXITCODE)" | Out-File $log -Append -Encoding UTF8
Test-RealIntact "next_step --self-test"

$changed = @()
foreach ($n in $realSteps) {
    if ((Get-Mode $n) -ne "real" -or (Get-OutputsDigest $n) -ne $before[$n]) { $changed += $n }
}
"real steps changed after tests: $($changed -join ',') (count=$($changed.Count))" | Out-File $log -Append -Encoding UTF8
"=== done $(Get-Date -Format 'HH:mm:ss') ===" | Out-File $log -Append -Encoding UTF8