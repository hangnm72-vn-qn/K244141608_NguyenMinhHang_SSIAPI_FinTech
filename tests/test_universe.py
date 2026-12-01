"""Vũ trụ cổ phiếu: đối chiếu với danh mục SSI, nhãn ô chọn, thông tin một mã, độ phủ dữ liệu, độ mới của danh mục."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

import universe as uv


def sec(rows):
    return pd.DataFrame(rows, columns=["symbol", "board", "stock_type", "name_vi", "icb_name", "updated_at"])


SECURITIES = sec([
    ["FPT", "HOSE", "Stock", "Công ty Cổ phần FPT", "Công nghệ thông tin", "2026-11-18 20:00:00"],
    ["VNM", "HOSE", "Stock", "Công ty Cổ phần Sữa Việt Nam Vinamilk rất dài dòng", "Thực phẩm và đồ uống", "2026-11-18 20:00:00"],
    ["E1VFVN30", "HOSE", "ETF", "Quỹ ETF VN30", None, "2026-11-18 20:00:00"],
    ["CTG", "HOSE", None, "VietinBank", "Ngân hàng", "2026-11-18 20:00:00"],
])


def prices(spec):
    rows = []
    for sym, n in spec.items():
        for i, d in enumerate(pd.bdate_range("2026-09-01", periods=n)):
            rows.append({"symbol": sym, "trading_date": d, "close": 100.0 + i, "volume": 1000})
    return pd.DataFrame(rows)


def test_check_symbols_flags_unknown_and_non_stock_but_not_missing_type():
    r = uv.check_symbols(["FPT", "ZZZ", "E1VFVN30", "CTG"], SECURITIES)
    assert r == {"checked": True, "unknown": ["ZZZ"], "not_stock": ["E1VFVN30"]}      # CTG thiếu loại: không báo nhầm


def test_check_symbols_without_securities_is_not_checked():
    for empty in (None, pd.DataFrame(), pd.DataFrame(columns=SECURITIES.columns)):
        assert uv.check_symbols(["FPT"], empty) == {"checked": False, "unknown": [], "not_stock": []}


def test_symbol_label_contains_symbol_name_and_sector_for_search():
    lab = uv.symbol_label("FPT", SECURITIES)
    assert lab == "FPT · Công ty Cổ phần FPT · Công nghệ thông tin"
    long = uv.symbol_label("VNM", SECURITIES)
    assert long.startswith("VNM · Công ty Cổ phần Sữa Việt Nam Vi") and "…" in long and long.endswith("Thực phẩm và đồ uống")
    assert uv.symbol_label("ZZZ", SECURITIES) == "ZZZ" and uv.symbol_label("FPT", None) == "FPT"
    assert uv.symbol_label("E1VFVN30", SECURITIES) == "E1VFVN30 · Quỹ ETF VN30"          # thiếu ngành thì bỏ phần ngành


def test_symbol_info_combines_securities_and_price_history():
    info = uv.symbol_info("FPT", SECURITIES, prices({"FPT": 12}))
    assert info["name"] == "Công ty Cổ phần FPT" and info["sector"] == "Công nghệ thông tin" and info["in_securities"]
    assert info["sessions"] == 12 and info["last_close"] == 111.0 and info["last_date"] == pd.bdate_range("2026-09-01", periods=12)[-1]
    none = uv.symbol_info("ZZZ", SECURITIES, prices({"FPT": 12}))
    assert none["securities_loaded"] and not none["in_securities"] and none["sessions"] == 0 and none["last_close"] is None
    assert uv.symbol_info("FPT", None, None)["securities_loaded"] is False


def test_describe_universe_status_levels_and_sorting():
    pr = prices({"FPT": 70, "VNM": 20})
    d = uv.describe_universe(["VNM", "FPT", "ZZZ", "FPT"], SECURITIES, pr)
    assert list(d["symbol"]) == ["FPT", "VNM", "ZZZ"]                      # bỏ trùng, sắp theo mã
    assert list(d["status"]) == [uv.STATUS_OK, uv.STATUS_SHORT, uv.STATUS_NONE]
    assert list(d["sessions"]) == [70, 20, 0] and pd.isna(d.loc[2, "last_date"]) and pd.isna(d.loc[2, "name"])
    assert uv.describe_universe([], SECURITIES, pr).empty
    assert list(uv.describe_universe(["FPT"], None, None)["status"]) == [uv.STATUS_NONE]


def test_securities_need_refresh_by_age_and_emptiness():
    now = dt.datetime(2026, 11, 22, 9, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=7)))
    assert uv.securities_need_refresh(None, now) and uv.securities_need_refresh(pd.DataFrame(), now)
    assert not uv.securities_need_refresh(SECURITIES, now)                         # 18/11 so với 22/11: 3,5 ngày
    old = SECURITIES.assign(updated_at="2026-11-10 08:00:00")
    assert uv.securities_need_refresh(old, now)
    assert uv.securities_need_refresh(SECURITIES.drop(columns="updated_at"), now)
    assert uv.securities_need_refresh(SECURITIES.assign(updated_at="rác"), now)
    assert not uv.securities_need_refresh(SECURITIES, dt.datetime(2026, 11, 20))   # now không có múi giờ vẫn dùng được