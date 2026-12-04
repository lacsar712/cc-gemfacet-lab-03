# -*- coding: utf-8 -*-
"""gf f03 · m2 · 工艺对账灯：粗磨中不得误标成「可改腰棱」绿（红测先行）。

失败测乙：策略灯把粗磨中误标成可改腰棱绿即红。
policy 负责语义判定（可改/不可改 + 灯色），gem_gate 负责按库里真实状态旁证亮灯；
两处都必须把「粗磨中」判为禁改，只有「粗磨完工」才给绿灯。
"""
from __future__ import annotations


def _rough(gf_db, status: str):
    from services import rough_svc
    rough_svc.create_item(
        {
            "rough_no": "RG-PAD-03",
            "stone_no": "ST-祖母19",
            "plan_no": "PL-祖母-D",
            "grit": 320.0,
            "status": status,
            "note": "策略灯基准",
        },
        "tester",
    )
    return rough_svc


def test_policy_lamp_red_while_in_progress(gf_db):
    """policy 语义层：粗磨中 → 禁改，灯不得为绿。"""
    from services.policy import girdle_change_lamp

    lamp = girdle_change_lamp("粗磨中")
    assert lamp["editable"] is False
    assert lamp["color"] != "green"
    assert lamp["color"] == "red"
    assert any("粗磨中" in r for r in lamp["reasons"])


def test_policy_lamp_green_only_when_completed(gf_db):
    """只有粗磨完工才给可改绿灯。"""
    from services.policy import girdle_change_lamp

    done = girdle_change_lamp("粗磨完工")
    assert done["editable"] is True
    assert done["color"] == "green"

    waiting = girdle_change_lamp("待开磨")
    assert waiting["editable"] is False
    assert waiting["color"] != "green"


def test_gem_gate_lamp_matches_real_rough_status(gf_db):
    """gem_gate 旁证锁：按库内 RG-PAD-03 真实状态亮灯，粗磨中必须红灯。"""
    rough_svc = _rough(gf_db, "粗磨中")
    from services.gem_gate import girdle_gate_lamp

    lamp = girdle_gate_lamp("RG-PAD-03")
    assert lamp["rough_no"] == "RG-PAD-03"
    assert lamp["editable"] is False
    assert lamp["color"] != "green"
    assert lamp["status"] == "粗磨中"

    # 完工后旁证灯才转绿
    item = rough_svc.get_item_by_no("RG-PAD-03")
    rough_svc.update_status(item["id"], "粗磨完工", "tester")
    lamp2 = girdle_gate_lamp("RG-PAD-03")
    assert lamp2["editable"] is True
    assert lamp2["color"] == "green"


def test_girdle_view_carries_lamp_and_no_dual_overlay(gf_db):
    """腰棱读集合拆开进行中与已定档，详情不得叠两套；视图带对账灯。"""
    _rough(gf_db, "粗磨中")
    from services.gem_gate import girdle_view

    view = girdle_view("RG-PAD-03")
    assert view["lamp"]["color"] != "green"
    assert isinstance(view["in_progress"], list)
    assert isinstance(view["official"], list)
    # 两套集合互不重叠（同一条变更不得同时出现在两处）
    ids_a = {r["change_no"] for r in view["in_progress"]}
    ids_b = {r["change_no"] for r in view["official"]}
    assert ids_a.isdisjoint(ids_b)
