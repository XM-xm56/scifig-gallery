import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

interface PythonCandidate {
  bin: string;
  prefixArgs: string[];
}

export function resolveRepoRoot(): string {
  const cwd = process.cwd();
  if (path.basename(cwd).toLowerCase() === "web") {
    return path.resolve(cwd, "..");
  }
  return cwd;
}

export function getPythonCandidates(repoRoot = resolveRepoRoot()): PythonCandidate[] {
  const raw: PythonCandidate[] = [];

  const envPy = process.env["PYTHON_EXECUTABLE"]?.trim();
  if (envPy) {
    raw.push({ bin: envPy, prefixArgs: [] });
  }

  // 1. Prefer project-local virtualenvs created by setup.ps1 / setup.sh
  const venvRelPaths =
    process.platform === "win32"
      ? [
          [".venv", "Scripts", "python.exe"],
          ["pipeline", ".venv", "Scripts", "python.exe"],
        ]
      : [
          [".venv", "bin", "python"],
          [".venv", "bin", "python3"],
          ["pipeline", ".venv", "bin", "python"],
        ];

  for (const parts of venvRelPaths) {
    const candidatePath = path.join(repoRoot, ...parts);
    try {
      if (fs.existsSync(candidatePath)) {
        raw.push({ bin: candidatePath, prefixArgs: [] });
      }
    } catch {
      // ignore
    }
  }

  // 2. On Windows, py -3 resolves official Python.org installs (e.g. Python 3.14) cleanly
  // without scanning host directories or hardcoding user paths.
  if (process.platform === "win32") {
    raw.push({ bin: "py", prefixArgs: ["-3"] });
  }

  // 3. System PATH fallbacks
  raw.push({ bin: "python", prefixArgs: [] });
  raw.push({ bin: "python3", prefixArgs: [] });

  const seen = new Set<string>();
  const unique: PythonCandidate[] = [];
  for (const item of raw) {
    const key =
      (process.platform === "win32" ? item.bin.toLowerCase() : item.bin) +
      "|" +
      item.prefixArgs.join(" ");
    if (!seen.has(key)) {
      seen.add(key);
      unique.push(item);
    }
  }
  return unique;
}

export function shouldRetryNextPython(
  exitCode: number,
  stdout: string,
  stderr: string
): boolean {
  if (!stdout.trim() && (!stderr.trim() || exitCode === 9009 || exitCode === 127)) {
    return true;
  }
  if (/ModuleNotFoundError|ImportError:\s*No module named/i.test(stderr)) {
    return true;
  }
  return false;
}

function killProcessTree(child: ChildProcess | null): void {
  if (!child || !child.pid) return;
  try {
    if (process.platform === "win32") {
      spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
        windowsHide: true,
        stdio: "ignore",
      });
    } else {
      child.kill("SIGKILL");
    }
  } catch {
    // ignore
  }
}

export function runPythonArgs(
  args: string[],
  options?: {
    signal?: AbortSignal;
    missingErrorMessage?: string;
    repoRoot?: string;
  }
): Promise<{ stdout: string; stderr: string; code: number }> {
  const candidates = getPythonCandidates(options?.repoRoot);
  const signal = options?.signal;
  const missingErrorMessage =
    options?.missingErrorMessage ||
    "未找到可用的 Python 环境，请先运行根目录的一键安装脚本 (setup.ps1) 或安装 pipeline/requirements.txt";

  return new Promise((resolve, reject) => {
    let idx = 0;
    let firstRealFailure: { stdout: string; stderr: string; code: number } | null = null;

    const tryNext = () => {
      if (idx >= candidates.length) {
        if (firstRealFailure) {
          resolve(firstRealFailure);
          return;
        }
        reject(new Error(missingErrorMessage));
        return;
      }

      const cand = candidates[idx++];
      const child = spawn(cand.bin, [...cand.prefixArgs, ...args], {
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"],
        env: { ...process.env, PYTHONIOENCODING: "utf-8" },
      });

      const onAbort = () => {
        killProcessTree(child);
        const err = new Error("任务已取消");
        err.name = "AbortError";
        reject(err);
      };

      if (signal?.aborted) {
        onAbort();
        return;
      }
      signal?.addEventListener("abort", onAbort, { once: true });

      const stdoutChunks: Buffer[] = [];
      const stderrChunks: Buffer[] = [];
      child.stdout?.on("data", (d: Buffer) => stdoutChunks.push(d));
      child.stderr?.on("data", (d: Buffer) => stderrChunks.push(d));

      child.on("error", () => {
        signal?.removeEventListener("abort", onAbort);
        tryNext();
      });

      child.on("close", (code) => {
        signal?.removeEventListener("abort", onAbort);
        const exitCode = code ?? 1;
        const stdout = Buffer.concat(stdoutChunks).toString("utf8");
        const stderr = Buffer.concat(stderrChunks).toString("utf8");

        if (exitCode !== 0) {
          if ((stderr.trim() || stdout.trim()) && !firstRealFailure) {
            firstRealFailure = { stdout, stderr, code: exitCode };
          }
          if (idx < candidates.length && shouldRetryNextPython(exitCode, stdout, stderr)) {
            tryNext();
            return;
          }
          resolve(
            firstRealFailure || {
              stdout,
              stderr: stderr || `Python 进程异常退出 (code=${exitCode})`,
              code: exitCode,
            }
          );
          return;
        }

        resolve({ stdout, stderr, code: 0 });
      });
    };

    tryNext();
  });
}
