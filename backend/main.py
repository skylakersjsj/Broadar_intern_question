# main.py — FastAPI 入口

from collections import defaultdict
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List

from backend.models import Order, Sheet, Strip, Batch, PlanResult, PlacedPart
from backend.core.parts_expander import expand_orders
from backend.core.bin_packer import pack
from backend.core.batch_planner import plan_batches
from backend.core.report_builder import build_report
from backend.config import SHEET_WIDTH, SHEET_HEIGHT

app = FastAPI(title="Cabinet Cutting Optimizer", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 请求 Schema ───────────────────────────────────────────────────────────────

class OrderRequest(BaseModel):
    order_id: str
    cabinet_width: float
    cabinet_height: float
    quantity: int


class OptimizeRequest(BaseModel):
    orders: List[OrderRequest]


# ── 接口 ──────────────────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/optimize")
def optimize(request: OptimizeRequest):
    """接收订单列表，返回排版与叠切批次规划结果。"""
    orders = _parse_orders(request)
    plan = run_optimization(orders)
    return _serialize_plan(plan)


@app.post("/report")
def generate_report(request: OptimizeRequest):
    """接收订单列表，运行优化，调用 Claude Haiku 生成自然语言切割报告。"""
    orders = _parse_orders(request)
    plan = run_optimization(orders)
    report_text = build_report(plan, orders)
    return {"report": report_text}


# ── 核心流程 ──────────────────────────────────────────────────────────────────

def run_optimization(orders: List[Order]) -> PlanResult:
    """
    三步流程：
    1. 展开订单为零件
    2. 排版（模板复制 + BFD 清尾）
    3. 叠切批次规划（按坐标分组）
    """
    parts = expand_orders(orders)
    placed = pack(parts)
    batches = plan_batches(placed)
    return _build_plan_result(placed, batches)


# ── 辅助函数 ──────────────────────────────────────────────────────────────────

def _parse_orders(request: OptimizeRequest) -> List[Order]:
    return [
        Order(
            order_id=o.order_id,
            cabinet_width=o.cabinet_width,
            cabinet_height=o.cabinet_height,
            quantity=o.quantity,
        )
        for o in request.orders
    ]


def _build_plan_result(
    placed_parts: List[PlacedPart],
    batches: List[Batch],
) -> PlanResult:
    sheets = _build_sheets(placed_parts)
    total_area = len(sheets) * SHEET_WIDTH * SHEET_HEIGHT
    used_area = sum(pp.part.width * pp.part.height for pp in placed_parts)
    utilization = round(used_area / total_area, 4) if total_area > 0 else 0.0
    return PlanResult(
        sheets=sheets,
        batches=batches,
        total_sheets=len(sheets),
        total_batches=len(batches),
        utilization=utilization,
    )


def _build_sheets(placed_parts: List[PlacedPart]) -> List[Sheet]:
    sheet_data: dict[int, List[PlacedPart]] = defaultdict(list)
    for pp in placed_parts:
        sheet_data[pp.sheet_id].append(pp)

    total_area = SHEET_WIDTH * SHEET_HEIGHT
    sheets = []

    for sheet_id, parts in sorted(sheet_data.items()):
        strip_data: dict[int, List[PlacedPart]] = defaultdict(list)
        for pp in parts:
            strip_data[pp.strip_index].append(pp)

        strips = []
        for strip_idx, strip_parts in sorted(strip_data.items()):
            sw = min(strip_parts[0].part.width, strip_parts[0].part.height)
            strips.append(Strip(strip_width=sw, placed_parts=strip_parts))

        used = sum(pp.part.width * pp.part.height for pp in parts)
        sheets.append(Sheet(
            sheet_id=sheet_id,
            strips=strips,
            placed_parts=parts,
            waste_area=round(total_area - used, 4),
            utilization=round(used / total_area, 4),
        ))

    return sheets


def _serialize_plan(plan: PlanResult) -> dict:
    return {
        "total_sheets": plan.total_sheets,
        "total_batches": plan.total_batches,
        "utilization": plan.utilization,
        "sheets": [
            {
                "sheet_id": s.sheet_id,
                "waste_area": s.waste_area,
                "utilization": s.utilization,
                "strips": [
                    {
                        "strip_width": strip.strip_width,
                        "parts": [
                            {
                                "part_id": pp.part.part_id,
                                "part_type": pp.part.part_type.value,
                                "width": pp.part.width,
                                "height": pp.part.height,
                                "x": pp.x,
                                "y": pp.y,
                                "rotated": pp.rotated,
                            }
                            for pp in strip.placed_parts
                        ],
                    }
                    for strip in s.strips
                ],
            }
            for s in plan.sheets
        ],
        "batches": [
            {
                "batch_id": b.batch_id,
                "dimensions": b.dimensions,
                "stack_count": b.stack_count,
                "sheet_ids": b.sheet_ids,
                "parts": [pp.part.part_id for pp in b.placed_parts],
            }
            for b in plan.batches
        ],
    }
