# -*- coding: utf-8 -*-
"""中国工作日/交易日判断：法定节假日与调休静默。

主判断：timor.tech 免费节假日 API（0=工作日, 1=周末, 2=节日, 3=调休上班）。
兜底：内嵌国务院办公厅 2027 年放假安排（国办发明电〔2026〕10 号），API 不可用时使用。
只用于决定「今天要不要发邮件」，不改动任何数据采集。
"""
from __future__ import annotations

import json
import ssl
import urllib.request
from datetime import date

# 2027 年法定节假日（放假日期，含与周末重叠部分）
HOLIDAYS_2027 = {
    # 元旦 1/1-1/3
    "2027-01-01", "2027-01-02", "2027-01-03",
    # 春节 2/5(除夕)-2/13
    "2027-02-05", "2027-02-06", "2027-02-07", "2027-02-08", "2027-02-09",
    "2027-02-10", "2027-02-11", "2027-02-12", "2027-02-13",
    # 清明 4/3-4/5
    "2027-04-03", "2027-04-04", "2027-04-05",
    # 劳动节 5/1-5/5
    "2027-05-01", "2027-05-02", "2027-05-03", "2027-05-04", "2027-05-05",
    # 端午 6/9
    "2027-06-09",
    # 中秋 9/15
    "2027-09-15",
    # 国庆 10/1-10/7
    "2027-10-01", "2027-10-02", "2027-10-03", "2027-10-04",
    "2027-10-05", "2027-10-06", "2027-10-07",
}

# 2027 年调休上班日（周末补班，应视为工作日）
MAKEUP_2027 = {
    "2027-01-31",  # 周日 春节调休
    "2027-02-14",  # 周日 春节调休
    "2027-05-08",  # 周六 劳动节调休
    "2027-09-26",  # 周日 国庆调休
    "2027-10-09",  # 周六 国庆调休
}


def _api_type(d: date) -> int | None:
    """返回 timor.tech 的 type：0 工作日 / 1 周末 / 2 节日 / 3 调休上班；失败返回 None"""
    u = f"https://timor.tech/api/holiday/info/{d:%Y-%m-%d}"
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(u, headers={"User-Agent": "futures-daily-report"})
    with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("code") != 0:
        return None
    return int(data["type"]["type"])


def is_workday(d: date) -> bool:
    """今天是否应推送：工作日/调休上班 = True；周末/法定节假日 = False"""
    try:
        t = _api_type(d)
        if t is not None:
            return t in (0, 3)
    except Exception:
        pass  # API 不可用 → 走兜底
    s = f"{d:%Y-%m-%d}"
    if s in MAKEUP_2027:
        return True
    if s in HOLIDAYS_2027:
        return False
    return d.weekday() < 5


if __name__ == "__main__":
    from datetime import timedelta
    today = date.today()
    for i in range(-1, 12):
        d = today + timedelta(days=i)
        print(d, "推送" if is_workday(d) else "静默")
