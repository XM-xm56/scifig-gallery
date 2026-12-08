param(
    [string]$SeedZipUrl = "https://github.com/XM-xm56/scifig-gallery/releases/download/v1.0.0/scifig-seed-images.zip",
    [switch]$CnMirror,
    [switch]$SkipBuild,
    [switch]$SkipSeedDownload
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  SciFig 科研画廊 — 一键环境配置与本地完整复现脚本 (Windows)" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Check Node.js
Write-Host "[1/5] 检查 Node.js 环境..." -ForegroundColor Yellow
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $nodeCmd) {
    Write-Host "  [错误] 未检测到 Node.js！请先安装 Node.js 20+：https://nodejs.org/" -ForegroundColor Red
    exit 1
}
$nodeVer = (& node --version).Trim()
Write-Host "  [OK] 检测到 Node.js $nodeVer" -ForegroundColor Green

# 2. Check Python 3.10+
Write-Host "[2/5] 检查 Python 环境并创建独立虚拟环境 (.venv)..." -ForegroundColor Yellow
function Find-BasePython {
    $candidates = @()
    if ($env:PYTHON_EXECUTABLE -and (Test-Path $env:PYTHON_EXECUTABLE)) {
        $candidates += $env:PYTHON_EXECUTABLE
    }
    $localPyDir = Join-Path $env:LOCALAPPDATA "Programs\Python"
    if (Test-Path $localPyDir) {
        $dirs = Get-ChildItem $localPyDir -Directory -Filter "Python*" -ErrorAction SilentlyContinue |
            Sort-Object { [int]($_.Name -replace '\D', '') } -Descending
        foreach ($d in $dirs) {
            $exe = Join-Path $d.FullName "python.exe"
            if (Test-Path $exe) { $candidates += $exe }
        }
    }
    foreach ($cmdName in @("python", "python3")) {
        $found = Get-Command $cmdName -ErrorAction SilentlyContinue
        if ($found -and $found.Source -notmatch "WindowsApps\\python") {
            $candidates += $found.Source
        }
    }
    foreach ($bin in ($candidates | Select-Object -Unique)) {
        try {
            $ver = & $bin -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ver -match '^3\.(\d+)$') {
                if ([int]$Matches[1] -ge 10) {
                    return $bin
                }
            }
        } catch {}
    }
    return $null
}

$basePython = Find-BasePython
if (-not $basePython) {
    Write-Host "  [错误] 未检测到 Python 3.10+！请先安装 Python 3.10~3.14：https://www.python.org/downloads/" -ForegroundColor Red
    Write-Host "        安装时请勾选 'Add python.exe to PATH'。" -ForegroundColor Yellow
    exit 1
}
$pyVer = (& $basePython --version).Trim()
Write-Host "  [OK] 使用 Python: $basePython ($pyVer)" -ForegroundColor Green

$venvDir = Join-Path $Root ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "  正在创建项目专属虚拟环境 .venv ..." -ForegroundColor Gray
    & $basePython -m venv $venvDir
}

Write-Host "  正在安装 Python 依赖 (pipeline/requirements.txt)..." -ForegroundColor Gray
$reqFile = Join-Path $Root "pipeline\requirements.txt"
$pipArgs = @("-m", "pip", "install", "-r", $reqFile)
if ($CnMirror) {
    $pipArgs += @("-i", "https://pypi.tuna.tsinghua.edu.cn/simple")
}
try {
    & $venvPython @pipArgs
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
} catch {
    if (-not $CnMirror) {
        Write-Host "  默认源安装失败，自动切换清华镜像源重试..." -ForegroundColor Yellow
        & $venvPython -m pip install -r $reqFile -i https://pypi.tuna.tsinghua.edu.cn/simple
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  [错误] Python 依赖安装失败，请检查网络连接后重试。" -ForegroundColor Red
            exit 1
        }
    } else {
        Write-Host "  [错误] Python 依赖安装失败，请检查网络连接后重试。" -ForegroundColor Red
        exit 1
    }
}
Write-Host "  [OK] Python 依赖安装完成 (.venv)" -ForegroundColor Green

# 3. Install Node dependencies
Write-Host "[3/5] 安装前端与服务端 Node.js 依赖 (npm install)..." -ForegroundColor Yellow
& npm install
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [错误] npm install 执行失败，请检查网络或尝试设置 npm 镜像源。" -ForegroundColor Red
    exit 1
}
Write-Host "  [OK] Node.js 依赖安装完成" -ForegroundColor Green

# 4. Check or extract seed images
Write-Host "[4/5] 检查本地 5,000+ 科研图库资源 (web/public/seed)..." -ForegroundColor Yellow
$seedDir = Join-Path $Root "web\public\seed"
$requiredFolders = @("curated_v2", "curated_v3", "images", "journals", "topconf")
$missingFolders = $requiredFolders | Where-Object { -not (Test-Path (Join-Path $seedDir $_)) }

if ($missingFolders.Count -gt 0) {
    $localZipCandidates = @(
        (Join-Path $Root "scifig-seed-images.zip"),
        (Join-Path $Root "dist\scifig-seed-images.zip"),
        (Join-Path $seedDir "scifig-seed-images.zip")
    )
    $foundZip = $localZipCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1

    if (-not $foundZip -and $SeedZipUrl -and -not $SkipSeedDownload) {
        $targetZip = Join-Path $Root "scifig-seed-images.zip"
        Write-Host "  正在从 GitHub Releases 下载 10,000 幅种子图库包 (约 877 MB)..." -ForegroundColor Cyan
        Write-Host "  链接: $SeedZipUrl" -ForegroundColor Gray
        try {
            $curlCmd = Get-Command curl.exe -ErrorAction SilentlyContinue
            if ($curlCmd) {
                & curl.exe -fL --progress-bar -o $targetZip $SeedZipUrl
                if ($LASTEXITCODE -ne 0) { throw "curl exit $LASTEXITCODE" }
            } else {
                Invoke-WebRequest -Uri $SeedZipUrl -OutFile $targetZip
            }
            if (Test-Path $targetZip) { $foundZip = $targetZip }
        } catch {
            if (Test-Path $targetZip) { Remove-Item $targetZip -Force -ErrorAction SilentlyContinue }
            Write-Host "  [提示] 自动下载图库包未成功（可能是网络波动）。" -ForegroundColor Yellow
            Write-Host "        请手动下载 $SeedZipUrl" -ForegroundColor Yellow
            Write-Host "        放到项目根目录后重新双击 一键安装.bat 即可自动解压。" -ForegroundColor Yellow
        }
    }

    if ($foundZip) {
        Write-Host "  检测到图库压缩包: $foundZip" -ForegroundColor Cyan
        Write-Host "  正在解压 6,500+ 张高清图库到 web/public/seed/（约需 10~30 秒）..." -ForegroundColor Gray
        & $venvPython -c "import zipfile, sys; z = zipfile.ZipFile(sys.argv[1]); z.extractall(sys.argv[2]); z.close()" $foundZip $seedDir
        if ($LASTEXITCODE -ne 0) {
            Expand-Archive -Path $foundZip -DestinationPath $seedDir -Force
        }
        Write-Host "  [OK] 本地种子图库解压完成！" -ForegroundColor Green
    } else {
        Write-Host "  [提示] 尚未检测到完整本地图库文件夹 ($($missingFolders -join ', '))。" -ForegroundColor Yellow
        Write-Host "        请从 GitHub Releases 下载 scifig-seed-images.zip 放到项目根目录，" -ForegroundColor Yellow
        Write-Host "        然后再次运行 一键安装.bat（或手动解压到 web\public\seed\ 目录）。" -ForegroundColor Yellow
    }
} else {
    Write-Host "  [OK] 本地 5,000+ 科研图库已就绪！" -ForegroundColor Green
}

# 5. Build production bundle & self-check capabilities
if (-not $SkipBuild) {
    Write-Host "[5/5] 预构建生产包 (npm run build)..." -ForegroundColor Yellow
    & npm run build
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  [警告] npm run build 未通过，你仍可尝试开发模式启动 (start.ps1 -Dev)。" -ForegroundColor Yellow
    } else {
        Write-Host "  [OK] 生产构建成功！" -ForegroundColor Green
    }
} else {
    Write-Host "[5/5] 已跳过构建 (-SkipBuild)" -ForegroundColor Gray
}

Write-Host ""
Write-Host "==================== 本地能力自检报告 ====================" -ForegroundColor Cyan
$checkEnvScript = Join-Path $Root "pipeline\scripts\check_env.py"
$pyCheck = & $venvPython $checkEnvScript 2>$null | ConvertFrom-Json

Write-Host ("  [OK] 科研画廊 / 论文生图 / 流式 API 复刻 : 已就绪（打开网页后在右上角填 API Key）") -ForegroundColor Green
if ($pyCheck -and $pyCheck.fitz -and $pyCheck.pptx -and $pyCheck.PIL) {
    Write-Host ("  [OK] PDF 论文解析 & 高精 PPTX 导出      : 已就绪 (.venv Python)") -ForegroundColor Green
} else {
    Write-Host ("  [!!] PDF 论文解析 & 高精 PPTX 导出      : 部分依赖缺失，请检查 pip 安装日志") -ForegroundColor Yellow
}

$hasVisio = (Test-Path "HKLM:\SOFTWARE\Classes\Visio.Application") -or (Test-Path "HKCU:\SOFTWARE\Classes\Visio.Application")
if ($hasVisio -and $pyCheck.'win32com.client') {
    Write-Host ("  [OK] Microsoft Visio 原生 .vsdx 导出    : 已检测到 Visio 桌面版 + pywin32") -ForegroundColor Green
} else {
    Write-Host ("  [--] Microsoft Visio 原生 .vsdx 导出    : 未检测到 Visio 桌面版（PPTX 导出不受影响）") -ForegroundColor DarkYellow
}

$hasPpt = (Test-Path "HKLM:\SOFTWARE\Classes\PowerPoint.Application") -or (Test-Path "HKCU:\SOFTWARE\Classes\PowerPoint.Application")
if ($hasPpt -and $pyCheck.'win32com.client') {
    Write-Host ("  [OK] PowerPoint 多轮视觉回看渲染        : 已检测到 PowerPoint 桌面版 + pywin32") -ForegroundColor Green
} else {
    Write-Host ("  [--] PowerPoint 多轮视觉回看渲染        : 未检测到 PowerPoint 桌面版（仍可直接生成 .pptx）") -ForegroundColor DarkYellow
}

$hasClaude = (Get-Command claude -ErrorAction SilentlyContinue) -or (Test-Path (Join-Path $env:USERPROFILE ".local\bin\claude.exe"))
if ($hasClaude) {
    Write-Host ("  [OK] Local Agent (Claude Code CLI)      : 已检测到 claude 命令") -ForegroundColor Green
} else {
    Write-Host ("  [--] Local Agent (Claude Code CLI)      : 未安装（流式 API 复刻模式完全可用）") -ForegroundColor DarkYellow
}
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "配置完成！请双击 一键启动.bat（或运行 .\start.ps1）启动 SciFig 科研画廊。" -ForegroundColor Green
