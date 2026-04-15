# models.py — 核心数据结构定义

from dataclasses import dataclass, field
from typing import List, Tuple
from enum import Enum


class PartType(str, Enum):
    SIDE = "side"       # 侧板
    TOP = "top"         # 顶板
    BOTTOM = "bottom"   # 底板
    BACK = "back"       # 背板


@dataclass
class Order:
    order_id: str           # 订单编号，如 "A001"
    cabinet_width: float    # 柜体外宽（英寸）
    cabinet_height: float   # 柜体外高（英寸）
    quantity: int           # 本订单柜体数量


@dataclass
class Part:
    part_id: str            # 唯一零件 ID，如 "A001-1-side-1"
    order_id: str           # 归属订单
    cabinet_label: str      # 归属柜体实例，如 "A001-1"、"A001-2"
    part_type: PartType     # 零件类型
    width: float            # 零件宽度（英寸）
    height: float           # 零件高度（英寸）


@dataclass
class PlacedPart:
    part: Part
    x: float                # 在板材上的 x 坐标（左上角）
    y: float                # 在板材上的 y 坐标（左上角）
    rotated: bool = False   # 是否旋转放置
    sheet_id: int = 0       # 所在板材编号，由 pack() 直接赋值
    strip_index: int = 0    # 所在条的索引（同一张板内从左到右编号）


@dataclass
class Strip:
    strip_width: float              # 条的宽度（竖切决定）
    placed_parts: List[PlacedPart] = field(default_factory=list)  # 条内零件，从上到下


@dataclass
class Sheet:
    sheet_id: int                           # 板材编号，从 1 开始
    strips: List[Strip] = field(default_factory=list)             # 竖切分条结构
    placed_parts: List[PlacedPart] = field(default_factory=list)  # 扁平化零件列表（方便遍历）
    waste_area: float = 0.0                 # 余料面积（平方英寸）
    utilization: float = 0.0               # 材料利用率 0~1


@dataclass
class Batch:
    batch_id: int
    dimensions: Tuple[float, float]         # (width, height)，已归一化为 (min, max)
    placed_parts: List[PlacedPart] = field(default_factory=list)
    stack_count: int = 0                    # 本批次叠切张数（= len(placed_parts)，上限 MAX_STACK）
    sheet_ids: List[int] = field(default_factory=list)  # 零件来自哪些板材


@dataclass
class PlanResult:
    sheets: List[Sheet]
    batches: List[Batch]
    total_sheets: int
    total_batches: int
    utilization: float                      # 全局材料利用率 0~1
