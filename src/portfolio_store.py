"""Lớp lưu trữ SQLite: sổ danh mục, nhật ký giao dịch, đọc và làm sạch dữ liệu.

Chỉ ghi sổ nội bộ trong database; không có kết nối nào tới hệ thống đặt lệnh.
Mọi hàm nhận đường dẫn database để có thể kiểm thử với database tạm.
"""
from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

import ssi_client

logger = logging.getLogger("portfolio_store")
SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,10}$")
SCHEMA_VERSION = 1   # 1: mọi dấu thời gian lưu theo giờ Việt Nam (UTC+7); 0: bản cũ dùng CURRENT_TIMESTAMP (UTC)


def _now() -> str:
    """Dấu thời gian hiện tại theo giờ Việt Nam (UTC+7), cùng định dạng với nhật ký cập nhật SSI."""
    return ssi_client.now_vn().strftime("%Y-%m-%d %H:%M:%S")


class PortfolioError(ValueError):
    """Lỗi nghiệp vụ có thông điệp để hiển thị trực tiếp cho người dùng."""


# ---------------------------------------------------------------- kiểm tra đầu vào
def clean_symbol(symbol) -> str:
    s = str(symbol or "").strip().upper()
    if not SYMBOL_RE.match(s):
        raise PortfolioError("Mã cổ phiếu không hợp lệ: chỉ gồm chữ và số, dài 2 đến 10 ký tự.")
    return s


def _positive_int(value, label) -> int:
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise PortfolioError(f"{label} phải là số.") from None
    if isinstance(value, bool) or not np.isfinite(f) or f != int(f) or f <= 0:
        raise PortfolioError(f"{label} phải là số nguyên lớn hơn 0.")
    return int(f)


def _positive_price(value, label) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise PortfolioError(f"{label} phải là số.") from None
    if not np.isfinite(f) or f <= 0:
        raise PortfolioError(f"{label} phải lớn hơn 0.")
    return f


# ---------------------------------------------------------------- kết nối
def ensure_schema(conn: sqlite3.Connection) -> None:
    ssi_client.ensure_tables(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS portfolio_holdings (
        id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL UNIQUE,
        quantity INTEGER NOT NULL CHECK(quantity > 0), avg_cost REAL NOT NULL CHECK(avg_cost >= 0),
        created_at TEXT DEFAULT (datetime('now','+7 hours')), updated_at TEXT DEFAULT (datetime('now','+7 hours')))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS portfolio_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL, transaction_type TEXT NOT NULL,
        quantity INTEGER NOT NULL, price REAL NOT NULL, avg_cost_before REAL, avg_cost_after REAL,
        realized_pnl REAL DEFAULT 0, created_at TEXT DEFAULT (datetime('now','+7 hours')))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS universe (
        name TEXT NOT NULL, symbol TEXT NOT NULL, added_at TEXT DEFAULT (datetime('now','+7 hours')), PRIMARY KEY (name, symbol))""")
    conn.commit()


_TIME_COLUMNS = (("portfolio_transactions", ("created_at",)), ("portfolio_holdings", ("created_at", "updated_at")),
                 ("universe", ("added_at",)))


def _migrate_timestamps(conn: sqlite3.Connection, db_path) -> None:
    """Bản cũ ghi dấu thời gian bằng CURRENT_TIMESTAMP của SQLite (UTC) nên lệch 7 giờ so với giờ Việt Nam.
    Chuyển các dòng cũ sang UTC+7 đúng một lần (đánh dấu bằng PRAGMA user_version) và sao lưu trước khi sửa."""
    if conn.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION:
        return
    n_rows = sum(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t, _ in _TIME_COLUMNS)
    if n_rows:
        backup = Path(db_path).with_suffix(".before_tz_fix.db")
        if not backup.exists():
            dest = sqlite3.connect(backup)
            try:
                conn.backup(dest)
            finally:
                dest.close()
            logger.info("Đã sao lưu %s trước khi chuyển dấu thời gian sang UTC+7", backup.name)
        for table, cols in _TIME_COLUMNS:
            for col in cols:
                conn.execute(f"UPDATE {table} SET {col} = datetime({col}, '+7 hours') WHERE {col} IS NOT NULL")
        logger.info("Đã chuyển %d dòng dấu thời gian cũ từ UTC sang UTC+7", n_rows)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def connect(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(Path(db_path))
    ensure_schema(conn)
    _migrate_timestamps(conn, db_path)
    return conn


def _write(db_path, steps):
    """Chạy các lệnh ghi trong một giao dịch SQLite: lỗi thì hoàn tác toàn bộ."""
    conn = connect(db_path)
    try:
        out = steps(conn.cursor())
        conn.commit()
        return out
    except PortfolioError as e:  # lỗi nghiệp vụ mong đợi: không phải sự cố hệ thống
        conn.rollback()
        logger.info("Từ chối thao tác danh mục: %s", e)
        raise
    except Exception:
        conn.rollback()
        logger.exception("Ghi sổ danh mục thất bại, đã hoàn tác")
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------- nghiệp vụ danh mục
def add_to_holding(db_path, symbol, qty, price) -> dict:
    """Mua mới hoặc mua thêm; giá vốn bình quân gia quyền theo số lượng."""
    symbol, qty, price = clean_symbol(symbol), _positive_int(qty, "Số lượng"), _positive_price(price, "Giá mua")

    def steps(cur):
        row = cur.execute("SELECT quantity, avg_cost FROM portfolio_holdings WHERE symbol=?", (symbol,)).fetchone()
        old_q, old_c = (int(row[0]), float(row[1])) if row else (0, 0.0)
        total = old_q + qty
        new_c = (old_q * old_c + qty * price) / total
        if row:
            cur.execute("UPDATE portfolio_holdings SET quantity=?, avg_cost=?, updated_at=? WHERE symbol=?",
                        (total, new_c, _now(), symbol))
        else:
            cur.execute("INSERT INTO portfolio_holdings (symbol, quantity, avg_cost, created_at, updated_at) VALUES (?,?,?,?,?)",
                        (symbol, total, new_c, _now(), _now()))
        cur.execute("INSERT INTO portfolio_transactions (symbol, transaction_type, quantity, price, avg_cost_before, "
                    "avg_cost_after, realized_pnl, created_at) VALUES (?, 'BUY', ?, ?, ?, ?, 0, ?)",
                    (symbol, qty, price, old_c if row else None, new_c, _now()))
        return {"existing": bool(row), "total": total, "avg": new_c}
    return _write(db_path, steps)


def sell_from_holding(db_path, symbol, qty, price) -> dict:
    """Bán bớt hoặc bán hết; giá vốn bình quân giữ nguyên, lãi lỗ thực hiện = (giá bán - giá vốn) × số lượng."""
    symbol, qty, price = clean_symbol(symbol), _positive_int(qty, "Số lượng"), _positive_price(price, "Giá bán")

    def steps(cur):
        row = cur.execute("SELECT quantity, avg_cost FROM portfolio_holdings WHERE symbol=?", (symbol,)).fetchone()
        if not row:
            raise PortfolioError(f"Không tìm thấy {symbol} trong danh mục.")
        have, avg = int(row[0]), float(row[1])
        if qty > have:
            raise PortfolioError(f"Số lượng bán ({qty:,}) vượt quá số đang nắm giữ ({have:,}).")
        left, pnl = have - qty, (price - avg) * qty
        if left == 0:
            cur.execute("DELETE FROM portfolio_holdings WHERE symbol=?", (symbol,))
        else:
            cur.execute("UPDATE portfolio_holdings SET quantity=?, updated_at=? WHERE symbol=?", (left, _now(), symbol))
        cur.execute("INSERT INTO portfolio_transactions (symbol, transaction_type, quantity, price, avg_cost_before, "
                    "avg_cost_after, realized_pnl, created_at) VALUES (?, 'SELL', ?, ?, ?, ?, ?, ?)",
                    (symbol, qty, price, avg, avg if left else 0.0, pnl, _now()))
        return {"left": left, "pnl": pnl}
    return _write(db_path, steps)


def set_holding(db_path, symbol, qty, avg_cost) -> None:
    """Sửa số lượng và giá vốn của vị thế nhập sai. Không tạo giao dịch và không tính lãi lỗ."""
    symbol, qty = clean_symbol(symbol), _positive_int(qty, "Số lượng")
    avg_cost = _positive_price(avg_cost, "Giá vốn")

    def steps(cur):
        n = cur.execute("UPDATE portfolio_holdings SET quantity=?, avg_cost=?, updated_at=? WHERE symbol=?",
                        (qty, avg_cost, _now(), symbol)).rowcount
        if n == 0:
            raise PortfolioError(f"Không tìm thấy {symbol} trong danh mục.")
    _write(db_path, steps)


def remove_holding(db_path, symbol) -> None:
    symbol = clean_symbol(symbol)

    def steps(cur):
        if cur.execute("DELETE FROM portfolio_holdings WHERE symbol=?", (symbol,)).rowcount == 0:
            raise PortfolioError(f"Không tìm thấy {symbol} trong danh mục.")
    _write(db_path, steps)


# ---------------------------------------------------------------- vũ trụ cổ phiếu (ví dụ VN100)
def parse_symbols(text: str):
    """Tách danh sách mã từ văn bản (dấu phẩy, khoảng trắng, xuống dòng). Trả về (mã hợp lệ không trùng, mã bị loại)."""
    tokens = [t for t in re.split(r"[\s,;]+", str(text or "").upper()) if t]
    valid, bad = [], []
    for t in tokens:
        (valid if SYMBOL_RE.match(t) else bad).append(t)
    return list(dict.fromkeys(valid)), list(dict.fromkeys(bad))


def get_universe(db_path, name: str = "VN100") -> list[str]:
    conn = connect(db_path)
    try:
        return [r[0] for r in conn.execute("SELECT symbol FROM universe WHERE name=? ORDER BY symbol", (name,))]
    finally:
        conn.close()


def set_universe(db_path, symbols, name: str = "VN100") -> int:
    """Thay toàn bộ danh sách mã của một vũ trụ. Mã sai định dạng bị từ chối cả lô (không lưu một nửa)."""
    clean, bad = parse_symbols(" ".join(symbols) if not isinstance(symbols, str) else symbols)
    if bad:
        raise PortfolioError("Mã không hợp lệ: " + ", ".join(bad[:10]))
    if not clean:
        raise PortfolioError("Danh sách mã đang trống.")

    def steps(cur):
        cur.execute("DELETE FROM universe WHERE name=?", (name,))
        cur.executemany("INSERT INTO universe (name, symbol, added_at) VALUES (?,?,?)", [(name, s, _now()) for s in clean])
    _write(db_path, steps)
    return len(clean)


def load_securities(db_path) -> pd.DataFrame:
    conn = connect(db_path)
    try:
        df = pd.read_sql_query("SELECT symbol, board, stock_type, name_vi, icb_name, updated_at FROM securities", conn)
    finally:
        conn.close()
    if not df.empty:
        df["symbol"] = df["symbol"].astype(str).str.upper().str.strip()
    return df


# ---------------------------------------------------------------- đọc dữ liệu
def load_transactions(db_path, limit: int = 100) -> pd.DataFrame:
    conn = connect(db_path)
    try:
        return pd.read_sql_query("SELECT created_at, symbol, transaction_type, quantity, price, realized_pnl "
                                 "FROM portfolio_transactions ORDER BY id DESC LIMIT ?", conn, params=(int(limit),))
    finally:
        conn.close()


def clean_holdings(raw: pd.DataFrame):
    warnings: list[str] = []
    if raw.empty:
        return raw.copy(), warnings
    df = raw.copy()
    df["symbol"] = df["symbol"].astype(str).str.upper().str.strip()
    for col in ("quantity", "avg_cost"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    bad = df["quantity"].isna() | df["avg_cost"].isna() | (df["quantity"] <= 0) | (df["avg_cost"] < 0) | ~df["symbol"].str.match(SYMBOL_RE)
    if bad.any():
        warnings.append(f"Đã bỏ {int(bad.sum())} dòng danh mục không hợp lệ (số lượng, giá vốn hoặc mã sai).")
    df = df[~bad]
    if df["symbol"].duplicated().any():
        warnings.append("Có mã xuất hiện nhiều dòng trong danh mục; đã gộp lại theo số lượng và giá vốn bình quân.")
        df = (df.assign(cost=df["quantity"] * df["avg_cost"]).groupby("symbol", as_index=False)
              .agg(quantity=("quantity", "sum"), cost=("cost", "sum")))
        df["avg_cost"] = df["cost"] / df["quantity"]
        df = df.drop(columns="cost")
    return df[["symbol", "quantity", "avg_cost"]].reset_index(drop=True), warnings


def clean_prices(raw: pd.DataFrame):
    warnings: list[str] = []
    if raw.empty:
        return raw.copy(), warnings
    df = raw.copy()
    df["symbol"] = df["symbol"].astype(str).str.upper().str.strip()
    date_text = df["trading_date"].astype(str).str[:10].str.replace("-", "/", regex=False)
    df["trading_date"] = pd.to_datetime(date_text, format="%Y/%m/%d", errors="coerce")
    for col in ("open", "high", "low", "close", "volume", "value"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    bad = df["trading_date"].isna() | df["close"].isna() | (df["close"] <= 0)
    if bad.any():
        warnings.append(f"Đã bỏ {int(bad.sum())} dòng giá thiếu ngày hợp lệ hoặc giá đóng cửa không dương.")
    df = df[~bad].copy()
    for col in ("open", "high", "low"):
        df.loc[df[col] <= 0, col] = np.nan
    df.loc[df["volume"] < 0, "volume"] = np.nan
    dup = df.duplicated(["symbol", "trading_date"], keep="last")
    if dup.any():
        warnings.append(f"Đã gộp {int(dup.sum())} dòng giá trùng ngày (giữ dòng sau cùng).")
        df = df[~dup]
    return df.sort_values(["symbol", "trading_date"]).reset_index(drop=True), warnings


def load_tables(db_path):
    """Trả về (danh mục, giá, nhật ký cập nhật, cảnh báo chất lượng dữ liệu) đã làm sạch."""
    conn = connect(db_path)
    try:
        h = pd.read_sql_query("SELECT symbol, quantity, avg_cost FROM portfolio_holdings", conn)
        p = pd.read_sql_query("SELECT symbol, trading_date, open, high, low, close, volume, value FROM price_history", conn)
        log = pd.read_sql_query("SELECT * FROM data_update_log ORDER BY id DESC LIMIT 50", conn)
    finally:
        conn.close()
    h, w1 = clean_holdings(h)
    p, w2 = clean_prices(p)
    return h, p, log, w1 + w2