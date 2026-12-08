import { NextResponse } from "next/server";
import { GITHUB_OWNER, GITHUB_REPO, GITHUB_REPO_URL } from "@/lib/site-links";

export const revalidate = 600;

const CACHE_TTL_MS = 10 * 60 * 1000;

const globalForStars = globalThis as unknown as {
  __scifigGithubStarsCache?: { stars: number | null; fetchedAt: number };
};

export async function GET() {
  const cached = globalForStars.__scifigGithubStarsCache;
  if (cached && Date.now() - cached.fetchedAt < CACHE_TTL_MS) {
    return NextResponse.json(
      { stars: cached.stars, repoUrl: GITHUB_REPO_URL },
      {
        headers: {
          "Cache-Control": "public, max-age=300, s-maxage=600",
        },
      }
    );
  }

  const apiUrl = `https://api.github.com/repos/${encodeURIComponent(
    GITHUB_OWNER
  )}/${encodeURIComponent(GITHUB_REPO)}`;

  try {
    const headers: Record<string, string> = {
      Accept: "application/vnd.github+json",
      "User-Agent": "SciFig-Gallery-Web",
    };
    if (process.env.GITHUB_TOKEN) {
      headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
    }

    const res = await fetch(apiUrl, {
      headers,
      next: { revalidate: 600 },
      signal: AbortSignal.timeout(3500),
    });

    if (!res.ok) {
      globalForStars.__scifigGithubStarsCache = {
        stars: cached?.stars ?? null,
        fetchedAt: Date.now() - CACHE_TTL_MS + 60_000,
      };
      return NextResponse.json(
        { stars: cached?.stars ?? null, repoUrl: GITHUB_REPO_URL },
        {
          headers: {
            "Cache-Control": "public, max-age=60, s-maxage=300",
          },
        }
      );
    }

    const data = (await res.json()) as { stargazers_count?: unknown };
    const stars =
      typeof data.stargazers_count === "number" &&
      Number.isFinite(data.stargazers_count)
        ? data.stargazers_count
        : null;

    globalForStars.__scifigGithubStarsCache = {
      stars,
      fetchedAt: Date.now(),
    };

    return NextResponse.json(
      { stars, repoUrl: GITHUB_REPO_URL },
      {
        headers: {
          "Cache-Control": "public, max-age=300, s-maxage=600",
        },
      }
    );
  } catch {
    globalForStars.__scifigGithubStarsCache = {
      stars: cached?.stars ?? null,
      fetchedAt: Date.now() - CACHE_TTL_MS + 60_000,
    };
    return NextResponse.json(
      { stars: cached?.stars ?? null, repoUrl: GITHUB_REPO_URL },
      {
        headers: {
          "Cache-Control": "public, max-age=60, s-maxage=300",
        },
      }
    );
  }
}
