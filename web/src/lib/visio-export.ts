import type { FigureItem } from "./types";
import type { FontFamilyKind, ReconstructedScene } from "@/app/api/pptx-reconstruct/route";
import {
  getOrReconstructScene,
  resolveFontFace,
  safeSlug,
  type PreparedReconstruction,
  type VlmClientConfig,
} from "./scene-reconstruct";

export interface VisioSkillExportResult {
  fileName: string;
  elementCount: number;
  skill: "Visiomaster" | "ms-vsdx-fallback";
  visioSvg?: string | null;
  visioPngDataUrl?: string | null;
  report?: Record<string, unknown>;
}

function xmlEsc(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

function normHexHash(hex: string, fallback = "#1E293B"): string {
  const s = (hex || "").trim().replace(/^#/, "");
  return /^[0-9A-Fa-f]{6}$/.test(s) ? `#${s.toUpperCase()}` : fallback;
}

function visioLinePattern(style: "solid" | "dash" | "lgDash" | "dot" | "none"): number {
  switch (style) {
    case "none":
      return 0;
    case "dash":
      return 2;
    case "lgDash":
      return 16;
    case "dot":
      return 3;
    case "solid":
    default:
      return 1;
  }
}

function visioArrowIndex(kind: "none" | "triangle" | "open"): number {
  if (kind === "triangle") return 4; // Crisp filled acute triangle arrow
  if (kind === "open") return 1; // Open angle arrow
  return 0;
}

function decodeDataUrl(dataUrl: string): { bytes: Uint8Array; ext: "png" | "jpg" } {
  const [header, b64] = dataUrl.split(",");
  const ext = header.includes("image/png") ? "png" : "jpg";
  if (typeof atob === "function") {
    const bin = atob(b64 || "");
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) {
      bytes[i] = bin.charCodeAt(i);
    }
    return { bytes, ext };
  }
  return { bytes: Uint8Array.from(Buffer.from(b64 || "", "base64")), ext };
}

function triggerBlobDownload(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

export interface VisioPackageInput {
  paperTitle: string;
  scene: ReconstructedScene;
  fullImageDataUrl: string;
  patchDataUrls: (string | null)[];
  slideW: number;
  slideH: number;
}

/**
 * Populate a JSZip instance with a strict Office 16+ MS-VSDX compliant package:
 * - Includes visio/windows.xml, DocumentSheet, StyleSheets, and XSD-valid FaceNames (no illegal ID attr)
 * - Uses standard OpenXML relationship URI for images (officeDocument/2006/relationships/image)
 * - Non-indexed <Section N="Character"> / <Section N="Paragraph"> + indexed <Section N="Geometry" IX="0">
 * - Live ShapeSheet formulas (LocPinX, TxtPinX, 1D BeginX/EndX dynamic connectors, OPENTEXTWIN())
 */
export function populateVisioZipPackage(
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  zip: any,
  input: VisioPackageInput
): void {
  const { paperTitle, scene, fullImageDataUrl, patchDataUrls, slideW, slideH } = input;

  const pageW = Number(slideW.toFixed(4));
  const pageH = Number(slideH.toFixed(4));
  const viewCenterX = Number((pageW / 2).toFixed(4));
  const viewCenterY = Number((pageH / 2).toFixed(4));
  const padX = 0.28;
  const padY = 0.24;
  const drawW = pageW - padX * 2;
  const drawH = pageH - padY * 2;

  const toTopX = (nx: number) => padX + (nx / 1000) * drawW;
  const toTopY = (ny: number) => padY + (ny / 1000) * drawH;
  const toW = (nw: number) => Math.max(0.05, (nw / 1000) * drawW);
  const toH = (nh: number) => Math.max(0.05, (nh / 1000) * drawH);

  const boxToVisio = (xIn: number, yIn: number, wIn: number, hIn: number) => ({
    pinX: Number((xIn + wIn / 2).toFixed(4)),
    pinY: Number((pageH - (yIn + hIn / 2)).toFixed(4)),
    w: Number(wIn.toFixed(4)),
    h: Number(hIn.toFixed(4)),
    locX: Number((wIn / 2).toFixed(4)),
    locY: Number((hIn / 2).toFixed(4)),
  });

  const ptToVisio = (xIn: number, yIn: number): [number, number] => [
    Number(xIn.toFixed(4)),
    Number((pageH - yIn).toFixed(4)),
  ];

  let nextShapeId = 1;
  const shapesXml: string[] = [];
  const page1Rels: { rId: string; target: string }[] = [];

  // Optional non-white canvas background sheet
  const bgHex = normHexHash(scene.backgroundHex, "#FFFFFF");
  if (bgHex !== "#FFFFFF") {
    const id = nextShapeId++;
    const b = boxToVisio(0, 0, pageW, pageH);
    shapesXml.push(
      `<Shape ID="${id}" NameU="CanvasBg.${id}" Name="CanvasBg.${id}" Type="Shape" LineStyle="0" FillStyle="0" TextStyle="0">` +
        `<Cell N="PinX" V="${b.pinX}"/>` +
        `<Cell N="PinY" V="${b.pinY}"/>` +
        `<Cell N="Width" V="${b.w}"/>` +
        `<Cell N="Height" V="${b.h}"/>` +
        `<Cell N="LocPinX" V="${b.locX}" F="Width*0.5"/>` +
        `<Cell N="LocPinY" V="${b.locY}" F="Height*0.5"/>` +
        `<Cell N="FillForegnd" V="${bgHex}"/>` +
        `<Cell N="FillPattern" V="1"/>` +
        `<Cell N="LinePattern" V="0"/>` +
        `<Section N="Geometry" IX="0">` +
        `<Cell N="NoFill" V="0"/><Cell N="NoLine" V="1"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
        `<Row T="RelMoveTo" IX="1"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
        `<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0"/></Row>` +
        `<Row T="RelLineTo" IX="3"><Cell N="X" V="1"/><Cell N="Y" V="1"/></Row>` +
        `<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="1"/></Row>` +
        `<Row T="RelLineTo" IX="5"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
        `</Section></Shape>`
    );
  }

  // 1. Containers (sorted largest-area first so outer dashed panels sit behind inner module boxes)
  const sortedContainers = [...scene.containers].sort((a, b) => b.w * b.h - a.w * a.h);
  for (const c of sortedContainers) {
    const id = nextShapeId++;
    const b = boxToVisio(toTopX(c.x), toTopY(c.y), toW(c.w), toH(c.h));
    const hasFill = c.fillOpacity > 0.02;
    const fillTrans = Number(Math.max(0, Math.min(0.96, 1 - c.fillOpacity)).toFixed(3));
    const linePat = c.strokeWidthPt <= 0 ? 0 : visioLinePattern(c.strokeStyle);
    const lineWIn = Number(((c.strokeWidthPt || 1) / 72).toFixed(5));
    const roundingIn =
      c.shape === "roundRect" && (c.cornerRadius ?? 0.07) > 0.01
        ? Number((Math.min(b.w, b.h) * Math.min(0.28, c.cornerRadius ?? 0.08)).toFixed(4))
        : 0;

    const geomSection =
      c.shape === "ellipse"
        ? `<Section N="Geometry" IX="0">` +
          `<Cell N="NoFill" V="${hasFill ? 0 : 1}"/><Cell N="NoLine" V="${linePat === 0 ? 1 : 0}"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
          `<Row T="Ellipse" IX="1">` +
          `<Cell N="X" V="${b.locX}" F="Width*0.5"/><Cell N="Y" V="${b.locY}" F="Height*0.5"/>` +
          `<Cell N="A" V="${b.w}" F="Width*1"/><Cell N="B" V="${b.locY}" F="Height*0.5"/>` +
          `<Cell N="C" V="${b.locX}" F="Width*0.5"/><Cell N="D" V="${b.h}" F="Height*1"/>` +
          `</Row></Section>`
        : `<Section N="Geometry" IX="0">` +
          `<Cell N="NoFill" V="${hasFill ? 0 : 1}"/><Cell N="NoLine" V="${linePat === 0 ? 1 : 0}"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
          `<Row T="RelMoveTo" IX="1"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
          `<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0"/></Row>` +
          `<Row T="RelLineTo" IX="3"><Cell N="X" V="1"/><Cell N="Y" V="1"/></Row>` +
          `<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="1"/></Row>` +
          `<Row T="RelLineTo" IX="5"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
          `</Section>`;

    shapesXml.push(
      `<Shape ID="${id}" NameU="Box.${id}" Name="Box.${id}" Type="Shape" LineStyle="0" FillStyle="0" TextStyle="0">` +
        `<Cell N="PinX" V="${b.pinX}"/>` +
        `<Cell N="PinY" V="${b.pinY}"/>` +
        `<Cell N="Width" V="${b.w}"/>` +
        `<Cell N="Height" V="${b.h}"/>` +
        `<Cell N="LocPinX" V="${b.locX}" F="Width*0.5"/>` +
        `<Cell N="LocPinY" V="${b.locY}" F="Height*0.5"/>` +
        `<Cell N="Angle" V="0"/>` +
        `<Cell N="FlipX" V="0"/>` +
        `<Cell N="FlipY" V="0"/>` +
        `<Cell N="EventDblClick" V="0" F="OPENTEXTWIN()"/>` +
        `<Cell N="FillForegnd" V="${normHexHash(c.fillHex, "#F8FAFC")}"/>` +
        `<Cell N="FillForegndTrans" V="${fillTrans}"/>` +
        `<Cell N="FillPattern" V="${hasFill ? 1 : 0}"/>` +
        `<Cell N="ShdwPattern" V="0"/>` +
        `<Cell N="LineColor" V="${normHexHash(c.strokeHex, "#1E293B")}"/>` +
        `<Cell N="LineWeight" V="${lineWIn}" U="PT"/>` +
        `<Cell N="LinePattern" V="${linePat}"/>` +
        `<Cell N="Rounding" V="${roundingIn}"/>` +
        geomSection +
        `</Shape>`
    );
  }

  // 2. Embedded Raster Sub-Image Patches (Type="Foreign")
  scene.imagePatches.forEach((p, idx) => {
    const dataUrl = patchDataUrls[idx];
    if (!dataUrl) return;
    const { bytes, ext } = decodeDataUrl(dataUrl);
    const mediaName = `patch_${idx + 1}.${ext}`;
    zip.file(`visio/media/${mediaName}`, bytes);
    const rId = `rIdImg${idx + 1}`;
    page1Rels.push({ rId, target: `../media/${mediaName}` });

    const id = nextShapeId++;
    const b = boxToVisio(toTopX(p.x), toTopY(p.y), toW(p.w), toH(p.h));
    shapesXml.push(
      `<Shape ID="${id}" NameU="Patch.${id}" Name="Patch.${id}" Type="Foreign" LineStyle="0" FillStyle="0" TextStyle="0">` +
        `<Cell N="PinX" V="${b.pinX}"/>` +
        `<Cell N="PinY" V="${b.pinY}"/>` +
        `<Cell N="Width" V="${b.w}"/>` +
        `<Cell N="Height" V="${b.h}"/>` +
        `<Cell N="LocPinX" V="${b.locX}" F="Width*0.5"/>` +
        `<Cell N="LocPinY" V="${b.locY}" F="Height*0.5"/>` +
        `<Cell N="Angle" V="0"/>` +
        `<Cell N="FlipX" V="0"/>` +
        `<Cell N="FlipY" V="0"/>` +
        `<Cell N="ImgOffsetX" V="0" F="ImgWidth*0"/>` +
        `<Cell N="ImgOffsetY" V="0" F="ImgHeight*0"/>` +
        `<Cell N="ImgWidth" V="${b.w}" F="Width*1"/>` +
        `<Cell N="ImgHeight" V="${b.h}" F="Height*1"/>` +
        `<Cell N="LinePattern" V="0"/>` +
        `<Cell N="FillPattern" V="0"/>` +
        `<Cell N="ShdwPattern" V="0"/>` +
        `<Section N="Geometry" IX="0">` +
        `<Cell N="NoFill" V="0"/><Cell N="NoLine" V="0"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
        `<Row T="RelMoveTo" IX="1"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
        `<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0"/></Row>` +
        `<Row T="RelLineTo" IX="3"><Cell N="X" V="1"/><Cell N="Y" V="1"/></Row>` +
        `<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="1"/></Row>` +
        `<Row T="RelLineTo" IX="5"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
        `</Section>` +
        `<ForeignData ForeignType="Bitmap" CompressionType="${ext === "png" ? "PNG" : "JPEG"}">` +
        `<Rel r:id="${rId}"/>` +
        `</ForeignData></Shape>`
    );
  });

  // 3. Connectors: 2D Block Arrows, Brackets, 1D Dynamic Straight Connectors & Multi-Vertex 90° Polylines
  for (const ln of scene.connectors) {
    if (ln.connectorType === "blockArrow") {
      const id = nextShapeId++;
      const b = boxToVisio(
        toTopX(ln.x ?? 0),
        toTopY(ln.y ?? 0),
        toW(ln.w ?? 40),
        toH(ln.h ?? 36)
      );
      const dir = ln.direction || "right";
      let poly: [number, number][];
      if (dir === "left") {
        poly = [[0, 0.5], [0.42, 1], [0.42, 0.72], [1, 0.72], [1, 0.28], [0.42, 0.28], [0, 0.5]];
      } else if (dir === "down") {
        poly = [[0.5, 0], [1, 0.42], [0.72, 0.42], [0.72, 1], [0.28, 1], [0.28, 0.42], [0.5, 0]];
      } else if (dir === "up") {
        poly = [[0.5, 1], [1, 0.58], [0.72, 0.58], [0.72, 0], [0.28, 0], [0.28, 0.58], [0.5, 1]];
      } else {
        poly = [[1, 0.5], [0.58, 1], [0.58, 0.72], [0, 0.72], [0, 0.28], [0.58, 0.28], [1, 0.5]];
      }
      const rowsXml = poly
        .map(([rx, ry], idx) =>
          idx === 0
            ? `<Row T="RelMoveTo" IX="1"><Cell N="X" V="${rx}"/><Cell N="Y" V="${ry}"/></Row>`
            : `<Row T="RelLineTo" IX="${idx + 1}"><Cell N="X" V="${rx}"/><Cell N="Y" V="${ry}"/></Row>`
        )
        .join("");

      const fHex = normHexHash(ln.fillHex || ln.colorHex, "#CBD5E1");
      const sHex = normHexHash(ln.colorHex, fHex);
      const hasBorder = ln.widthPt > 0;
      shapesXml.push(
        `<Shape ID="${id}" NameU="BlockArrow.${id}" Name="BlockArrow.${id}" Type="Shape" LineStyle="0" FillStyle="0" TextStyle="0">` +
          `<Cell N="PinX" V="${b.pinX}"/>` +
          `<Cell N="PinY" V="${b.pinY}"/>` +
          `<Cell N="Width" V="${b.w}"/>` +
          `<Cell N="Height" V="${b.h}"/>` +
          `<Cell N="LocPinX" V="${b.locX}" F="Width*0.5"/>` +
          `<Cell N="LocPinY" V="${b.locY}" F="Height*0.5"/>` +
          `<Cell N="FillForegnd" V="${fHex}"/>` +
          `<Cell N="FillPattern" V="1"/>` +
          `<Cell N="ShdwPattern" V="0"/>` +
          `<Cell N="LineColor" V="${sHex}"/>` +
          `<Cell N="LineWeight" V="${((ln.widthPt || 0.75) / 72).toFixed(5)}" U="PT"/>` +
          `<Cell N="LinePattern" V="${hasBorder ? 1 : 0}"/>` +
          `<Section N="Geometry" IX="0">` +
          `<Cell N="NoFill" V="0"/><Cell N="NoLine" V="${hasBorder ? 0 : 1}"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
          rowsXml +
          `</Section></Shape>`
      );
    } else if (ln.connectorType === "bracket") {
      const id = nextShapeId++;
      const b = boxToVisio(
        toTopX(ln.x ?? 0),
        toTopY(ln.y ?? 0),
        Math.max(0.1, toW(ln.w ?? 20)),
        Math.max(0.2, toH(ln.h ?? 80))
      );
      const dir = ln.direction || "leftBrace";
      let ptsRel: [number, number][];
      if (dir === "rightBracket" || dir === "rightBrace") {
        ptsRel =
          dir === "rightBrace"
            ? [[0, 1], [0.55, 0.92], [0.55, 0.56], [1, 0.5], [0.55, 0.44], [0.55, 0.08], [0, 0]]
            : [[0, 1], [1, 1], [1, 0], [0, 0]];
      } else {
        ptsRel =
          dir === "leftBrace"
            ? [[1, 1], [0.45, 0.92], [0.45, 0.56], [0, 0.5], [0.45, 0.44], [0.45, 0.08], [1, 0]]
            : [[1, 1], [0, 1], [0, 0], [1, 0]];
      }
      const rowsXml = ptsRel
        .map(([rx, ry], idx) =>
          idx === 0
            ? `<Row T="RelMoveTo" IX="1"><Cell N="X" V="${rx}"/><Cell N="Y" V="${ry}"/></Row>`
            : `<Row T="RelLineTo" IX="${idx + 1}"><Cell N="X" V="${rx}"/><Cell N="Y" V="${ry}"/></Row>`
        )
        .join("");

      shapesXml.push(
        `<Shape ID="${id}" NameU="Bracket.${id}" Name="Bracket.${id}" Type="Shape" LineStyle="0" FillStyle="0" TextStyle="0">` +
          `<Cell N="PinX" V="${b.pinX}"/>` +
          `<Cell N="PinY" V="${b.pinY}"/>` +
          `<Cell N="Width" V="${b.w}"/>` +
          `<Cell N="Height" V="${b.h}"/>` +
          `<Cell N="LocPinX" V="${b.locX}" F="Width*0.5"/>` +
          `<Cell N="LocPinY" V="${b.locY}" F="Height*0.5"/>` +
          `<Cell N="FillPattern" V="0"/>` +
          `<Cell N="ShdwPattern" V="0"/>` +
          `<Cell N="LineColor" V="${normHexHash(ln.colorHex, "#475569")}"/>` +
          `<Cell N="LineWeight" V="${((ln.widthPt || 1.2) / 72).toFixed(5)}" U="PT"/>` +
          `<Cell N="LinePattern" V="${visioLinePattern(ln.style)}"/>` +
          `<Section N="Geometry" IX="0">` +
          `<Cell N="NoFill" V="1"/><Cell N="NoLine" V="0"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
          rowsXml +
          `</Section></Shape>`
      );
    } else if (ln.points && ln.points.length >= 2) {
      const vPts = ln.points.map(([nx, ny]) => ptToVisio(toTopX(nx), toTopY(ny)));
      const lineWIn = Number(((ln.widthPt || 1.1) / 72).toFixed(5));
      const linePat = visioLinePattern(ln.style);
      const bArr = visioArrowIndex(ln.startArrow);
      const eArr = visioArrowIndex(ln.endArrow);
      const arrowSz = ln.widthPt <= 1.15 ? 1 : 2;

      if (vPts.length === 2) {
        // True 1D Visio connector with live ShapeSheet formulas so dragging endpoints dynamically rotates/stretches!
        const id = nextShapeId++;
        const [[bx, by], [ex, ey]] = vPts;
        const len = Math.max(0.01, Number(Math.hypot(ex - bx, ey - by).toFixed(4)));
        const angle = Number(Math.atan2(ey - by, ex - bx).toFixed(6));
        shapesXml.push(
          `<Shape ID="${id}" NameU="Connector.${id}" Name="Connector.${id}" Type="Shape" LineStyle="0" FillStyle="0" TextStyle="0">` +
            `<Cell N="PinX" V="${((bx + ex) / 2).toFixed(4)}" F="(BeginX+EndX)*0.5"/>` +
            `<Cell N="PinY" V="${((by + ey) / 2).toFixed(4)}" F="(BeginY+EndY)*0.5"/>` +
            `<Cell N="Width" V="${len}" F="SQRT((EndX-BeginX)^2+(EndY-BeginY)^2)"/>` +
            `<Cell N="Height" V="0"/>` +
            `<Cell N="LocPinX" V="${(len / 2).toFixed(4)}" F="Width*0.5"/>` +
            `<Cell N="LocPinY" V="0"/>` +
            `<Cell N="Angle" V="${angle}" F="ATAN2(EndY-BeginY,EndX-BeginX)"/>` +
            `<Cell N="BeginX" V="${bx}"/>` +
            `<Cell N="BeginY" V="${by}"/>` +
            `<Cell N="EndX" V="${ex}"/>` +
            `<Cell N="EndY" V="${ey}"/>` +
            `<Cell N="ObjType" V="2"/>` +
            `<Cell N="FillPattern" V="0"/>` +
            `<Cell N="ShdwPattern" V="0"/>` +
            `<Cell N="LineColor" V="${normHexHash(ln.colorHex, "#1E293B")}"/>` +
            `<Cell N="LineWeight" V="${lineWIn}" U="PT"/>` +
            `<Cell N="LinePattern" V="${linePat}"/>` +
            `<Cell N="BeginArrow" V="${bArr}"/>` +
            `<Cell N="EndArrow" V="${eArr}"/>` +
            `<Cell N="BeginArrowSize" V="${arrowSz}"/>` +
            `<Cell N="EndArrowSize" V="${arrowSz}"/>` +
            `<Section N="Geometry" IX="0">` +
            `<Cell N="NoFill" V="1"/><Cell N="NoLine" V="0"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
            `<Row T="MoveTo" IX="1"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
            `<Row T="LineTo" IX="2"><Cell N="X" V="${len}" F="Width"/><Cell N="Y" V="0"/></Row>` +
            `</Section></Shape>`
        );
      } else {
        // Multi-segment 90° orthogonal polyline preserving exact elbow bends
        const id = nextShapeId++;
        const xs = vPts.map((p) => p[0]);
        const ys = vPts.map((p) => p[1]);
        const minX = Math.min(...xs);
        const maxX = Math.max(...xs);
        const minY = Math.min(...ys);
        const maxY = Math.max(...ys);
        const w = Math.max(0.02, Number((maxX - minX).toFixed(4)));
        const h = Math.max(0.02, Number((maxY - minY).toFixed(4)));
        const pinX = Number((minX + w / 2).toFixed(4));
        const pinY = Number((minY + h / 2).toFixed(4));

        const rowsXml = vPts
          .map(([vx, vy], idx) => {
            const rx = Number(((vx - minX) / w).toFixed(4));
            const ry = Number(((vy - minY) / h).toFixed(4));
            return idx === 0
              ? `<Row T="RelMoveTo" IX="1"><Cell N="X" V="${rx}"/><Cell N="Y" V="${ry}"/></Row>`
              : `<Row T="RelLineTo" IX="${idx + 1}"><Cell N="X" V="${rx}"/><Cell N="Y" V="${ry}"/></Row>`;
          })
          .join("");

        shapesXml.push(
          `<Shape ID="${id}" NameU="Elbow.${id}" Name="Elbow.${id}" Type="Shape" LineStyle="0" FillStyle="0" TextStyle="0">` +
            `<Cell N="PinX" V="${pinX}"/>` +
            `<Cell N="PinY" V="${pinY}"/>` +
            `<Cell N="Width" V="${w}"/>` +
            `<Cell N="Height" V="${h}"/>` +
            `<Cell N="LocPinX" V="${(w / 2).toFixed(4)}" F="Width*0.5"/>` +
            `<Cell N="LocPinY" V="${(h / 2).toFixed(4)}" F="Height*0.5"/>` +
            `<Cell N="FillPattern" V="0"/>` +
            `<Cell N="ShdwPattern" V="0"/>` +
            `<Cell N="LineColor" V="${normHexHash(ln.colorHex, "#1E293B")}"/>` +
            `<Cell N="LineWeight" V="${lineWIn}" U="PT"/>` +
            `<Cell N="LinePattern" V="${linePat}"/>` +
            `<Cell N="BeginArrow" V="${bArr}"/>` +
            `<Cell N="EndArrow" V="${eArr}"/>` +
            `<Cell N="BeginArrowSize" V="${arrowSz}"/>` +
            `<Cell N="EndArrowSize" V="${arrowSz}"/>` +
            `<Section N="Geometry" IX="0">` +
            `<Cell N="NoFill" V="1"/><Cell N="NoLine" V="0"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
            rowsXml +
            `</Section></Shape>`
        );
      }
    }
  }

  // 4. Independent Editable Text Shapes with Exact Serif/Sans/Math/CJK Font Face & Point Size
  for (const t of scene.texts) {
    const id = nextShapeId++;
    const b = boxToVisio(
      toTopX(t.x),
      toTopY(t.y),
      Math.max(0.24, toW(t.w) * 1.06),
      Math.max(0.18, toH(t.h) * 1.08)
    );
    const fontName: string = resolveFontFace(t.fontFamily as FontFamilyKind);
    const sizeIn = Number((t.fontSizePt / 72).toFixed(5));
    const styleMask = (t.bold ? 1 : 0) | (t.italic ? 2 : 0);
    const horzAlign = t.align === "left" ? 0 : t.align === "right" ? 2 : 1;

    shapesXml.push(
      `<Shape ID="${id}" NameU="Text.${id}" Name="Text.${id}" Type="Shape" LineStyle="0" FillStyle="0" TextStyle="0">` +
        `<Cell N="PinX" V="${b.pinX}"/>` +
        `<Cell N="PinY" V="${b.pinY}"/>` +
        `<Cell N="Width" V="${b.w}"/>` +
        `<Cell N="Height" V="${b.h}"/>` +
        `<Cell N="LocPinX" V="${b.locX}" F="Width*0.5"/>` +
        `<Cell N="LocPinY" V="${b.locY}" F="Height*0.5"/>` +
        `<Cell N="EventDblClick" V="0" F="OPENTEXTWIN()"/>` +
        `<Cell N="TxtPinX" V="${b.locX}" F="Width*0.5"/>` +
        `<Cell N="TxtPinY" V="${b.locY}" F="Height*0.5"/>` +
        `<Cell N="TxtWidth" V="${b.w}" F="Width*1"/>` +
        `<Cell N="TxtHeight" V="${b.h}" F="Height*1"/>` +
        `<Cell N="TxtLocPinX" V="${b.locX}" F="TxtWidth*0.5"/>` +
        `<Cell N="TxtLocPinY" V="${b.locY}" F="TxtHeight*0.5"/>` +
        `<Cell N="FillPattern" V="0"/>` +
        `<Cell N="LinePattern" V="0"/>` +
        `<Cell N="ShdwPattern" V="0"/>` +
        `<Cell N="TextBkgnd" V="0"/>` +
        `<Cell N="VerticalAlign" V="1"/>` +
        `<Cell N="LeftMargin" V="0.02" U="PT"/>` +
        `<Cell N="RightMargin" V="0.02" U="PT"/>` +
        `<Cell N="TopMargin" V="0.01" U="PT"/>` +
        `<Cell N="BottomMargin" V="0.01" U="PT"/>` +
        `<Section N="Character">` +
        `<Row IX="0">` +
        `<Cell N="Font" V="${xmlEsc(fontName)}"/>` +
        `<Cell N="AsianFont" V="Microsoft YaHei"/>` +
        `<Cell N="Color" V="${normHexHash(t.colorHex, "#0F172A")}"/>` +
        `<Cell N="Size" V="${sizeIn}" U="PT"/>` +
        `<Cell N="Style" V="${styleMask}"/>` +
        `</Row></Section>` +
        `<Section N="Paragraph">` +
        `<Row IX="0">` +
        `<Cell N="HorzAlign" V="${horzAlign}"/>` +
        `<Cell N="SpLine" V="-1.15"/>` +
        `</Row></Section>` +
        `<Section N="Geometry" IX="0">` +
        `<Cell N="NoFill" V="1"/><Cell N="NoLine" V="1"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
        `<Row T="RelMoveTo" IX="1"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
        `<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0"/></Row>` +
        `<Row T="RelLineTo" IX="3"><Cell N="X" V="1"/><Cell N="Y" V="1"/></Row>` +
        `<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="1"/></Row>` +
        `<Row T="RelLineTo" IX="5"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
        `</Section>` +
        `<Text><cp IX="0"/><pp IX="0"/>${xmlEsc(t.text.replace(/\r\n/g, "\n"))}</Text>` +
        `</Shape>`
    );
  }

  // Page 2: Full Original Reference Figure Page
  const refImg = decodeDataUrl(fullImageDataUrl);
  const refMediaName = `original_ref.${refImg.ext}`;
  zip.file(`visio/media/${refMediaName}`, refImg.bytes);
  const refBox = boxToVisio(padX, padY, drawW, drawH);

  const page1Xml =
    `<?xml version="1.0" encoding="utf-8" standalone="yes"?>` +
    `<PageContents xmlns="http://schemas.microsoft.com/office/visio/2012/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xml:space="preserve">` +
    `<Shapes>${shapesXml.join("")}</Shapes>` +
    `</PageContents>`;

  const page2Xml =
    `<?xml version="1.0" encoding="utf-8" standalone="yes"?>` +
    `<PageContents xmlns="http://schemas.microsoft.com/office/visio/2012/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xml:space="preserve">` +
    `<Shapes>` +
    `<Shape ID="1" NameU="OriginalRef.1" Name="OriginalRef.1" Type="Foreign" LineStyle="0" FillStyle="0" TextStyle="0">` +
    `<Cell N="PinX" V="${refBox.pinX}"/>` +
    `<Cell N="PinY" V="${refBox.pinY}"/>` +
    `<Cell N="Width" V="${refBox.w}"/>` +
    `<Cell N="Height" V="${refBox.h}"/>` +
    `<Cell N="LocPinX" V="${refBox.locX}" F="Width*0.5"/>` +
    `<Cell N="LocPinY" V="${refBox.locY}" F="Height*0.5"/>` +
    `<Cell N="Angle" V="0"/>` +
    `<Cell N="FlipX" V="0"/>` +
    `<Cell N="FlipY" V="0"/>` +
    `<Cell N="ImgOffsetX" V="0" F="ImgWidth*0"/>` +
    `<Cell N="ImgOffsetY" V="0" F="ImgHeight*0"/>` +
    `<Cell N="ImgWidth" V="${refBox.w}" F="Width*1"/>` +
    `<Cell N="ImgHeight" V="${refBox.h}" F="Height*1"/>` +
    `<Cell N="LinePattern" V="0"/>` +
    `<Cell N="FillPattern" V="0"/>` +
    `<Cell N="ShdwPattern" V="0"/>` +
    `<Section N="Geometry" IX="0">` +
    `<Cell N="NoFill" V="0"/><Cell N="NoLine" V="0"/><Cell N="NoShow" V="0"/><Cell N="NoSnap" V="0"/><Cell N="NoQuickDrag" V="0"/>` +
    `<Row T="RelMoveTo" IX="1"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
    `<Row T="RelLineTo" IX="2"><Cell N="X" V="1"/><Cell N="Y" V="0"/></Row>` +
    `<Row T="RelLineTo" IX="3"><Cell N="X" V="1"/><Cell N="Y" V="1"/></Row>` +
    `<Row T="RelLineTo" IX="4"><Cell N="X" V="0"/><Cell N="Y" V="1"/></Row>` +
    `<Row T="RelLineTo" IX="5"><Cell N="X" V="0"/><Cell N="Y" V="0"/></Row>` +
    `</Section>` +
    `<ForeignData ForeignType="Bitmap" CompressionType="${refImg.ext === "png" ? "PNG" : "JPEG"}">` +
    `<Rel r:id="rIdRef1"/>` +
    `</ForeignData>` +
    `</Shape>` +
    `</Shapes>` +
    `</PageContents>`;

  // [Content_Types].xml
  zip.file(
    "[Content_Types].xml",
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
      `<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">` +
      `<Default Extension="png" ContentType="image/png"/>` +
      `<Default Extension="jpg" ContentType="image/jpeg"/>` +
      `<Default Extension="jpeg" ContentType="image/jpeg"/>` +
      `<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>` +
      `<Default Extension="xml" ContentType="application/xml"/>` +
      `<Override PartName="/visio/document.xml" ContentType="application/vnd.ms-visio.drawing.main+xml"/>` +
      `<Override PartName="/visio/pages/pages.xml" ContentType="application/vnd.ms-visio.pages+xml"/>` +
      `<Override PartName="/visio/pages/page1.xml" ContentType="application/vnd.ms-visio.page+xml"/>` +
      `<Override PartName="/visio/pages/page2.xml" ContentType="application/vnd.ms-visio.page+xml"/>` +
      `<Override PartName="/visio/windows.xml" ContentType="application/vnd.ms-visio.windows+xml"/>` +
      `<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>` +
      `<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>` +
      `</Types>`
  );

  // _rels/.rels
  zip.file(
    "_rels/.rels",
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
      `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">` +
      `<Relationship Id="rId1" Type="http://schemas.microsoft.com/visio/2010/relationships/document" Target="visio/document.xml"/>` +
      `<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>` +
      `<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>` +
      `</Relationships>`
  );

  const nowIso = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
  zip.file(
    "docProps/core.xml",
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
      `<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">` +
      `<dc:title>${xmlEsc(paperTitle)}</dc:title>` +
      `<dc:creator>SciFig 1:1 Visio Reconstructor</dc:creator>` +
      `<dcterms:created xsi:type="dcterms:W3CDTF">${nowIso}</dcterms:created>` +
      `<dcterms:modified xsi:type="dcterms:W3CDTF">${nowIso}</dcterms:modified>` +
      `<dc:language>zh-CN</dc:language>` +
      `</cp:coreProperties>`
  );

  zip.file(
    "docProps/app.xml",
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
      `<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">` +
      `<Application>Microsoft Visio</Application>` +
      `<ScaleCrop>false</ScaleCrop>` +
      `<HeadingPairs><vt:vector size="2" baseType="variant"><vt:variant><vt:lpstr>Pages</vt:lpstr></vt:variant><vt:variant><vt:i4>2</vt:i4></vt:variant></vt:vector></HeadingPairs>` +
      `<TitlesOfParts><vt:vector size="2" baseType="lpstr"><vt:lpstr>1:1 可编辑复刻图层</vt:lpstr><vt:lpstr>原图对照页</vt:lpstr></vt:vector></TitlesOfParts>` +
      `<LinksUpToDate>false</LinksUpToDate>` +
      `<SharedDoc>false</SharedDoc>` +
      `<HyperlinksChanged>false</HyperlinksChanged>` +
      `<AppVersion>16.0000</AppVersion>` +
      `</Properties>`
  );

  // visio/document.xml — strict VisioSchema15.xsd compliance
  zip.file(
    "visio/document.xml",
    `<?xml version="1.0" encoding="utf-8" standalone="yes"?>` +
      `<VisioDocument xmlns="http://schemas.microsoft.com/office/visio/2012/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xml:space="preserve">` +
      `<DocumentSettings TopPage="0" DefaultTextStyle="0" DefaultLineStyle="0" DefaultFillStyle="0" DefaultGuideStyle="0">` +
      `<GlueSettings>9</GlueSettings>` +
      `<SnapSettings>65847</SnapSettings>` +
      `<SnapExtensions>34</SnapExtensions>` +
      `<SnapAngles/>` +
      `<DynamicGridEnabled>1</DynamicGridEnabled>` +
      `<ProtectStyles>0</ProtectStyles>` +
      `<ProtectShapes>0</ProtectShapes>` +
      `<ProtectMasters>0</ProtectMasters>` +
      `<ProtectBkgnds>0</ProtectBkgnds>` +
      `</DocumentSettings>` +
      `<Colors>` +
      `<ColorEntry IX="0" RGB="#000000"/>` +
      `<ColorEntry IX="1" RGB="#FFFFFF"/>` +
      `</Colors>` +
      `<FaceNames>` +
      `<FaceName NameU="Times New Roman" UnicodeRanges="-536868097 -1073732485 9 0" CharSets="1073742335 -65536" Panose="2 2 6 3 5 4 5 2 3 4" Flags="325"/>` +
      `<FaceName NameU="Arial" UnicodeRanges="-536859905 -1073711037 9 0" CharSets="1073742335 -65536" Panose="2 11 6 4 2 2 2 2 2 4" Flags="325"/>` +
      `<FaceName NameU="Cambria" UnicodeRanges="-536870145 1073743103 0 0" CharSets="536871423 0" Panose="2 4 5 3 5 4 6 3 2 4" Flags="325"/>` +
      `<FaceName NameU="Consolas" UnicodeRanges="-536870145 64767 0 0" CharSets="536871423 0" Panose="2 11 6 9 2 2 4 3 2 4" Flags="329"/>` +
      `<FaceName NameU="Microsoft YaHei" UnicodeRanges="-2147483001 684670034 22 0" CharSets="536936959 539492352" Panose="2 11 5 3 2 2 4 2 2 4" Flags="421"/>` +
      `</FaceNames>` +
      `<StyleSheets>` +
      `<StyleSheet ID="0" NameU="No Style" IsCustomNameU="1" Name="No Style" IsCustomName="1">` +
      `<Cell N="EnableLineProps" V="1"/>` +
      `<Cell N="EnableFillProps" V="1"/>` +
      `<Cell N="EnableTextProps" V="1"/>` +
      `<Cell N="HideForApply" V="0"/>` +
      `<Cell N="LineWeight" V="0.01389"/>` +
      `<Cell N="LineColor" V="0"/>` +
      `<Cell N="LinePattern" V="1"/>` +
      `<Cell N="Rounding" V="0"/>` +
      `<Cell N="EndArrowSize" V="2"/>` +
      `<Cell N="BeginArrow" V="0"/>` +
      `<Cell N="EndArrow" V="0"/>` +
      `<Cell N="LineCap" V="0"/>` +
      `<Cell N="BeginArrowSize" V="2"/>` +
      `<Cell N="LineColorTrans" V="0"/>` +
      `<Cell N="FillForegnd" V="1"/>` +
      `<Cell N="FillBkgnd" V="0"/>` +
      `<Cell N="FillPattern" V="1"/>` +
      `<Cell N="ShdwForegnd" V="0"/>` +
      `<Cell N="ShdwPattern" V="0"/>` +
      `<Cell N="FillForegndTrans" V="0"/>` +
      `<Cell N="FillBkgndTrans" V="0"/>` +
      `<Cell N="LeftMargin" V="0"/>` +
      `<Cell N="RightMargin" V="0"/>` +
      `<Cell N="TopMargin" V="0"/>` +
      `<Cell N="BottomMargin" V="0"/>` +
      `<Cell N="VerticalAlign" V="1"/>` +
      `<Cell N="TextBkgnd" V="0"/>` +
      `<Cell N="DefaultTabStop" V="0.5"/>` +
      `<Cell N="TextDirection" V="0"/>` +
      `<Cell N="TextBkgndTrans" V="0"/>` +
      `<Section N="Character">` +
      `<Row IX="0">` +
      `<Cell N="Font" V="Arial"/>` +
      `<Cell N="AsianFont" V="Microsoft YaHei"/>` +
      `<Cell N="Color" V="0"/>` +
      `<Cell N="Style" V="0"/>` +
      `<Cell N="Case" V="0"/>` +
      `<Cell N="Pos" V="0"/>` +
      `<Cell N="FontScale" V="1"/>` +
      `<Cell N="Size" V="0.13889" U="PT"/>` +
      `<Cell N="LangID" V="zh-CN"/>` +
      `</Row>` +
      `</Section>` +
      `<Section N="Paragraph">` +
      `<Row IX="0">` +
      `<Cell N="IndFirst" V="0"/>` +
      `<Cell N="IndLeft" V="0"/>` +
      `<Cell N="IndRight" V="0"/>` +
      `<Cell N="SpLine" V="-1.2"/>` +
      `<Cell N="SpBefore" V="0"/>` +
      `<Cell N="SpAfter" V="0"/>` +
      `<Cell N="HorzAlign" V="1"/>` +
      `</Row>` +
      `</Section>` +
      `</StyleSheet>` +
      `</StyleSheets>` +
      `<DocumentSheet NameU="TheDoc" IsCustomNameU="1" Name="TheDoc" IsCustomName="1" LineStyle="0" FillStyle="0" TextStyle="0">` +
      `<Cell N="OutputFormat" V="0"/>` +
      `<Cell N="LockPreview" V="0"/>` +
      `<Cell N="AddMarkup" V="0"/>` +
      `<Cell N="ViewMarkup" V="0"/>` +
      `<Cell N="PreviewQuality" V="0"/>` +
      `<Cell N="PreviewScope" V="0"/>` +
      `<Cell N="DocLangID" V="zh-CN"/>` +
      `</DocumentSheet>` +
      `</VisioDocument>`
  );

  zip.file(
    "visio/_rels/document.xml.rels",
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
      `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">` +
      `<Relationship Id="rId1" Type="http://schemas.microsoft.com/visio/2010/relationships/pages" Target="pages/pages.xml"/>` +
      `<Relationship Id="rId2" Type="http://schemas.microsoft.com/visio/2010/relationships/windows" Target="windows.xml"/>` +
      `</Relationships>`
  );

  zip.file(
    "visio/windows.xml",
    `<?xml version="1.0" encoding="utf-8" standalone="yes"?>` +
      `<Windows ClientWidth="1440" ClientHeight="810" xmlns="http://schemas.microsoft.com/office/visio/2012/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xml:space="preserve">` +
      `<Window ID="0" WindowType="Drawing" WindowState="1073741824" WindowLeft="0" WindowTop="0" WindowWidth="1440" WindowHeight="810" ContainerType="Page" Page="0" ViewScale="-1" ViewCenterX="${viewCenterX}" ViewCenterY="${viewCenterY}">` +
      `<ShowRulers>1</ShowRulers>` +
      `<ShowGrid>1</ShowGrid>` +
      `<ShowPageBreaks>0</ShowPageBreaks>` +
      `<ShowGuides>1</ShowGuides>` +
      `<ShowConnectionPoints>1</ShowConnectionPoints>` +
      `<GlueSettings>9</GlueSettings>` +
      `<SnapSettings>65847</SnapSettings>` +
      `<SnapExtensions>34</SnapExtensions>` +
      `<SnapAngles/>` +
      `<DynamicGridEnabled>1</DynamicGridEnabled>` +
      `<TabSplitterPos>0.5</TabSplitterPos>` +
      `</Window>` +
      `</Windows>`
  );

  zip.file(
    "visio/pages/pages.xml",
    `<?xml version="1.0" encoding="utf-8" standalone="yes"?>` +
      `<Pages xmlns="http://schemas.microsoft.com/office/visio/2012/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xml:space="preserve">` +
      `<Page ID="0" NameU="Page-1" Name="1:1 可编辑复刻图层" ViewScale="-1" ViewCenterX="${viewCenterX}" ViewCenterY="${viewCenterY}">` +
      `<PageSheet LineStyle="0" FillStyle="0" TextStyle="0">` +
      `<Cell N="PageWidth" V="${pageW}"/>` +
      `<Cell N="PageHeight" V="${pageH}"/>` +
      `<Cell N="ShdwOffsetX" V="0.125"/>` +
      `<Cell N="ShdwOffsetY" V="-0.125"/>` +
      `<Cell N="PageScale" V="1"/>` +
      `<Cell N="DrawingScale" V="1"/>` +
      `<Cell N="DrawingSizeType" V="0"/>` +
      `<Cell N="DrawingScaleType" V="0"/>` +
      `<Cell N="InhibitSnap" V="0"/>` +
      `<Cell N="UIVisibility" V="0"/>` +
      `<Cell N="ShdwType" V="0"/>` +
      `<Cell N="ShdwObliqueAngle" V="0"/>` +
      `<Cell N="ShdwScaleFactor" V="1"/>` +
      `<Cell N="DrawingResizeType" V="1"/>` +
      `<Cell N="PageShapeSplit" V="1"/>` +
      `</PageSheet>` +
      `<Rel r:id="rId1"/>` +
      `</Page>` +
      `<Page ID="1" NameU="Page-2" Name="原图对照页" ViewScale="-1" ViewCenterX="${viewCenterX}" ViewCenterY="${viewCenterY}">` +
      `<PageSheet LineStyle="0" FillStyle="0" TextStyle="0">` +
      `<Cell N="PageWidth" V="${pageW}"/>` +
      `<Cell N="PageHeight" V="${pageH}"/>` +
      `<Cell N="ShdwOffsetX" V="0.125"/>` +
      `<Cell N="ShdwOffsetY" V="-0.125"/>` +
      `<Cell N="PageScale" V="1"/>` +
      `<Cell N="DrawingScale" V="1"/>` +
      `<Cell N="DrawingSizeType" V="0"/>` +
      `<Cell N="DrawingScaleType" V="0"/>` +
      `<Cell N="InhibitSnap" V="0"/>` +
      `<Cell N="UIVisibility" V="0"/>` +
      `<Cell N="ShdwType" V="0"/>` +
      `<Cell N="ShdwObliqueAngle" V="0"/>` +
      `<Cell N="ShdwScaleFactor" V="1"/>` +
      `<Cell N="DrawingResizeType" V="1"/>` +
      `<Cell N="PageShapeSplit" V="1"/>` +
      `</PageSheet>` +
      `<Rel r:id="rId2"/>` +
      `</Page>` +
      `</Pages>`
  );

  zip.file(
    "visio/pages/_rels/pages.xml.rels",
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
      `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">` +
      `<Relationship Id="rId1" Type="http://schemas.microsoft.com/visio/2010/relationships/page" Target="page1.xml"/>` +
      `<Relationship Id="rId2" Type="http://schemas.microsoft.com/visio/2010/relationships/page" Target="page2.xml"/>` +
      `</Relationships>`
  );

  zip.file("visio/pages/page1.xml", page1Xml);
  if (page1Rels.length > 0) {
    const relsItems = page1Rels
      .map(
        (rel) =>
          `<Relationship Id="${rel.rId}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="${rel.target}"/>`
      )
      .join("");
    zip.file(
      "visio/pages/_rels/page1.xml.rels",
      `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
        `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">` +
        relsItems +
        `</Relationships>`
    );
  }

  zip.file("visio/pages/page2.xml", page2Xml);
  zip.file(
    "visio/pages/_rels/page2.xml.rels",
    `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>` +
      `<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">` +
      `<Relationship Id="rIdRef1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/${refMediaName}"/>` +
      `</Relationships>`
  );
}

function triggerBase64VisioDownload(base64: string, fileName: string): void {
  const bin = atob(base64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  const blob = new Blob([bytes], {
    type: "application/vnd.ms-visio.drawing.main+xml",
  });
  triggerBlobDownload(blob, fileName);
}

/**
 * 1:1 Replica Native Microsoft Visio (.vsdx) Exporter
 * Primary engine: `Visiomaster` skill (pixel-space scene.json -> scene_validate ->
 * scene_audit -> scene_to_visio.py Microsoft Visio COM -> native .vsdx + .svg + .png).
 * Automatic fallback: pure-JS MS-VSDX Office 16+ OpenXML package if Visio COM is unavailable.
 */
export async function exportPreparedSceneToVisioViaSkill(
  prep: PreparedReconstruction,
  docTitle: string,
  fileNameStem: string,
  signal?: AbortSignal
): Promise<VisioSkillExportResult> {
  const { scene, canvasW, canvasH, fullImageDataUrl, patchDataUrls, slideW, slideH } =
    prep;

  const elementCount =
    scene.containers.length +
    scene.imagePatches.length +
    scene.connectors.length +
    scene.texts.length;

  // 1. Primary path: invoke deployed `Visiomaster` skill API (Visio COM)
  try {
    const res = await fetch("/api/skill-visio", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        title: docTitle,
        fileNameStem,
        scene,
        canvasW,
        canvasH,
        slideW,
        slideH,
        fullImageDataUrl,
        patchDataUrls,
      }),
    });
    if (res.ok) {
      const data = (await res.json()) as {
        vsdxBase64?: string;
        visioSvg?: string | null;
        visioPngDataUrl?: string | null;
        fileName?: string;
        report?: Record<string, unknown>;
      };
      if (data.vsdxBase64) {
        const fileName = data.fileName || `${fileNameStem}.vsdx`;
        triggerBase64VisioDownload(data.vsdxBase64, fileName);
        const reportedTotal =
          Number(data.report?.nodeCount || 0) + Number(data.report?.edgeCount || 0);
        return {
          fileName,
          elementCount: reportedTotal > 0 ? reportedTotal : elementCount,
          skill: "Visiomaster",
          visioSvg: data.visioSvg ?? null,
          visioPngDataUrl: data.visioPngDataUrl ?? null,
          report: data.report,
        };
      }
    }
  } catch (err) {
    if (err instanceof Error && err.name === "AbortError") throw err;
    // Fall through to pure-JS Office 16 MS-VSDX fallback
  }

  // 2. Fallback path: strict Office 16+ MS-VSDX pure-JS packager
  const JSZip = (await import("jszip")).default;
  const zip = new JSZip();

  populateVisioZipPackage(zip, {
    paperTitle: docTitle,
    scene,
    fullImageDataUrl,
    patchDataUrls,
    slideW,
    slideH,
  });

  const blob = await zip.generateAsync({
    type: "blob",
    mimeType: "application/vnd.ms-visio.drawing.main+xml",
    compression: "DEFLATE",
  });

  const fileName = fileNameStem.endsWith(".vsdx")
    ? fileNameStem
    : `${fileNameStem}.vsdx`;
  triggerBlobDownload(blob, fileName);
  return { fileName, elementCount, skill: "ms-vsdx-fallback" };
}

/**
 * 1:1 Replica Native Microsoft Visio (.vsdx) Exporter for Gallery FigureItems
 * (Uses `Visiomaster` skill with automatic MS-VSDX fallback).
 */
export async function exportAiReconstructedVisio(
  item: FigureItem,
  config: VlmClientConfig,
  opts?: { signal?: AbortSignal; onStage?: (stage: "reconstruct" | "render") => void }
): Promise<VisioSkillExportResult> {
  opts?.onStage?.("reconstruct");
  const prep = await getOrReconstructScene(item, config, opts?.signal);
  opts?.onStage?.("render");
  const stem = `SciFig_${safeSlug(item.venue)}_${item.venue_year}_${safeSlug(
    item.id.slice(0, 8)
  )}_1to1`;
  return await exportPreparedSceneToVisioViaSkill(
    prep,
    item.paper_title,
    stem,
    opts?.signal
  );
}
