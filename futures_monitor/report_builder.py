# -*- coding: utf-8 -*-
"""把采集数据整理成「超级详细」的 Markdown 简报 + HTML 邮件正文。"""
from __future__ import annotations

import html
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def fmt(v, suffix="", plus=False):
    if v is None or v == "":
        return "—"
    if isinstance(v, str):
        s = v.strip()
        try:
            v = float(s) if "." in s else int(s)
        except ValueError:
            return s + suffix
    if isinstance(v, float):
        s = f"{v:,.2f}".rstrip("0").rstrip(".")
    elif isinstance(v, int):
        s = f"{v:,}"
    else:
        return str(v) + suffix
    if plus and isinstance(v, (int, float)) and v > 0:
        s = "+" + s
    return s + suffix


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def build_markdown(d: dict) -> str:
    gs = d["glass_soda"]
    lz = gs["longzhong"]
    zc = gs["zhuochuang"]
    g = d["goldman"]
    L = []
    A = L.append

    A(f"# 玻璃·纯碱期货 + 高盛期货席位监控简报")
    A(f"生成时间：{d['generated_at']} ｜ 郑商所交易日：{d['czce_trade_date']} ｜ 持仓交易日：{d['em_trade_date']}")
    A("> 数据来源：郑商所官网、上期所官网、东方财富数据中心、隆众资讯、卓创资讯、新浪财经。"
      "付费源（iFind/Choice、隆众/卓创付费明细、五矿问策/CTRM）未配置账号，不编造数据。")
    if d.get("warnings"):
        A("> ⚠️ 数据告警：" + "；".join(d["warnings"]))
    A("")

    # ============ 一、玻璃纯碱 ============
    A("## 一、玻璃 / 纯碱：库存、销售、产量数据全景")
    A("")
    A("### 1.1 隆众资讯 · 纯碱周度产业数据")
    soda = lz.get("soda", {})
    A(f"- 最新聚焦摘要（{soda.get('url','')}）：{soda.get('summary','未获取到')}")
    m = soda.get("metrics", {})
    if m:
        A("")
        A(md_table(["指标", "数值"], [
            ["纯碱周度产量", fmt(m.get("产量_万吨"), " 万吨")],
            ["产量环比", fmt(m.get("产量环比_pct"), "%", True)],
            ["产能利用率", fmt(m.get("产能利用率"), "%")],
            ["纯碱企业库存", fmt(m.get("企业库存_万吨"), " 万吨")],
            ["轻碱出厂价（华东）", m.get("轻碱出厂价", "—") + " 元/吨" if m.get("轻碱出厂价") else "—"],
            ["重碱出厂价（华东）", fmt(m.get("重碱出厂价"), " 元/吨")],
            ["下游浮法玻璃周产量", fmt(m.get("浮法玻璃产量_万吨"), " 万吨")],
            ["下游光伏玻璃在产产能", fmt(m.get("光伏玻璃在产产能_万吨"), " 万吨")],
        ]))
    A("")
    A("### 1.2 隆众资讯 · 浮法玻璃周度产业数据")
    glass = lz.get("glass", {})
    A(f"- 最新聚焦摘要（{glass.get('url','')}）：{glass.get('summary','未获取到')}")
    gm = glass.get("metrics", {})
    if gm:
        A("")
        A(md_table(["指标", "数值"], [
            ["浮法玻璃日熔量", fmt(gm.get("日熔量_万吨"), " 万吨") + (" / " + fmt(gm.get("日熔量_吨"), " 吨/日") if gm.get("日熔量_吨") else "")],
            ["开工率", fmt(gm.get("开工率"), "%")],
            ["样本企业总库存", fmt(gm.get("样本企业总库存_万重箱"), " 万重箱")],
            ["库存环比", fmt(gm.get("库存环比_万重箱"), " 万重箱", True) + (" / " + fmt(gm.get("库存环比_%"), "%", True) if gm.get("库存环比_%") else "")],
            ["库存天数", fmt(gm.get("库存天数"), " 天")],
            ["深加工订单天数", fmt(gm.get("深加工订单天数"), " 天")],
        ]))
    A("")
    A("### 1.3 卓创资讯 · 交叉对照与口径提醒")
    for key, label in [("soda", "纯碱"), ("glass", "浮法玻璃")]:
        items = zc.get(key, {}).get("latest_titles", [])
        A(f"- **{label}**最新公开条目：")
        for it in items[:6]:
            A(f"  - {it['title']}（{it['url']}）")
    for art in zc.get("public_articles", []):
        A(f"- 公开观点《{art['title']}》：{art['excerpt'][:350]}")
    A("> ⚠️ **口径打架提醒**：隆众与卓创的样本企业和轻碱统计口径不同，尤其轻碱库存方向经常不一致；"
      "两家用同一方向才下结论，背离时以郑商所仓单 + 现货成交验证。卓创日度产销率/重点省份库存明细需订阅账号。")
    A("")
    A("### 1.4 郑商所官方仓单日报（可交割库存）")
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        w = gs["czce_warehouse_receipts"].get(var, {})
        A(f"**{name}{var}**：仓单合计 {fmt(w.get('total_lots'))} 张（每张 {fmt(w.get('tons_per_lot'))} 吨，"
          f"折 {fmt(w.get('total_tons'), ' 吨')}），当日增减 {fmt(w.get('total_chg_lots'), ' 张', True)}"
          f"（{fmt(w.get('chg_tons'), ' 吨', True)}），有效预报 {fmt(w.get('forecast_lots'))} 张。")
        whs = w.get("warehouses", [])
        if whs:
            A(md_table(["仓库编号", "仓库/厂库", "仓单(张)", "当日增减(张)"],
                       [[x["code"], x["name"], fmt(x["lots"]), fmt(x["chg"], "", True)] for x in whs]))
        A("")
    A("### 1.5 郑商所盘面行情（FG / SA 全合约）")
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        qs = gs["czce_quotes"].get(var, [])
        if not qs:
            continue
        A(f"**{name}{var}**（按持仓量排序）：")
        rows = sorted(qs, key=lambda x: x["oi"] or 0, reverse=True)
        A(md_table(["合约", "收盘", "结算", "涨跌1", "成交量(手)", "持仓量(手)", "持仓增减(手)"],
                   [[x["contract"], fmt(x["close"]), fmt(x["settle"]), fmt(x["chg1"], "", True),
                     fmt(x["volume"]), fmt(x["oi"]), fmt(x["oi_chg"], "", True)] for x in rows[:10]]))
        A("")
    A("### 1.6 郑商所前20席位多空持仓（FG / SA）")
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        h = gs["czce_holding"].get(var, {})
        if not h:
            continue
        A(f"**{name}{var}**：前20多单合计 {fmt(h.get('top_long_sum'))} 手，前20空单合计 {fmt(h.get('top_short_sum'))} 手；"
          f"高盛期货(代客) 多头 {fmt((h.get('goldman_long') or {}).get('oi'))} / "
          f"空头 {fmt((h.get('goldman_short') or {}).get('oi'))} 手。")
        A(md_table(["名次", "多头会员", "多单", "多单增减", "空头会员", "空单", "空单增减"],
                   [[i + 1, h["long"][i]["member"], fmt(h["long"][i]["oi"]), fmt(h["long"][i]["chg"], "", True),
                     h["short"][i]["member"], fmt(h["short"][i]["oi"]), fmt(h["short"][i]["chg"], "", True)]
                    for i in range(min(10, len(h.get("long", [])), len(h.get("short", []))))]))
        A("")
    A("### 1.7 主力连续近12日走势")
    for sym, name in [("FG0", "玻璃主力连续"), ("SA0", "纯碱主力连续")]:
        ks = gs["sina_kline"].get(sym, [])
        if ks:
            A(f"**{name}**：最新 {ks[-1]['d']} 收 {fmt(ks[-1]['c'])}，"
              f"近12日区间 {fmt(min(x['l'] for x in ks if x['l']))}~{fmt(max(x['h'] for x in ks if x['h']))}，"
              f"持仓 {fmt(ks[-1]['oi'])}。")
            A(md_table(["日期", "收盘", "结算", "成交量(手)", "持仓量(手)"],
                       [[x["d"], fmt(x["c"]), fmt(x["s"]), fmt(x["v"]), fmt(x["oi"])] for x in ks[-8:]]))
    A("> 注：主力连续换月时持仓/成交会跳变，跨月比较请以同一合约为准。")
    A("")

    # ============ 二、高盛期货 ============
    A("## 二、高盛期货（深圳）全市场持仓变动")
    A(f"> **口径说明**：{g['org_name']}（会员代码 {g['org_code']}）是国内期货经纪公司，"
      "交易所披露的是其**全部客户代客持仓汇总**，并非高盛集团自营头寸或官方观点；"
      "未进入前20榜单的一侧按空值处理，净持仓为东财榜单口径近似值。")
    A("")
    A("### 2.1 四大重点板块总览")
    rows = []
    for cat, v in g["by_category"].items():
        rows.append([cat, v["count"], fmt(v["total_long"]), fmt(v["total_short"]),
                     fmt(v["long_short_diff"], "", True), fmt(v["day_long_chg"], "", True),
                     fmt(v["day_short_chg"], "", True)])
    A(md_table(["板块", "上榜合约数", "多单合计", "空单合计", "多空差", "当日多单增减", "当日空单增减"], rows))
    A("")
    A("### 2.2 近5个交易日总持仓轨迹")
    hist = g["history"]
    A(md_table(["日期", "上榜合约数", "多单合计", "空单合计"],
               [[h["date"], h["contracts"], fmt(h["total_long"]), fmt(h["total_short"])] for h in hist]))
    A("")
    A("### 2.3 当日主要变动 Top 20（按单边最大增减排序）")
    A(md_table(["板块", "品种", "合约", "多头持仓", "多头增减", "空头持仓", "空头增减", "净持仓方向"],
               [[p["category"], p["variety_name"], p["contract"], fmt(p["long"]), fmt(p["long_chg"], "", True),
                 fmt(p["short"]), fmt(p["short_chg"], "", True),
                 fmt((p["net_long"] or 0) - (p["net_short"] or 0), "", True)]
                for p in g["top_changes"][:20]]))
    A("")
    for cat in ["黑色系", "农产品", "白糖", "化工"]:
        items = g["by_category"].get(cat, {}).get("items", [])
        A(f"### 2.4 {cat} · 逐合约明细（{len(items)} 条）")
        if not items:
            A("（当日无上榜记录）")
            continue
        items = sorted(items, key=lambda x: max(abs(x["long_chg"] or 0), abs(x["short_chg"] or 0)), reverse=True)
        A(md_table(["合约", "市场", "多单", "多单增减", "空单", "空头增减", "多空差", "结算价"],
                   [[p["contract"], p["market"], fmt(p["long"]), fmt(p["long_chg"], "", True),
                     fmt(p["short"]), fmt(p["short_chg"], "", True),
                     fmt((p["long"] or 0) - (p["short"] or 0), "", True), fmt(p["settle"])]
                    for p in items]))
        A("")
    A("### 2.5 持仓较大 / 较活跃化工品种（前20席位成交与持仓）")
    chem = sorted(d["active_chemicals"].items(), key=lambda kv: kv[1]["top20_volume"], reverse=True)
    A(md_table(["品种", "主力合约", "前20席位成交量(手)", "前20多单", "前20空单", "结算价"],
               [[f"{v['name']} {k}", v["main_contract"], fmt(v["top20_volume"]),
                 fmt(v["top20_long"]), fmt(v["top20_short"]), fmt(v["settle"])]
                for k, v in chem]))
    A("")

    A("## 三、AI 综合分析要点（供深度研判）")
    A("1. 玻璃/纯碱供需：结合隆众周度产量、企业库存、日熔量/开工率、深加工订单天数与郑商所仓单当日增减，"
      "判断库存拐点与产销强弱；注意隆众与卓创口径分歧，尤其轻碱。")
    A("2. 盘面结构：结合主力合约持仓增减、前20席位多空差、仓单注册/注销方向，识别虚实盘与交割压力。")
    A("3. 高盛席位动向：结合五大交易日连续变化与当日 Top 增减，区分移仓换月、日内调仓与趋势性加减仓；"
      "白糖 SR 空头、黑色系螺纹、化工 PVC/甲醇/玻璃等重点关注。")
    A("4. 风险提示：以上为公开数据整理与辅助分析，不构成投资建议；期货有风险，入市需谨慎。")
    return "\n".join(L)


def html_table(headers, rows, max_rows=None):
    if max_rows:
        rows = rows[:max_rows]
    th = "".join(f"<th style='padding:5px;border:1px solid #dfe3e8;background:#f3f6fa;text-align:left'>{html.escape(str(x))}</th>" for x in headers)
    trs = []
    for r in rows:
        tds = "".join(f"<td style='padding:4px 5px;border:1px solid #e8ecf0'>{html.escape(str(x))}</td>" for x in r)
        trs.append(f"<tr>{tds}</tr>")
    return f"<table style='border-collapse:collapse;font-size:12px;margin:6px 0'>{th}{''.join(trs)}</table>"


def build_html(d: dict, ai_analysis: str = "") -> str:
    gs = d["glass_soda"]
    lz = gs["longzhong"]
    zc = gs["zhuochuang"]
    g = d["goldman"]
    out = []
    A = out.append
    A("<div style='font-family:-apple-system,BlinkMacSystemFont,\"Microsoft YaHei\",Arial,sans-serif;color:#1f2937;max-width:980px;margin:0 auto;font-size:13px;line-height:1.6'>")
    A("<div style='background:#1e3a5f;color:#fff;padding:16px 20px;border-radius:6px'>"
      "<div style='font-size:20px;font-weight:700'>玻璃·纯碱期货 + 高盛期货席位日报</div>"
      f"<div style='opacity:.85;margin-top:6px'>生成 {html.escape(d['generated_at'])} ｜ 郑商所 {html.escape(d['czce_trade_date'])} ｜ 持仓 {html.escape(d['em_trade_date'])}</div>"
      "</div>")
    A("<p style='color:#6b7280;font-size:12px'>来源：郑商所官网、上期所官网、东方财富数据中心、隆众资讯、卓创资讯、新浪财经。"
      "付费源（iFind/Choice/隆众卓创明细/五矿问策）未配置账号，不编造数据。</p>")
    if ai_analysis:
        A("<div style='background:#f0f7ff;border-left:4px solid #2563eb;padding:12px 16px;margin:14px 0;border-radius:4px'>"
          "<div style='font-weight:700;color:#1e40af;margin-bottom:6px'>AI 综合分析与动向研判</div>"
          "<div style='white-space:pre-wrap'>" + html.escape(ai_analysis) + "</div></div>")

    A("<h2 style='font-size:16px;border-bottom:2px solid #1e3a5f;padding-bottom:6px;margin-top:22px'>一、玻璃 / 纯碱：库存 · 销售 · 产量</h2>")
    A("<h3 style='font-size:14px;color:#1e3a5f'>1. 隆众周度产业数据</h3>")
    for key, label in [("soda", "纯碱"), ("glass", "浮法玻璃")]:
        s = lz.get(key, {})
        A(f"<p><b>{label}</b>：<a href='{html.escape(s.get('url',''))}'>{html.escape(s.get('summary','未获取到'))}</a></p>")
        ms = s.get("metrics", {})
        if ms:
            A(html_table(["指标", "数值"], [[k, v] for k, v in ms.items()]))

    A("<h3 style='font-size:14px;color:#1e3a5f'>2. 卓创交叉对照（口径警示）</h3>")
    for key, label in [("soda", "纯碱"), ("glass", "浮法玻璃")]:
        items = zc.get(key, {}).get("latest_titles", [])[:5]
        if items:
            A(f"<p><b>{label}</b>：" + "；".join(f"<a href='{html.escape(i['url'])}'>{html.escape(i['title'])}</a>" for i in items) + "</p>")
    A("<p style='background:#fff7ed;border-left:3px solid #ea580c;padding:8px 12px'>"
      "<b>口径提醒</b>：隆众与卓创样本/轻碱口径常打架，方向不一致时勿单看一家，须结合郑商所仓单与现货成交验证。"
      "卓创明细表需订阅账号。</p>")

    A("<h3 style='font-size:14px;color:#1e3a5f'>3. 郑商所仓单日报（可交割库存）</h3>")
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        w = gs["czce_warehouse_receipts"].get(var, {})
        A(f"<p><b>{name}{var}</b>：仓单 {fmt(w.get('total_lots'))} 张（{fmt(w.get('total_tons'), ' 吨')}），"
          f"当日 {fmt(w.get('total_chg_lots'), ' 张', True)}，有效预报 {fmt(w.get('forecast_lots'))} 张</p>")
        whs = w.get("warehouses", [])
        if whs:
            A(html_table(["仓库编号", "仓库/厂库", "仓单(张)", "当日增减(张)"],
                         [[x["code"], x["name"], fmt(x["lots"]), fmt(x["chg"], "", True)] for x in whs]))

    A("<h3 style='font-size:14px;color:#1e3a5f'>4. 郑商所盘面行情（主力合约）</h3>")
    qrows = []
    for var in ["FG", "SA"]:
        qs = sorted(gs["czce_quotes"].get(var, []), key=lambda x: x["oi"] or 0, reverse=True)[:5]
        qrows += [[x["contract"], fmt(x["close"]), fmt(x["settle"]), fmt(x["chg1"], "", True),
                   fmt(x["volume"]), fmt(x["oi"]), fmt(x["oi_chg"], "", True)] for x in qs]
    A(html_table(["合约", "收盘", "结算", "涨跌1", "成交量(手)", "持仓量(手)", "持仓增减(手)"], qrows))

    A("<h3 style='font-size:14px;color:#1e3a5f'>5. 郑商所前20席位多空（FG / SA）</h3>")
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        h = gs["czce_holding"].get(var, {})
        if h.get("long") and h.get("short"):
            A(f"<p><b>{name}{var}</b>：前20多单 {fmt(h.get('top_long_sum'))} 手 / 前20空单 {fmt(h.get('top_short_sum'))} 手；"
              f"高盛多头 {fmt((h.get('goldman_long') or {}).get('oi'))}，空头 {fmt((h.get('goldman_short') or {}).get('oi'))}</p>")
            A(html_table(["多头会员", "多单", "增减", "空头会员", "空单", "增减"],
                         [[h["long"][i]["member"], fmt(h["long"][i]["oi"]), fmt(h["long"][i]["chg"], "", True),
                           h["short"][i]["member"], fmt(h["short"][i]["oi"]), fmt(h["short"][i]["chg"], "", True)]
                          for i in range(min(8, len(h["long"]), len(h["short"])))]))

    krows = []
    for sym, name in [("FG0", "玻璃主力连续"), ("SA0", "纯碱主力连续")]:
        for x in gs["sina_kline"].get(sym, [])[-6:]:
            krows.append([name, x["d"], fmt(x["c"]), fmt(x["s"]), fmt(x["v"]), fmt(x["oi"])])
    if krows:
        A("<h3 style='font-size:14px;color:#1e3a5f'>6. 主力连续近6日走势</h3>")
        A(html_table(["品种", "日期", "收盘", "结算", "成交量", "持仓量"], krows))

    A("<h2 style='font-size:16px;border-bottom:2px solid #1e3a5f;padding-bottom:6px;margin-top:22px'>二、高盛期货（深圳）持仓主要变动</h2>")
    A("<p style='background:#f3f4f6;padding:8px 12px;font-size:12px'>"
      "口径：国内期货经纪公司代客业务全部客户持仓汇总，非高盛集团自营观点；未上榜一侧为空值，净持仓为榜单口径近似。</p>")
    A(html_table(["板块", "上榜合约", "多单合计", "空单合计", "多空差", "当日多增减", "当日空增减"],
                 [[k, v["count"], fmt(v["total_long"]), fmt(v["total_short"]), fmt(v["long_short_diff"], "", True),
                   fmt(v["day_long_chg"], "", True), fmt(v["day_short_chg"], "", True)]
                  for k, v in g["by_category"].items()]))
    A("<p><b>近5日总持仓轨迹</b></p>")
    A(html_table(["日期", "上榜合约数", "多单合计", "空单合计"],
                 [[h["date"], h["contracts"], fmt(h["total_long"]), fmt(h["total_short"])] for h in g["history"]]))
    A("<p><b>当日主要变动 Top 20</b></p>")
    A(html_table(["板块", "品种", "合约", "多单", "多增减", "空单", "空增减"],
                 [[p["category"], p["variety_name"], p["contract"], fmt(p["long"]), fmt(p["long_chg"], "", True),
                   fmt(p["short"]), fmt(p["short_chg"], "", True)] for p in g["top_changes"][:20]]))
    for cat in ["黑色系", "农产品", "白糖", "化工"]:
        items = sorted(g["by_category"].get(cat, {}).get("items", []),
                       key=lambda x: max(abs(x["long_chg"] or 0), abs(x["short_chg"] or 0)), reverse=True)
        A(f"<h3 style='font-size:14px;color:#1e3a5f'>{cat} 逐合约（{len(items)}）</h3>")
        A(html_table(["合约", "市场", "多单", "多增减", "空单", "空增减", "结算价"],
                     [[p["contract"], p["market"], fmt(p["long"]), fmt(p["long_chg"], "", True),
                       fmt(p["short"]), fmt(p["short_chg"], "", True), fmt(p["settle"])] for p in items]))
    chem = sorted(d["active_chemicals"].items(), key=lambda kv: kv[1]["top20_volume"], reverse=True)
    A("<h3 style='font-size:14px;color:#1e3a5f'>活跃化工品种（前20席位成交/持仓）</h3>")
    A(html_table(["品种", "主力合约", "前20成交(手)", "前20多单", "前20空单", "结算价"],
                 [[f"{v['name']} {k}", v["main_contract"], fmt(v["top20_volume"]),
                   fmt(v["top20_long"]), fmt(v["top20_short"]), fmt(v["settle"])] for k, v in chem]))
    A("<p style='color:#9ca3af;font-size:11px;margin-top:20px;border-top:1px solid #e5e7eb;padding-top:10px'>"
      "本报告基于公开数据自动整理与 AI 辅助分析，仅供参考，不构成任何投资建议。期货有风险，入市需谨慎。</p>")
    A("</div>")
    return "\n".join(out)


def build_compact_html(d: dict, ai_analysis: str = "") -> str:
    """适合直接放进邮件正文的精简版（保留全部核心数据与 AI 分析，体积约 15-25KB）。"""
    gs, lz, zc, g = d["glass_soda"], d["glass_soda"]["longzhong"], d["glass_soda"]["zhuochuang"], d["goldman"]
    o = []
    A = o.append
    A("<div style='font-family:\"Microsoft YaHei\",Arial,sans-serif;color:#1f2937;max-width:900px;font-size:13px;line-height:1.65'>")
    A("<div style='background:#1e3a5f;color:#fff;padding:14px 18px;border-radius:6px'>"
      "<div style='font-size:19px;font-weight:700'>玻璃·纯碱期货 + 高盛期货席位日报</div>"
      f"<div style='opacity:.85;font-size:12px;margin-top:4px'>生成 {html.escape(d['generated_at'])} ｜ 郑商所交易日 {html.escape(d['czce_trade_date'])} ｜ 持仓交易日 {html.escape(d['em_trade_date'])}</div></div>")
    A("<p style='color:#6b7280;font-size:11px'>来源：郑商所官网、上期所官网、东方财富数据中心、隆众资讯、卓创资讯、新浪财经。"
      "付费源（iFind/Choice/隆众卓创明细/五矿问策/CTRM）未配账号，不编造数据。</p>")
    if ai_analysis:
        A("<div style='background:#f0f7ff;border-left:4px solid #2563eb;padding:12px 16px;margin:12px 0'>"
          "<div style='font-weight:700;color:#1e40af;margin-bottom:6px'>AI 综合分析与动向研判</div>"
          "<div style='white-space:pre-wrap'>" + html.escape(ai_analysis) + "</div></div>")

    A("<h3 style='color:#1e3a5f;border-bottom:2px solid #1e3a5f;padding-bottom:4px'>一、玻璃 / 纯碱 库存·销售·产量</h3>")
    key_metrics = ["产量_万吨", "产量环比_pct", "产能利用率", "开工率", "企业库存_万吨",
                   "样本企业总库存_万重箱", "库存环比_万重箱", "库存天数", "日熔量_万吨",
                   "深加工订单天数", "轻碱出厂价", "重碱出厂价"]
    rows = []
    for key, label in [("soda", "纯碱"), ("glass", "浮法玻璃")]:
        for k, v in lz.get(key, {}).get("metrics", {}).items():
            if k in key_metrics:
                rows.append([label, k, v])
    A(html_table(["品种", "隆众指标", "数值"], rows))
    A("<p style='font-size:12px'><b>隆众纯碱摘要</b>：" + html.escape(lz.get("soda", {}).get("summary", "")) + "</p>")
    A("<p style='font-size:12px'><b>隆众玻璃摘要</b>：" + html.escape(lz.get("glass", {}).get("summary", "")) + "</p>")
    A("<p style='font-size:12px'><b>卓创交叉对照</b>：" +
      "；".join(html.escape(x["title"]) for x in (zc.get("soda", {}).get("latest_titles", [])[:2] + zc.get("glass", {}).get("latest_titles", [])[:2])) + "</p>")
    A("<p style='background:#fff7ed;border-left:3px solid #ea580c;padding:6px 10px;font-size:12px'>"
      "⚠️ 隆众/卓创样本与轻碱口径常打架，方向一致才下结论；卓创明细需订阅。</p>")

    wr = []
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        w = gs["czce_warehouse_receipts"].get(var, {})
        wr.append([f"{name}{var}", fmt(w.get("total_lots")) + " 张", fmt(w.get("total_tons"), " 吨"),
                   fmt(w.get("total_chg_lots"), " 张", True), fmt(w.get("forecast_lots")) + " 张"])
    A("<p><b>郑商所官方仓单日报</b></p>")
    A(html_table(["品种", "仓单", "折吨", "当日增减", "有效预报"], wr))
    qr = []
    for var in ["FG", "SA"]:
        for x in sorted(gs["czce_quotes"].get(var, []), key=lambda y: y["oi"] or 0, reverse=True)[:4]:
            qr.append([x["contract"], fmt(x["close"]), fmt(x["settle"]), fmt(x["chg1"], "", True),
                       fmt(x["volume"]), fmt(x["oi"]), fmt(x["oi_chg"], "", True)])
    A("<p><b>主力合约行情</b></p>")
    A(html_table(["合约", "收盘", "结算", "涨跌1", "成交量", "持仓量", "持仓增减"], qr))
    hr = []
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        h = gs["czce_holding"].get(var, {})
        if h.get("long"):
            hr.append([f"{name}{var}", fmt(h.get("top_long_sum")), fmt(h.get("top_short_sum")),
                       fmt((h.get("top_long_sum") or 0) - (h.get("top_short_sum") or 0), "", True),
                       fmt((h.get("goldman_long") or {}).get("oi")), fmt((h.get("goldman_short") or {}).get("oi"))])
    A(html_table(["品种", "前20多单", "前20空单", "多空差", "高盛多单", "高盛空单"], hr))

    A("<h3 style='color:#1e3a5f;border-bottom:2px solid #1e3a5f;padding-bottom:4px'>二、高盛期货（深圳）持仓变动</h3>")
    A("<p style='background:#f3f4f6;padding:6px 10px;font-size:11px'>口径：国内期货经纪公司代客业务全部客户持仓汇总，非高盛集团自营观点；未上榜一侧按空值处理。</p>")
    A(html_table(["板块", "上榜合约", "多单合计", "空单合计", "多空差", "当日多增减", "当日空增减"],
                 [[k, v["count"], fmt(v["total_long"]), fmt(v["total_short"]), fmt(v["long_short_diff"], "", True),
                   fmt(v["day_long_chg"], "", True), fmt(v["day_short_chg"], "", True)]
                  for k, v in g["by_category"].items()]))
    A("<p><b>近5日总持仓轨迹</b></p>")
    A(html_table(["日期", "上榜合约", "多单合计", "空单合计"],
                 [[h["date"], h["contracts"], fmt(h["total_long"]), fmt(h["total_short"])] for h in g["history"]]))
    A("<p><b>当日主要变动 Top 20</b></p>")
    A(html_table(["板块", "合约", "多单", "多增减", "空单", "空增减"],
                 [[p["category"], p["contract"], fmt(p["long"]), fmt(p["long_chg"], "", True),
                   fmt(p["short"]), fmt(p["short_chg"], "", True)] for p in g["top_changes"][:12]]))
    chem = sorted(d["active_chemicals"].items(), key=lambda kv: kv[1]["top20_volume"], reverse=True)[:10]
    A("<p><b>活跃化工品种 Top10（前20席位成交）</b></p>")
    A(html_table(["品种", "主力合约", "前20成交(手)", "前20多单", "前20空单", "结算价"],
                 [[f"{v['name']} {k}", v["main_contract"], fmt(v["top20_volume"]),
                   fmt(v["top20_long"]), fmt(v["top20_short"]), fmt(v["settle"])] for k, v in chem]))
    A("<p style='color:#9ca3af;font-size:11px;border-top:1px solid #e5e7eb;padding-top:8px'>"
      "完整分板块逐合约明细、分仓库仓单、全合约行情见本地完整版 HTML/Markdown 报告。本内容仅供参考，不构成投资建议。</p>")
    A("</div>")
    return "\n".join(o)


def build_files(data: dict, ai_analysis: str = "", prefix: str = ""):
    out = BASE / "reports"
    out.mkdir(exist_ok=True)
    suffix = prefix or data["generated_at"].replace(":", "").replace(" ", "_")
    md = build_markdown(data)
    ht = build_html(data, ai_analysis)
    p_md = out / f"brief_{suffix}.md"
    p_html = out / f"brief_{suffix}.html"
    p_md.write_text(md, encoding="utf-8")
    p_html.write_text(ht, encoding="utf-8")
    return p_md, p_html


if __name__ == "__main__":
    import sys
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else max((BASE / "reports").glob("data_*.json"), key=lambda p: p.stat().st_mtime)
    data = json.loads(src.read_text(encoding="utf-8"))
    ai = ""
    if len(sys.argv) > 2 and sys.argv[2] == "--ai":
        ai = sys.stdin.read()
    p = build_files(data, ai)
    print("BUILT", p)
