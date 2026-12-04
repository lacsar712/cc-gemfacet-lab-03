# -*- coding: utf-8 -*-
"""gf f03 测试隔离：db.DATA_DIR 在导入时即定型，
必须在导入任何后端模块之前把 GEMFACET_DATA 指到每个用例独立的临时目录。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


@pytest.fixture()
def gf_db(tmp_path, monkeypatch):
    data_dir = tmp_path / "gfdata"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("GEMFACET_DATA", str(data_dir))
    # 清掉已缓存的后端模块，使其按新的 GEMFACET_DATA 重新解析 DB_PATH
    for name in list(sys.modules):
        if name == "db" or name.startswith("services") or name in {"seed", "auth", "session_util"}:
            sys.modules.pop(name, None)
    import db  # noqa: E402
    from seed import seed_data  # noqa: E402

    db.ensure_db()
    seed_data()
    return data_dir
