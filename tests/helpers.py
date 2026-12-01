"""Tiện ích dùng chung cho kiểm thử: tạo database tạm và dữ liệu giá giả lập (chỉ dùng trong kiểm thử)."""
import shutil
import sqlite3
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

import portfolio_store as store


def tmp_dir():
    return Path(tempfile.mkdtemp(prefix="atlas_test_"))


def walk(seed, sigma, n=40, p0=100.0):
    rng = np.random.default_rng(seed)
    return p0 * np.cumprod(1 + rng.normal(0, sigma, n))


def make_db(path, holdings=None, series=None, volume=1_000_000, start="2026-10-01"):
    """holdings: {sym: (qty, avg_cost)}; series: {sym: [close,...]} (ngày làm việc liên tiếp, định dạng YYYY/MM/DD)."""
    conn = store.connect(path)
    for sym, closes in (series or {}).items():
        dates = pd.bdate_range(start, periods=len(closes))
        for d, c in zip(dates, closes):
            conn.execute("INSERT OR REPLACE INTO price_history VALUES (?,?,?,?,?,?,?,?)",
                         (sym, d.strftime("%Y/%m/%d"), c, c * 1.01, c * 0.99, float(c), volume, c * volume))
    for sym, (q, c) in (holdings or {}).items():
        conn.execute("INSERT INTO portfolio_holdings (symbol, quantity, avg_cost) VALUES (?,?,?)", (sym, q, c))
    conn.commit()
    conn.close()
    return path


def rows(path, sql, params=()):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()
