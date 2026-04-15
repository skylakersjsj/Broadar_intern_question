# parts_expander.py — 将订单展开为每一块具体零件，并建立零件与订单的追踪映射

from typing import List
from backend.models import Order, Part, PartType
from backend.config import CABINET_DEPTH, MATERIAL_THICKNESS, RABBET_DEPTH


def expand_orders(orders: List[Order]) -> List[Part]:
    """读取订单列表，按柜体结构规则展开为所有需要切割的零件。"""
    all_parts = []
    for order in orders:
        dims = calculate_part_dimensions(order)
        for cabinet_index in range(1, order.quantity + 1):
            cabinet_label = f"{order.order_id}-{cabinet_index}"
            for part_type, (width, height, count) in dims.items():
                for i in range(1, count + 1):
                    suffix = f"-{i}" if count > 1 else ""
                    part_id = f"{cabinet_label}-{part_type.value}{suffix}"
                    all_parts.append(Part(
                        part_id=part_id,
                        order_id=order.order_id,
                        cabinet_label=cabinet_label,
                        part_type=part_type,
                        width=width,
                        height=height,
                    ))
    return all_parts


def calculate_part_dimensions(order: Order) -> dict:
    """根据柜体外宽(W)、外高(H)及 config 常量推算每种零件的精确尺寸。
    返回 {PartType: (width, height, quantity)}

    推导逻辑：
      侧板深度   = CABINET_DEPTH
      顶/底板深度 = CABINET_DEPTH - MATERIAL_THICKNESS   （背板占去后部空间）
      顶/底板宽度 = W - 2 × MATERIAL_THICKNESS           （两侧侧板各占 3/4"）
      背板宽度   = W - 2×MATERIAL_THICKNESS + 2×RABBET_DEPTH  （插入 rabbet，不含侧板全厚）
      背板高度   = H - 2 × MATERIAL_THICKNESS            （顶底板各占 3/4"）
    """
    W = order.cabinet_width
    H = order.cabinet_height
    D = CABINET_DEPTH

    side_w   = H
    side_h   = D

    tb_w     = W - 2 * MATERIAL_THICKNESS
    tb_h     = D - MATERIAL_THICKNESS

    back_w   = W - 2 * MATERIAL_THICKNESS + 2 * RABBET_DEPTH
    back_h   = H - 2 * MATERIAL_THICKNESS

    return {
        PartType.SIDE:   (side_w, side_h, 2),
        PartType.TOP:    (tb_w,   tb_h,   1),
        PartType.BOTTOM: (tb_w,   tb_h,   1),
        PartType.BACK:   (back_w, back_h, 1),
    }
