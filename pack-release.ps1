$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$seedDir = Join-Path $Root "web\public\seed"
$outZip = Join-Path $Root "dist\scifig-seed-images.zip"
$packScript = Join-Path $Root "pipeline\scripts\pack_seed_images.py"

$pyBin = $null
foreach ($cand in @(
    (Join-Path $Root ".venv\Scripts\python.exe"),
    (Get-Command python -ErrorAction SilentlyContinue | ForEach-Object Source),
    (Get-Command python3 -ErrorAction SilentlyContinue | ForEach-Object Source)
)) {
    if ($cand -and (Test-Path $cand)) {
        $pyBin = $cand
        break
    }
}

if (-not $pyBin) {
    Write-Host "[错误] 未找到 Python，无法快速打包图库。" -ForegroundColor Red
    exit 1
}

Write-Host "正在打包 5,000+ 种子图库到 $outZip ..." -ForegroundColor Cyan
& $pyBin $packScript $seedDir $outZip
if ($LASTEXITCODE -ne 0) {
    Write-Host "[错误] 打包失败！" -ForegroundColor Red
    exit 1
}
Write-Host "打包完成！发布到 GitHub 时请将 dist\scifig-seed-images.zip 上传到 GitHub Releases。" -ForegroundColor Green
