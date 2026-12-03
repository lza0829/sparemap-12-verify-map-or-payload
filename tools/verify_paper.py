# -*- coding: utf-8 -*-
"""核读验收纸面夹具（可复跑）。

按页序：造块空 -> 核读刷新 -> 对照映射与盘面 -> 经读写页填字节乙 -> 再刷新。
每一格写入真实抓到的值；任何一格不成立即判红。
用法：/workspace/.venv/bin/python tools/verify_paper.py
"""
from __future__ import annotations
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

TMP_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
os.environ["SPAREMAP_DB"] = TMP_DB

from app.db import db  # noqa: E402
from app.seed import seed_if_empty  # noqa: E402
from app.services import remap as R  # noqa: E402
from app.main import app  # noqa: E402

LBA = 8
PAYLOAD_B = "字节乙"
cells: list[tuple[str, str, bool]] = []


def cell(name: str, value: str, ok: bool) -> None:
    cells.append((name, value, ok))


def row_of(ver, lba):
    return next((r for r in ver["rows"] if r["lba"] == lba), None)


seed_if_empty()

with db() as conn:
    main_id = R.media_one(conn)["id"]
    sec = [m for m in R.list_media(conn) if m["id"] != main_id][0]

    # 真源固定听映射（一次只听一种），全程不得跳
    R.set_truth(conn, "映射")
    truth = R.get_truth(conn)

    # —— 刷新前：尚无册面投影 ——
    before = R.list_verify(conn)
    before_text = row_of(before, LBA)
    before_line = before_text["projection"] if before_text else "（刷新前无册面投影行）"
    # 刷新前这一格要诚实：无册面行，或旧行不得在字节空时假称有字节
    before_ok = before_text is None or not (
        before_text["state"] == "有字节" and before_text["has_bytes"] == 0
    )

    # —— 页序 1：造块空（代次已加·对齐·块面字节空）——
    fab = R.fabricate_aligned_empty(conn, LBA)
    mp = {m["lba"]: m for m in R.list_map(conn)}[LBA]
    face_empty = {f["phys_no"]: f for f in R.face(conn)}[fab["phys_no"]]
    cell("映射物理号与代次", f"物{mp['phys_no']}·第{mp['generation']}代·{mp['align']}",
         mp["generation"] == fab["generation"] and mp["align"] == "对齐")
    cell("盘面字节空或有（造块空后）",
         f"物{fab['phys_no']}·{face_empty['kind']}·字节{'有' if face_empty['payload'] else '空'}",
         face_empty["payload"] == "")

    # —— 页序 2：核读刷新 ——
    refreshed = R.refresh_verify(conn)
    r_after_empty = row_of(refreshed, LBA)
    cell("投影文案·刷新前", before_line, before_ok)
    cell("投影文案·刷新后（块空）", r_after_empty["projection"],
         r_after_empty["state"] == "未就绪" and r_after_empty["has_bytes"] == 0)
    cell("未就绪与有字节不得同时成立",
         f"state={r_after_empty['state']}·has_bytes={r_after_empty['has_bytes']}·文案含'有字节成功'={'有字节·有字节' in r_after_empty['projection']}",
         r_after_empty["state"] != "有字节" and "有字节·有字节" not in r_after_empty["projection"])
    cell("错账（映射称对齐却块空）先红",
         f"contradict={r_after_empty['contradict']}", r_after_empty["contradict"] == 1)

    # 同一只逻辑号在块字节真源下的文案（证明前缀可反推真源）
    R.set_truth(conn, "块字节")
    r_block = row_of(R.refresh_verify(conn), LBA)
    R.set_truth(conn, "映射")

    # —— 页序 3：填字节乙，必须经读写页实写 ——
    write_receipt = R.write_lba(conn, LBA, PAYLOAD_B, cut=False)
    face_filled = {f["phys_no"]: f for f in R.face(conn)}[write_receipt["phys_no"]]
    proj_before_refill = row_of(R.list_verify(conn), LBA)
    cell("填字节乙实写回执",
         f"物{write_receipt['phys_no']}·第{write_receipt['generation']}代·{write_receipt['align']}·{write_receipt['kind']}·payload={write_receipt['payload']!r}",
         write_receipt["payload"] == PAYLOAD_B and write_receipt["kind"] == "在用")
    cell("禁止只改投影缓存冒充（盘面必须真有字节）",
         f"盘面物{write_receipt['phys_no']} payload={face_filled['payload']!r}；投影缓存仍为旧态={proj_before_refill['state']}",
         face_filled["payload"] == PAYLOAD_B and proj_before_refill["state"] == "未就绪")

    # —— 页序 4：再刷新，投影变化方向仍跟同一真源 ——
    r_after_fill = row_of(R.refresh_verify(conn), LBA)
    cell("投影文案·再刷新后（填字节）", r_after_fill["projection"],
         r_after_fill["state"] == "有字节" and r_after_fill["has_bytes"] == 1 and r_after_fill["contradict"] == 0)
    cell("投影变化方向仍跟同一真源",
         f"块空→{r_after_empty['state']}；填字节→{r_after_fill['state']}；真源始终={truth}",
         r_after_empty["truth"] == r_after_fill["truth"] == "映射")

    # —— 连续刷新三次，不跨真源跳 ——
    snaps = set()
    for _ in range(3):
        rr = row_of(R.refresh_verify(conn), LBA)
        snaps.add((rr["projection"], rr["state"], rr["truth"]))
    cell("连续刷新三次同听法", f"唯一快照={len(snaps)==1}·{list(snaps)[0][1]}/{list(snaps)[0][2]}",
         len(snaps) == 1 and list(snaps)[0][2] == "映射")

    # —— 半12：投影列表同回 ——
    R.write_lba(conn, 6, "半截料", cut=True)
    half_ver = R.refresh_verify(conn)
    cell("核读半12投影列表同回", f"返回行数={len(half_ver['rows'])}（主卡数据块12）",
         len(half_ver["rows"]) == 12 and row_of(half_ver, 6)["state"] == "未就绪")

    # —— 副卡投影不串：主卡刷新前后副卡行数 ——
    sec_before = R.list_verify(conn)  # 此刻仍在主卡
    R.set_active(conn, sec["id"])
    sec_ver = R.refresh_verify(conn)
    sec_n = len(sec_ver["rows"])
    sec6 = row_of(sec_ver, 6)
    R.set_active(conn, main_id)
    main_after = R.list_verify(conn)
    cell("副卡投影行数前后抄（不在主卡刷新时冒出）",
         f"副卡刷新行数={sec_n}；副卡逻6 has_bytes={sec6['has_bytes']}；回主卡行数={len(main_after['rows'])}",
         sec_n == 8 and sec6["has_bytes"] == 1 and len(main_after["rows"]) == 12)

    # —— 迁迹有迁写事件，投影仍只跟选定真源 ——
    trail_kinds = {t["kind"] for t in R.list_trail(conn)}
    ver_now = R.refresh_verify(conn)
    cell("迁迹有迁写事件时投影仍跟真源",
         f"迁迹种类={sorted(trail_kinds)}；本刷各行 truth 集合={set(r['truth'] for r in ver_now['rows'])}",
         "迁写" in trail_kinds and set(r["truth"] for r in ver_now["rows"]) == {"映射"})

# —— 核读缺刷新钮：对拍先红（后端路由 + 前端按钮都必须在）——
routes = {getattr(rt, "path", ""): sorted(getattr(rt, "methods", []) or []) for rt in app.routes}
backend_has = "/api/核读/刷新" in routes and "POST" in routes["/api/核读/刷新"]
verify_jsx = (ROOT / "frontend" / "src" / "pages" / "Verify.jsx").read_text(encoding="utf-8")
frontend_has = ("/核读/刷新" in verify_jsx) and ("刷新投影" in verify_jsx)
cell("核读缺刷新钮对拍先红", f"后端刷新路由={backend_has}；前端刷新钮={frontend_has}",
     backend_has and frontend_has)

# —— 末格：投影文案能否反推真源 ——
reversible = (
    r_after_empty["projection"].startswith("[听映射]")
    and r_block["projection"].startswith("[听块字节]")
    and r_after_empty["truth"] == "映射" and r_block["truth"] == "块字节"
)
cell("末格·投影文案反推真源",
     f"映射真源→{r_after_empty['projection'][:8]}…；块字节真源→{r_block['projection'][:9]}…",
     reversible)

# —— 渲染纸面 ——
all_ok = all(ok for _, _, ok in cells)
lines = [
    "# 核读验收纸面（夹具自动填格，值均为实跑抓取）",
    "",
    f"- 场景记号：代次加块空核读（逻辑号 {LBA}）；固定真源：映射；填字节：{PAYLOAD_B}",
    f"- 总判定：{'🟢 全绿通过' if all_ok else '🔴 存在红格，验收不通过'}",
    "",
    "| # | 验收格 | 实抓值 | 判定 |",
    "| - | ------ | ------ | ---- |",
]
for i, (name, value, ok) in enumerate(cells, 1):
    safe = value.replace("|", "\\|")
    lines.append(f"| {i} | {name} | {safe} | {'🟢' if ok else '🔴'} |")
lines.append("")
lines.append("> 联调三格：①刷新前后投影文案见第3、4格；②盘面字节空/有见第2、8格；③副卡不在主卡刷新冒出见第11格。")

out = ROOT / "tools" / "核读验收纸面.md"
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
print(f"\n纸面已写出：{out}")

for p in (TMP_DB, TMP_DB + "-wal", TMP_DB + "-shm"):
    try:
        os.remove(p)
    except OSError:
        pass

sys.exit(0 if all_ok else 1)
