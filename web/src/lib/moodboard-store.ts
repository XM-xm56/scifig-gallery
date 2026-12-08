"use client";

import { useCallback, useEffect, useState } from "react";
import type { MoodboardCollection } from "./types";

const STORAGE_KEY = "scifig_moodboard_collections_v1";

const DEFAULT_COLLECTIONS: MoodboardCollection[] = [
  {
    id: "board-mcm",
    name: "数模竞赛备选 (美赛)",
    description: "全文求解总流程图（Our Work）与双层优化算法框图参考",
    figureIds: ["10101010-2222-4222-8222-000000000002", "10101010-4444-4444-8444-000000000004"],
    createdAt: "2026-11-25T00:00:00Z",
  },
  {
    id: "board-paper-fig1",
    name: "小论文 Figure 1 动机图灵感",
    description: "顶会开篇痛点对比（Existing vs. Ours）构图与蓝橙配色收集",
    figureIds: ["10101010-1111-4111-8111-000000000001"],
    createdAt: "2026-11-25T00:00:00Z",
  },
];

export function useMoodboard() {
  const [collections, setCollections] = useState<MoodboardCollection[]>(DEFAULT_COLLECTIONS);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved) as MoodboardCollection[];
        if (Array.isArray(parsed) && parsed.length > 0) {
          setCollections(parsed);
        }
      }
    } catch {
      // Ignore storage parse error
    } finally {
      setHydrated(true);
    }
  }, []);

  const persist = useCallback((next: MoodboardCollection[]) => {
    setCollections(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      window.dispatchEvent(new Event("scifig-moodboard-updated"));
    } catch {
      // Ignore quota error
    }
  }, []);

  useEffect(() => {
    const syncHandler = () => {
      try {
        const saved = window.localStorage.getItem(STORAGE_KEY);
        if (saved) {
          setCollections(JSON.parse(saved) as MoodboardCollection[]);
        }
      } catch {
        // Ignore
      }
    };
    window.addEventListener("scifig-moodboard-updated", syncHandler);
    return () => window.removeEventListener("scifig-moodboard-updated", syncHandler);
  }, []);

  const isSavedAnywhere = useCallback(
    (figureId: string) => collections.some((c) => c.figureIds.includes(figureId)),
    [collections]
  );

  const toggleFigureInBoard = useCallback(
    (figureId: string, boardId?: string) => {
      const targetId = boardId || collections[0]?.id;
      if (!targetId) return;
      const next = collections.map((col) => {
        if (col.id !== targetId) return col;
        const exists = col.figureIds.includes(figureId);
        return {
          ...col,
          figureIds: exists
            ? col.figureIds.filter((id) => id !== figureId)
            : [figureId, ...col.figureIds],
        };
      });
      persist(next);
    },
    [collections, persist]
  );

  const createBoard = useCallback(
    (name: string, description = "") => {
      const trimmed = name.trim();
      if (!trimmed) return null;
      const newBoard: MoodboardCollection = {
        id: `board-${Date.now()}`,
        name: trimmed,
        description: description.trim() || "自定义图表灵感集",
        figureIds: [],
        createdAt: new Date().toISOString(),
      };
      persist([...collections, newBoard]);
      return newBoard.id;
    },
    [collections, persist]
  );

  const deleteBoard = useCallback(
    (boardId: string) => {
      if (collections.length <= 1) return;
      persist(collections.filter((c) => c.id !== boardId));
    },
    [collections, persist]
  );

  const totalUniqueSaved = new Set(collections.flatMap((c) => c.figureIds)).size;

  return {
    collections,
    hydrated,
    totalUniqueSaved,
    isSavedAnywhere,
    toggleFigureInBoard,
    createBoard,
    deleteBoard,
  };
}
