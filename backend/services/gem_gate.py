# -*- coding: utf-8 -*-
"""琢链只读联检（宝石切磨鉴证）。"""
from __future__ import annotations
from typing import Any
from db import connect
from services.policy import girdle_change_lamp

def _one(sql: str, args: tuple[Any, ...]) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None

def latest_stone(stone_no: str):
    return _one("SELECT * FROM stone_intake WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def latest_plan(stone_no: str):
    return _one("SELECT * FROM cut_plan WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def latest_rough(stone_no: str):
    return _one("SELECT * FROM rough_grind WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def latest_facet(stone_no: str):
    return _one("SELECT * FROM facet_cut WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def latest_clarity(stone_no: str):
    return _one("SELECT * FROM clarity_grade WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def latest_carat(stone_no: str):
    return _one("SELECT * FROM carat_weigh WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def latest_mount(stone_no: str):
    return _one("SELECT * FROM mount_issue WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def latest_cert(stone_no: str):
    return _one("SELECT * FROM cert_seal WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,))

def stone_ready(stone_no: str) -> bool:
    s = latest_stone(stone_no)
    return bool(s and s.get("status") == "已点收")

def plan_fixed(stone_no: str) -> bool:
    p = latest_plan(stone_no)
    return bool(p and p.get("status") == "正式切向")

def rough_done(stone_no: str) -> bool:
    r = latest_rough(stone_no)
    return bool(r and r.get("status") == "粗磨完工")

def facet_aligned(stone_no: str) -> bool:
    f = latest_facet(stone_no)
    return bool(f and f.get("status") == "精琢齐" and int(f.get("face_count") or 0) >= 52)

def clarity_pass(stone_no: str) -> bool:
    c = latest_clarity(stone_no)
    return bool(c and c.get("status") == "净度已过" and c.get("rank") in ("FL", "VVS", "VS", "SI"))

def carat_done(stone_no: str) -> bool:
    w = latest_carat(stone_no)
    return bool(w and w.get("status") == "已复称")

def mount_issued(stone_no: str) -> bool:
    m = latest_mount(stone_no)
    return bool(m and m.get("status") == "已出证")

def explain_blockers(stone_no: str) -> list[str]:
    reasons: list[str] = []
    s = latest_stone(stone_no)
    if not s:
        return ["原石号不存在"]
    if s.get("status") != "已点收":
        reasons.append("原石仍待点收")
    p = latest_plan(stone_no)
    if not p:
        reasons.append("尚无切向规划")
    elif p.get("status") != "正式切向":
        reasons.append("切向仍为试切")
    r = latest_rough(stone_no)
    if not r:
        reasons.append("尚无粗磨记录")
    elif r.get("status") == "待开磨":
        reasons.append("粗磨尚未开台")
    elif r.get("status") == "粗磨中":
        reasons.append("粗磨仍在进行")
    elif r.get("status") != "粗磨完工":
        reasons.append(f"粗磨状态异常：{r.get('status')}")
    f = latest_facet(stone_no)
    if not f:
        reasons.append("尚无精琢记录")
    elif f.get("status") == "精琢中":
        reasons.append("精琢仍未齐")
    elif f.get("status") != "精琢齐":
        reasons.append("精琢未齐")
    c = latest_clarity(stone_no)
    if not c:
        reasons.append("尚无净度鉴级")
    elif c.get("status") == "待鉴":
        reasons.append("净度仍待鉴")
    elif c.get("status") == "退琢":
        reasons.append("净度判为退琢")
    elif c.get("status") != "净度已过":
        reasons.append("净度未过")
    w = latest_carat(stone_no)
    if not w:
        reasons.append("尚无克拉复称")
    elif w.get("status") != "已复称":
        reasons.append("克拉未复称")
    m = latest_mount(stone_no)
    if not m:
        reasons.append("尚无镶托出证")
    elif m.get("status") != "已出证":
        reasons.append("镶托仍为草稿")
    return reasons

def can_seal_cert(stone_no: str) -> dict[str, Any]:
    blockers = explain_blockers(stone_no)
    return {"ok": not blockers, "blockers": blockers, "stone_no": stone_no}

def snapshot(stone_no: str) -> dict[str, Any]:
    return {
        "stone_no": stone_no,
        "stone": latest_stone(stone_no),
        "plan": latest_plan(stone_no),
        "rough": latest_rough(stone_no),
        "facet": latest_facet(stone_no),
        "clarity": latest_clarity(stone_no),
        "carat": latest_carat(stone_no),
        "mount": latest_mount(stone_no),
        "cert": latest_cert(stone_no),
        "flags": {
            "stone_ok": stone_ready(stone_no),
            "plan_ok": plan_fixed(stone_no),
            "rough_ok": rough_done(stone_no),
            "facet_ok": facet_aligned(stone_no),
            "clarity_ok": clarity_pass(stone_no),
            "carat_ok": carat_done(stone_no),
            "mount_ok": mount_issued(stone_no),
        },
        "blockers": explain_blockers(stone_no),
    }

def lab_overview() -> dict[str, Any]:
    with connect() as conn:
        stones = [dict(r) for r in conn.execute(
            "SELECT stone_no, status FROM stone_intake ORDER BY id DESC LIMIT 40"
        ).fetchall()]
        pending_rough = int(conn.execute(
            "SELECT COUNT(*) AS c FROM rough_grind WHERE status!='粗磨完工'"
        ).fetchone()["c"])
        draft_cert = int(conn.execute(
            "SELECT COUNT(*) AS c FROM cert_seal WHERE status='草稿证书'"
        ).fetchone()["c"])
        reject = int(conn.execute(
            "SELECT COUNT(*) AS c FROM clarity_grade WHERE status='退琢'"
        ).fetchone()["c"])
    risky = [
        {"stone_no": x["stone_no"], "blockers": explain_blockers(x["stone_no"])}
        for x in stones[:15]
        if explain_blockers(x["stone_no"])
    ]
    return {
        "stones": stones,
        "pending_rough": pending_rough,
        "draft_certs": draft_cert,
        "reject_clarity": reject,
        "risky": risky,
        "note": "总览只读；非纺织/渥堆字段。",
    }

def triage_queue(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = [str(r["stone_no"]) for r in conn.execute(
            "SELECT stone_no FROM stone_intake ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()]
    out: list[dict[str, Any]] = []
    for stone_no in rows:
        blockers = explain_blockers(stone_no)
        if blockers:
            out.append({"stone_no": stone_no, "blocker_count": len(blockers), "top": blockers[:3]})
    out.sort(key=lambda x: (-x["blocker_count"], x["stone_no"]))
    return out

def gem_report(stone_no: str) -> dict[str, Any]:
    return {
        "stone_no": stone_no,
        "snapshot": snapshot(stone_no),
        "seal": can_seal_cert(stone_no),
        "blockers": explain_blockers(stone_no),
    }


# ---- gf f03：腰棱角变更旁证锁（只读联检，不持有写口）----

def latest_rough_by_no(rough_no: str) -> dict[str, Any] | None:
    return _one(
        "SELECT * FROM rough_grind WHERE rough_no=? ORDER BY id DESC LIMIT 1",
        (rough_no,),
    )


def girdle_book_rows(rough_no: str) -> list[dict[str, Any]]:
    """腰棱工艺正式档（已定档集合）。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM girdle_book WHERE rough_no=? ORDER BY id DESC",
            (rough_no,),
        ).fetchall()
    return [dict(r) for r in rows]


def girdle_pending_rows(rough_no: str) -> list[dict[str, Any]]:
    """进行中影子单集合（只读旁层；不落正式档）。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM girdle_change_order WHERE rough_no=? AND state='进行中' ORDER BY id DESC",
            (rough_no,),
        ).fetchall()
    return [dict(r) for r in rows]


def girdle_gate_lamp(rough_no: str) -> dict[str, Any]:
    """按库内粗磨真实状态亮旁证灯：粗磨中绝不给可改绿灯。"""
    rough = latest_rough_by_no(rough_no)
    if not rough:
        return {
            "rough_no": rough_no,
            "editable": False,
            "color": "red",
            "status": None,
            "reasons": ["粗磨记录不存在"],
        }
    lamp = girdle_change_lamp(rough.get("status"))
    lamp["rough_no"] = rough_no
    return lamp


def girdle_view(rough_no: str) -> dict[str, Any]:
    """腰棱读集合：进行中与已定档拆开，详情不叠两套；带对账灯与粗磨条拒因。"""
    lamp = girdle_gate_lamp(rough_no)
    in_progress = girdle_pending_rows(rough_no)
    official = girdle_book_rows(rough_no)
    reject_reasons: list[str] = []
    if not lamp["editable"]:
        reject_reasons.extend(lamp["reasons"])
    return {
        "rough_no": rough_no,
        "lamp": lamp,
        "in_progress": in_progress,
        "official": official,
        "reject_reasons": reject_reasons,
    }


def self_check() -> dict[str, Any]:
    return {
        "helpers": [
            "stone_ready", "plan_fixed", "rough_done", "facet_aligned",
            "clarity_pass", "carat_done", "mount_issued", "explain_blockers", "can_seal_cert",
            "girdle_gate_lamp", "girdle_view", "girdle_book_rows", "girdle_pending_rows",
        ],
    }
