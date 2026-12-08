import type { Metadata } from "next";
import "./globals.css";
import { LocaleProvider } from "@/lib/i18n";
import { ReconstructTaskProvider } from "@/lib/reconstruct-task-store";
import { Navbar } from "@/components/Navbar";
import { Footer } from "@/components/Footer";
import { BackgroundTaskDock } from "@/components/BackgroundTaskDock";
import { SpatialBackdrop } from "@/components/SpatialBackdrop";

export const metadata: Metadata = {
  title: "SciFig 科研画廊 — 顶会 · 顶刊 · 数学建模灵感库",
  description:
    "收录 CVPR/NeurIPS/ICLR/ICML/ACL 顶会、Nature 子刊/IEEE 顶刊及美赛 O 奖论文主图、模型架构图与流程图，支持构图拓扑与五色科研色卡检索。",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen flex flex-col font-sans relative overflow-x-hidden">
        <SpatialBackdrop />
        <LocaleProvider>
          <ReconstructTaskProvider>
            <Navbar />
            <main className="flex-1">{children}</main>
            <Footer />
            <BackgroundTaskDock />
          </ReconstructTaskProvider>
        </LocaleProvider>
      </body>
    </html>
  );
}
