import type { ColorSwatch, FigureItem } from "./types";

export type PaletteCodeFormat = "latex" | "python" | "ppt" | "css";

export function formatPaletteSnippet(
  swatches: ColorSwatch[],
  format: PaletteCodeFormat,
  titleHint = "SciFig"
): string {
  const safePrefix = titleHint.replace(/[^a-zA-Z0-9]/g, "").slice(0, 10) || "SciFig";

  if (format === "latex") {
    const lines = [
      "% \\usepackage[HTML]{xcolor}",
      ...swatches.map((s, idx) => {
        const cleanHex = s.hex.replace("#", "").toUpperCase();
        return `\\definecolor{${safePrefix}C${idx + 1}}{HTML}{${cleanHex}} % ${Math.round(s.ratio * 100)}%`;
      }),
    ];
    return lines.join("\n");
  }

  if (format === "python") {
    const hexList = swatches.map((s) => `"${s.hex}"`).join(", ");
    return [
      `palette = [${hexList}]`,
      "import matplotlib.pyplot as plt",
      "plt.rcParams['axes.prop_cycle'] = plt.cycler(color=palette)",
    ].join("\n");
  }

  if (format === "ppt") {
    return swatches
      .map(
        (s, idx) =>
          `C${idx + 1}: ${s.hex}  RGB(${s.rgb[0]}, ${s.rgb[1]}, ${s.rgb[2]})  ${Math.round(s.ratio * 100)}%`
      )
      .join("\n");
  }

  return [
    ":root {",
    ...swatches.map((s, idx) => `  --scifig-c${idx + 1}: ${s.hex};`),
    "}",
  ].join("\n");
}

export function formatBibtex(item: FigureItem): string {
  const keySlug = item.external_id.replace(/[^a-zA-Z0-9]/g, "_").toLowerCase();
  const authorStr =
    item.paper_authors.length > 0 ? item.paper_authors.join(" and ") : item.venue;
  const entryType = item.source_category === "journal" ? "article" : "inproceedings";
  const venueField = item.source_category === "journal" ? "journal" : "booktitle";

  return [
    `@${entryType}{${keySlug},`,
    `  title = {${item.paper_title}},`,
    `  author = {${authorStr}},`,
    `  ${venueField} = {${item.venue}},`,
    `  year = {${item.venue_year}},`,
    `  url = {${item.paper_url}}`,
    `}`,
  ].join("\n");
}
