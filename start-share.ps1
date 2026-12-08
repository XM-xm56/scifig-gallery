$ErrorActionPreference = "Stop"
Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "  SciFig 科研画廊 — 一键启动本地服务与公网临时分享链接" -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor Cyan

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path "web\.next\BUILD_ID")) {
    Write-Host "[1/3] 首次生成生产构建包..." -ForegroundColor Yellow
    npm run build
}

Write-Host "[2/3] 后台启动本地高速生产服务 (http://localhost:3000)..." -ForegroundColor Green
$srv = Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run start" -WorkingDirectory $root -PassThru -WindowStyle Minimized
Start-Sleep -Seconds 3

Write-Host "[3/3] 正在申请 Cloudflare 公网 HTTPS 分享链接 (按 Ctrl+C 结束分享)..." -ForegroundColor Green
try {
    & "$root\pipeline\.cache\cloudflared.exe" tunnel --url http://127.0.0.1:3000 --no-autoupdate
} finally {
    if ($srv -and -not $srv.HasExited) {
        Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    }
}
