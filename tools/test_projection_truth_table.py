# -*- coding: utf-8 -*-
"""投影真值表单测：对齐/错位 × 字节有/无 × 两种真源，锁定错账与未就绪判定。

不依赖 pytest，直接 assert；任一不符即非零退出。
用法：/workspace/.venv/bin/python tools/test_projection_truth_table.py
"""
from __future__ import annotations
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
TMP = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
os.environ["SPAREMAP_DB"] = TMP

from app.db import db  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402
from app.services import remap as R  # noqa: E402

seed_if_empty()
LBA = 0
# (map_align, has_bytes) -> (期望state, 期望contradict)，按真源分别给
EXPECT = {
    "映射": {
        ("对齐", 1): ("有字节", 0),
        ("对齐", 0): ("未就绪", 1),   # 代次再高对齐，块空就是错账、不得画成功
        ("错位", 1): ("未就绪", 1),   # 块有字节但映射错位，仍按未就绪且红
        ("错位", 0): ("未就绪", 0),
    },
    "块字节": {
        ("对齐", 1): ("有字节", 0),
        ("对齐", 0): ("未就绪", 1),
        ("错位", 1): ("有字节", 1),   # 听块：有字节，但与映射错位打架，红
        ("错位", 0): ("未就绪", 0),
    },
}

fails = []
with db() as conn:
    media = R.media_one(conn)
    mrow = R.map_of(conn, media["id"], LBA)
    block = R.block_at(conn, media["id"], mrow["phys_no"])
    for truth in ("映射", "块字节"):
        R.set_truth(conn, truth)
        for (align, has), (estate, econtra) in EXPECT[truth].items():
            payload = "料" if has else ""
            conn.execute("UPDATE map_rows SET align=? WHERE id=?", (align, mrow["id"]))
            conn.execute("UPDATE blocks SET payload=? WHERE id=?", (payload, block["id"]))
            fresh_map = dict(R.map_of(conn, media["id"], LBA))
            out = R._projection_row(conn, media, fresh_map, truth)
            ok_state = out["state"] == estate
            ok_contra = out["contradict"] == econtra
            ok_bytes = out["has_bytes"] == has
            ok_prefix = out["projection"].startswith(f"[听{truth}]")
            no_loading = "加载中" not in out["projection"]
            no_contradictory_success = not (out["state"] == "有字节" and out["has_bytes"] == 0)
            no_wait_with_success_word = not (out["state"] == "未就绪" and "有字节·有字节" in out["projection"])
            cond = all((ok_state, ok_contra, ok_bytes, ok_prefix, no_loading,
                        no_contradictory_success, no_wait_with_success_word))
            tag = "PASS" if cond else "FAIL"
            print(f"{tag} 真源={truth} 映射={align} 字节={'有' if has else '空'} "
                  f"-> state={out['state']}(期望{estate}) contradict={out['contradict']}(期望{econtra}) | {out['projection']}")
            if not cond:
                fails.append((truth, align, has, out))

for p in (TMP, TMP + "-wal", TMP + "-shm"):
    try: os.remove(p)
    except OSError: pass

if fails:
    print("\n真值表有失败：", fails)
    sys.exit(1)
print("\n投影真值表 8/8 全过：未就绪不与有字节共存，错账不靠加载中原谅。")
