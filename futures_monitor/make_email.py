# -*- coding: utf-8 -*-
"""生成适合邮件正文的 Markdown / HTML 精简版（含完整 AI 分析）。"""
import glob
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import report_builder as rb

BASE = Path(__file__).resolve().parent


def make_md(d, ai):
    gs, lz, zc, g = d["glass_soda"], d["glass_soda"]["longzhong"], d["glass_soda"]["zhuochuang"], d["goldman"]
    L = []
    A = L.append
    A("# 玻璃·纯碱期货 + 高盛期货席位日报")
    A(f"生成 {d['generated_at']} ｜ 郑商所交易日 {d['czce_trade_date']} ｜ 持仓交易日 {d['em_trade_date']}")
    A("来源：郑商所官网、上期所官网、东财数据中心、隆众资讯、卓创资讯、新浪财经。付费源未配账号，不编造数据。")
    A("")
    A("## AI 综合分析与动向研判")
    A(ai)
    A("")
    A("## 一、玻璃 / 纯碱核心数据")
    for k, label in [("soda", "纯碱"), ("glass", "浮法玻璃")]:
        s = lz.get(k, {})
        A(f"**{label}隆众摘要**：{s.get('summary','')}")
        A(rb.md_table(["指标", "数值"], [[kk, vv] for kk, vv in s.get("metrics", {}).items()]))
    A("**卓创交叉对照**：" + "；".join(
        x["title"] for x in (zc.get("soda", {}).get("latest_titles", [])[:2] + zc.get("glass", {}).get("latest_titles", [])[:2])))
    A("> 口径提醒：隆众/卓创样本与轻碱口径常打架，方向一致才下结论；卓创明细需订阅。")
    A("")
    A("**郑商所仓单日报**")
    A(rb.md_table(["品种", "仓单", "折吨", "当日增减", "有效预报"],
                  [[name + var, rb.fmt(w.get("total_lots")) + "张", rb.fmt(w.get("total_tons"), "吨"),
                    rb.fmt(w.get("total_chg_lots"), "张", True), rb.fmt(w.get("forecast_lots")) + "张"]
                   for var, name in [("FG", "玻璃"), ("SA", "纯碱")]
                   for w in [gs["czce_warehouse_receipts"].get(var, {})]]))
    A("**主力合约行情**")
    qr = []
    for var in ["FG", "SA"]:
        for x in sorted(gs["czce_quotes"].get(var, []), key=lambda y: y["oi"] or 0, reverse=True)[:3]:
            qr.append([x["contract"], rb.fmt(x["close"]), rb.fmt(x["settle"]), rb.fmt(x["chg1"], "", True),
                       rb.fmt(x["volume"]), rb.fmt(x["oi"]), rb.fmt(x["oi_chg"], "", True)])
    A(rb.md_table(["合约", "收盘", "结算", "涨跌1", "成交量", "持仓量", "持仓增减"], qr))
    A("**前20席位多空**")
    hr = []
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        h = gs["czce_holding"].get(var, {})
        if h.get("long"):
            hr.append([name + var, rb.fmt(h.get("top_long_sum")), rb.fmt(h.get("top_short_sum")),
                       rb.fmt((h.get("top_long_sum") or 0) - (h.get("top_short_sum") or 0), "", True),
                       rb.fmt((h.get("goldman_long") or {}).get("oi")), rb.fmt((h.get("goldman_short") or {}).get("oi"))])
    A(rb.md_table(["品种", "前20多单", "前20空单", "多空差", "高盛多单", "高盛空单"], hr))
    A("")
    A("## 二、高盛期货（深圳）持仓变动")
    A("> 口径：国内期货经纪公司代客业务全部客户持仓汇总，非高盛集团自营观点；未上榜一侧为空值。")
    A(rb.md_table(["板块", "上榜合约", "多单合计", "空单合计", "多空差", "当日多增减", "当日空增减"],
                  [[k, v["count"], rb.fmt(v["total_long"]), rb.fmt(v["total_short"]),
                    rb.fmt(v["long_short_diff"], "", True), rb.fmt(v["day_long_chg"], "", True),
                    rb.fmt(v["day_short_chg"], "", True)] for k, v in g["by_category"].items()]))
    A("**近5日总持仓轨迹**")
    A(rb.md_table(["日期", "上榜合约", "多单合计", "空单合计"],
                  [[h["date"], h["contracts"], rb.fmt(h["total_long"]), rb.fmt(h["total_short"])] for h in g["history"]]))
    A("**当日主要变动 Top 15**")
    A(rb.md_table(["板块", "合约", "多单", "多增减", "空单", "空增减"],
                  [[x["category"], x["contract"], rb.fmt(x["long"]), rb.fmt(x["long_chg"], "", True),
                    rb.fmt(x["short"]), rb.fmt(x["short_chg"], "", True)] for x in g["top_changes"][:15]]))
    A("**活跃化工品种 Top10（前20席位成交）**")
    chem = sorted(d["active_chemicals"].items(), key=lambda kv: kv[1]["top20_volume"], reverse=True)[:10]
    A(rb.md_table(["品种", "主力合约", "前20成交", "前20多单", "前20空单", "结算价"],
                  [[v["name"] + " " + k, v["main_contract"], rb.fmt(v["top20_volume"]),
                    rb.fmt(v["top20_long"]), rb.fmt(v["top20_short"]), rb.fmt(v["settle"])] for k, v in chem]))
    A("")
    A("> 完整版（分板块逐合约明细、分仓库仓单、全合约行情）见本地报告。内容仅供参考，不构成投资建议。")
    return "\n".join(L)


if __name__ == "__main__":
    files = glob.glob(str(BASE / "reports" / "data_*.json"))
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(max(files, key=os.path.getmtime))
    d = json.loads(src.read_text(encoding="utf-8"))
    ai = (BASE / "ai_analysis.txt").read_text(encoding="utf-8") if (BASE / "ai_analysis.txt").exists() else ""
    txt = make_md(d, ai)
    out = BASE / "reports" / "email_compact.md"
    out.write_text(txt, encoding="utf-8")
    print("WROTE", out, "bytes", len(txt.encode("utf-8")), "chars", len(txt),
          "maxline", max(len(x) for x in txt.splitlines()))
