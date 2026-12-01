"""Logic thuần cho vũ trụ cổ phiếu: đối chiếu mã với danh mục chứng khoán SSI, mô tả độ phủ dữ liệu, thông tin một mã.

Không truy cập database hay mạng: nhận DataFrame đã làm sạch (securities, prices) nên kiểm thử được độc lập.
"""
from __future__ import annotations

import pandas as pd

OTHER_OPTION = "__other__"          # lựa chọn "Nhập mã khác..." trong ô chọn mã
SECURITIES_MAX_AGE_DAYS = 7          # danh mục chứng khoán cũ hơn mức này thì tự tải lại khi đồng bộ
MIN_SESSIONS = 60                    # số phiên tạm đủ để tính biến động (khớp risk_engine.OBS_RELIABLE)
LABEL_NAME_MAX = 34

STATUS_OK, STATUS_SHORT, STATUS_NONE = "Đủ dữ liệu", "Ít phiên", "Chưa có giá"


def _sec_index(securities: pd.DataFrame | None) -> pd.DataFrame:
    if securities is None or securities.empty or "symbol" not in securities:
        return pd.DataFrame()
    return securities.drop_duplicates("symbol").set_index("symbol")


def _clean(v):
    """Chuỗi sạch hoặc None (NaN, rỗng đều coi là không có)."""
    return None if v is None or pd.isna(v) or not str(v).strip() else str(v).strip()


def check_symbols(symbols, securities: pd.DataFrame | None) -> dict:
    """Đối chiếu mã với danh mục chứng khoán SSI. `checked` False nghĩa là chưa có danh mục để đối chiếu.

    unknown: mã không có trong danh mục; not_stock: mã có trong danh mục nhưng không phải cổ phiếu (quỹ, chứng quyền...).
    Mã thiếu loại (stockType rỗng) được coi là cổ phiếu để không báo nhầm."""
    sec = _sec_index(securities)
    if sec.empty:
        return {"checked": False, "unknown": [], "not_stock": []}
    unknown = [s for s in symbols if s not in sec.index]
    not_stock = []
    for s in symbols:
        if s in sec.index:
            t = _clean(sec.loc[s].get("stock_type"))
            if t and t.lower() != "stock":
                not_stock.append(s)
    return {"checked": True, "unknown": unknown, "not_stock": not_stock}


def symbol_info(symbol: str, securities: pd.DataFrame | None, prices: pd.DataFrame | None) -> dict:
    """Thông tin hiển thị cho một mã: tên, ngành, giá đóng cửa gần nhất, số phiên đã có."""
    sec = _sec_index(securities)
    in_sec = bool(not sec.empty and symbol in sec.index)
    row = sec.loc[symbol] if in_sec else None
    info = {"symbol": symbol, "in_securities": in_sec, "securities_loaded": not sec.empty,
            "name": _clean(row.get("name_vi")) if in_sec else None,
            "sector": _clean(row.get("icb_name")) if in_sec else None,
            "stock_type": _clean(row.get("stock_type")) if in_sec else None,
            "last_close": None, "last_date": None, "sessions": 0}
    if prices is not None and not prices.empty:
        p = prices[prices["symbol"] == symbol]
        if not p.empty:
            last = p.sort_values("trading_date").iloc[-1]
            info.update(last_close=float(last["close"]), last_date=pd.Timestamp(last["trading_date"]), sessions=int(len(p)))
    return info


def symbol_label(symbol: str, securities: pd.DataFrame | None) -> str:
    """Nhãn trong ô chọn mã: gõ mã, tên hoặc ngành đều lọc được vì cả ba nằm trong nhãn."""
    sec = _sec_index(securities)
    if sec.empty or symbol not in sec.index:
        return symbol
    name, sector = _clean(sec.loc[symbol].get("name_vi")), _clean(sec.loc[symbol].get("icb_name"))
    parts = [symbol]
    if name and name.upper() != symbol:
        parts.append(name if len(name) <= LABEL_NAME_MAX else name[:LABEL_NAME_MAX - 1].rstrip() + "…")
    if sector:
        parts.append(sector)
    return " · ".join(parts)


def describe_universe(symbols, securities: pd.DataFrame | None, prices: pd.DataFrame | None,
                      min_sessions: int = MIN_SESSIONS) -> pd.DataFrame:
    """Bảng độ phủ dữ liệu của vũ trụ: mỗi mã một dòng (tên, ngành, số phiên, phiên gần nhất, trạng thái)."""
    cols = ["symbol", "name", "sector", "sessions", "last_date", "status"]
    if not symbols:
        return pd.DataFrame(columns=cols)
    counts = prices.groupby("symbol").size() if prices is not None and not prices.empty else pd.Series(dtype=int)
    lasts = prices.groupby("symbol")["trading_date"].max() if prices is not None and not prices.empty else pd.Series(dtype="datetime64[ns]")
    sec = _sec_index(securities)
    rows = []
    for s in sorted(dict.fromkeys(symbols)):
        n = int(counts.get(s, 0))
        rows.append({
            "symbol": s,
            "name": _clean(sec.loc[s].get("name_vi")) if not sec.empty and s in sec.index else None,
            "sector": _clean(sec.loc[s].get("icb_name")) if not sec.empty and s in sec.index else None,
            "sessions": n,
            "last_date": lasts.get(s) if n else pd.NaT,
            "status": STATUS_OK if n >= min_sessions else STATUS_SHORT if n > 0 else STATUS_NONE,
        })
    return pd.DataFrame(rows, columns=cols)


def securities_need_refresh(securities: pd.DataFrame | None, now, max_age_days: int = SECURITIES_MAX_AGE_DAYS) -> bool:
    """True nếu chưa có danh mục chứng khoán hoặc đã cũ hơn max_age_days (so theo giờ Việt Nam)."""
    if securities is None or securities.empty or "updated_at" not in securities:
        return True
    stamp = pd.to_datetime(
        securities["updated_at"],
        format="%Y-%m-%d %H:%M:%S",
        errors="coerce"
    ).max()
    if pd.isna(stamp):
        return True
    now = pd.Timestamp(now)
    if now.tzinfo is not None:
        now = now.tz_localize(None)        # giữ nguyên giờ treo tường (UTC+7)
    return (now - stamp) > pd.Timedelta(days=max_age_days)