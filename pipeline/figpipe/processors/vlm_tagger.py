from __future__ import annotations

import base64
import io
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from PIL import Image

from figpipe.http_utils import http_post_json
from figpipe.models import (
    FIGURE_TYPES,
    LAYOUT_TOPOLOGIES,
    VISUAL_STYLES,
    PaperMetadata,
    VLMAnalysisResult,
)
from figpipe.processors.rule_filter import infer_fallback_type

SYSTEM_PROMPT = """你是一位资深的顶会/顶刊科研绘图与数学建模视觉设计审稿专家。
请分析用户提供的论文插图与原始图注，严格返回 JSON 对象（不要输出 Markdown 代码块标记），字段规范如下：

{
  "is_target_figure": true, // 布尔值：只有【动机图/Teaser、总体模型框架图、技术路线/算法流程图、核心子模块结构图】才返回 true；如果是折线图、柱状图、消融实验表、混淆矩阵、纯实验可视化对比图、照片拼图，必须返回 false！
  "figure_type": "motivation | architecture | flowchart | module",
  "layout_topology": "left_to_right | top_to_bottom | dual_branch_compare | center_radial | cyclic_iterative | multi_panel_grid",
  "visual_styles": ["flat_card", "isometric_3d", "minimal_line", "tensor_math", "real_sample_embedded", "icon_rich"], // 从这6个枚举中选 1~3 个匹配的标签
  "summary_zh": "40字以内中文一句话概括该图的构图组织方式与表达内容",
  "summary_en": "Concise 1-sentence English summary of layout structure and core concept (under 25 words)",
  "design_takeaways": [
    "具体可借鉴的排版/配色/视觉引导技巧1（如：左侧红灰底色块展示传统方法瓶颈，右侧蓝橙高亮展示本文改进模块）",
    "具体可借鉴的排版/配色/视觉引导技巧2"
  ],
  "quality_score": 8, // 1~10 整数，评估构图美感、对齐工整度与配色协调性
  "suggested_domains": ["CV", "NLP", "Time-Series", "Graph", "Optimization", "Multimodal"] // 选 1~2 个学科领域词
}"""


def _encode_image_webp_b64(image_path: Path, max_side: int = 1280) -> tuple[str, str]:
    with Image.open(image_path) as img:
        rgb = img.convert("RGB")
        rgb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="WEBP", quality=85)
        return base64.b64encode(buf.getvalue()).decode("ascii"), "image/webp"


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


class CloudVLMTagger:
    """
    Unified Cloud Multimodal API Tagger supporting:
      1. OpenAI-compatible Vision API (Alibaba Qwen-VL, OpenAI, SiliconFlow, OpenRouter, DeepSeek)
      2. Google Gemini Official REST API (gemini-2.5-flash / gemini-2.0-flash)
      3. Offline heuristic mock mode (for zero-cost local pipeline verification)
    """

    def __init__(
        self,
        provider: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        mock_mode: bool = False,
    ) -> None:
        self.provider = (provider or os.getenv("VLM_PROVIDER", "openai_compatible")).strip().lower()
        self.base_url = (
            base_url or os.getenv("VLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
        ).rstrip("/")
        self.api_key = api_key or os.getenv("VLM_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
        self.model = model or os.getenv(
            "VLM_MODEL",
            "gemini-2.5-flash" if self.provider == "gemini" else "qwen-vl-max-latest",
        )
        self.mock_mode = mock_mode or not bool(self.api_key)

    def analyze_figure(
        self,
        image_path: Path,
        paper: PaperMetadata,
        figure_label: str,
        caption: str,
        figure_index: int = 1,
    ) -> VLMAnalysisResult:
        if self.mock_mode:
            return self._heuristic_fallback(image_path, paper, figure_label, caption, figure_index)

        user_prompt = (
            f"论文来源：{paper.venue} ({paper.venue_year}) | 类别：{paper.source_category}\n"
            f"论文标题：{paper.title}\n"
            f"图号：{figure_label}\n"
            f"原始图注：{caption or '（无图注，请完全依据画面视觉结构判断）'}"
        )

        last_err: Exception | None = None
        for attempt in range(3):
            try:
                if self.provider == "gemini":
                    payload = self._call_gemini(image_path, user_prompt)
                else:
                    payload = self._call_openai_compatible(image_path, user_prompt)
                return self._normalize_payload(payload, paper, figure_label, caption, figure_index)
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(1.5 * (attempt + 1))

        raise RuntimeError(f"Cloud VLM API call failed after 3 retries: {last_err}") from last_err

    def _call_openai_compatible(self, image_path: Path, user_prompt: str) -> dict[str, Any]:
        b64_data, mime_type = _encode_image_webp_b64(image_path)
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.model,
            "temperature": 0.15,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{b64_data}"},
                        },
                    ],
                },
            ],
        }
        data = http_post_json(url, body=body, headers=headers, timeout=60.0)
        raw_content = data["choices"][0]["message"]["content"]
        return _extract_json_object(raw_content)

    def _call_gemini(self, image_path: Path, user_prompt: str) -> dict[str, Any]:
        b64_data, mime_type = _encode_image_webp_b64(image_path)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": user_prompt},
                        {"inlineData": {"mimeType": mime_type, "data": b64_data}},
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.15,
                "responseMimeType": "application/json",
            },
        }
        data = http_post_json(url, body=body, params={"key": self.api_key}, timeout=60.0)
        raw_content = data["candidates"][0]["content"]["parts"][0]["text"]
        return _extract_json_object(raw_content)

    def _normalize_payload(
        self,
        payload: dict[str, Any],
        paper: PaperMetadata,
        figure_label: str,
        caption: str,
        figure_index: int,
    ) -> VLMAnalysisResult:
        fig_type = str(payload.get("figure_type", "")).strip()
        if fig_type not in FIGURE_TYPES:
            fig_type = infer_fallback_type(figure_label, caption, paper.source_category, figure_index)

        topology = str(payload.get("layout_topology", "left_to_right")).strip()
        if topology not in LAYOUT_TOPOLOGIES:
            topology = "left_to_right"

        raw_styles = payload.get("visual_styles") or []
        styles = [s for s in raw_styles if isinstance(s, str) and s in VISUAL_STYLES]
        if not styles:
            styles = ["flat_card"]

        takeaways = [str(t).strip() for t in (payload.get("design_takeaways") or []) if str(t).strip()]
        if not takeaways:
            takeaways = ["采用模块化分区框与主次分明的导向箭头组织视觉流向。"]

        score = int(payload.get("quality_score", 8))
        score = max(1, min(10, score))

        domains = [str(d).strip() for d in (payload.get("suggested_domains") or []) if str(d).strip()]

        return VLMAnalysisResult(
            is_target_figure=bool(payload.get("is_target_figure", True)),
            figure_type=fig_type,  # type: ignore[arg-type]
            layout_topology=topology,  # type: ignore[arg-type]
            visual_styles=styles,
            summary_zh=str(payload.get("summary_zh") or caption[:48] or f"{paper.title} 结构示意图").strip(),
            summary_en=str(payload.get("summary_en") or caption[:80] or f"Structural diagram from {paper.title}").strip(),
            design_takeaways=takeaways[:4],
            quality_score=score,
            suggested_domains=domains[:3],
        )

    def _heuristic_fallback(
        self,
        image_path: Path,
        paper: PaperMetadata,
        figure_label: str,
        caption: str,
        figure_index: int,
    ) -> VLMAnalysisResult:
        with Image.open(image_path) as img:
            w, h = img.size
        aspect = w / max(1, h)
        fig_type = infer_fallback_type(figure_label, caption, paper.source_category, figure_index)
        if fig_type == "motivation":
            topology = "dual_branch_compare"
        elif aspect >= 1.55:
            topology = "left_to_right"
        elif aspect <= 0.85:
            topology = "top_to_bottom"
        else:
            topology = "multi_panel_grid"

        short_cap = caption.strip()[:60] if caption.strip() else f"{paper.venue} 论文图表"
        return VLMAnalysisResult(
            is_target_figure=True,
            figure_type=fig_type,  # type: ignore[arg-type]
            layout_topology=topology,  # type: ignore[arg-type]
            visual_styles=["flat_card", "minimal_line"],
            summary_zh=f"基于规则离线提取：{short_cap}",
            summary_en=f"Heuristic offline extraction for {figure_label} in {paper.venue}.",
            design_takeaways=[
                "使用清晰的区块背景色区分不同处理阶段，降低复杂公式与流程阅读负担。",
                "配置 VLM_API_KEY 后重新运行可获得针对本图的精细视觉亮点拆解。",
            ],
            quality_score=7,
            suggested_domains=paper.domains or ["General"],
        )
