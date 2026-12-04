# -*- coding: utf-8 -*-
"""gf f03 · m3 · 两名工艺员同时抢改同一颗腰棱（红测先行）。

争用失败测：同一原石被两名工艺员同时改腰棱都成功即红。
要求单轨占用：同事务跨表双写（占用/工艺档），并发下恰好一成一败，
工艺正式档只落一行；被拒方拿到明确占用拒因而非静默成功。
"""
from __future__ import annotations

import threading


def _completed_rough(gf_db):
    from services import rough_svc
    rough_svc.create_item(
        {
            "rough_no": "RG-PAD-03",
            "stone_no": "ST-祖母19",
            "plan_no": "PL-祖母-D",
            "grit": 320.0,
            "status": "粗磨中",
            "note": "争用基准",
        },
        "tester",
    )
    item = rough_svc.get_item_by_no("RG-PAD-03")
    rough_svc.update_status(item["id"], "粗磨完工", "tester")
    return rough_svc


def race_gf_girdle_03(gf_db):
    """两路抢改腰棱：并发调用，返回 (结果列表, 工艺档行数)。"""
    rough_svc = _completed_rough(gf_db)
    from db import count_table
    from services.gem_gate import girdle_book_rows

    barrier = threading.Barrier(2)
    results: list[dict] = []
    lock = threading.Lock()

    def worker(actor: str, change_no: str, angle: float):
        barrier.wait()  # 两路同时放行，最大化争抢
        try:
            out = rough_svc.change_girdle(
                "RG-PAD-03", {"target_angle": angle, "change_no": change_no}, actor
            )
            payload = {"actor": actor, "ok": True, "state": out.get("state")}
        except Exception as exc:  # noqa: BLE001 - 争用下需要捕获拒因
            payload = {"actor": actor, "ok": False, "error": str(exc)}
        with lock:
            results.append(payload)

    t1 = threading.Thread(target=worker, args=("工艺员甲", "GC-RACE-1", 41.0))
    t2 = threading.Thread(target=worker, args=("工艺员乙", "GC-RACE-2", 44.0))
    t1.start(); t2.start()
    t1.join(); t2.join()
    return results, len(girdle_book_rows("RG-PAD-03")), count_table("girdle_book")


def test_race_exactly_one_wins(gf_db):
    results, book_rows, total = race_gf_girdle_03(gf_db)
    assert len(results) == 2
    oks = [r for r in results if r["ok"]]
    fails = [r for r in results if not r["ok"]]
    assert len(oks) == 1, f"并发下必须恰好一成一败，实际：{results}"
    assert len(fails) == 1
    # 被拒方必须带占用/单轨拒因，而不是静默
    assert fails[0]["error"]
    # 工艺正式档只落一行（不允许两行工艺档）
    assert book_rows == 1
    assert total == 1


def test_race_ledger_and_audit_consistent(gf_db):
    """同事务双写联查：占用表与工艺档、审计账册对得上，无悬空影子。"""
    results, _, _ = race_gf_girdle_03(gf_db)
    from db import connect
    from services.gem_gate import girdle_view

    view = girdle_view("RG-PAD-03")
    # 已定档集合恰好一条，进行中集合为空（落定即不留影子）
    assert len(view["official"]) == 1
    assert view["in_progress"] == []

    with connect() as conn:
        occ = conn.execute(
            "SELECT COUNT(*) AS c FROM girdle_change_order WHERE rough_no=?",
            ("RG-PAD-03",),
        ).fetchone()["c"]
        book = conn.execute(
            "SELECT COUNT(*) AS c FROM girdle_book WHERE rough_no=?",
            ("RG-PAD-03",),
        ).fetchone()["c"]
        audits = conn.execute(
            "SELECT COUNT(*) AS c FROM audit_trail WHERE entity='girdle_book' AND detail LIKE ?",
            ("%RG-PAD-03%",),
        ).fetchone()["c"]
    # 变更单与工艺档一一对应（单轨），且成功那笔留有审计
    assert occ == 1
    assert book == 1
    assert audits >= 1
    assert any(r["ok"] for r in results)
