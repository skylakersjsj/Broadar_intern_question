# bin_packer.py — Guillotine cut 排版：模板复制 + BFD 清尾

from collections import defaultdict
from itertools import combinations as _combinations
from typing import List, Optional
from backend.models import Part, PlacedPart
from backend.config import (
    SHEET_WIDTH, SHEET_HEIGHT, MAX_STACK,
    MIN_TEMPLATE_COPIES, TEMPLATE_MIN_UTIL,
)


def pack(parts: List[Part]) -> List[PlacedPart]:
    """
    两阶段排版。

    阶段1 — 模板复制：
      按 (strip_width, strip_height) 建纯条，对剩余量 >= MIN_TEMPLATE_COPIES 的签名
      做组合打分，选出最优列组合构建模板，复制 N 张（2~MAX_STACK）。
      循环直到没有签名满足条件。

    阶段2 — BFD 清尾：
      把余料零件用 by_height=False 重新建条（混高度，提高垂直利用率），
      BFD 优先填入模板板的空列，装不下再开新板。
    """
    # 阶段1 用纯条（by_height=True），保证同签名条在各板位置完全一致
    strips = _create_strips(parts, by_height=True)

    sig_groups: dict[tuple, list] = defaultdict(list)
    for s in strips:
        sig_groups[_strip_signature(s)].append(s)

    placed: list[PlacedPart] = []
    sheet_remaining: list[float] = []
    sheet_next_x: list[float] = []
    sheet_strip_count: list[int] = []

    # ── 阶段1：模板迭代 ──────────────────────────────────────────────────────
    while True:
        template_cols = _build_template_columns(sig_groups)
        if not template_cols:
            break

        template_width = sum(sw for _, _, sw in template_cols)

        # 本轮复制张数：取模板内所有签名剩余条数的最小值，上限 MAX_STACK
        copy_count = min(
            min(len(sig_groups[sig]) for sig, _, _ in template_cols),
            MAX_STACK,
        )

        base_idx = len(sheet_remaining)
        for _ in range(copy_count):
            sheet_remaining.append(SHEET_WIDTH - template_width)
            sheet_next_x.append(template_width)
            sheet_strip_count.append(len(template_cols))

        for copy_idx in range(copy_count):
            sheet_id = base_idx + copy_idx + 1
            for col_idx, (sig, x_offset, _) in enumerate(template_cols):
                _, strip_items = sig_groups[sig].pop(0)
                y = 0.0
                for part, sh, rotated in strip_items:
                    placed.append(PlacedPart(
                        part=part, x=x_offset, y=y,
                        rotated=rotated, sheet_id=sheet_id,
                        strip_index=col_idx,
                    ))
                    y += sh

    # ── 阶段2：BFD 清尾 ──────────────────────────────────────────────────────
    # 从 sig_groups 中取回剩余零件（纯条 → 还原为 Part 列表）
    remaining_parts: list[Part] = []
    for strips_list in sig_groups.values():
        for sw, strip_items in strips_list:
            for part, sh, rotated in strip_items:
                remaining_parts.append(part)

    if remaining_parts:
        # 用 by_height=False 重建条：允许不同高度混排，提高垂直利用率
        remaining_strips = _create_strips(remaining_parts, by_height=False)
        remaining_strips.sort(key=lambda s: s[0], reverse=True)
        placed.extend(_place_strips_bfd(
            remaining_strips, sheet_remaining, sheet_next_x, sheet_strip_count
        ))

    return placed


# ── 模板列构建（组合打分）────────────────────────────────────────────────────

def _build_template_columns(sig_groups: dict) -> Optional[list]:
    """
    从剩余量 >= MIN_TEMPLATE_COPIES 的签名中，枚举子集组合，
    按 score = total_width × copy_count 打分（同分时偏好更多签名类型），
    返回最优的列布局 [(sig, x_offset, strip_width)]。

    若无合格签名或最优分低于 TEMPLATE_MIN_UTIL 阈值，返回 None。
    """
    eligible = {sig: v for sig, v in sig_groups.items() if len(v) >= MIN_TEMPLATE_COPIES}
    if not eligible:
        return None

    sigs = list(eligible.keys())
    best_cols: Optional[list] = None
    best_rank = (-1.0, -1)   # (score, subset_size)，均越大越好

    # 枚举所有非空子集（最大 6 个签名，超出 48" 的子集自动跳过）
    max_size = min(len(sigs), 6)
    for size in range(1, max_size + 1):
        for subset in _combinations(sigs, size):
            total_width = sum(s[0] for s in subset)
            if total_width > SHEET_WIDTH:
                continue
            if total_width / SHEET_WIDTH < TEMPLATE_MIN_UTIL:
                continue

            copy_count = min(min(len(eligible[s]) for s in subset), MAX_STACK)
            score = total_width * copy_count
            rank = (score, size)   # 同分时，签名种类更多的优先

            if rank > best_rank:
                best_rank = rank
                # 宽条在左，生成带 x 偏移的列表
                x = 0.0
                cols = []
                for sig in sorted(subset, key=lambda s: -s[0]):
                    cols.append((sig, x, sig[0]))
                    x += sig[0]
                best_cols = cols

    return best_cols


# ── 通用 BFD 条分配 ────────────────────────────────────────────────────────────

def _place_strips_bfd(
    strips: list,
    sheet_remaining: list,
    sheet_next_x: list,
    sheet_strip_count: list,
) -> list:
    """
    BFD 条分配：找剩余宽度最小但够用的板，不够则开新板。
    就地修改传入的状态列表，返回新产生的 PlacedPart。
    """
    placed: list[PlacedPart] = []

    for strip in strips:
        strip_width, strip_items = strip

        best_sheet = None
        best_left = float("inf")
        for idx, rem in enumerate(sheet_remaining):
            if rem >= strip_width:
                left = rem - strip_width
                if left < best_left:
                    best_left = left
                    best_sheet = idx

        if best_sheet is None:
            sheet_remaining.append(SHEET_WIDTH - strip_width)
            sheet_next_x.append(strip_width)
            sheet_strip_count.append(1)
            target = len(sheet_remaining) - 1
        else:
            sheet_remaining[best_sheet] -= strip_width
            sheet_next_x[best_sheet] += strip_width
            sheet_strip_count[best_sheet] += 1
            target = best_sheet

        sheet_id = target + 1
        strip_index = sheet_strip_count[target] - 1
        x_offset = sheet_next_x[target] - strip_width

        y = 0.0
        for part, sh, rotated in strip_items:
            placed.append(PlacedPart(
                part=part, x=x_offset, y=y,
                rotated=rotated, sheet_id=sheet_id, strip_index=strip_index,
            ))
            y += sh

    return placed


# ── 建条 ──────────────────────────────────────────────────────────────────────

def _normalize(part: Part):
    """以较小边作条宽，返回 (strip_width, strip_height, rotated)。"""
    w, h = part.width, part.height
    if w <= h:
        return w, h, False
    return h, w, True


def _create_strips(parts: List[Part], by_height: bool = False) -> list:
    """
    贪心建条。

    by_height=True ：按 (sw, sh) 两维分组，同条零件尺寸完全相同（模板阶段用）。
    by_height=False：按 sw 单维分组，组内按 sh 降序混装，最大化垂直利用率（清尾用）。
    """
    groups: dict = defaultdict(list)
    for part in parts:
        sw, sh, rotated = _normalize(part)
        key = (sw, sh) if by_height else sw
        groups[key].append((part, sh, rotated))

    if not by_height:
        for key in groups:
            groups[key].sort(key=lambda x: x[1], reverse=True)

    strips = []
    for key, items in groups.items():
        sw = key[0] if by_height else key
        current, current_h = [], 0.0
        for part, sh, rotated in items:
            if current_h + sh <= SHEET_HEIGHT:
                current.append((part, sh, rotated))
                current_h += sh
            else:
                strips.append((sw, current))
                current, current_h = [(part, sh, rotated)], sh
        if current:
            strips.append((sw, current))
    return strips


def _strip_signature(strip) -> tuple:
    """条签名 (sw, sh)。"""
    sw, items = strip
    _, sh, _ = items[0]
    return (sw, sh)
