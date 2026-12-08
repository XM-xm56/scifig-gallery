"use client";

import { useEffect, useRef } from "react";

/**
 * Whole-page low-saturation 3D architectural spatial environment.
 * Combines subtle mouse parallax + vertical scroll depth parallax at 60fps with zero React re-renders.
 */
export function SpatialBackdrop() {
  const layerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (
      typeof window === "undefined" ||
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }

    let rafId = 0;
    let targetX = 0;
    let targetY = 0;
    let curX = 0;
    let curY = 0;
    let targetScroll = 0;
    let curScroll = 0;

    const onMove = (e: MouseEvent) => {
      targetX = (e.clientX / Math.max(1, window.innerWidth) - 0.5) * 34;
      targetY = (e.clientY / Math.max(1, window.innerHeight) - 0.5) * 24;
    };

    const onScroll = () => {
      targetScroll = Math.min(1, window.scrollY / Math.max(1, window.innerHeight * 1.8));
    };

    const tick = () => {
      curX += (targetX - curX) * 0.06;
      curY += (targetY - curY) * 0.06;
      curScroll += (targetScroll - curScroll) * 0.08;
      if (layerRef.current) {
        layerRef.current.style.setProperty("--bg-px", `${curX.toFixed(2)}px`);
        layerRef.current.style.setProperty("--bg-py", `${curY.toFixed(2)}px`);
        layerRef.current.style.setProperty("--bg-sy", `${(curScroll * 90).toFixed(2)}px`);
        layerRef.current.style.setProperty("--bg-tilt", `${(64 - curScroll * 7).toFixed(2)}deg`);
      }
      rafId = requestAnimationFrame(tick);
    };

    window.addEventListener("mousemove", onMove, { passive: true });
    window.addEventListener("scroll", onScroll, { passive: true });
    rafId = requestAnimationFrame(tick);

    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <div
      ref={layerRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 -z-10 overflow-hidden select-none"
    >
      {/* Top 3D Architectural Ceiling Perspective Grid (Warm Muted Stone) */}
      <div
        className="absolute -top-10 inset-x-[-8%] h-[420px] opacity-40"
        style={{
          backgroundImage:
            "linear-gradient(to right, rgba(96, 92, 84, 0.12) 1px, transparent 1px), linear-gradient(to bottom, rgba(96, 92, 84, 0.12) 1px, transparent 1px)",
          backgroundSize: "56px 56px",
          transform:
            "perspective(680px) rotateX(var(--bg-tilt, 64deg)) translate3d(var(--bg-px, 0px), calc(var(--bg-py, 0px) - var(--bg-sy, 0px) * 0.4), 0)",
          transformOrigin: "center top",
          maskImage:
            "radial-gradient(ellipse 80% 74% at 50% 0%, #000 10%, transparent 80%)",
          WebkitMaskImage:
            "radial-gradient(ellipse 80% 74% at 50% 0%, #000 10%, transparent 80%)",
        }}
      />

      {/* Bottom 3D Horizon Perspective Floor Plane */}
      <div
        className="absolute -bottom-16 inset-x-[-8%] h-[340px] opacity-35"
        style={{
          backgroundImage:
            "linear-gradient(to right, rgba(96, 92, 84, 0.11) 1px, transparent 1px), linear-gradient(to bottom, rgba(96, 92, 84, 0.11) 1px, transparent 1px)",
          backgroundSize: "58px 58px",
          transform:
            "perspective(680px) rotateX(-64deg) translate3d(calc(var(--bg-px, 0px) * -0.7), calc(var(--bg-sy, 0px) * 0.35), 0)",
          transformOrigin: "center bottom",
          maskImage:
            "radial-gradient(ellipse 78% 74% at 50% 100%, #000 10%, transparent 80%)",
          WebkitMaskImage:
            "radial-gradient(ellipse 78% 74% at 50% 100%, #000 10%, transparent 80%)",
        }}
      />

      {/* Soft Warm Studio Skylight Volumetric Orbs (Zero Glare / Zero Visual Fatigue) */}
      <div
        className="absolute -top-24 left-[14%] h-[420px] w-[520px] rounded-full bg-[#fffefb]/85 blur-[115px] animate-aurora-slow"
        style={{
          transform:
            "translate3d(calc(var(--bg-px, 0px) * -0.85), calc(var(--bg-py, 0px) * -0.85), 0)",
        }}
      />
      <div
        className="absolute top-[22%] -right-24 h-[440px] w-[440px] rounded-full bg-[#dad6cd]/45 blur-[120px] animate-aurora-slower"
        style={{
          transform:
            "translate3d(calc(var(--bg-px, 0px) * 1.1), calc(var(--bg-py, 0px) * 0.8 - var(--bg-sy, 0px) * 0.5), 0)",
        }}
      />
      <div
        className="absolute bottom-[6%] -left-20 h-[380px] w-[460px] rounded-full bg-[#d8d4cb]/45 blur-[120px] animate-aurora-slow"
        style={{
          transform:
            "translate3d(calc(var(--bg-px, 0px) * 0.75), calc(var(--bg-py, 0px) * -0.6 + var(--bg-sy, 0px) * 0.4), 0)",
        }}
      />
    </div>
  );
}
