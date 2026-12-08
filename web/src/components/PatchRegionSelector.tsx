"use client";

import { useRef, useState } from "react";
import { X } from "lucide-react";
import type { ManualPatchBox } from "@/lib/skill-stream-client";

interface PatchRegionSelectorProps {
  src: string;
  alt: string;
  enabled: boolean;
  patches: ManualPatchBox[];
  onChange: (next: ManualPatchBox[]) => void;
  zoomPct?: number;
  isEn?: boolean;
  imgClassName?: string;
}

export function PatchRegionSelector({
  src,
  alt,
  enabled,
  patches,
  onChange,
  zoomPct = 100,
  isEn = false,
  imgClassName = "",
}: PatchRegionSelectorProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [dragStart, setDragStart] = useState<[number, number] | null>(null);
  const [dragCur, setDragCur] = useState<[number, number] | null>(null);

  const clientToNorm = (clientX: number, clientY: number): [number, number] | null => {
    const el = containerRef.current;
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 2 || rect.height <= 2) return null;
    const nx = Math.max(0, Math.min(1000, ((clientX - rect.left) / rect.width) * 1000));
    const ny = Math.max(0, Math.min(1000, ((clientY - rect.top) / rect.height) * 1000));
    return [nx, ny];
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!enabled) return;
    if ((e.target as HTMLElement).closest("button")) return;
    const pt = clientToNorm(e.clientX, e.clientY);
    if (!pt) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragStart(pt);
    setDragCur(pt);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!enabled || !dragStart) return;
    const pt = clientToNorm(e.clientX, e.clientY);
    if (pt) setDragCur(pt);
  };

  const handlePointerUp = () => {
    if (!enabled || !dragStart || !dragCur) {
      setDragStart(null);
      setDragCur(null);
      return;
    }
    const x = Math.round(Math.min(dragStart[0], dragCur[0]));
    const y = Math.round(Math.min(dragStart[1], dragCur[1]));
    const w = Math.round(Math.abs(dragCur[0] - dragStart[0]));
    const h = Math.round(Math.abs(dragCur[1] - dragStart[1]));
    if (w >= 18 && h >= 18 && patches.length < 10) {
      const idx = patches.length + 1;
      onChange([
        ...patches,
        {
          id: `mp_${Date.now()}_${idx}`,
          x,
          y,
          w,
          h,
          label: isEn ? `Plot #${idx}` : `结果图 #${idx}`,
        },
      ]);
    }
    setDragStart(null);
    setDragCur(null);
  };

  const draftRect =
    dragStart && dragCur
      ? {
          x: Math.min(dragStart[0], dragCur[0]),
          y: Math.min(dragStart[1], dragCur[1]),
          w: Math.abs(dragCur[0] - dragStart[0]),
          h: Math.abs(dragCur[1] - dragStart[1]),
        }
      : null;

  return (
    <div
      ref={containerRef}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      style={{
        width: `${zoomPct}%`,
        maxWidth: zoomPct === 100 ? "100%" : "none",
      }}
      className={`relative inline-block select-none transition-all duration-150 ${
        enabled ? "cursor-crosshair ring-2 ring-sky-500/60 rounded-xl" : ""
      }`}
    >
      <img
        src={src}
        alt={alt}
        draggable={false}
        className={`w-full h-auto block object-contain ${imgClassName}`}
      />

      {/* Saved user-locked result-plot crop boxes */}
      {patches.map((p) => (
        <div
          key={p.id}
          style={{
            left: `${p.x / 10}%`,
            top: `${p.y / 10}%`,
            width: `${p.w / 10}%`,
            height: `${p.h / 10}%`,
          }}
          className="absolute border-2 border-sky-600 bg-sky-500/15 rounded-md pointer-events-auto shadow-sm"
        >
          <div className="absolute -top-6 left-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md bg-sky-600 text-white text-[11px] font-bold whitespace-nowrap shadow">
            <span>{p.label}</span>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onChange(patches.filter((item) => item.id !== p.id));
              }}
              aria-label="Remove crop box"
              className="hover:bg-sky-800 rounded p-0.5"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        </div>
      ))}

      {/* Live drag rectangle */}
      {draftRect && draftRect.w > 4 && draftRect.h > 4 && (
        <div
          style={{
            left: `${draftRect.x / 10}%`,
            top: `${draftRect.y / 10}%`,
            width: `${draftRect.w / 10}%`,
            height: `${draftRect.h / 10}%`,
          }}
          className="absolute border-2 border-dashed border-sky-600 bg-sky-400/20 rounded-md pointer-events-none"
        />
      )}
    </div>
  );
}
