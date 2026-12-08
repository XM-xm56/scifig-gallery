import { execFile } from "node:child_process";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { promisify } from "node:util";
import { NextResponse } from "next/server";
import { GITHUB_OWNER, GITHUB_REPO, GITHUB_REPO_URL } from "@/lib/site-links";

export const dynamic = "force-dynamic";

const execFileAsync = promisify(execFile);

const NEEDS_BUILD_MARKER = ".scifig-needs-build";
const UPDATE_STATE_FILE = ".scifig-update-state.json";
const UPDATE_CHECK_TTL_MS = 10 * 60 * 1000;

let updateInProgress = false;

const globalForUpdateCheck = globalThis as unknown as {
  __scifigUpdateCheckCache?: { payload: Record<string, unknown>; fetchedAt: number };
};

interface CommitInfo {
  hash: string;
  shortHash: string;
  date: string;
  message: string;
}

interface UpdateStep {
  label: string;
  status: "ok" | "skipped" | "warn" | "error";
  detail: string;
}

function isLocalRequest(req: Request): boolean {
  const forwarded = req.headers.get("x-forwarded-for");
  if (forwarded) {
    const firstIp = forwarded.split(",")[0]?.trim() || "";
    if (
      firstIp &&
      firstIp !== "127.0.0.1" &&
      firstIp !== "::1" &&
      firstIp !== "::ffff:127.0.0.1"
    ) {
      return false;
    }
  }
  const host = (req.headers.get("host") || "").toLowerCase();
  return (
    host.startsWith("localhost") ||
    host.startsWith("127.0.0.1") ||
    host.startsWith("[::1]")
  );
}

async function pathExists(p: string): Promise<boolean> {
  try {
    await fs.access(p);
    return true;
  } catch {
    return false;
  }
}

async function resolveRepoRoot(): Promise<string> {
  const cwd = process.cwd();
  if (await pathExists(path.join(cwd, "web", "package.json"))) {
    return cwd;
  }
  const parent = path.resolve(cwd, "..");
  if (await pathExists(path.join(parent, "web", "package.json"))) {
    return parent;
  }
  return cwd;
}

async function runCmd(
  bin: string,
  args: string[],
  cwd: string,
  timeoutMs = 20_000
): Promise<{ ok: boolean; stdout: string; stderr: string; code: number }> {
  try {
    const { stdout, stderr } = await execFileAsync(bin, args, {
      cwd,
      timeout: timeoutMs,
      maxBuffer: 8 * 1024 * 1024,
      windowsHide: true,
    });
    return {
      ok: true,
      stdout: String(stdout || "").trim(),
      stderr: String(stderr || "").trim(),
      code: 0,
    };
  } catch (err) {
    const e = err as {
      stdout?: string;
      stderr?: string;
      code?: number;
      message?: string;
    };
    return {
      ok: false,
      stdout: String(e.stdout || "").trim(),
      stderr: String(e.stderr || e.message || "").trim(),
      code: typeof e.code === "number" ? e.code : 1,
    };
  }
}

async function runNpm(
  args: string[],
  cwd: string,
  timeoutMs = 180_000
): Promise<{ ok: boolean; stdout: string; stderr: string; code: number }> {
  if (process.platform === "win32") {
    return runCmd("cmd.exe", ["/c", "npm", ...args], cwd, timeoutMs);
  }
  return runCmd("npm", args, cwd, timeoutMs);
}

function parseGitLogLine(line: string): CommitInfo | null {
  const parts = line.split("\x1f");
  if (parts.length < 4) return null;
  return {
    hash: parts[0],
    shortHash: parts[1],
    date: parts[2],
    message: parts.slice(3).join(" ").trim(),
  };
}

async function detectMode(repoRoot: string): Promise<"git" | "zip"> {
  if (!(await pathExists(path.join(repoRoot, ".git")))) {
    return "zip";
  }
  const gitVer = await runCmd("git", ["--version"], repoRoot, 5_000);
  return gitVer.ok ? "git" : "zip";
}

async function fetchGitHubCommits(
  branch = "main",
  perPage = 6
): Promise<CommitInfo[]> {
  const url = `https://api.github.com/repos/${encodeURIComponent(
    GITHUB_OWNER
  )}/${encodeURIComponent(GITHUB_REPO)}/commits?sha=${encodeURIComponent(
    branch
  )}&per_page=${perPage}`;
  const headers: Record<string, string> = {
    Accept: "application/vnd.github+json",
    "User-Agent": "SciFig-Gallery-Updater",
  };
  if (process.env.GITHUB_TOKEN) {
    headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
  }
  const res = await fetch(url, {
    headers,
    cache: "no-store",
    signal: AbortSignal.timeout(10_000),
  });
  if (!res.ok) {
    throw new Error(`GitHub API HTTP ${res.status}`);
  }
  const rows = (await res.json()) as Array<{
    sha?: string;
    commit?: { message?: string; committer?: { date?: string } };
  }>;
  return rows
    .filter((r) => typeof r.sha === "string")
    .map((r) => ({
      hash: r.sha!,
      shortHash: r.sha!.slice(0, 7),
      date: r.commit?.committer?.date || "",
      message: (r.commit?.message || "").split("\n")[0].trim(),
    }));
}

async function readZipState(repoRoot: string): Promise<CommitInfo | null> {
  try {
    const raw = await fs.readFile(path.join(repoRoot, UPDATE_STATE_FILE), "utf8");
    const parsed = JSON.parse(raw) as { commit?: CommitInfo };
    return parsed.commit?.hash ? parsed.commit : null;
  } catch {
    return null;
  }
}

async function writeZipState(repoRoot: string, commit: CommitInfo): Promise<void> {
  await fs.writeFile(
    path.join(repoRoot, UPDATE_STATE_FILE),
    JSON.stringify({ updatedAt: new Date().toISOString(), commit }, null, 2),
    "utf8"
  );
}

const ZIP_PRESERVE_TOP = new Set([
  ".git",
  "node_modules",
  ".venv",
  "venv",
  "exports",
  "dist",
  ".env",
  ".env.local",
  NEEDS_BUILD_MARKER,
  UPDATE_STATE_FILE,
]);

function shouldSkipRelativePath(relPosix: string): boolean {
  const first = relPosix.split("/")[0];
  if (ZIP_PRESERVE_TOP.has(first)) return true;
  if (relPosix.startsWith("web/.next/")) return true;
  if (relPosix === "web/.next") return true;
  if (relPosix.startsWith("web/public/seed/curated_v2/")) return true;
  if (relPosix.startsWith("web/public/seed/curated_v3/")) return true;
  if (relPosix.startsWith("web/public/seed/images/")) return true;
  if (relPosix.startsWith("web/public/seed/journals/")) return true;
  if (relPosix.startsWith("web/public/seed/topconf/")) return true;
  if (relPosix === "web/.env" || relPosix === "web/.env.local") return true;
  if (relPosix === "pipeline/.env" || relPosix === "pipeline/.env.local") return true;
  if (relPosix.endsWith(".zip") || relPosix.endsWith(".tar.gz")) return true;
  return false;
}

async function copyOverlayDir(
  srcDir: string,
  dstDir: string,
  baseRel = "",
  changed: string[] = []
): Promise<string[]> {
  const entries = await fs.readdir(srcDir, { withFileTypes: true });
  for (const entry of entries) {
    const relPosix = baseRel ? `${baseRel}/${entry.name}` : entry.name;
    if (shouldSkipRelativePath(relPosix)) continue;
    const srcPath = path.join(srcDir, entry.name);
    const dstPath = path.join(dstDir, entry.name);
    if (entry.isDirectory()) {
      await fs.mkdir(dstPath, { recursive: true });
      await copyOverlayDir(srcPath, dstPath, relPosix, changed);
    } else if (entry.isFile()) {
      const srcBuf = await fs.readFile(srcPath);
      let same = false;
      try {
        const dstBuf = await fs.readFile(dstPath);
        if (dstBuf.equals(srcBuf)) same = true;
      } catch {
        // file does not exist yet
      }
      if (!same) {
        await fs.mkdir(path.dirname(dstPath), { recursive: true });
        await fs.writeFile(dstPath, srcBuf);
        changed.push(relPosix);
      }
    }
  }
  return changed;
}

export async function GET(req: Request) {
  if (!isLocalRequest(req)) {
    return NextResponse.json({
      isLocal: false,
      mode: "git",
      runtimeMode: process.env.NODE_ENV === "production" ? "production" : "development",
      branch: "main",
      repoUrl: GITHUB_REPO_URL,
      currentCommit: null,
      latestCommit: null,
      hasUpdate: false,
      behindCount: 0,
      commits: [],
      hasLocalChanges: false,
      needsRestart: false,
    });
  }

  const forceCheck = new URL(req.url).searchParams.get("force") === "1";
  const cachedCheck = globalForUpdateCheck.__scifigUpdateCheckCache;
  if (
    !forceCheck &&
    cachedCheck &&
    Date.now() - cachedCheck.fetchedAt < UPDATE_CHECK_TTL_MS
  ) {
    return NextResponse.json(cachedCheck.payload);
  }

  const repoRoot = await resolveRepoRoot();
  const mode = await detectMode(repoRoot);
  const runtimeMode =
    process.env.NODE_ENV === "production" ? "production" : "development";
  const needsRestart = await pathExists(path.join(repoRoot, NEEDS_BUILD_MARKER));

  const respondCached = (payload: Record<string, unknown>) => {
    globalForUpdateCheck.__scifigUpdateCheckCache = {
      payload,
      fetchedAt: Date.now(),
    };
    return NextResponse.json(payload);
  };

  if (mode === "git") {
    const branchRes = await runCmd(
      "git",
      ["rev-parse", "--abbrev-ref", "HEAD"],
      repoRoot,
      5_000
    );
    const branch =
      branchRes.ok && branchRes.stdout && branchRes.stdout !== "HEAD"
        ? branchRes.stdout
        : "main";

    const curRes = await runCmd(
      "git",
      ["log", "-1", "--format=%H%x1f%h%x1f%cI%x1f%s", "HEAD"],
      repoRoot,
      5_000
    );
    const currentCommit = curRes.ok ? parseGitLogLine(curRes.stdout) : null;

    const dirtyRes = await runCmd(
      "git",
      ["status", "--porcelain", "--untracked-files=no"],
      repoRoot,
      5_000
    );
    const hasLocalChanges = dirtyRes.ok && dirtyRes.stdout.length > 0;

    const fetchRes = await runCmd(
      "git",
      ["fetch", "--quiet", "origin", branch],
      repoRoot,
      15_000
    );

    if (!fetchRes.ok) {
      // Fallback to GitHub REST API if git fetch failed (e.g. proxy / credential issue)
      try {
        const ghCommits = await fetchGitHubCommits(branch, 6);
        const latestCommit = ghCommits[0] || null;
        const idx = currentCommit
          ? ghCommits.findIndex((c) => c.hash === currentCommit.hash)
          : -1;
        const hasUpdate = Boolean(
          latestCommit && (!currentCommit || latestCommit.hash !== currentCommit.hash)
        );
        const newCommits =
          idx > 0 ? ghCommits.slice(0, idx) : hasUpdate ? ghCommits.slice(0, 5) : [];
        return respondCached({
          isLocal: true,
          mode,
          runtimeMode,
          branch,
          repoUrl: GITHUB_REPO_URL,
          currentCommit,
          latestCommit,
          hasUpdate,
          behindCount: newCommits.length,
          commits: newCommits,
          hasLocalChanges,
          needsRestart,
          warning: "Git 直连超时，已通过 GitHub API 检查版本",
        });
      } catch {
        return NextResponse.json({
          isLocal: true,
          mode,
          runtimeMode,
          branch,
          repoUrl: GITHUB_REPO_URL,
          currentCommit,
          latestCommit: null,
          hasUpdate: false,
          behindCount: 0,
          commits: [],
          hasLocalChanges,
          needsRestart,
          error: "无法连接 GitHub 检查更新，请确认网络可访问 GitHub 后重试。",
        });
      }
    }

    const remoteRef = `origin/${branch}`;
    const latestRes = await runCmd(
      "git",
      ["log", "-1", "--format=%H%x1f%h%x1f%cI%x1f%s", remoteRef],
      repoRoot,
      5_000
    );
    const latestCommit = latestRes.ok ? parseGitLogLine(latestRes.stdout) : null;

    const countRes = await runCmd(
      "git",
      ["rev-list", "--count", `HEAD..${remoteRef}`],
      repoRoot,
      5_000
    );
    const behindCount = countRes.ok ? Math.max(0, Number.parseInt(countRes.stdout, 10) || 0) : 0;

    const logRes =
      behindCount > 0
        ? await runCmd(
            "git",
            ["log", "--max-count=8", "--format=%H%x1f%h%x1f%cI%x1f%s", `HEAD..${remoteRef}`],
            repoRoot,
            5_000
          )
        : { ok: true, stdout: "", stderr: "", code: 0 };

    const commits = logRes.ok && logRes.stdout
      ? logRes.stdout
          .split(/\r?\n/)
          .map(parseGitLogLine)
          .filter((c): c is CommitInfo => c !== null)
      : [];

    return respondCached({
      isLocal: true,
      mode,
      runtimeMode,
      branch,
      repoUrl: GITHUB_REPO_URL,
      currentCommit,
      latestCommit,
      hasUpdate: behindCount > 0,
      behindCount,
      commits,
      hasLocalChanges,
      needsRestart,
    });
  }

  // ZIP mode (user downloaded archive without .git)
  const currentCommit = await readZipState(repoRoot);
  try {
    const ghCommits = await fetchGitHubCommits("main", 6);
    const latestCommit = ghCommits[0] || null;
    const idx = currentCommit
      ? ghCommits.findIndex((c) => c.hash === currentCommit.hash)
      : -1;
    const hasUpdate = Boolean(
      latestCommit && (!currentCommit || latestCommit.hash !== currentCommit.hash)
    );
    const commits =
      idx > 0 ? ghCommits.slice(0, idx) : hasUpdate ? ghCommits.slice(0, 5) : [];

    return respondCached({
      isLocal: true,
      mode: "zip",
      runtimeMode,
      branch: "main",
      repoUrl: GITHUB_REPO_URL,
      currentCommit,
      latestCommit,
      hasUpdate,
      behindCount: commits.length,
      commits,
      hasLocalChanges: false,
      needsRestart,
    });
  } catch {
    return NextResponse.json({
      isLocal: true,
      mode: "zip",
      runtimeMode,
      branch: "main",
      repoUrl: GITHUB_REPO_URL,
      currentCommit,
      latestCommit: null,
      hasUpdate: false,
      behindCount: 0,
      commits: [],
      hasLocalChanges: false,
      needsRestart,
      error: "无法连接 GitHub 检查更新，请确认网络可访问 GitHub 后重试。",
    });
  }
}

export async function POST(req: Request) {
  if (!isLocalRequest(req)) {
    return NextResponse.json(
      { ok: false, error: "仅允许在本地访问时执行一键更新。" },
      { status: 403 }
    );
  }

  if (updateInProgress) {
    return NextResponse.json(
      { ok: false, error: "已有更新任务正在执行中，请稍候..." },
      { status: 409 }
    );
  }

  updateInProgress = true;
  globalForUpdateCheck.__scifigUpdateCheckCache = undefined;
  const steps: UpdateStep[] = [];

  try {
    const repoRoot = await resolveRepoRoot();
    const mode = await detectMode(repoRoot);
    const runtimeMode =
      process.env.NODE_ENV === "production" ? "production" : "development";

    let changedFiles: string[] = [];
    let updated = false;
    let newCommit: CommitInfo | null = null;

    if (mode === "git") {
      const branchRes = await runCmd(
        "git",
        ["rev-parse", "--abbrev-ref", "HEAD"],
        repoRoot,
        5_000
      );
      const branch =
        branchRes.ok && branchRes.stdout && branchRes.stdout !== "HEAD"
          ? branchRes.stdout
          : "main";

      const beforeHashRes = await runCmd("git", ["rev-parse", "HEAD"], repoRoot, 5_000);
      const beforeHash = beforeHashRes.ok ? beforeHashRes.stdout : "";

      // 1. Protect local tracked changes via git stash (untracked exports/seed/.env untouched)
      const dirtyRes = await runCmd(
        "git",
        ["status", "--porcelain", "--untracked-files=no"],
        repoRoot,
        5_000
      );
      let didStash = false;
      if (dirtyRes.ok && dirtyRes.stdout.length > 0) {
        const stashMsg = `scifig-auto-update-${Date.now()}`;
        const stashRes = await runCmd(
          "git",
          ["stash", "push", "-m", stashMsg],
          repoRoot,
          15_000
        );
        if (!stashRes.ok) {
          steps.push({
            label: "暂存本地修改",
            status: "error",
            detail: stashRes.stderr || "暂存失败",
          });
          return NextResponse.json(
            { ok: false, mode, runtimeMode, steps, error: "暂存本地修改失败，更新已中止。" },
            { status: 500 }
          );
        }
        didStash = true;
        steps.push({
          label: "保护本地修改",
          status: "ok",
          detail: "已自动暂存本地修改，更新完成后将尝试恢复。",
        });
      }

      // 2. Fetch & Pull
      const fetchRes = await runCmd("git", ["fetch", "origin", branch], repoRoot, 25_000);
      if (!fetchRes.ok) {
        if (didStash) {
          await runCmd("git", ["stash", "pop"], repoRoot, 10_000);
        }
        steps.push({
          label: "连接 GitHub 仓库",
          status: "error",
          detail: fetchRes.stderr || "git fetch 失败",
        });
        return NextResponse.json(
          {
            ok: false,
            mode,
            runtimeMode,
            steps,
            error: "无法拉取 GitHub 远程更新，请检查网络或代理设置后重试。",
          },
          { status: 502 }
        );
      }

      let pullRes = await runCmd(
        "git",
        ["pull", "--ff-only", "origin", branch],
        repoRoot,
        30_000
      );
      if (!pullRes.ok) {
        // Fallback to rebase if local branch diverged
        const rebaseRes = await runCmd(
          "git",
          ["rebase", `origin/${branch}`],
          repoRoot,
          30_000
        );
        if (!rebaseRes.ok) {
          await runCmd("git", ["rebase", "--abort"], repoRoot, 10_000);
          if (didStash) {
            await runCmd("git", ["stash", "pop"], repoRoot, 10_000);
          }
          steps.push({
            label: "拉取最新代码",
            status: "error",
            detail: rebaseRes.stderr || pullRes.stderr || "合并冲突",
          });
          return NextResponse.json(
            {
              ok: false,
              mode,
              runtimeMode,
              steps,
              error: "本地分支与远程存在冲突，已自动回滚以保护你的本地文件。",
            },
            { status: 409 }
          );
        }
        pullRes = rebaseRes;
      }

      const afterHashRes = await runCmd("git", ["rev-parse", "HEAD"], repoRoot, 5_000);
      const afterHash = afterHashRes.ok ? afterHashRes.stdout : "";
      updated = Boolean(beforeHash && afterHash && beforeHash !== afterHash);

      if (updated) {
        const diffRes = await runCmd(
          "git",
          ["diff", "--name-only", beforeHash, afterHash],
          repoRoot,
          10_000
        );
        changedFiles = diffRes.ok && diffRes.stdout ? diffRes.stdout.split(/\r?\n/) : [];
      }

      const curRes = await runCmd(
        "git",
        ["log", "-1", "--format=%H%x1f%h%x1f%cI%x1f%s", "HEAD"],
        repoRoot,
        5_000
      );
      newCommit = curRes.ok ? parseGitLogLine(curRes.stdout) : null;

      steps.push({
        label: "拉取最新代码",
        status: "ok",
        detail: updated
          ? `已更新到 ${newCommit?.shortHash || afterHash.slice(0, 7)}（变更 ${changedFiles.length} 个文件）`
          : "当前已是最新代码，无需重复拉取。",
      });

      // 3. Restore stashed local changes safely
      if (didStash) {
        const popRes = await runCmd("git", ["stash", "pop"], repoRoot, 15_000);
        if (popRes.ok) {
          steps.push({
            label: "恢复本地修改",
            status: "ok",
            detail: "已自动恢复你之前的本地修改。",
          });
        } else {
          // Avoid leaving conflict markers inside source files; keep backup safely in git stash
          await runCmd("git", ["checkout", "--", "."], repoRoot, 10_000);
          steps.push({
            label: "恢复本地修改",
            status: "warn",
            detail:
              "本地修改与新版有重叠，为保证页面正常运行已先保留在 git stash 中（可用 git stash list 查看）。",
          });
        }
      }
    } else {
      // ZIP mode update: download GitHub main archive and safely overlay code files
      const zipUrl = `https://github.com/${encodeURIComponent(
        GITHUB_OWNER
      )}/${encodeURIComponent(GITHUB_REPO)}/archive/refs/heads/main.zip`;

      const ghCommits = await fetchGitHubCommits("main", 1).catch(() => []);
      newCommit = ghCommits[0] || null;

      const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), "scifig-update-"));
      const zipPath = path.join(tmpDir, "main.zip");
      const extractDir = path.join(tmpDir, "extracted");

      try {
        const res = await fetch(zipUrl, {
          headers: { "User-Agent": "SciFig-Gallery-Updater" },
          signal: AbortSignal.timeout(45_000),
        });
        if (!res.ok) {
          throw new Error(`下载更新包失败 (HTTP ${res.status})`);
        }
        const buf = Buffer.from(await res.arrayBuffer());
        await fs.writeFile(zipPath, buf);
        steps.push({
          label: "下载最新源码包",
          status: "ok",
          detail: `已下载 ${(buf.length / 1024 / 1024).toFixed(2)} MB`,
        });

        await fs.mkdir(extractDir, { recursive: true });
        const extractRes =
          process.platform === "win32"
            ? await runCmd(
                "powershell.exe",
                [
                  "-NoProfile",
                  "-Command",
                  `Expand-Archive -LiteralPath '${zipPath.replace(/'/g, "''")}' -DestinationPath '${extractDir.replace(/'/g, "''")}' -Force`,
                ],
                tmpDir,
                60_000
              )
            : await runCmd("unzip", ["-oq", zipPath, "-d", extractDir], tmpDir, 60_000);

        if (!extractRes.ok) {
          throw new Error(extractRes.stderr || "解压更新包失败");
        }

        const topEntries = await fs.readdir(extractDir, { withFileTypes: true });
        const innerDir = topEntries.find((e) => e.isDirectory());
        if (!innerDir) {
          throw new Error("更新包结构异常，未找到源码目录");
        }

        changedFiles = await copyOverlayDir(
          path.join(extractDir, innerDir.name),
          repoRoot
        );
        updated = changedFiles.length > 0;

        if (newCommit) {
          await writeZipState(repoRoot, newCommit);
        }

        steps.push({
          label: "覆盖更新源码文件",
          status: "ok",
          detail: updated
            ? `已安全更新 ${changedFiles.length} 个文件（已自动保留图库、.venv 与本地配置）`
            : "文件内容已与最新版本一致。",
        });
      } finally {
        await fs.rm(tmpDir, { recursive: true, force: true }).catch(() => {});
      }
    }

    // 4. Auto-sync Node.js dependencies if package manifests changed
    const nodeDepsChanged = changedFiles.some(
      (f) =>
        f === "package.json" ||
        f === "package-lock.json" ||
        f === "web/package.json" ||
        f === "web/package-lock.json"
    );
    if (nodeDepsChanged) {
      const npmRes = await runNpm(["install"], repoRoot, 180_000);
      steps.push({
        label: "同步 Node.js 依赖",
        status: npmRes.ok ? "ok" : "warn",
        detail: npmRes.ok
          ? "检测到依赖更新，已自动执行 npm install。"
          : `npm install 未完全成功，请稍后手动运行 npm install（${npmRes.stderr.slice(0, 120)}）。`,
      });
    } else {
      steps.push({
        label: "同步 Node.js 依赖",
        status: "skipped",
        detail: "依赖清单未变化，无需重新安装。",
      });
    }

    // 5. Auto-sync Python dependencies if pipeline/requirements.txt changed
    const pyDepsChanged = changedFiles.some((f) => f === "pipeline/requirements.txt");
    if (pyDepsChanged) {
      const venvPython =
        process.platform === "win32"
          ? path.join(repoRoot, ".venv", "Scripts", "python.exe")
          : path.join(repoRoot, ".venv", "bin", "python");
      if (await pathExists(venvPython)) {
        const reqPath = path.join(repoRoot, "pipeline", "requirements.txt");
        let pipRes = await runCmd(
          venvPython,
          ["-m", "pip", "install", "-r", reqPath],
          repoRoot,
          180_000
        );
        if (!pipRes.ok) {
          pipRes = await runCmd(
            venvPython,
            [
              "-m",
              "pip",
              "install",
              "-r",
              reqPath,
              "-i",
              "https://pypi.tuna.tsinghua.edu.cn/simple",
            ],
            repoRoot,
            180_000
          );
        }
        steps.push({
          label: "同步 Python 依赖",
          status: pipRes.ok ? "ok" : "warn",
          detail: pipRes.ok
            ? "已自动同步 .venv 中的 Python 依赖。"
            : "Python 依赖自动同步失败，请稍后重新运行一次 一键安装.bat。",
        });
      } else {
        steps.push({
          label: "同步 Python 依赖",
          status: "skipped",
          detail: "未检测到 .venv 虚拟环境，跳过 Python 依赖同步。",
        });
      }
    }

    // 6. Mark production rebuild if running via start.ps1 / start.sh (next start)
    const webChanged = changedFiles.some(
      (f) => f.startsWith("web/") || f === "package.json"
    );
    const needsRestart = runtimeMode === "production" && updated && webChanged;
    if (needsRestart) {
      await fs.writeFile(
        path.join(repoRoot, NEEDS_BUILD_MARKER),
        `updated_at=${new Date().toISOString()}\n`,
        "utf8"
      );
      steps.push({
        label: "标记生产包重建",
        status: "ok",
        detail: "已写入自动构建标记，重启「一键启动.bat」后会自动重新构建并加载新版。",
      });
    }

    return NextResponse.json({
      ok: true,
      mode,
      runtimeMode,
      updated,
      changedCount: changedFiles.length,
      currentCommit: newCommit,
      needsRestart,
      steps,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    steps.push({ label: "执行更新", status: "error", detail: message });
    return NextResponse.json(
      { ok: false, steps, error: message },
      { status: 500 }
    );
  } finally {
    updateInProgress = false;
  }
}
