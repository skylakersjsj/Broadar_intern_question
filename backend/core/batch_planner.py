# batch_planner.py — 叠切批次规划：相同坐标零件分组，轮询不同板材凑批

from collections import defaultdict, deque
from typing import List
from backend.models import PlacedPart, Batch
from backend.config import MAX_STACK


def plan_batches(placed_parts: List[PlacedPart]) -> List[Batch]:
    """
    按零件在板上的坐标 (x, y) 分组：只有坐标完全相同的零件才能真实叠切。
    组内按 sheet_id 轮询取件，每批最多 MAX_STACK 件且每张板最多出 1 件。
    """
    groups = group_by_position(placed_parts)
    batches: List[Batch] = []
    batch_id = 1

    for pos_key, parts_at_pos in sorted(groups.items()):
        dims = (
            min(parts_at_pos[0].part.width, parts_at_pos[0].part.height),
            max(parts_at_pos[0].part.width, parts_at_pos[0].part.height),
        )
        for batch_parts in split_into_batches(parts_at_pos, MAX_STACK):
            sheet_ids = sorted({pp.sheet_id for pp in batch_parts})
            batches.append(Batch(
                batch_id=batch_id,
                dimensions=dims,
                placed_parts=batch_parts,
                stack_count=len(batch_parts),
                sheet_ids=sheet_ids,
            ))
            batch_id += 1

    return batches


def group_by_position(placed_parts: List[PlacedPart]) -> dict:
    """
    按 (x, y, min_dim, max_dim) 归组。
    坐标相同保证切割路径对齐，尺寸相同保证叠放后切割有效。
    两者缺一不可：BFD 清尾时不同宽度的条可能落在同一 x，
    若只看坐标会把不同尺寸的零件误归为可叠切。
    """
    groups: dict[tuple, List[PlacedPart]] = defaultdict(list)
    for pp in placed_parts:
        w, h = pp.part.width, pp.part.height
        key = (round(pp.x, 6), round(pp.y, 6), min(w, h), max(w, h))
        groups[key].append(pp)
    return groups


def split_into_batches(
    placed_parts: List[PlacedPart], max_stack: int
) -> List[List[PlacedPart]]:
    """
    轮询分批：先按 sheet_id 分子队列，每轮从每张板各取 1 件凑成一批。
    保证同一批内每张板最多出现 1 次，最大化真实叠切机会。
    """
    sheet_queues: dict[int, List[PlacedPart]] = defaultdict(list)
    for pp in placed_parts:
        sheet_queues[pp.sheet_id].append(pp)

    queues = [deque(parts) for _, parts in sorted(sheet_queues.items())]

    batches = []
    while any(queues):
        batch: List[PlacedPart] = []
        for queue in queues:
            if queue and len(batch) < max_stack:
                batch.append(queue.popleft())
        queues = [q for q in queues if q]
        if batch:
            batches.append(batch)

    return batches


def calculate_efficiency_score(batches: List[Batch]) -> float:
    """
    叠切效率评分：实际节省的切割次数 / 不叠切时所需总次数。
    每批节省 (stack_count - 1) 次；只计算跨多张板的批次（真实叠切）。
    """
    total_pieces = sum(b.stack_count for b in batches)
    real_batches = [b for b in batches if len(b.sheet_ids) > 1]
    saved = sum(b.stack_count - 1 for b in real_batches)
    if total_pieces == 0:
        return 0.0
    return round(saved / total_pieces, 4)
