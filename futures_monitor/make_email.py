# -*- coding: utf-8 -*-
"""生成精简核心版邮件正文（Markdown + HTML）。

只保留最关键的一屏数据：玻璃/纯碱核心指标、仓单与主力、高盛席位变动、3条研判要点。
完整明细仍由 report_builder 生成到本地报告，不再塞进邮件。
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import report_builder as rb

BASE = Path(__file__).resolve().parent


def make_md(d: dict, ai: str = "") -> str:
    gs = d["glass_soda"]
    lz = gs["longzhong"]
    g = d["goldman"]
    sm_m = (lz.get("soda", {}) or {}).get("metrics", {}) or {}
    gm_m = (lz.get("glass", {}) or {}).get("metrics", {}) or {}
    hist = sorted(g.get("history", []), key=lambda x: x.get("date", ""))
    L = []
    A = L.append

    A("# 玻璃·纯碱 + 高盛席位核心数据")
    A(f"{d['czce_trade_date']} 收盘 ｜ 持仓日 {d['em_trade_date']} ｜ 生成 {d['generated_at']}")
    A("")

    s_chg = sm_m.get("库存环比_万吨")
    g_chg = gm_m.get("库存环比_万重箱")

    def as_f(x):
        try:
            return float(str(x).replace("+", ""))
        except (TypeError, ValueError):
            return None

    s_c, g_c = as_f(s_chg), as_f(g_chg)
    if s_c is not None and g_c is not None and s_c > 0 and g_c < 0:
        head = "玻璃强于纯碱：玻璃去库延续、仓单极低；纯碱减产但库存反增。"
    elif s_c is not None and g_c is not None and s_c < 0 and g_c < 0:
        head = "双品种去库，库存压力均边际缓解。"
    else:
        head = "玻璃/纯碱基本面分化，以库存方向与仓单验证为准。"
    A(f"**一句话**：{head}")
    A("")

    A("## 玻璃 / 纯碱")
    A(rb.md_table(
        ["指标", "纯碱 SA", "浮法玻璃 FG"],
        [
            ["产量/供应",
             f"{rb.fmt(sm_m.get('产量_万吨'), ' 万吨')}（环比 {rb.fmt(sm_m.get('产量环比_pct'), '%', True)}）",
             f"日熔 {rb.fmt(gm_m.get('日熔量_万吨'), ' 万吨')}、开工 {rb.fmt(gm_m.get('开工率'), '%')}"],
            ["库存",
             f"{rb.fmt(sm_m.get('企业库存_万吨'), ' 万吨')}（{rb.fmt(sm_m.get('库存环比_万吨'), ' 万吨', True)}）",
             f"{rb.fmt(gm_m.get('样本企业总库存_万重箱'), ' 万重箱')}（{rb.fmt(gm_m.get('库存环比_万重箱'), ' 万重箱', True)}）"],
            ["销售/价格",
             f"轻碱 {sm_m.get('轻碱出厂价') or '—'}、重碱 {sm_m.get('重碱出厂价') or '—'} 元/吨",
             f"订单 {rb.fmt(gm_m.get('深加工订单天数'), ' 天')}、库存天数 {rb.fmt(gm_m.get('库存天数'), ' 天')}"],
        ]))

    wh_rows = []
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        w = gs["czce_warehouse_receipts"].get(var, {}) or {}
        wh_rows.append([name + var, rb.fmt(w.get("total_lots")) + " 张",
                        rb.fmt(w.get("total_chg_lots"), " 张", True),
                        rb.fmt(w.get("total_tons"), " 吨")])
    A("**仓单**")
    A(rb.md_table(["品种", "仓单", "当日", "折吨"], wh_rows))

    q_rows = []
    for var in ["FG", "SA"]:
        qs = sorted(gs["czce_quotes"].get(var, []), key=lambda x: x.get("oi") or 0, reverse=True)
        if qs:
            q = qs[0]
            q_rows.append([q["contract"], rb.fmt(q["close"]), rb.fmt(q["chg1"], "", True),
                           rb.fmt(q["oi"]), rb.fmt(q["oi_chg"], "", True)])
    A("**主力合约**")
    A(rb.md_table(["合约", "收盘", "涨跌1", "持仓", "持仓增减"], q_rows))

    h_rows = []
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        h = gs["czce_holding"].get(var, {}) or {}
        if h.get("long"):
            diff = (h.get("top_long_sum") or 0) - (h.get("top_short_sum") or 0)
            h_rows.append([name + var, rb.fmt(h.get("top_long_sum")), rb.fmt(h.get("top_short_sum")),
                           rb.fmt(diff, "", True)])
    A("**前20席位**")
    A(rb.md_table(["品种", "多单", "空单", "多空差"], h_rows))
    A("")

    A("## 高盛期货(深圳)席位")
    A("> 代客全部客户持仓汇总，非高盛集团自营观点。")
    A(rb.md_table(
        ["板块", "多单", "空单", "当日多", "当日空"],
        [[k, rb.fmt(v.get("total_long")), rb.fmt(v.get("total_short")),
          rb.fmt(v.get("day_long_chg"), "", True), rb.fmt(v.get("day_short_chg"), "", True)]
         for k, v in g.get("by_category", {}).items()]))
    if hist:
        n0 = hist[0]["total_long"] - hist[0]["total_short"]
        n1 = hist[-1]["total_long"] - hist[-1]["total_short"]
        A(f"**近{len(hist)}日净差**：{rb.fmt(n0, '', True)} → {rb.fmt(n1, '', True)}（"
          + ("边际偏多" if n1 > n0 else "边际偏空" if n1 < n0 else "持平") + "）")

    tc = []
    for x in g.get("top_changes", [])[:5]:
        parts = []
        if x.get("short_chg"):
            parts.append(f"空{rb.fmt(x['short_chg'], '', True)}")
        if x.get("long_chg"):
            parts.append(f"多{rb.fmt(x['long_chg'], '', True)}")
        if parts:
            tc.append(f"{x['contract']} " + "/".join(parts))
    if tc:
        A("**Top5 变动**：" + "｜".join(tc))
    A("")

    A("## 研判要点")
    pts = []
    if s_c is not None and s_c > 0:
        pts.append(f"纯碱库存反增 {rb.fmt(sm_m.get('库存环比_万吨'), ' 万吨')}，减产未换来去库，短期偏僵持。")
    elif s_c is not None:
        pts.append("纯碱库存边际去化，关注去库持续性。")
    if g_c is not None and g_c < 0:
        pts.append(f"玻璃库存继续去化（{rb.fmt(gm_m.get('库存环比_万重箱'), ' 万重箱')}），仓单极低，供给收缩更彻底。")
    acts = []
    for x in g.get("top_changes", [])[:3]:
        if (x.get("short_chg") or 0) > 1000:
            acts.append(f"{x['contract']} 空头加 {rb.fmt(x['short_chg'], '', True)}")
        elif (x.get("short_chg") or 0) < -1000:
            acts.append(f"{x['contract']} 空头减 {rb.fmt(x['short_chg'], '', True)}")
        elif (x.get("long_chg") or 0) > 1000:
            acts.append(f"{x['contract']} 多头加 {rb.fmt(x['long_chg'], '', True)}")
        elif (x.get("long_chg") or 0) < -1000:
            acts.append(f"{x['contract']} 多头减 {rb.fmt(x['long_chg'], '', True)}")
    if acts:
        pts.append("席位主要动作：" + "；".join(acts) + "。")
    for i, t in enumerate(pts[:3], 1):
        A(f"{i}. {t}")
    if not pts:
        A("今日无显著异常信号，以上述数据为准。")
    A("")
    A("> 口径：隆众/卓创样本与统计日不同，方向一致才下结论；数据来自公开源，不构成投资建议。")
    A("> 完整明细（全合约、分仓库、逐席位）见本地/云端报告存档。")
    return "\n".join(L)


def make_html(md: str) -> str:
    """Markdown → 简洁 HTML（邮件正文）"""
    css = (
        "body{font-family:'Microsoft YaHei',Arial,sans-serif;line-height:1.75;"
        "color:#24292f;max-width:720px;margin:0 auto;padding:18px}"
        "h1{font-size:20px;border-bottom:2px solid #1e3a5f;padding-bottom:8px}"
        "h2{font-size:16px;color:#1e3a5f;margin:22px 0 8px;border-left:3px solid #1e3a5f;padding-left:8px}"
        "p,li{font-size:13px;margin:6px 0}"
        "table{border-collapse:collapse;width:100%;margin:8px 0;font-size:12px}"
        "th{background:#f3f6fa;padding:6px 8px;border:1px solid #dfe3e8;text-align:left;white-space:nowrap}"
        "td{padding:5px 8px;border:1px solid #e8ecf0;white-space:nowrap}"
        "blockquote{background:#f8f9fb;border-left:3px solid #c9d2dc;margin:10px 0;padding:8px 12px;"
        "color:#57606a;font-size:12px}"
        "strong{color:#1e3a5f}"
    )

    def esc(t):
        return html.escape(t)

    out = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{css}</style></head><body>"]
    in_table = False
    for raw in md.splitlines():
        s = raw.strip()
        if not s:
            if in_table:
                out.append("</table>")
                in_table = False
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r"-+", c) for c in cells):
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                out.append("<tr>" + "".join(f"<th>{esc(c)}</th>" for c in cells) + "</tr>")
            else:
                out.append("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if s.startswith("### "):
            out.append(f"<h3>{esc(s[4:])}</h3>")
        elif s.startswith("## "):
            out.append(f"<h2>{esc(s[3:])}</h2>")
        elif s.startswith("# "):
            out.append(f"<h1>{esc(s[2:])}</h1>")
        elif s.startswith("> "):
            out.append(f"<blockquote>{esc(s[2:])}</blockquote>")
        elif re.match(r"^\d+\.\s", s):
            body = re.sub(r"^\d+\.\s", "", s)
            out.append(f"<li>{esc(body)}</li>")
        else:
            out.append(f"<p>{esc(s)}</p>")
    if in_table:
        out.append("</table>")
    out.append("</body></html>")
    return "".join(out)


if __name__ == "__main__":
    import glob
    import json
    import os
    files = glob.glob(str(BASE / "reports" / "data_*.json"))
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(max(files, key=os.path.getmtime))
    d = json.loads(src.read_text(encoding="utf-8"))
    md = make_md(d, "")
    out = BASE / "reports" / "email_core.md"
    out.write_text(md, encoding="utf-8")
    print("WROTE", out, "chars", len(md))
    print(md[:2500])
