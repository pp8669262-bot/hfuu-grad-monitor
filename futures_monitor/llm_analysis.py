# -*- coding: utf-8 -*-
"""调用智谱 GLM（免费档 GLM-4-Flash）生成 AI 精简分析。

API Key 由环境变量 LLM_API_KEY 注入（GitHub Actions Secret），不写入仓库。
OpenAI 兼容接口：https://open.bigmodel.cn/api/paas/v4/chat/completions
失败时返回 None，由调用方 fallback 到内置规则引擎，绝不伪造分析。
"""
from __future__ import annotations

import json
import os
import urllib.request
import ssl

API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
MODEL = os.environ.get("LLM_MODEL", "glm-4-flash")
SYSTEM_PROMPT = (
    "你是期货数据分析师。根据用户提供的当日数据，输出恰好三段中文分析，格式必须完全如下：\n"
    "【玻璃/纯碱】<基本面判断一句话>\n"
    "【席位动向】<高盛席位主要动作一句话，必须点名1-2个具体合约及其加减仓>\n"
    "【次日盯盘】<需要跟踪的事项，逗号分隔>\n\n"
    "硬性要求：\n"
    "- 每段仅一句（次日盯盘可为逗号分隔短语），不换行、不加序号、不加其他段落\n"
    "- 只能引用用户给出的数字，禁止编造；数字不明确就写「数据待确认」\n"
    "- 第一段综合对比玻璃与纯碱的库存/产量方向与强弱；第二段点名当日变动最大的1-2个合约，说明多/空加减仓；第三段列2-3个待验证点\n"
    "- 不输出免责声明、标题或解释，严格输出三行。"
)


def _build_user_prompt(d: dict) -> str:
    gs = d["glass_soda"]
    lz = gs["longzhong"]
    g = d["goldman"]
    sm_m = (lz.get("soda", {}) or {}).get("metrics", {}) or {}
    gm_m = (lz.get("glass", {}) or {}).get("metrics", {}) or {}
    hist = sorted(g.get("history", []), key=lambda x: x.get("date", ""))
    L = []
    L.append(f"交易日 {d['czce_trade_date']}，持仓日 {d['em_trade_date']}。")
    L.append(f"纯碱指标：{json.dumps(sm_m, ensure_ascii=False)}")
    L.append(f"玻璃指标：{json.dumps(gm_m, ensure_ascii=False)}")
    for var, name in [("FG", "玻璃"), ("SA", "纯碱")]:
        w = gs["czce_warehouse_receipts"].get(var, {}) or {}
        L.append(f"{name}仓单：{w.get('total_lots')}张（{w.get('total_chg_lots')}张），折吨 {w.get('total_tons')}")
        qs = sorted(gs["czce_quotes"].get(var, []), key=lambda x: x.get("oi") or 0, reverse=True)
        if qs:
            q = qs[0]
            L.append(f"{name}主力 {q['contract']}：收盘 {q['close']}，涨跌 {q['chg1']}，持仓 {q['oi']}（{q['oi_chg']}）")
        h = gs["czce_holding"].get(var, {}) or {}
        if h.get("long"):
            L.append(f"{name}前20：多 {h.get('top_long_sum')}，空 {h.get('top_short_sum')}")
    L.append("高盛席位分板块（括号内为当日增减：正数=加仓，负数=减仓）：")
    for k, v in g.get("by_category", {}).items():
        dsl = v['day_long_chg']
        dss = v['day_short_chg']
        L.append(f"  {k}: 多单{v['total_long']}（当日{'加' if dsl>0 else '减' if dsl<0 else '持平'}{abs(dsl)}手）"
                 f" 空单{v['total_short']}（当日{'加' if dss>0 else '减' if dss<0 else '持平'}{abs(dss)}手）")
    if hist:
        L.append("近5日净差轨迹（按日期）：" + " → ".join(
            f"{h['date'][5:]}:{h['total_long'] - h['total_short']}" for h in hist))
    top = []
    for x in g.get("top_changes", [])[:8]:
        parts = []
        if x.get("long_chg"):
            parts.append(f"多单{'加' if x['long_chg']>0 else '减'}{abs(x['long_chg'])}手")
        if x.get("short_chg"):
            parts.append(f"空单{'加' if x['short_chg']>0 else '减'}{abs(x['short_chg'])}手")
        top.append(f"{x['contract']}({x['category']})" + ("".join(parts) if parts else "变化小"))
    L.append("当日主要变动（加=增仓 减=减仓）：" + "；".join(top))
    if top:
        L.append("注意：第二段「席位动向」必须优先选取上面前3项中的合约来写。")
    L.append("请按系统提示输出 3 段分析。示例格式：\n"
             "【玻璃/纯碱】玻璃去库而纯碱累库，玻璃占优。\n"
             "【席位动向】白糖空头减仓，PVC 空头加仓。\n"
             "【次日盯盘】FG 仓单注册，SR/V 空头是否延续。")
    return "\n".join(L)


def llm_analyze(d: dict, slot: str = "morning") -> str | None:
    key = os.environ.get("LLM_API_KEY", "")
    if not key:
        return None
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(d)},
        ],
        "temperature": 0.1,
        "max_tokens": 500,
    }).encode("utf-8")
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(
        API_URL, data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            data = json.loads(r.read().decode("utf-8"))
        text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
        if not text:
            return None
        # 强校验：必须含三段标记，否则视为失败 fallback
        if not all(k in text for k in ("【玻璃/纯碱】", "【席位动向】", "【次日盯盘】")):
            print("LLM_ANALYZE_BAD_FORMAT", text[:200], flush=True)
            return None
        # 清理模型可能添加的 markdown 标题/粗体包装，保留段落
        lines = []
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                continue
            if s.startswith("#"):
                continue
            lines.append(s)
        return "\n".join(lines) if lines else None
    except Exception as e:
        print(f"LLM_ANALYZE_FAIL {type(e).__name__}: {e}", flush=True)
        return None


if __name__ == "__main__":
    import glob
    import os as _os
    files = glob.glob(str(__import__("pathlib").Path(__file__).resolve().parent / "reports" / "data_*.json"))
    p = max(files, key=_os.path.getmtime)
    d = json.loads(__import__("pathlib").Path(p).read_text(encoding="utf-8"))
    print(llm_analyze(d) or "NO_LLM_KEY_OR_FAIL")
