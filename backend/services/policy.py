# -*- coding: utf-8 -*-
"""琢链状态策略（宝石鉴证语义，非渥堆/轧染）。"""
from __future__ import annotations
from typing import Any

ALLOWED_STATUS = {
    "stone_intake": {"待点收", "已点收"},
    "cut_plan": {"试切", "正式切向"},
    "rough_grind": {"待开磨", "粗磨中", "粗磨完工"},
    "facet_cut": {"精琢中", "精琢齐"},
    "clarity_grade": {"待鉴", "净度已过", "退琢"},
    "carat_weigh": {"未复称", "已复称"},
    "mount_issue": {"草稿出证", "已出证"},
    "cert_seal": {"草稿证书", "已封存", "作废"},
}
RANKS = {"待定", "FL", "VVS", "VS", "SI", "退琢档"}

PAGE_HINTS = {
    "stones": "待点收原石不得立切向规划。",
    "plans": "试切可改；正式切向后才开粗磨。",
    "roughs": "粗磨中禁改目标腰棱；未完禁精琢。",
    "facets": "面数未满禁鉴级；未齐禁净度。",
    "clarities": "净度未过禁克拉复称；退琢禁封证书。",
    "carats": "未复称禁镶托出证。",
    "mounts": "草稿出证不得对外冒充已封存。",
    "certificates": "草稿证书不得冒充已封存。",
}

def validate_status(table: str, status: str) -> None:
    allowed = ALLOWED_STATUS.get(table)
    if not allowed:
        raise ValueError(f"未知表 {table}")
    if status not in allowed:
        raise ValueError(f"状态「{status}」非法，允许：{' / '.join(sorted(allowed))}")

def validate_rank(rank: str) -> None:
    if rank not in RANKS:
        raise ValueError("净度档只能是 FL / VVS / VS / SI / 待定 / 退琢档")


# gf f03：腰棱角变更对账灯。仅「粗磨完工」给可改绿灯；粗磨中/待开磨一律红灯。
GIRDLE_EDITABLE_STATUS = "粗磨完工"


def girdle_change_lamp(rough_status: str) -> dict[str, Any]:
    """工艺策略灯：判定当前粗磨态是否允许改目标腰棱角，并给灯色与拒因。"""
    status = str(rough_status or "")
    if status == GIRDLE_EDITABLE_STATUS:
        return {
            "editable": True,
            "color": "green",
            "status": status,
            "reasons": [],
        }
    if status == "粗磨中":
        reasons = ["粗磨中：粗磨仍在进行，禁改目标腰棱角"]
    elif status == "待开磨":
        reasons = ["待开磨：粗磨尚未开台，禁改目标腰棱角"]
    else:
        reasons = [f"粗磨态「{status or '未知'}」未完工，禁改目标腰棱角"]
    return {
        "editable": False,
        "color": "red",
        "status": status,
        "reasons": reasons,
    }

def transition_note(table: str, old: str, new: str) -> str:
    return f"{table} 从 {old} 改为 {new}；琢链联读须重算。"

def seal_gate_text() -> list[str]:
    return [
        "原石须已点收",
        "切向须正式定档",
        "粗磨须完工",
        "精琢须齐",
        "净度须已过且非退琢",
        "须已克拉复称",
        "镶托须已出证",
    ]

def policy_bundle() -> dict[str, Any]:
    return {
        "allowed_status": {k: sorted(v) for k, v in ALLOWED_STATUS.items()},
        "ranks": sorted(RANKS),
        "page_hints": [{"slug": k, "hint": v} for k, v in PAGE_HINTS.items()],
        "seal_gates": seal_gate_text(),
        "girdle_lamp": {
            "editable_status": GIRDLE_EDITABLE_STATUS,
            "rule": "仅粗磨完工可改目标腰棱角；粗磨中红灯禁改，变更单轨。",
        },
        "note": "本台不使用扣留匣/齐套贯验/放行证/溶样插标语义。",
    }
