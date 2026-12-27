# -*- coding: utf-8 -*-
"""GitHub Actions 云端入口：采集 -> 自动综合分析 -> 生成报告 -> SMTP 推送。

邮件授权码通过环境变量 MAIL_AUTH_CODE 注入（GitHub Actions Secrets.MAIL_PASS），
不写入仓库文件。仅依赖 Python 标准库。
用法：python cloud_run.py --slot morning|evening [--no-send]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

# 仓库 .gitignore 忽略 config.json（防授权码入库），云端首次运行时从模板生成
if not (BASE / "config.json").exists():
    (BASE / "config.json").write_text(
        (BASE / "cloud_config.json").read_text(encoding="utf-8"), encoding="utf-8"
    )

import collector
import report_builder
import make_email
import sender
import cloud_analysis
import llm_analysis

CN_TZ = timezone(timedelta(hours=8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", choices=["morning", "evening", "manual"], default="morning")
    ap.add_argument("--no-send", action="store_true", help="只生成报告，不发邮件")
    args = ap.parse_args()

    data = collector.collect()
    out = BASE / "reports"
    out.mkdir(exist_ok=True)
    ts = datetime.now(CN_TZ).strftime("%Y-%m-%d_%H%M%S")
    (out / f"data_{ts}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    ai = cloud_analysis.analyze(data, args.slot)
    (BASE / "ai_analysis.txt").write_text(ai, encoding="utf-8")

    ai_brief = llm_analysis.llm_analyze(data, args.slot) or ""
    if ai_brief:
        (BASE / "ai_brief.txt").write_text(ai_brief, encoding="utf-8")

    md = make_email.make_md(data, ai_brief)
    (out / "email_compact.md").write_text(md, encoding="utf-8")
    core_html = make_email.make_html(md)
    (out / "email_compact.html").write_text(core_html, encoding="utf-8")
    p_md, p_html = report_builder.build_files(data, ai, prefix=f"{args.slot}_{ts}")

    slot_label = {"morning": "上午08:30档", "evening": "下午18:00档", "manual": "手动档"}[args.slot]
    subject = f"【{slot_label}】玻璃纯碱库存产销产量 + 高盛期货持仓变动日报（{data['czce_trade_date']}）"

    status = "未发送（--no-send）"
    now_cn = datetime.now(CN_TZ)
    import trade_calendar
    should_send = trade_calendar.is_workday(now_cn.date())
    if not args.no_send and not should_send:
        status = f"未发送（周末/法定节假日静默；报告已生成，交易日 {data['czce_trade_date']}）"
    elif not args.no_send:
        ok, msg = sender.send_html(subject, core_html, plain_body=md)
        status = f"SMTP {'成功' if ok else '失败'}：{msg}"

    print(json.dumps({
        "slot": args.slot,
        "generated_at": data["generated_at"],
        "czce_trade_date": data["czce_trade_date"],
        "em_trade_date": data["em_trade_date"],
        "sources": data["sources"],
        "warnings": data["warnings"],
        "ai_chars": len(ai),
        "llm_used": bool(ai_brief),
        "llm_chars": len(ai_brief),
        "email_md_chars": len(md),
        "core_html_bytes": len(core_html.encode("utf-8")),
        "full_html": str(p_html),
        "subject": subject,
        "day_skip": not should_send,
        "send_status": status,
    }, ensure_ascii=False, indent=2))
    if "失败" in status:
        sys.exit(2)


if __name__ == "__main__":
    main()
