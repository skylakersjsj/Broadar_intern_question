# report_builder.py — 将优化结果序列化为 JSON，交给 Claude 生成完整生产报告

import json
from collections import defaultdict
from typing import List

import anthropic

from backend.config import ANTHROPIC_API_KEY
from backend.models import PlanResult, Order
from backend.core.batch_planner import calculate_efficiency_score


def build_report(plan: PlanResult, orders: List[Order]) -> str:
    """将 PlanResult 序列化为结构化 JSON，调用 LLM 生成完整四节生产报告。"""
    data = _serialize_for_report(plan, orders)
    prompt = _build_prompt(data)
    return _call_llm(prompt)


# ── 数据序列化 ────────────────────────────────────────────────────────────────

def _serialize_for_report(plan: PlanResult, orders: List[Order]) -> dict:
    """将 PlanResult 整理为 LLM 友好的 JSON，覆盖报告四节所需全部数据。"""
    total_waste = sum(s.waste_area for s in plan.sheets)
    score = calculate_efficiency_score(plan.batches)

    # 节 2：逐张板，按 (部件类型, 宽, 高) 分组计数
    sheets_data = []
    for sheet in plan.sheets:
        groups: dict[tuple, int] = defaultdict(int)
        for pp in sheet.placed_parts:
            key = (pp.part.part_type.value, pp.part.width, pp.part.height)
            groups[key] += 1
        sheets_data.append({
            "sheet_id": sheet.sheet_id,
            "utilization": sheet.utilization,
            "waste_area": sheet.waste_area,
            "parts": [
                {"type": k[0], "width": k[1], "height": k[2], "count": v}
                for k, v in sorted(groups.items())
            ],
        })

    # 节 3：批次明细 + 条结构（用于开条再横切分析）
    batches_data = [
        {
            "batch_id": b.batch_id,
            "width": b.dimensions[0],
            "height": b.dimensions[1],
            "stack_count": b.stack_count,
            "sheet_ids": b.sheet_ids,
            "stackable": len(b.sheet_ids) > 1,
        }
        for b in plan.batches
    ]

    strip_summary: dict[tuple, int] = defaultdict(int)
    for sheet in plan.sheets:
        for strip in sheet.strips:
            strip_summary[(strip.strip_width, len(strip.placed_parts))] += 1

    strips_data = [
        {"strip_width": k[0], "parts_per_strip": k[1], "occurrences": v}
        for k, v in sorted(strip_summary.items(), key=lambda x: -x[1])
    ]

    # 节 4：按柜体实例分组的零件映射
    cabinet_parts: dict[str, list] = defaultdict(list)
    for sheet in plan.sheets:
        for pp in sheet.placed_parts:
            cabinet_parts[pp.part.cabinet_label].append({
                "part_id": pp.part.part_id,
                "type": pp.part.part_type.value,
                "width": pp.part.width,
                "height": pp.part.height,
                "sheet_id": pp.sheet_id,
            })

    return {
        "summary": {
            "orders": [
                {
                    "order_id": o.order_id,
                    "cabinet_width": o.cabinet_width,
                    "cabinet_height": o.cabinet_height,
                    "quantity": o.quantity,
                }
                for o in orders
            ],
            "total_sheets": plan.total_sheets,
            "total_parts": sum(len(s.placed_parts) for s in plan.sheets),
            "total_waste_sqin": round(total_waste, 2),
            "utilization": plan.utilization,
            "total_batches": plan.total_batches,
            "stackable_batches": sum(1 for b in plan.batches if len(b.sheet_ids) > 1),
            "efficiency_score": score,
        },
        "sheets": sheets_data,
        "batches": batches_data,
        "strips": strips_data,
        "order_mapping": {
            label: parts
            for label, parts in sorted(cabinet_parts.items())
        },
    }


# ── Prompt 构建 ───────────────────────────────────────────────────────────────

def _build_prompt(data: dict) -> str:
    data_json = json.dumps(data, ensure_ascii=False, indent=2)
    return f"""以下是板材切割优化系统的完整计算结果（JSON 格式）：

{data_json}

---

请根据以上数据，严格按照下列四节格式生成生产报告，直接输出报告正文，不要加额外解释：

## 1) 材料统计
- 共需多少张 3/4" 主材板
- 总余料面积（平方英寸）
- 材料利用率

## 2) 切割计划
逐张列出每张板上的零件，格式为：
第 X 张板（利用率 XX%）：
  <部件类型> <宽>" × <高>"  × <数量>
  ...

## 3) 效率计划
- 切割批次总数，其中可叠切批次数
- 列出所有可叠切批次（批次号、尺寸、叠几张、来自哪几张板）
- 说明哪些宽度的条料适合先统一纵向开条再横切，以及原因
- 叠切效率评分及其含义

## 4) 订单映射
按订单和柜体实例分组，列出每块零件：
订单 <order_id> / 柜体 <cabinet_label>：
  <part_id>  <部件类型>  <宽>" × <高>"  （第 <sheet_id> 张板）
  ..."""


# ── API 调用 ──────────────────────────────────────────────────────────────────

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    return _client


_SYSTEM_PROMPT = "你是专业的家具厂生产计划员，根据板材切割优化系统的计算结果生成简洁的中文生产报告，风格专业直接，适合车间主任阅读。"


def _call_llm(prompt: str) -> str:
    if not ANTHROPIC_API_KEY:
        return "⚠️ 未配置 ANTHROPIC_API_KEY，请在 .env 文件中填入 API key 后重启服务。"
    try:
        message = _get_client().messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=2048,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text
    except anthropic.APIConnectionError as e:
        return f"⚠️ 网络连接失败，请检查网络后重试。（{e}）"
    except anthropic.RateLimitError:
        return "⚠️ API 请求频率超限，请稍后重试。"
    except anthropic.APIStatusError as e:
        return f"⚠️ API 返回错误 {e.status_code}：{e.message}"
