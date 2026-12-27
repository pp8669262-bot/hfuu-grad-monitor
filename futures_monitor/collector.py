# -*- coding: utf-8 -*-
"""
玻璃/纯碱产业数据 + 高盛期货(深圳)全市场持仓采集器
数据源：郑商所官网、上期所官网、东方财富数据中心、隆众资讯、卓创资讯、新浪财经
仅采集公开可核验数据；付费源(iFind/Choice/隆众卓创明细/五矿问策)未配置时不编造。
"""
from __future__ import annotations

import gzip
import io
import json
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
CTX = ssl._create_unverified_context()
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9", "Accept-Encoding": "gzip, identity"}

CATEGORY_MAP = {
    "黑色系": ["RB", "HC", "I", "J", "JM", "ZC", "SM", "SF", "SS", "WR", "LG", "LCD"],
    "农产品": ["M", "Y", "P", "A", "B", "C", "CS", "RM", "OI", "CF", "AP", "CJ", "LH", "JD", "RR", "PK"],
    "白糖": ["SR"],
    "化工": ["SA", "FG", "TA", "MA", "UR", "EG", "EB", "PP", "L", "V", "PF", "PR",
             "BU", "RU", "NR", "SH", "PG", "PX", "SP", "BR", "LC", "FU", "LU", "SC"],
    "有色贵金属": ["CU", "AL", "ZN", "PB", "NI", "SN", "AU", "AG", "BC", "AO"],
}
VAR_NAMES = {
    "FG": "玻璃", "SA": "纯碱", "SR": "白糖", "TA": "PTA", "MA": "甲醇", "UR": "尿素",
    "EG": "乙二醇", "EB": "苯乙烯", "PP": "聚丙烯", "L": "聚乙烯", "V": "PVC",
    "PF": "短纤", "PR": "瓶片", "BU": "沥青", "RU": "天然橡胶", "SH": "烧碱",
    "PG": "液化石油气", "PX": "对二甲苯", "SP": "纸浆", "BR": "丁二烯橡胶",
    "RB": "螺纹钢", "HC": "热卷", "I": "铁矿石", "J": "焦炭", "JM": "焦煤",
    "SM": "锰硅", "SF": "硅铁", "SS": "不锈钢", "M": "豆粕", "Y": "豆油",
    "P": "棕榈油", "A": "豆一", "B": "豆二", "C": "玉米", "CS": "玉米淀粉",
    "RM": "菜粕", "OI": "菜油", "CF": "棉花", "AP": "苹果", "LH": "生猪", "JD": "鸡蛋",
}
MARKET_NAMES = {
    "069001005": "上期所", "069001007": "大商所", "069001008": "郑商所",
    "069001009": "能源中心", "069001016": "广期所", "069001021": "广期所/其他",
}


def http_get(url: str, headers: dict | None = None, timeout: int = 20, data: bytes | None = None) -> str:
    h = dict(HEADERS)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h, data=data)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=CTX)
    except urllib.error.HTTPError as e:
        # 412 挑战页也要读一下判断，不作为成功
        raise RuntimeError(f"HTTP {e.code} {url}") from e
    raw = r.read()
    enc = r.headers.get("Content-Encoding", "").lower()
    if "gzip" in enc or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    elif "deflate" in enc:
        import zlib
        raw = zlib.decompress(raw)
    return raw.decode("utf-8", "replace")


def num(s: str) -> int | float | None:
    if s is None:
        return None
    s = str(s).strip().replace(",", "").replace(" ", "")
    if s in ("", "-", "--", "null", "None"):
        return None
    try:
        return int(s) if "." not in s else float(s)
    except ValueError:
        return None


def html_text(s: str) -> str:
    s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.I)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    return re.sub(r"\s+", " ", s).strip()


def recent_dates(n: int = 10) -> list[date]:
    d = date.today()
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out


def czce_fetch(kind: str, trading_day: date) -> str | None:
    """kind: Daily / Holding / Whsheet"""
    url = (f"http://www.czce.com.cn/cn/DFSStaticFiles/Future/{trading_day.year}/"
           f"{trading_day:%Y%m%d}/FutureData{kind}.txt")
    try:
        txt = http_get(url, timeout=15)
        if "郑州商品交易所" in txt[:200]:
            return txt
    except Exception:
        pass
    return None


def parse_czce_daily(txt: str) -> list[dict]:
    rows = []
    for line in txt.splitlines()[2:]:
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 13 or not re.match(r"^[A-Z]{1,2}\d{3,4}$", parts[0]):
            continue
        code = parts[0]
        rows.append({
            "contract": code,
            "variety": re.match(r"^[A-Z]{1,2}", code).group(0),
            "presettle": num(parts[1]), "open": num(parts[2]),
            "high": num(parts[3]), "low": num(parts[4]),
            "close": num(parts[5]), "settle": num(parts[6]),
            "chg1": num(parts[7]), "chg2": num(parts[8]),
            "volume": num(parts[9]), "oi": num(parts[10]), "oi_chg": num(parts[11]),
            "turnover": num(parts[12]),
        })
    return rows


def parse_czce_holding(txt: str, variety: str) -> dict:
    """解析郑商所品种持仓排名表（20大班次）"""
    out = {}
    lines = txt.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("品种：") and re.search(rf"{variety}\b", line) and "日期" in line:
            start = i + 2
            break
    if start is None:
        return out
    longs, shorts, trades = [], [], []
    for line in lines[start:]:
        if line.startswith("品种：") or line.startswith("合计"):
            break
        p = [x.strip() for x in line.split("|")]
        if len(p) < 10 or not p[0].isdigit():
            continue
        trades.append({"member": p[1], "volume": num(p[2]), "chg": num(p[3])})
        longs.append({"member": p[4], "oi": num(p[5]), "chg": num(p[6])})
        shorts.append({"member": p[7], "oi": num(p[8]), "chg": num(p[9])})
    out = {"long": longs[:20], "short": shorts[:20], "trade": trades[:20]}
    out["goldman_long"] = next((x for x in longs if "高盛" in x["member"]), None)
    out["goldman_short"] = next((x for x in shorts if "高盛" in x["member"]), None)
    out["goldman_trade"] = next((x for x in trades if "高盛" in x["member"]), None)
    out["top_long_sum"] = sum(x["oi"] or 0 for x in longs)
    out["top_short_sum"] = sum(x["oi"] or 0 for x in shorts)
    return out


def parse_czce_whsheet(txt: str, variety: str) -> dict:
    """解析仓单日报：按表头定位列，取品种下首个总计(仓单数量/当日增减/有效预报)，并列出非零仓库"""
    lines = txt.splitlines()
    start = None
    tons_per_lot = None
    for i, line in enumerate(lines):
        if line.startswith("品种：") and re.search(rf"{variety}\b", line):
            start = i + 1
            m = re.search(r"每张仓单\s*=\s*([\d.]+)手合约\s*\*\s*([\d.]+)吨/手\s*=\s*([\d.]+)吨", line)
            if m:
                tons_per_lot = float(m.group(3))
            break
    if start is None:
        return {}
    cols = {}
    for line in lines[start:]:
        if line.startswith("品种："):
            break
        p = [x.strip() for x in line.split("|")]
        if "仓单数量" in p:
            cols = {name: idx for idx, name in enumerate(p) if name}
            break
    if not cols:
        return {}
    i_qty = cols.get("仓单数量")
    i_chg = cols.get("当日增减")
    i_fc = cols.get("有效预报")
    i_name = cols.get("仓库简称") or cols.get("厂库简称")
    total, total_chg, forecast, warehouses = None, None, None, []
    for line in lines[start:]:
        if line.startswith("品种："):
            break
        p = [x.strip() for x in line.split("|")]
        if p and p[0] == "总计":
            total = num(p[i_qty]) if i_qty is not None and len(p) > i_qty else None
            total_chg = num(p[i_chg]) if i_chg is not None and len(p) > i_chg else None
            forecast = num(p[i_fc]) if i_fc is not None and len(p) > i_fc else None
            break
        if p and p[0] not in ("小计", "总计") and re.match(r"^\d{4}$", p[0]):
            qty = num(p[i_qty]) if i_qty is not None and len(p) > i_qty else None
            chg = num(p[i_chg]) if i_chg is not None and len(p) > i_chg else None
            if qty:
                warehouses.append({"code": p[0], "name": p[i_name] if i_name is not None and len(p) > i_name else "",
                                   "lots": qty, "chg": chg})
    return {
        "total_lots": total,
        "total_chg_lots": total_chg,
        "forecast_lots": forecast,
        "tons_per_lot": tons_per_lot,
        "total_tons": (total * tons_per_lot) if (total is not None and tons_per_lot) else None,
        "chg_tons": (total_chg * tons_per_lot) if (total_chg is not None and tons_per_lot) else None,
        "warehouses": warehouses,
    }


def em_query(report: str, flt: str = "", page_size: int = 500, page: int = 1, columns: str = "ALL",
             sort_columns: str = "", sort_types: str = "") -> list[dict]:
    p = {"reportName": report, "columns": columns, "pageNumber": str(page),
         "pageSize": str(page_size), "source": "WEB", "client": "WEB"}
    if flt:
        p["filter"] = flt
    if sort_columns:
        p["sortColumns"] = sort_columns
        p["sortTypes"] = sort_types
    url = "https://datacenter-web.eastmoney.com/api/data/v1/get?" + urllib.parse.urlencode(p)
    txt = http_get(url, headers={"Referer": "https://data.eastmoney.com/futures/sh/position.html"}, timeout=25)
    d = json.loads(txt)
    if not d.get("success"):
        return []
    res = d.get("result") or {}
    return res.get("data") or []


def find_latest_em_date() -> str | None:
    for dt in recent_dates(10):
        rows = em_query("RPT_FUTU_DAILYPOSITION", f"(TRADE_DATE='{dt:%Y-%m-%d}')(ORG_CODE=\"{CONFIG['goldman_org_code']}\")", 1)
        if rows:
            return f"{dt:%Y-%m-%d}"
    return None


def collect_goldman(latest_date: str) -> dict:
    org = CONFIG["goldman_org_code"]
    rows = em_query("RPT_FUTU_DAILYPOSITION",
                    f"(ORG_CODE=\"{org}\")(TRADE_DATE='{latest_date}')", 500)
    positions = []
    for r in rows:
        code = r.get("SECURITY_CODE") or ""
        var = str(r.get("TRADE_CODE") or "").upper()
        cat = "其他"
        for k, lst in CATEGORY_MAP.items():
            if var in lst:
                cat = k
                break
        positions.append({
            "contract": code, "variety": var, "variety_name": VAR_NAMES.get(var, var),
            "category": cat,
            "market": MARKET_NAMES.get(str(r.get("TRADE_MARKET_CODE")), "其他"),
            "long": r.get("LONG_POSITION"), "long_chg": r.get("LP_CHANGE"),
            "short": r.get("SHORT_POSITION"), "short_chg": r.get("SP_CHANGE"),
            "net_long": r.get("NET_LONG_POSITION"), "net_short": r.get("NET_SHORT_POSITION"),
            "net_chg": r.get("NLP_CHANGE"), "net_short_chg": r.get("NSP_CHANGE"),
            "volume": r.get("VOLUME"), "volume_chg": r.get("VOLUME_CHANGE"),
            "settle": r.get("SETTLE_PRICE"),
            "long_avg": r.get("LP_AVERAGE_PRICE"), "short_avg": r.get("SP_AVERAGE_PRICE"),
            "long_rank": r.get("LP_RANK"), "short_rank": r.get("SP_RANK"),
            "volume_rank": r.get("VOLUME_RANK"),
        })

    # 近 N 日历史：按品种汇总多空净持仓，观察趋势
    hist = []
    days = recent_dates(CONFIG.get("history_days", 5) + 3)
    for dt in days:
        ds = f"{dt:%Y-%m-%d}"
        rr = em_query("RPT_FUTU_DAILYPOSITION",
                      f"(ORG_CODE=\"{org}\")(TRADE_DATE='{ds}')", 500,
                      columns="TRADE_CODE,LONG_POSITION,SHORT_POSITION,NET_LONG_POSITION,NET_SHORT_POSITION,LP_CHANGE,SP_CHANGE,SECURITY_CODE")
        if not rr:
            continue
        by_var = defaultdict(lambda: {"long": 0, "short": 0, "net": 0})
        for x in rr:
            v = str(x.get("TRADE_CODE") or "").upper()
            by_var[v]["long"] += x.get("LONG_POSITION") or 0
            by_var[v]["short"] += x.get("SHORT_POSITION") or 0
            by_var[v]["net"] += (x.get("LONG_POSITION") or 0) - (x.get("SHORT_POSITION") or 0)
        hist.append({"date": ds, "contracts": len(rr),
                     "total_long": sum(v["long"] for v in by_var.values()),
                     "total_short": sum(v["short"] for v in by_var.values()),
                     "by_variety": {k: dict(v) for k, v in by_var.items()}})
        if len(hist) >= CONFIG.get("history_days", 5):
            break

    # 汇总各品类
    by_category = {}
    for cat in CONFIG["focus_categories"]:
        items = [p for p in positions if p["category"] == cat]
        by_category[cat] = {
            "count": len(items),
            "total_long": sum(p["long"] or 0 for p in items),
            "total_short": sum(p["short"] or 0 for p in items),
            "long_short_diff": sum((p["long"] or 0) - (p["short"] or 0) for p in items),
            "net_em": sum((p["net_long"] or 0) - (p["net_short"] or 0) for p in items),
            "day_long_chg": sum(p["long_chg"] or 0 for p in items),
            "day_short_chg": sum(p["short_chg"] or 0 for p in items),
            "items": items,
        }

    # 主要变动（按 |多空增减| 排序）
    def impact(p):
        return max(abs(p["long_chg"] or 0), abs(p["short_chg"] or 0))

    changes = sorted(positions, key=impact, reverse=True)[:25]
    return {
        "org_code": org, "org_name": CONFIG["goldman_org_name"],
        "trade_date": latest_date, "positions": positions,
        "by_category": by_category, "top_changes": changes,
        "history": hist,
    }


def collect_active_chemicals(latest_date: str) -> dict:
    """统计化工品种前20席位成交/持仓活跃度（东财全市场会员持仓）"""
    out = {}
    for var in CONFIG["active_chemicals"]:
        try:
            rows = em_query("RPT_FUTU_DAILYPOSITION",
                            f"(TRADE_DATE='{latest_date}')(TRADE_CODE=\"{var}\")", 500,
                            columns="SECURITY_CODE,TRADE_CODE,VOLUME,LONG_POSITION,SHORT_POSITION,SETTLE_PRICE,MEMBER_NAME_ABBR")
        except Exception:
            rows = []
        if not rows:
            continue
        by_contract = defaultdict(lambda: {"volume": 0, "long": 0, "short": 0, "members": 0})
        for r in rows:
            c = by_contract[r.get("SECURITY_CODE")]
            c["volume"] += r.get("VOLUME") or 0
            c["long"] += r.get("LONG_POSITION") or 0
            c["short"] += r.get("SHORT_POSITION") or 0
            c["members"] += 1
        main = max(by_contract.items(), key=lambda kv: kv[1]["volume"])
        out[var] = {
            "name": VAR_NAMES.get(var, var), "main_contract": main[0],
            "top20_volume": main[1]["volume"], "top20_long": main[1]["long"],
            "top20_short": main[1]["short"], "settle": next((r.get("SETTLE_PRICE") for r in rows if r.get("SECURITY_CODE") == main[0]), None),
        }
    return out


def collect_longzhong() -> dict:
    """隆众公开专区：纯碱、玻璃的周度产量/库存/产销/价格/利润与聚焦摘要"""
    urls = {
        "soda": "https://ca.oilchem.net/chlor-alkali/sodaash.shtml",
        # 隆众玻璃专区 Glass_zone.shtml 已改版为空壳，Float_glass.shtml 为含「隆众聚焦」的数据页
        "glass": "https://ca.oilchem.net/chlor-alkali/Float_glass.shtml",
    }
    out = {}
    for k, u in urls.items():
        candidates = [u]
        if k == "glass":
            candidates.append("https://ca.oilchem.net/chlor-alkali/Glass_zone.shtml")
        for u in candidates:
            try:
                d = http_get(u, timeout=20)
                t = html_text(d)
                if k == "glass" and ("日熔量" not in t and "样本企业总库存" not in t and "隆众聚焦" not in t):
                    continue  # 空壳页，换下一个候选
                break
            except Exception:
                continue
        else:
            out[k] = {"url": u, "error": "all candidate URLs failed"}
            continue
        try:
            # 抓取“隆众聚焦”首条摘要
            focus = ""
            m = re.search(r"隆众聚焦[^\]]*\][^ ]*?\s*(?:隆众资讯\s*)?(\d{2}-\d{2})\s*(20\d{2}年\d{1,2}月\d{1,2}日[，,].{50,600})", t)
            if m:
                focus = m.group(2)
            else:
                m2 = re.search(r"(20\d{2}年\d{1,2}月\d{1,2}日[，,][^\[]{40,550})", t)
                if m2:
                    focus = m2.group(1)
            # 抓取该栏目 div 中的首段长摘要
            if not focus:
                for cand in re.findall(r"20\d{2}年\d{1,2}月\d{1,2}日[^\[]{60,600}", t):
                    if any(w in cand for w in ("产量", "库存", "日熔量", "产销")):
                        focus = cand
                        break
            nums = {}
            patterns = {
                "产量_万吨": r"(?:本周|周)?产量\s*([\d.]+)\s*万吨",
                "产能利用率": r"产能利用率\s*([\d.]+)\s*%",
                "开工率": r"开工率\s*([\d.]+)\s*%",
                "企业库存_万吨": r"(?:企业)?(?:总)?库存\s*([\d.]+)\s*万吨",
                "样本企业总库存_万重箱": r"总库存\s*([\d.]+)\s*万重箱",
                "库存天数": r"库存天数\s*([\d.]+)\s*天",
                "日熔量_万吨": r"日熔量(?:降至|合计|共计)?\s*([\d.]+)\s*万吨",
                "日熔量_吨": r"日熔量(?:降至|合计|共计)?\s*([\d,]+)\s*吨",
                "深加工订单天数": r"深加工订单天数[^。；]{0,20}?([\d.]+)\s*天",
                "浮法玻璃产量_万吨": r"浮法玻璃产量\s*([\d.]+)\s*万吨",
                "光伏玻璃在产产能_万吨": r"光伏玻璃在产产能\s*([\d.]+)\s*万吨",
                "轻碱出厂价": r"轻碱出厂价格\s*([\d\-]+)\s*元",
                "重碱出厂价": r"重碱出厂价格\s*([\d\-]+)\s*元",
            }
            for name, pat in patterns.items():
                mm = re.search(pat, focus)
                if mm:
                    nums[name] = mm.group(1)
            mp = re.search(r"产量[^。；]{0,40}?(增加|减少|上涨|下降|增长|跌幅|增幅|涨|跌)[^。；]{0,20}?([\d.]+)\s*%", focus)
            if mp:
                neg = mp.group(1) in ("减少", "下降", "跌幅", "跌")
                nums["产量环比_pct"] = ("-" if neg else "+") + mp.group(2)
            mk = re.search(r"库存[^。；]{0,60}?(?:环比|较上周四|较周一)[^。；]{0,20}?(减少|增加|下降|上涨|跌幅|增幅)?\s*([\d.]+)\s*(万重箱|万吨|%)", focus)
            if mk:
                neg = mk.group(1) in ("减少", "下降", "跌幅", "跌")
                nums["库存环比_" + mk.group(3)] = ("-" if neg else "+") + mk.group(2)
            mk2 = re.search(r"环比\s*([-+]?[\d.]+)\s*%", focus)
            if mk2 and "库存环比_%" not in nums:
                nums["库存环比_%"] = mk2.group(1)
            # 周度指标涨跌幅（隆众页面数据表）
            kpis = re.findall(r"([^\s]{2,14})\s*([-+]?[\d.]+%)\s*(20\d{2}-\d{2}-\d{2})", t)
            out[k] = {"url": u, "summary": focus[:700], "metrics": nums,
                      "kpi_changes": kpis[:10]}
        except Exception as e:
            out[k] = {"url": u, "error": str(e)}
    return out


def collect_zhuochuang() -> dict:
    """卓创公开频道：标题、链接与公开观点文章正文"""
    urls = {
        "soda": "https://ioc.sci99.com/product/soda_ash",
        "glass": "https://nonmetal.sci99.com/product/float_glass",
    }
    out = {}
    for k, u in urls.items():
        items, err = [], ""
        for attempt in range(2):
            try:
                d = http_get(u, timeout=25)
                links = re.findall(r'<a\b[^>]*href="(https?://[^"]+/info/[^"]+\.html[^"]*)"[^>]*?(?:title="([^"]+)"|>([^<]+)<)', d, re.S)
                seen, items = set(), []
                for href, t1, t2 in links:
                    title = (t1 or t2 or "").strip()
                    if title and href not in seen and any(w in title for w in ("库存", "产量", "产销", "周度", "早间", "分析", "价格")):
                        seen.add(href)
                        items.append({"title": title, "url": href})
                break
            except Exception as e:
                err = str(e)
        out[k] = {"url": u, "latest_titles": items[:12], "error": err if not items else ""}
    # 公开可全文阅读的卓创观点文章
    public_articles = []
    for u in ["https://www.sci99.com/info/3_1000005_45878.html",
              "https://www.sci99.com/info/3_1000005_45894.html"]:
        try:
            t = html_text(http_get(u, timeout=20))
            title = re.search(r"^(.{5,80}?)-卓创资讯", t)
            body = re.search(r"(截至\d{1,2}月\d{1,2}日.{80,900})", t)
            public_articles.append({"title": title.group(1) if title else u, "url": u,
                                    "excerpt": body.group(1)[:700] if body else ""})
        except Exception:
            pass
    out["public_articles"] = public_articles
    out["paywall_note"] = "卓创日度产销率/重点省份库存明细表需订阅账号；公开标题与观点文章可用"
    return out


def collect_sina_kline(symbol: str, days: int = 12) -> list[dict]:
    url = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_t=/"
           f"InnerFuturesNewService.getDailyKLine?symbol={symbol}")
    try:
        txt = http_get(url, timeout=15)
        m = re.search(r"var\s+_t\s*=\s*\(?(\[.*\])\s*\)?\s*;?", txt, re.S)
        if not m:
            return []
        arr = json.loads(m.group(1))
        out = []
        for x in arr[-days:]:
            out.append({"d": x.get("d"), "o": num(x.get("o")), "h": num(x.get("h")),
                        "l": num(x.get("l")), "c": num(x.get("c")), "v": num(x.get("v")),
                        "oi": num(x.get("p") or x.get("oi")), "s": num(x.get("s"))})
        return out
    except Exception:
        return []


def collect_shfe_kx(trading_day: date) -> dict:
    url = f"https://www.shfe.com.cn/data/tradedata/future/dailydata/kx{trading_day:%Y%m%d}.dat"
    try:
        d = json.loads(http_get(url, headers={"Referer": "https://www.shfe.com.cn/"}, timeout=15))
        return {"trade_date": f"{trading_day:%Y-%m-%d}",
                "contracts": [x for x in d.get("o_curinstrument", []) if x.get("PRODUCTID", "").endswith("_f")]}
    except Exception:
        return {}


def collect() -> dict:
    warnings = []
    # 1) 找最近交易日
    czce_day, czce_daily, czce_holding, czce_wh = None, None, None, None
    for dt in recent_dates(10):
        daily = czce_fetch("Daily", dt)
        if daily:
            czce_day = dt
            czce_daily = daily
            czce_holding = czce_fetch("Holding", dt)
            czce_wh = czce_fetch("Whsheet", dt)
            break
    if not czce_day:
        warnings.append("郑商所官网数据暂不可达")
        czce_day = date.today() - timedelta(days=1)

    em_date = find_latest_em_date()
    if not em_date:
        warnings.append("东方财富持仓数据暂不可达")
        em_date = f"{czce_day:%Y-%m-%d}"

    data = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "czce_trade_date": f"{czce_day:%Y-%m-%d}",
        "em_trade_date": em_date,
        "warnings": warnings,
        "sources": {},
    }

    # 2) 郑商所玻璃/纯碱行情、仓单、持仓排名
    daily_rows = parse_czce_daily(czce_daily) if czce_daily else []
    focus = CONFIG["focus_glass_soda"]
    data["glass_soda"] = {
        "czce_quotes": {v: [r for r in daily_rows if r["variety"] == v] for v in focus},
        "czce_warehouse_receipts": {
            v: parse_czce_whsheet(czce_wh, v) if czce_wh else {} for v in focus
        },
        "czce_holding": {
            v: parse_czce_holding(czce_holding, v) if czce_holding else {} for v in focus
        },
        "sina_kline": {s: collect_sina_kline(s) for s in ["FG0", "SA0"]},
        "longzhong": collect_longzhong(),
        "zhuochuang": collect_zhuochuang(),
    }
    data["sources"]["czce"] = "ok" if czce_daily else "fail"
    data["sources"]["longzhong"] = "ok" if data["glass_soda"]["longzhong"].get("soda", {}).get("summary") else "partial"
    data["sources"]["zhuochuang"] = "ok" if data["glass_soda"]["zhuochuang"].get("soda", {}).get("latest_titles") else "partial"

    # 3) 高盛期货全市场持仓
    data["goldman"] = collect_goldman(em_date)
    data["active_chemicals"] = collect_active_chemicals(em_date)
    data["sources"]["eastmoney"] = "ok" if data["goldman"]["positions"] else "fail"

    # 4) 上期所行情（黑色系/化工参考）
    shfe = collect_shfe_kx(czce_day)
    if shfe.get("contracts"):
        data["shfe_quotes"] = [
            {"contract": f"{x['PRODUCTGROUPID']}{x['DELIVERYMONTH']}", "variety": x["PRODUCTGROUPID"].upper(),
             "name": x.get("PRODUCTNAME"), "close": x.get("CLOSEPRICE"), "settle": x.get("SETTLEMENTPRICE"),
             "volume": x.get("VOLUME"), "oi": x.get("OPENINTEREST"), "oi_chg": x.get("OPENINTERESTCHG")}
            for x in shfe["contracts"] if x.get("PRODUCTGROUPID", "").upper() in ("RB", "HC", "BU", "RU", "SP", "BR")
        ]
    data["sources"]["shfe"] = "ok" if shfe.get("contracts") else "partial"
    return data


if __name__ == "__main__":
    result = collect()
    out_dir = BASE / "reports"
    out_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    path = out_dir / f"data_{ts}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SAVED", path)
    print("CZCE", result["czce_trade_date"], "EM", result["em_trade_date"])
    print("SOURCES", result["sources"])
    print("GOLDMAN rows", len(result["goldman"]["positions"]), "history", len(result["goldman"]["history"]))
    print("FG whsheet", result["glass_soda"]["czce_warehouse_receipts"].get("FG"))
    print("SA whsheet", result["glass_soda"]["czce_warehouse_receipts"].get("SA"))
    print("LZ soda", (result["glass_soda"]["longzhong"].get("soda", {}).get("summary") or "")[:200])
    print("LZ glass", (result["glass_soda"]["longzhong"].get("glass", {}).get("summary") or "")[:200])
