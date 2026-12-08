# SciFig 科研画廊（Public Web Gallery & AI Scientific Figure Studio）

面向**顶会论文（CVPR / NeurIPS / ICLR / ICML / ACL / AAAI / ICCV 等）**、**顶级期刊（Nature 子刊 / IEEE Trans 等）**与**数学建模竞赛（美赛 O 奖 / 国赛 / 研赛）**的科研图表灵感检索、论文生图与 **1:1 可编辑 PPT / Visio 复刻工作台**。

---

## 一、 核心能力一览

1. **10,000 幅顶会与数模科研画廊（`web/`）**
   * **多维交叉筛选瀑布流**：来源渠道 × 具体会议/赛事 × 图表角色 × 构图拓扑 × 学术色系 × 全文检索。
   * **一键导出配色代码**：点击详情页即可复制 **Overleaf LaTeX `xcolor`**、**Python Matplotlib 色板数组**、**PPT/Visio RGB 参数**与 **BibTeX 引用**。
   * **灵感收藏板与构图解析**：支持自定义收藏板与分级版权合规展示。
2. **AI 论文生图 & 1:1 可编辑复刻工作台（`/studio` & 详情页复刻）**
   * **PDF 论文一键解析（`PyMuPDF`）**：上传整篇论文 PDF，自动提取正文方法论与内嵌图表。
   * **AI 科研构图生成**：兼容 **通义千问 Qwen-VL（阿里云百炼）**、**Google Gemini**、**OpenAI / DeepSeek / SiliconFlow**，在网页右上角「AI 配置」填入自己的 API Key 即可直接使用。
   * **可编辑 `.pptx` 高精导出**：基于 `scientific-illustrator` OOXML 引擎（`python-pptx`）生成原生可编辑矢量形状、连接线与文字，支持 Windows PowerPoint 多轮视觉自检。
   * **可编辑 `.vsdx` 原生导出（Windows）**：基于 `Visiomaster` 引擎调用本机 Microsoft Visio COM 接口，输出可编辑 `.vsdx` + `.svg` + `.png`。
3. **双通道无损入库流水线（`pipeline/`）**
   * **顶会渠道（`ingest-arxiv`）**：自动识别 `CC-BY` / `CC-BY-SA` / `CC0` 开放许可，拉取 LaTeX `.tar.gz` 源码包 300 DPI 无损渲染矢量 PDF 原图。
   * **数模与期刊渠道（`ingest-pdf`）**：融合矢量绘图簇与图注锚点，完整截取 PPT / Visio / TikZ 绘制的流程图。

---

## 二、 本地一键部署（100% 完整复现本地效果）

### 准备条件
* **必装**：[Node.js 20+](https://nodejs.org/)、[Python 3.10 ~ 3.14](https://www.python.org/downloads/)（Windows 安装时请勾选 `Add python.exe to PATH`）
* **按需（用于桌面端增强功能）**：见下方[第四节：本地能力与软件对照表](#四-本地能力与软件要求对照表)

### Windows 用户（推荐，双击即可）
1. **克隆本仓库**（或点击 GitHub 右上角 `Code -> Download ZIP` 解压）：
   ```powershell
   git clone https://github.com/XM-xm56/scifig-gallery.git
   cd scifig-gallery
   ```
2. **首次配置环境（自动安装依赖并拉取 10,000 幅种子图库）**：
   双击根目录的 **`一键安装.bat`**（或在 PowerShell 执行 `.\setup.ps1`）。
   脚本会自动完成：创建独立 `.venv` 虚拟环境 → 安装全部 Python 依赖（含 `PyMuPDF`、`python-pptx`、`pywin32` 等）→ 执行 `npm install` → 自动从 [Releases](https://github.com/XM-xm56/scifig-gallery/releases/tag/v1.0.0) 下载并解压 `scifig-seed-images.zip`（约 877 MB）到 `web/public/seed/` → 预构建并输出本地能力自检报告。
   > 若国内终端直连 GitHub 下载较慢，可先通过浏览器或加速下载 [scifig-seed-images.zip](https://github.com/XM-xm56/scifig-gallery/releases/download/v1.0.0/scifig-seed-images.zip) 放到项目根目录，再双击 `一键安装.bat`，脚本会自动识别本地压缩包并秒速解压。
3. **启动使用**：
   双击根目录的 **`一键启动.bat`**（或执行 `.\start.ps1`），浏览器会自动打开 `http://localhost:3000`。

> 提示：如果国内下载 Python 依赖较慢，可在 PowerShell 中运行 `.\setup.ps1 -CnMirror` 强制使用清华 PyPI 镜像源。

### macOS / Linux 用户
```bash
git clone https://github.com/XM-xm56/scifig-gallery.git
cd scifig-gallery
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

---

## 三、 配置 AI 模型（启用论文生图 & 1:1 复刻）

无需修改代码或环境变量文件：打开 `http://localhost:3000` 后，点击页面右上角 **「AI 配置」**，填入你自己的 API Key（仅保存在你本机浏览器中）：
* **推荐国内直连**：阿里云百炼 `qwen-vl-max-latest`（OpenAI 兼容接口）
* **海外 / 多模态高精度**：Google `gemini-2.5-flash` / `gemini-2.5-pro` 或 OpenAI / DeepSeek / OpenRouter

---

## 四、 本地能力与软件要求对照表

| 功能模块 | 本地所需环境 | 缺少时的降级表现 |
|---|---|---|
| 10,000 幅科研画廊浏览、筛选、色卡导出、灵感板 | Node.js 20+ + `scifig-seed-images.zip` | 缺图库包时仅展示文字目录，放入解压即可恢复 |
| AI 论文生图、流式 API 1:1 复刻、前端基础 PPT 导出 | 网页右上角填入自己的 AI API Key | 未填 Key 时提示先配置 |
| PDF 论文解析、高精 `scientific-illustrator` PPTX、视觉像素校准 | Python 3.10+（由 `一键安装.bat` 自动装入 `.venv`） | 仅依赖 Python 的后端接口不可用 |
| **Microsoft Visio 原生 `.vsdx` 导出 & 多轮渲染回看** | **Windows + Microsoft Visio 桌面版 + `pywin32`** | Mac/Linux 或未装 Visio 时不可用，PPT 导出不受影响 |
| **PowerPoint COM 视觉自检（Visual Review）** | **Windows + Microsoft PowerPoint 桌面版 + `pywin32`** | 关闭视觉回看仍可直接导出可编辑 `.pptx` |
| **Local Agent 深度复刻模式** | 本机安装并登录 **Claude Code CLI (`claude`)** | 仅该模式不可用，流式 API 模式完全可用 |

---

## 五、 导入你自己的数模 PDF 与 arXiv 论文

复制 `pipeline/.env.example` 为 `pipeline/.env` 并填入多模态 API Key 后，使用 `.venv` 中的 Python 运行入库命令：

```powershell
# 批量提取本地数模 / 期刊 PDF 文件夹到本地画廊
.\.venv\Scripts\python.exe -m figpipe.cli ingest-pdf --input "D:/论文库/美赛O奖合集" --category math_modeling --venue "MCM/ICM (美赛)" --year 2025 --award "O-Prize" --output local

# 自动拉取 arXiv 顶会无损原图
.\.venv\Scripts\python.exe -m figpipe.cli ingest-arxiv --query "cat:cs.CV AND (ti:framework OR ti:architecture)" --max-papers 10 --output local
```

> 运行上述命令前请先 `cd pipeline`（或将 `PYTHONPATH=pipeline`）。

---

## 六、 仓库作者发布到 GitHub 的标准流程

本项目已通过 `.gitignore` 自动排除了 `node_modules/`、`.venv/`、`.env`、`exports/`、`dist/` 以及约 877 MB 的大图文件夹，确保 Git 仓库轻量且无任何个人隐私路径：

1. **打包图库附件**（如尚未生成 `dist/scifig-seed-images.zip`）：
   ```powershell
   .\pack-release.ps1
   ```
2. **推送代码到 GitHub**：
   ```powershell
   git init
   git branch -M main
   git add .
   git commit -m "Initial release: SciFig Scientific Figure Gallery & AI Studio"
   git remote add origin https://github.com/XM-xm56/scifig-gallery.git
   git push -u origin main
   ```
3. **上传种子图库到 GitHub Releases**：
   在 GitHub 仓库右侧点击 **Releases → Draft a new release**（标签如 `v1.0.0`），把 `dist/scifig-seed-images.zip` 拖进附件区并发布即可。

---

## 七、 进阶：公网网站部署（零流量费 + 国内高校直连优化）

如需将画廊部分部署为公网公开网站（无需别人本地安装）：
1. **初始化 Supabase**：创建项目，在 SQL Editor 执行 `supabase/migrations/001_init_schema.sql`。
2. **配置 Cloudflare R2 图床**：创建存储桶并绑定自定义子域名（如 `img.yourdomain.com`），在 `pipeline/.env` 填好 R2 与 Supabase 密钥后运行 `python -m figpipe.cli sync-cloud` 将本地图库同步上云。
3. **部署前端（`web/`）**：在 Cloudflare Pages / 腾讯云 EdgeOne Pages 或 Linux 云服务器中部署，配置 `SUPABASE_URL`、`SUPABASE_ANON_KEY`、`NEXT_PUBLIC_SITE_URL` 即可。
   * 注意：公网部署时切勿在服务器 `.env` 中填入个人付费 API Key，并建议仅保留浏览器自带 Key 的纯 Web 功能（Visio COM 与 Local Agent 仅限本机运行）。
