# -*- coding: utf-8 -*-
"""邮件推送（163 SMTP SSL）。授权码在 config.json -> smtp.auth_code 或环境变量 MAIL_AUTH_CODE 中配置。"""
from __future__ import annotations

import json
import os
import smtplib
import sys
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))


def send_html(subject: str, html_body: str, plain_body: str = "") -> tuple[bool, str]:
    smtp = CONFIG["smtp"]
    auth = os.environ.get("MAIL_AUTH_CODE") or smtp.get("auth_code", "")
    if not auth:
        return False, "未配置 163 邮箱授权码（config.json -> smtp.auth_code 或环境变量 MAIL_AUTH_CODE）"
    if not smtp.get("enabled"):
        return False, "config.json -> smtp.enabled 为 false（未启用独立 SMTP 推送）"
    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr((str(Header(smtp.get("sender_name", "期货日报"), "utf-8")), smtp["username"]))
    msg["To"] = CONFIG["recipient"]
    if plain_body:
        msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    try:
        if smtp.get("ssl", True):
            s = smtplib.SMTP_SSL(smtp["host"], int(smtp["port"]), timeout=25)
        else:
            s = smtplib.SMTP(smtp["host"], int(smtp["port"]), timeout=25)
            s.starttls()
        with s:
            s.login(smtp["username"], auth)
            s.sendmail(smtp["username"], [CONFIG["recipient"]], msg.as_string())
        return True, "sent"
    except Exception as e:
        return False, f"SMTP 发送失败：{type(e).__name__}: {e}"


if __name__ == "__main__":
    html_path = Path(sys.argv[1])
    subject = sys.argv[2] if len(sys.argv) > 2 else "玻璃纯碱期货 + 高盛席位日报"
    ok, msg = send_html(subject, html_path.read_text(encoding="utf-8"))
    print("SEND", ok, msg)
