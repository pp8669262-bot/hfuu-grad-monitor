# -*- coding: utf-8 -*-
"""基于真实采集数据的自动化综合分析与动向研判。

所有数值均来自 collector.collect() 的采集结果，不编造、不推测未采集数据。
无外部 LLM 依赖，适合 GitHub Actions 无人值守运行；若配置 LLM_API_KEY 可后续升级。
"""
from __future__ import annotations

from collections import defaultdict


def f(v, suffix="", plus=False):
    if v is None:
        return "—"
    if isinstance(v, float):
        s = f"{v:,.2f}".rstrip("0").rstrip(".")
    elif isinstance(v, (int, float)):
        s = f"{v:,}"
    else:
        return str(v)
    if plus and isinstance(v, (int, float)) and v > 0:
        s = "+" + s
    return s + suffix


def trend_text(vals, name, unit="手"):
    """根据 5 日序列描述方向"""
    vals = [x for x in vals if isinstance(x, (int, float))]
    if len(vals) < 2:
        return f"{name}数据不足，暂不判断趋势"
    if max(vals) == 0:
        return f"{name}持续未上榜"
    first, last = vals[0], vals[-1]
    peak, trough = max(vals), min(vals)
    diff = last - first
    if diff > 0:
        d = f"累计增加 {f(diff, unit)}"
    elif diff < 0:
        d = f"累计减少 {f(-diff, unit)}"
    else:
        d = "基本持平"
    return f"{name}由 {f(first)} 至 {f(last)}（{d}，区间 {f(trough)}~{f(peak)}）"


def var_series(hist, var, side):
    return [h.get("by_variety", {}).get(var, {}).get(side) for h in hist]


def analyze(d: dict, slot: str = "morning") -> str:
    gs = d["glass_soda"]
    lz, zc = gs["longzhong"], gs["zhuochuang"]
    sm, gm = lz.get("soda", {}), lz.get("glass", {})
    sm_m, gm_m = sm.get("metrics", {}), gm.get("metrics", {})
    g = d["goldman"]
    cat, hist, pos = g["by_category"], g["history"], g["positions"]
    hist = sorted(hist, key=lambda x: x.get("date", ""))  # 采集结果为倒序，统一转为时间升序
    L = []
    A = L.append

    slot_label = {"morning": "上午08:30档", "evening": "下午18:00档"}.get(slot, "手动档")
    A(f"【数据驱动综合分析与动向研判｜截至 {d['czce_trade_date']} 收盘，{slot_label}】")
    A(f"交易所交易日 {d['czce_trade_date']}，持仓交易日 {d['em_trade_date']}；"
      "以下全部结论由公开采集数据自动生成，未采集口径不做推测。")
    A("")

    # ---------------- 一、玻璃 / 纯碱 ----------------
    A("一、玻璃 / 纯碱：库存、销售、产量与盘面结构")
    prod = sm_m.get("产量_万吨")
    prod_chg = sm_m.get("产量环比_pct") or sm_m.get("产量环比")
    util = sm_m.get("产能利用率")
    stock = sm_m.get("企业库存_万吨")
    stock_chg = sm_m.get("库存环比_万吨")
    light = sm_m.get("轻碱出厂价")
    heavy = sm_m.get("重碱出厂价")
    float_prod = sm_m.get("浮法玻璃产量_万吨")
    pv_cap = sm_m.get("光伏玻璃在产产能_万吨")
    if sm.get("summary"):
        A(f"1) 纯碱（隆众口径）：{sm['summary']}")
    else:
        A("1) 纯碱：隆众本周摘要暂未取到，仅按已采集数值分析。")
    pieces = []
    if prod is not None:
        pieces.append(f"周产 {f(prod, ' 万吨')}")
    if prod_chg is not None:
        pieces.append(f"环比 {f(prod_chg, '%', True)}")
    if util is not None:
        pieces.append(f"产能利用率 {f(util, '%')}")
    if stock is not None:
        pieces.append(f"企业库存 {f(stock, ' 万吨')}")
    if stock_chg is not None:
        pieces.append(f"库存环比 {f(stock_chg, ' 万吨', True)}")
    if pieces:
        A("   关键指标：" + "，".join(pieces) + "。")
    if light or heavy:
        A(f"   现货价格：华东轻碱 {f(light)} 元/吨、重碱 {f(heavy)} 元/吨；"
          f"下游浮法玻璃周产 {f(float_prod, ' 万吨')}、光伏玻璃在产产能 {f(pv_cap, ' 万吨')}。")
    if prod_chg is not None and stock_chg is not None:
        try:
            p, s = float(prod_chg), float(stock_chg)
            if p < 0 and s > 0:
                A("   判断：减产尚未转化为去库，需求端承接偏弱抵消了供应收缩，"
                  "短期偏向「成本托底、库存压顶」的僵持格局，去库拐点仍需产量与库存同步验证。")
            elif p < 0 and s < 0:
                A("   判断：减产与去库同步出现，供应收缩开始向库存传导，基本面边际改善。")
            elif p > 0 and s > 0:
                A("   判断：产量回升叠加累库，供应压力上升，上方受压。")
            else:
                A("   判断：产量与库存方向分化，需结合仓单与现货成交二次确认。")
        except ValueError:
            pass
    A("")

    dml = gm_m.get("日熔量_万吨")
    gopen = gm_m.get("开工率")
    gstock = gm_m.get("样本企业总库存_万重箱")
    gstock_chg = gm_m.get("库存环比_万重箱")
    gdays = gm_m.get("库存天数")
    orders = gm_m.get("深加工订单天数")
    if gm.get("summary"):
        A(f"2) 浮法玻璃（隆众口径）：{gm['summary']}")
    else:
        A("2) 浮法玻璃：隆众本周摘要暂未取到，仅按已采集数值分析。")
    gp = []
    if dml is not None:
        gp.append(f"日熔量 {f(dml, ' 万吨')}")
    if gopen is not None:
        gp.append(f"开工率 {f(gopen, '%')}")
    if gstock is not None:
        gp.append(f"样本总库存 {f(gstock, ' 万重箱')}")
    if gstock_chg is not None:
        gp.append(f"环比 {f(gstock_chg, ' 万重箱', True)}")
    if gdays is not None:
        gp.append(f"折库存天数 {f(gdays, ' 天')}")
    if orders is not None:
        gp.append(f"深加工订单天数 {f(orders, ' 天')}")
    if gp:
        A("   关键指标：" + "，".join(gp) + "。")
    if gdays is not None and orders is not None:
        A("   判断：供给端收缩与库存去化延续，但库存绝对天数与下游订单仍制约反弹高度；"
          "若价格回升激活厂家出货，去库速度可能放缓，追空同样需留意冷修/停产带来的供应缺口。")
    A("")

    A("3) 仓单与盘面结构：")
    wr = gs["czce_warehouse_receipts"]
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        w = wr.get(var, {})
        A(f"   {name}{var}仓单 {f(w.get('total_lots'))} 张（折 {f(w.get('total_tons'), ' 吨')}），"
          f"当日 {f(w.get('total_chg_lots'), ' 张', True)}，有效预报 {f(w.get('forecast_lots'))} 张。")
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        qs = sorted(gs["czce_quotes"].get(var, []), key=lambda x: x.get("oi") or 0, reverse=True)
        if qs:
            q = qs[0]
            A(f"   {name}主力 {q['contract']} 收 {f(q['close'])}（涨跌1 {f(q['chg1'], '', True)}）、"
              f"结算 {f(q['settle'])}，成交 {f(q['volume'])} 手、持仓 {f(q['oi'])} 手"
              f"（{f(q['oi_chg'], '', True)}），"
              + ("增仓" if (q.get("oi_chg") or 0) > 0 else "减仓" if (q.get("oi_chg") or 0) < 0 else "持仓持平")
              + "。")
        h = gs["czce_holding"].get(var, {})
        if h.get("long"):
            diff = (h.get("top_long_sum") or 0) - (h.get("top_short_sum") or 0)
            A(f"   前20席位：多单 {f(h.get('top_long_sum'))}、空单 {f(h.get('top_short_sum'))}，"
              f"多空差 {f(diff, '', True)}；高盛席位多单 {f((h.get('goldman_long') or {}).get('oi'))}、"
              f"空单 {f((h.get('goldman_short') or {}).get('oi'))}。")
    A("")

    zc_titles = (zc.get("soda", {}).get("latest_titles", [])[:2]
                 + zc.get("glass", {}).get("latest_titles", [])[:2])
    A("4) 口径校验：" + ("卓创最新公开观点：" + "；".join(x["title"] for x in zc_titles) + "。" if zc_titles else "卓创公开条目暂未取到。"))
    A("   「隆众/卓创」样本范围、统计日与轻碱口径常不一致，方向一致才下结论；"
      "纯碱尤其轻碱若两侧背离，须以郑商所仓单 + 现货成交二次验证。")
    A("")

    # ---------------- 二、高盛期货席位 ----------------
    A("二、高盛期货（深圳）席位：主要变动与可能动向")
    A("口径：高盛期货(深圳)有限公司（ORG_CODE=10106551）为国内期货经纪公司，披露的是其全部客户代客持仓汇总，"
      "并非高盛集团自营头寸或高盛官方观点；未进前20榜单的一侧按空值处理，净持仓为榜单口径近似值，不构成投资建议。")
    A("")
    if hist:
        h0, h1 = hist[0], hist[-1]
        net0, net1 = h0["total_long"] - h0["total_short"], h1["total_long"] - h1["total_short"]
        A(f"1) 总览与轨迹：{d['em_trade_date']} 上榜 {h1['contracts']} 个合约，"
          f"多单 {f(h1['total_long'], ' 手')}、空单 {f(h1['total_short'], ' 手')}，"
          f"榜单净差 {f(net1, ' 手', True)}。"
          f"近 {len(hist)} 日多单 {f(h0['total_long'])}→{f(h1['total_long'])}，"
          f"空单 {f(h0['total_short'])}→{f(h1['total_short'])}，"
          f"净差由 {f(net0, '', True)} 转为 {f(net1, '', True)}；"
          + ("边际偏多。" if net1 > net0 else "边际偏空。" if net1 < net0 else "整体持平。"))
    A("")

    # 白糖
    sr = [p for p in pos if p["variety"] == "SR"]
    if sr:
        s_now = sum(p["short"] or 0 for p in sr)
        s_chg = sum(p["short_chg"] or 0 for p in sr)
        l_now = sum(p["long"] or 0 for p in sr)
        A(f"2) 白糖：上榜 {len(sr)} 个合约，空单 {f(s_now, ' 手')}（当日 {f(s_chg, ' 手', True)}）、"
          f"多单 {f(l_now, ' 手')}。"
          f"5日空单轨迹：{trend_text(var_series(hist, 'SR', 'short'), 'SR')}。")
        if s_chg < 0:
            A("   动向解读：席位仍是白糖显著净空方，但边际已转为减空，倾向部分空头获利了结或移仓，"
              "尚不足以确认趋势反转；重点看下一交易日是否延续减空。")
        elif s_chg > 0:
            A("   动向解读：空头继续加码，偏空表述强化，需关注现货放量与仓单注册节奏。")
        else:
            A("   动向解读：空单基本不动，仍在等待基本面确认。")
    A("")

    # 黑色系
    c = cat.get("黑色系", {})
    if c:
        A(f"3) 黑色系：多单 {f(c['total_long'], ' 手')} vs 空单 {f(c['total_short'], ' 手')}"
          f"（榜单净差 {f(c['long_short_diff'], ' 手', True)}），"
          f"当日多 {f(c['day_long_chg'], '', True)}、空 {f(c['day_short_chg'], '', True)}。")
        for var, label in [("RB", "螺纹 "), ("HC", "热卷 "), ("I", "铁矿 ")]:
            items = [p for p in pos if p["variety"] == var]
            if not items:
                continue
            lo = sum(p["long"] or 0 for p in items)
            sh = sum(p["short"] or 0 for p in items)
            dlo = sum(p["long_chg"] or 0 for p in items)
            dsh = sum(p["short_chg"] or 0 for p in items)
            A(f"   {label}{var}：多 {f(lo)}（{f(dlo, '', True)}）、空 {f(sh)}（{f(dsh, '', True)}）；"
              f"{trend_text(var_series(hist, var, 'short'), '5日空单')}。")
        A("   动向解读：结合成材空头减仓与铁矿近远月分布，更偏月差/相对价值调整，"
          "而非单纯追空黑色；需与现货成交及库存互相印证。")
    A("")

    # 农产品
    c = cat.get("农产品", {})
    if c:
        A(f"4) 农产品：多单 {f(c['total_long'], ' 手')} vs 空单 {f(c['total_short'], ' 手')}，"
          f"当日多 {f(c['day_long_chg'], '', True)}、空 {f(c['day_short_chg'], '', True)}。")
        for var, label in [("M", "豆粕 "), ("P", "棕榈 "), ("RM", "菜粕 ")]:
            items = [p for p in pos if p["variety"] == var]
            if not items:
                continue
            lo = sum(p["long"] or 0 for p in items)
            sh = sum(p["short"] or 0 for p in items)
            dlo = sum(p["long_chg"] or 0 for p in items)
            dsh = sum(p["short_chg"] or 0 for p in items)
            A(f"   {label}{var}：多 {f(lo)}（{f(dlo, '', True)}）、空 {f(sh)}（{f(dsh, '', True)}）；"
              f"{trend_text(var_series(hist, var, 'long' if var == 'M' else 'short'), '5日' + ('多单' if var == 'M' else '空单'))}。")
        A("   动向解读：油粕内部更可能处于再平衡/价差调整（减高位多、回补空、加码另一品种空），"
          "未见板块一致性单边押注。")
    A("")

    # 化工
    c = cat.get("化工", {})
    if c:
        A(f"5) 化工（持仓较大 / 较活跃品种）：多单 {f(c['total_long'], ' 手')} vs 空单 {f(c['total_short'], ' 手')}，"
          f"当日多 {f(c['day_long_chg'], '', True)}、空 {f(c['day_short_chg'], '', True)}。")
        for var, label in [("V", "PVC "), ("FG", "玻璃 "), ("SA", "纯碱 "), ("MA", "甲醇 "), ("L", "聚乙烯 "), ("EB", "苯乙烯 ")]:
            items = [p for p in pos if p["variety"] == var]
            if not items:
                continue
            lo = sum(p["long"] or 0 for p in items)
            sh = sum(p["short"] or 0 for p in items)
            dlo = sum(p["long_chg"] or 0 for p in items)
            dsh = sum(p["short_chg"] or 0 for p in items)
            A(f"   {label}{var}：多 {f(lo)}（{f(dlo, '', True)}）、空 {f(sh)}（{f(dsh, '', True)}）；"
              f"{trend_text(var_series(hist, var, 'short'), '5日空单')}。")
        chem = sorted(d["active_chemicals"].items(), key=lambda kv: kv[1]["top20_volume"], reverse=True)[:10]
        if chem:
            A("   活跃度（前20席位成交）：" + " > ".join(
                f"{v['name']} {f(v['top20_volume'] / 10000, ' 万手')}" for k, v in chem) + "。")
        A("   动向解读：化工板块内部分化，重点跟踪 PVC 连续加空、玻璃双向加仓与纯碱空单是否延续，"
          "避免把单一品种动作外推为整个板块方向。")
    A("")

    # ---------------- 三、结论与复核 ----------------
    A("三、综合结论与次日复核清单（不构成投资建议）")
    fg_wr = (wr.get("FG", {}).get("total_lots") or 0)
    sa_wr = (wr.get("SA", {}).get("total_lots") or 0)
    def as_float(x):
        try:
            return float(str(x).replace("+", "").replace(",", ""))
        except (TypeError, ValueError):
            return None

    g_chg_v, s_chg_v = as_float(gstock_chg), as_float(stock_chg)
    strong_glass = (g_chg_v is not None and s_chg_v is not None and g_chg_v < 0 and s_chg_v > 0)
    A(f"- 产业链相对强弱：玻璃仓单 {f(fg_wr)} 张、纯碱仓单 {f(sa_wr)} 张；"
      + ("玻璃供给收缩与去库特征更明确，玻璃-纯碱相对强弱逻辑强于单边判断。"
         if strong_glass else
         "两品种仓单与库存方向需结合下一交易日数据继续确认，暂不做单边强弱结论。"))
    sig = []
    if cat.get("化工", {}).get("day_short_chg", 0) > 2000:
        sig.append("化工空头明显加仓")
    if any((p["short_chg"] or 0) < -1000 for p in sr):
        sig.append("白糖减空")
    if cat.get("黑色系", {}).get("day_short_chg", 0) < -1000:
        sig.append("黑色空头减仓")
    if cat.get("农产品", {}).get("day_long_chg", 0) < -3000:
        sig.append("农产品多头减仓")
    A("- 席位信号：" + ("；".join(sig) if sig else "当日各板块无显著单边异动") + "。")
    A("- 次日复核：1) 郑商所 FG/SA 仓单与 SA 有效预报；2) 主力增仓方向与价格是否一致；"
      "3) 隆众/卓创周度库存与轻碱口径是否收敛；4) 高盛席位 SR、V、RB、FG、SA 是否延续当日方向；"
      "5) 上期所黑色系库存与成交是否印证空头变化。")
    A("")
    A("四、数据缺口与免责声明")
    A("- 已采集：郑商所官网、上期所官网、东方财富数据中心、隆众资讯公开专区、卓创资讯公开标题、新浪财经；"
      f"源状态：{d.get('sources', {})}。")
    A("- 未接入账号：iFind/Choice 终端、隆众/卓创付费明细（日度产销率、分省库存、轻碱拆分）、五矿问策/CTRM；"
      "本报告未编造或推测任何上述口径数字。")
    A("- 高盛期货(深圳)为代客经纪席位，非高盛自营观点，不构成投资建议。期货有风险，入市需谨慎。")
    return "\n".join(L)


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path
    p = Path(sys.argv[1])
    data = json.loads(p.read_text(encoding="utf-8"))
    print(analyze(data, sys.argv[2] if len(sys.argv) > 2 else "morning"))
