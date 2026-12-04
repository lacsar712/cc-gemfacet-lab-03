# -*- coding: utf-8 -*-
"""宝石切磨鉴证台 · 粗磨台（宝石切磨主链，非渥堆/轧染/矿样同骨）。"""
from __future__ import annotations

import threading
from typing import Any

from db import audit, connect, now_iso


# gf f03：同一粗磨号腰棱变更的进程内单轨锁；数据库 UNIQUE 约束再做跨连接兜底。
_girdle_locks: dict[str, threading.Lock] = {}
_girdle_locks_guard = threading.Lock()


def _girdle_lock(rough_no: str) -> threading.Lock:
    with _girdle_locks_guard:
        lock = _girdle_locks.get(rough_no)
        if lock is None:
            lock = threading.Lock()
            _girdle_locks[rough_no] = lock
        return lock


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM rough_grind ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM rough_grind WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def get_item_by_no(rough_no: str) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute(
            "SELECT * FROM rough_grind WHERE rough_no=? ORDER BY id DESC LIMIT 1",
            (rough_no,),
        ).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '待开磨')
    data.setdefault("note", '')
    data.setdefault("actor", 'system')
    if data.get("rough_no") in (None, ""):
        raise ValueError("rough_no不能为空")
    if data.get("stone_no") in (None, ""):
        raise ValueError("stone_no不能为空")
    if data.get("plan_no") in (None, ""):
        raise ValueError("plan_no不能为空")
    if data.get("grit") in (None, ""):
        raise ValueError("grit不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["grit"] = float(data["grit"])

    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    if 'actor' in ['rough_no', 'stone_no', 'plan_no', 'grit', 'status', 'note', 'actor', 'created_at', 'updated_at']:
        data["actor"] = actor or data.get("actor") or "system"
    cols = ['rough_no', 'stone_no', 'plan_no', 'grit', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO rough_grind (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("rough_grind", item_id, "create", "粗磨台写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("rough_grind", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE rough_grind SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("rough_grind", item_id, "status", transition_note("rough_grind", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


class GirdleConflict(ValueError):
    """腰棱变更单轨占用冲突（竞态下后到者）。"""


def _fingerprint(rough_no: str, change_no: str, target_angle: float) -> str:
    import hashlib
    raw = f"{rough_no}|{change_no}|{target_angle}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def change_girdle(rough_no: str, payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """改目标腰棱角写口。

    - 工艺策略灯前置：粗磨中（或任何未完工态）一律 PermissionError 拒回，不写任何表；
    - 仅粗磨完工放行；同事务跨表双写（变更单 + 工艺正式档 + 完工鉴证快照）；
    - 同号变更单轨：change_no 唯一、同一粗磨号同时只许一条未决/已定档单。
    """
    import sqlite3

    from services.policy import girdle_change_lamp

    data = dict(payload or {})
    change_no = str(data.get("change_no") or "").strip()
    if not change_no:
        raise ValueError("change_no不能为空")
    if data.get("target_angle") in (None, ""):
        raise ValueError("target_angle不能为空")
    try:
        target_angle = float(data["target_angle"])
    except (TypeError, ValueError):
        raise ValueError("target_angle须为数值")

    rough = get_item_by_no(rough_no)
    if not rough:
        raise ValueError("粗磨记录不存在")

    # 策略灯前置拦截：粗磨中偷改腰棱在此见红，且不留任何影子/工艺档
    lamp = girdle_change_lamp(rough.get("status"))
    if not lamp["editable"]:
        raise PermissionError("；".join(lamp["reasons"]) or "当前粗磨态禁改目标腰棱角")

    stone_no = str(rough.get("stone_no") or "")
    ts = now_iso()
    fingerprint = _fingerprint(rough_no, change_no, target_angle)

    with _girdle_lock(rough_no):
        try:
            with connect() as conn:
                # 单轨复核：同粗磨号已有任意变更单（进行中/已定档）即占用
                occ = conn.execute(
                    "SELECT COUNT(*) AS c FROM girdle_change_order WHERE rough_no=?",
                    (rough_no,),
                ).fetchone()["c"]
                if occ:
                    raise GirdleConflict(f"粗磨号 {rough_no} 已有在途/已定档腰棱变更，变更单轨占用中")

                conn.execute(
                    "INSERT INTO girdle_change_order"
                    "(change_no, rough_no, stone_no, target_angle, state, actor, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (change_no, rough_no, stone_no, target_angle, "已定档",
                     actor or "system", ts, ts),
                )
                # 工艺正式档：只承接完工后的定档
                conn.execute(
                    "INSERT INTO girdle_book"
                    "(change_no, rough_no, stone_no, target_angle, state, actor, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (change_no, rough_no, stone_no, target_angle, "已定档",
                     actor or "system", ts, ts),
                )
                # 完工态鉴证快照：捺进指纹，回刷已完工态据此拒回
                conn.execute(
                    "INSERT INTO girdle_seal_snapshot"
                    "(rough_no, change_no, target_angle, fingerprint, actor, created_at)"
                    " VALUES (?,?,?,?,?,?)",
                    (rough_no, change_no, target_angle, fingerprint, actor or "system", ts),
                )
                conn.commit()
        except sqlite3.IntegrityError as exc:
            # UNIQUE(change_no) 或 UNIQUE(rough_no 快照) 兜底并发争抢
            raise GirdleConflict(f"腰棱变更单轨冲突：{change_no} 已被占用") from exc

    audit("girdle_book", None, "girdle_change",
          f"腰棱定档 {rough_no} {change_no} angle={target_angle}", actor)
    return {
        "change_no": change_no,
        "rough_no": rough_no,
        "stone_no": stone_no,
        "target_angle": target_angle,
        "state": "已定档",
        "fingerprint": fingerprint,
    }


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "粗磨台", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "rough_svc.py",
        "title": "粗磨台",
        "table": "rough_grind",
        "summary": summarize(),
        "note": "粗磨台写口只服务本工序；下游可读须走 gem_gate 联读。",
    }


def stone_snapshot(stone_no: str) -> dict[str, Any]:
    with connect() as conn:
        stone = conn.execute("SELECT * FROM stone_intake WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
        plan = conn.execute("SELECT * FROM cut_plan WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
        rough = conn.execute("SELECT * FROM rough_grind WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
        facet = conn.execute("SELECT * FROM facet_cut WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
        clarity = conn.execute("SELECT * FROM clarity_grade WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
        carat = conn.execute("SELECT * FROM carat_weigh WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
        mount = conn.execute("SELECT * FROM mount_issue WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
        cert = conn.execute("SELECT * FROM cert_seal WHERE stone_no=? ORDER BY id DESC LIMIT 1", (stone_no,)).fetchone()
    return {
        "stone_no": stone_no,
        "stone": dict(stone) if stone else None,
        "plan": dict(plan) if plan else None,
        "rough": dict(rough) if rough else None,
        "facet": dict(facet) if facet else None,
        "clarity": dict(clarity) if clarity else None,
        "carat": dict(carat) if carat else None,
        "mount": dict(mount) if mount else None,
        "cert": dict(cert) if cert else None,
    }


def gem_check_01() -> str:
    """鉴证台值班核对 1：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对1 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_02() -> str:
    """鉴证台值班核对 2：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对2 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_03() -> str:
    """鉴证台值班核对 3：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对3 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_04() -> str:
    """鉴证台值班核对 4：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对4 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_05() -> str:
    """鉴证台值班核对 5：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对5 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_06() -> str:
    """鉴证台值班核对 6：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对6 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_07() -> str:
    """鉴证台值班核对 7：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对7 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_08() -> str:
    """鉴证台值班核对 8：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对8 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_09() -> str:
    """鉴证台值班核对 9：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对9 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_10() -> str:
    """鉴证台值班核对 10：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对10 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_11() -> str:
    """鉴证台值班核对 11：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对11 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_12() -> str:
    """鉴证台值班核对 12：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对12 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_13() -> str:
    """鉴证台值班核对 13：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对13 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_14() -> str:
    """鉴证台值班核对 14：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对14 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_15() -> str:
    """鉴证台值班核对 15：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对15 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def gem_check_16() -> str:
    """鉴证台值班核对 16：粗磨台与邻工序对照。"""
    s = summarize()
    return '粗磨台核对16 total=' + str(s['total']) + ' by=' + str(s['by_status'])


def gem_bundle() -> list[str]:
    return [fn() for fn in [gem_check_01, gem_check_02, gem_check_03, gem_check_04, gem_check_05, gem_check_06, gem_check_07, gem_check_08, gem_check_09, gem_check_10, gem_check_11, gem_check_12, gem_check_13, gem_check_14, gem_check_15, gem_check_16]]
