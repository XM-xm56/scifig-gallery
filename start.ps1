param(
    [switch]$Dev,
    [int]$Port = 3000
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "  SciFig 科研画廊 — 本地启动服务" -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor Cyan

if (-not (Test-Path (Join-Path $Root "node_modules"))) {
    Write-Host "[提示] 未检测到 node_modules，请先双击运行 一键安装.bat（或 .\setup.ps1）！" -ForegroundColor Red
    exit 1
}

$url = "http://localhost:$Port"

if ($Dev) {
    Write-Host "正在以开发模式启动 ($url) ..." -ForegroundColor Green
    Start-Job -ScriptBlock {
        param($u)
        Start-Sleep -Seconds 3
        Start-Process $u
    } -ArgumentList $url | Out-Null
    $env:PORT = "$Port"
    & npm run dev
} else {
    $needsBuildMarker = Join-Path $Root ".scifig-needs-build"
    $missingBuild = -not (Test-Path (Join-Path $Root "web\.next\BUILD_ID"))
    $hasUpdateMarker = Test-Path $needsBuildMarker
    if ($missingBuild -or $hasUpdateMarker) {
        if ($hasUpdateMarker) {
            Write-Host "[1/2] 检测到新版本更新，正在自动重新构建生产包..." -ForegroundColor Yellow
        } else {
            Write-Host "[1/2] 首次启动，正在生成生产构建包..." -ForegroundColor Yellow
        }
        & npm run build
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[错误] 构建失败，请检查上方报错信息。" -ForegroundColor Red
            exit 1
        }
        if ($hasUpdateMarker) {
            Remove-Item -LiteralPath $needsBuildMarker -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "[2/2] 启动本地高速服务，浏览器即将自动打开 $url ..." -ForegroundColor Green
    Write-Host "      （保持此窗口运行即可；按 Ctrl+C 停止服务）" -ForegroundColor Gray
    Start-Job -ScriptBlock {
        param($u, $p)
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            try {
                $tcp = New-Object System.Net.Sockets.TcpClient("127.0.0.1", $p)
                $tcp.Close()
                Start-Process $u
                break
            } catch {}
        }
    } -ArgumentList $url, $Port | Out-Null

    $env:PORT = "$Port"
    & npm run start
}
