# -*- coding: utf-8 -*-
"""gf f03 · m1 · 粗磨进行中禁改目标腰棱角（红测先行）。

复现「进行中偷改腰棱」：RG-PAD-03 仍处粗磨中时，任何目标腰棱角变更
都必须被拒回；不得在工艺正式档（girdle_book）落新增行；粗磨状态不得被带走；
同一粗磨号的变更单轨（进行中只允许一条未决单，且同号不得重复建行）。
"""
from __future__ import annotations

import pytest


def _make_in_progress(gf_db):
    from services import rough_svc
    rough_svc.create_item(
        {
            "rough_no": "RG-PAD-03",
            "stone_no": "ST-祖母19",
            "plan_no": "PL-祖母-D",
            "grit": 320.0,
            "status": "粗磨中",
            "note": "RG-PAD-03 粗磨中基准",
        },
        "tester",
    )
    return rough_svc


def test_inprogress_girdle_change_is_rejected(gf_db):
    """失败测甲：粗磨中仍写入腰棱变更即红。"""
    rough_svc = _make_in_progress(gf_db)
    from db import count_table

    before = count_table("girdle_book")
    with pytest.raises(PermissionError):
        rough_svc.change_girdle(
            "RG-PAD-03", {"target_angle": 41.5, "change_no": "GC-PAD-03-1"}, "工艺员甲"
        )
    # 拒回后工艺档不涨
    assert count_table("girdle_book") == before


def test_inprogress_status_untouched_and_reason_returned(gf_db):
    """拒因贴在粗磨条，且粗磨仍是「粗磨中」。"""
    rough_svc = _make_in_progress(gf_db)
    from services.gem_gate import girdle_view

    with pytest.raises(PermissionError) as exc:
        rough_svc.change_girdle(
            "RG-PAD-03", {"target_angle": 41.5, "change_no": "GC-PAD-03-2"}, "工艺员甲"
        )
    assert "粗磨中" in str(exc.value)
    rough = rough_svc.get_item_by_no("RG-PAD-03")
    assert rough["status"] == "粗磨中"
    # 拒因贴在粗磨条（联读视图按粗磨号给出拒因）
    view = girdle_view("RG-PAD-03")
    assert view["rough_no"] == "RG-PAD-03"
    assert any("粗磨中" in r for r in view["reject_reasons"])


def test_completed_change_writes_one_official_row(gf_db):
    """粗磨完工后改腰棱才放行，且同号变更单轨：只落一行工艺正式档。"""
    rough_svc = _make_in_progress(gf_db)
    item = rough_svc.get_item_by_no("RG-PAD-03")
    rough_svc.update_status(item["id"], "粗磨完工", "tester")

    out = rough_svc.change_girdle(
        "RG-PAD-03", {"target_angle": 42.0, "change_no": "GC-PAD-03-OK"}, "工艺员甲"
    )
    assert out["state"] == "已定档"
    assert float(out["target_angle"]) == 42.0

    from services.gem_gate import girdle_book_rows
    rows = girdle_book_rows("RG-PAD-03")
    assert len(rows) == 1
    assert rows[0]["change_no"] == "GC-PAD-03-OK"

    # 同号变更单再提必须被挡，禁止第二行工艺档
    with pytest.raises(ValueError):
        rough_svc.change_girdle(
            "RG-PAD-03", {"target_angle": 43.0, "change_no": "GC-PAD-03-OK"}, "工艺员乙"
        )
    from db import count_table
    assert count_table("girdle_book") == 1


def test_rejected_change_leaves_no_pending_shadow(gf_db):
    """被拒的进行中变更不得留下进行中影子单。"""
    rough_svc = _make_in_progress(gf_db)
    from services.gem_gate import girdle_view

    with pytest.raises(PermissionError):
        rough_svc.change_girdle(
            "RG-PAD-03", {"target_angle": 40.0, "change_no": "GC-SHADOW-1"}, "工艺员甲"
        )
    view = girdle_view("RG-PAD-03")
    assert view["in_progress"] == []
    assert view["official"] == []
