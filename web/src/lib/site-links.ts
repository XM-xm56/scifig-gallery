export const GITHUB_OWNER =
  process.env.NEXT_PUBLIC_GITHUB_OWNER?.trim() || "XM-xm56";

export const GITHUB_REPO =
  process.env.NEXT_PUBLIC_GITHUB_REPO?.trim() || "scifig-gallery";

export const GITHUB_PROFILE_URL =
  process.env.NEXT_PUBLIC_GITHUB_PROFILE_URL?.trim() ||
  `https://github.com/${GITHUB_OWNER}`;

export const GITHUB_REPO_URL =
  process.env.NEXT_PUBLIC_GITHUB_REPO_URL?.trim() ||
  `https://github.com/${GITHUB_OWNER}/${GITHUB_REPO}`;
