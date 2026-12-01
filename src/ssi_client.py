"""Lớp kết nối SSI FastConnect: lấy token, tải OHLCV ngày, lưu SQLite và ghi nhật ký cập nhật.

Chỉ đọc dữ liệu thị trường. Không có chức năng đặt, sửa hay hủy lệnh.
Khóa truy cập đọc từ biến môi trường / tệp .env (SSI_API_KEY, SSI_API_SECRET).
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone

import requests
from pathlib import Path
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)
logger = logging.getLogger("ssi_client")

VN_TZ = timezone(timedelta(hours=7))  # Asia/Ho_Chi_Minh, không có giờ mùa hè
BASE_URL = "https://api.ssi.com.vn/api/v3"
TOKEN_URL = f"{BASE_URL}/auth/token"
OHLC_URL = f"{BASE_URL}/data/ohlc"
MIN_INTERVAL = 0.25   # giữ dưới 5 yêu cầu/giây
PAGE_SIZE = 100       # số nến mỗi trang
MAX_PAGES = 12        # chặn vòng lặp phân trang (tối đa 1.200 phiên mỗi lần gọi)
MAX_DAYS = 800        # khoảng lịch sử tối đa mỗi lần tải (khoảng hơn 2 năm)
OVERLAP_DAYS = 7      # khi cập nhật gia tăng, tải lại 7 ngày cuối để nhận dữ liệu điều chỉnh muộn
SECURITIES_URL = f"{BASE_URL}/data/securitiesByBoard"
SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,10}$")


class SSIError(RuntimeError):
    """Lỗi có thông điệp đủ rõ để hiển thị cho người dùng."""


def now_vn() -> datetime:
    return datetime.now(VN_TZ)


def credentials_configured() -> bool:
    return bool(os.getenv("SSI_API_KEY") and os.getenv("SSI_API_SECRET"))


def get_access_token() -> str:
    if not credentials_configured():
        raise SSIError("Chưa cấu hình SSI_API_KEY / SSI_API_SECRET trong tệp .env.")
    try:
        r = requests.post(TOKEN_URL, json={"apiKey": os.getenv("SSI_API_KEY"),
                                           "apiSecret": os.getenv("SSI_API_SECRET")}, timeout=20)
        r.raise_for_status()
        token = r.json().get("accessToken")
    except requests.HTTPError as e:
        raise SSIError(f"SSI từ chối xác thực (HTTP {e.response.status_code}). Kiểm tra lại khóa và IP đã đăng ký.") from e
    except ValueError as e:  # phải đứng trước RequestException: requests.JSONDecodeError kế thừa cả hai
        raise SSIError("Phản hồi xác thực của SSI không phải JSON hợp lệ.") from e
    except requests.RequestException as e:
        raise SSIError(f"Không kết nối được SSI: {type(e).__name__}.") from e
    if not token:
        raise SSIError("Phản hồi của SSI không có accessToken.")
    return token


def _get_json(url: str, params: dict, token: str, label: str):
    """GET có xử lý 429 (thử lại một lần) và quy mọi lỗi về SSIError có thông điệp rõ."""
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        for attempt in (1, 2):
            r = requests.get(url, params=params, timeout=20, headers=headers)
            if r.status_code == 429 and attempt == 1:  # vượt giới hạn tần suất: chờ rồi thử lại một lần
                logger.warning("%s: SSI trả 429, chờ 1 giây rồi thử lại", label)
                time.sleep(1.0)
                continue
            r.raise_for_status()
            return r.json()
    except requests.HTTPError as e:
        code = e.response.status_code
        msg = "vượt giới hạn tần suất của SSI, hãy thử lại sau" if code == 429 else f"SSI trả lỗi HTTP {code}"
        raise SSIError(f"{label}: {msg}.") from e
    except ValueError as e:  # phải đứng trước RequestException: requests.JSONDecodeError kế thừa cả hai
        raise SSIError(f"{label}: phản hồi không phải JSON hợp lệ.") from e
    except requests.RequestException as e:
        raise SSIError(f"{label}: lỗi kết nối ({type(e).__name__}).") from e


def _extract_list(payload, label: str) -> list:
    """Lấy danh sách bản ghi từ phản hồi dạng {"data": [...]} hoặc danh sách trần; None nghĩa là không có dữ liệu."""
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if data is None:
        data = next((v for v in payload.values() if isinstance(v, list)), None)
    if data is None:
        return []
    if not isinstance(data, list):
        raise SSIError(f"{label}: định dạng dữ liệu SSI bất thường.")
    return data


def fetch_ohlc(token: str, symbol: str, days: int = 60) -> list[dict]:
    """Tải nến ngày, tự phân trang (mỗi trang 100 phiên) cho đến khi hết dữ liệu hoặc không còn ngày mới."""
    end = now_vn()
    start = end - timedelta(days=min(int(days), MAX_DAYS))
    out: list[dict] = []
    seen: set = set()
    for page in range(1, MAX_PAGES + 1):
        if page > 1:
            time.sleep(MIN_INTERVAL)
        params = {"symbol": symbol, "from": start.strftime("%Y/%m/%d 00:00:00"),
                  "to": end.strftime("%Y/%m/%d 23:59:59"), "timeFrame": "1d",
                  "pageIndex": page, "pageSize": PAGE_SIZE}
        data = _extract_list(_get_json(OHLC_URL, params, token, symbol), symbol)
        new = [c for c in data if isinstance(c, dict) and (c.get("tradingDate") or c.get("trading_date")) not in seen]
        if not new:
            break  # trang trống hoặc API lặp lại trang cũ
        seen.update(c.get("tradingDate") or c.get("trading_date") for c in new)
        out.extend(new)
        if len(data) < PAGE_SIZE:
            break
    return out


def fetch_securities(token: str, board: str = "HOSE") -> list[dict]:
    """Danh sách chứng khoán theo sàn (nhóm API thứ hai): mã, loại, tên, ngành ICB."""
    return [x for x in _extract_list(_get_json(SECURITIES_URL, {"board": board}, token, f"Danh mục {board}"),
                                     f"Danh mục {board}") if isinstance(x, dict)]


def fetch_index_securities(token: str, index: str = "VN100") -> list[dict]:
    """Lấy danh sách chứng khoán thuộc một chỉ số (ví dụ VN100) qua SSI FastConnect API v3.

    API v3 dùng chính endpoint securitiesByBoard với tham số ``index``.
    Theo tài liệu SSI, mỗi request chỉ truyền một trong ba tham số: symbol,
    board hoặc index. Phản hồi thành công là danh sách bản ghi có trường
    ``symbol``; hàm chuẩn hóa mã và loại bỏ bản ghi trùng.
    """
    index_code = str(index or "").strip().upper()
    if not index_code or not re.fullmatch(r"[A-Z0-9_-]{2,20}", index_code):
        raise SSIError("Mã chỉ số không hợp lệ.")

    payload = _get_json(
        SECURITIES_URL,
        {"index": index_code},
        token,
        f"Danh sách thành phần chỉ số {index_code}",
    )
    items = _extract_list(payload, f"Danh sách thành phần chỉ số {index_code}")

    # Chỉ giữ các bản ghi có mã chứng khoán hợp lệ; giữ nguyên các trường
    # metadata SSI trả về để app có thể dùng tên, sàn và ngành nếu cần.
    out: list[dict] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get("symbol") or "").strip().upper()
        if not SYMBOL_RE.fullmatch(symbol) or symbol in seen:
            continue
        row = dict(item)
        row["symbol"] = symbol
        out.append(row)
        seen.add(symbol)

    if not out:
        raise SSIError(
            f"SSI không trả về thành phần hợp lệ cho chỉ số {index_code}; "
            "không cập nhật Universe."
        )
    return out


def fetch_index_symbols(token: str, index: str = "VN100") -> list[str]:
    """Lấy riêng danh sách mã chứng khoán của một chỉ số, không trùng lặp."""
    return [item["symbol"] for item in fetch_index_securities(token, index)]


def ensure_tables(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS price_history (
        symbol TEXT NOT NULL, trading_date TEXT NOT NULL, open REAL, high REAL, low REAL,
        close REAL, volume INTEGER, value REAL, PRIMARY KEY (symbol, trading_date))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS securities (
        symbol TEXT PRIMARY KEY, board TEXT, stock_type TEXT, name_vi TEXT, icb_name TEXT, updated_at TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS data_update_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, fetched_at TEXT NOT NULL,
        rows_saved INTEGER DEFAULT 0, status TEXT NOT NULL, message TEXT)""")


def _norm_date(value) -> str | None:
    """Giữ định dạng YYYY/MM/DD như dữ liệu đã lưu để INSERT OR REPLACE không tạo bản ghi trùng."""
    if not value:
        return None
    return str(value)[:10].replace("-", "/")


def _num(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def save_candles(conn: sqlite3.Connection, symbol: str, candles: list[dict]) -> int:
    """Lưu các phiên hợp lệ; bỏ qua bản ghi thiếu ngày hoặc giá đóng cửa không dương."""
    saved = 0
    for c in candles:
        if not isinstance(c, dict):
            continue
        date, close = _norm_date(c.get("tradingDate") or c.get("trading_date")), _num(c.get("close"))
        if date is None or close is None or close <= 0:
            continue
        vol = _num(c.get("volume"))
        conn.execute(
            "INSERT OR REPLACE INTO price_history (symbol, trading_date, open, high, low, close, volume, value) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (symbol, date, _num(c.get("open")), _num(c.get("high")), _num(c.get("low")), close,
             int(vol) if vol is not None and vol >= 0 else None, _num(c.get("value"))))
        saved += 1
    return saved



def save_securities(conn: sqlite3.Connection, board: str, items: list[dict]) -> int:
    """Lưu metadata; ưu tiên tên Việt, dự phòng tên Anh và không ghi đè dữ liệu tốt bằng NULL."""
    saved = 0
    stamp = now_vn().strftime("%Y-%m-%d %H:%M:%S")

    for it in items:
        sym = str(it.get("symbol") or "").strip().upper()
        if not SYMBOL_RE.match(sym):
            continue

        name = it.get("symbolNameVi") or it.get("symbolNameEn")

        conn.execute(
            """INSERT INTO securities (symbol, board, stock_type, name_vi, icb_name, updated_at)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(symbol) DO UPDATE SET
                   board=COALESCE(excluded.board, securities.board),
                   stock_type=COALESCE(excluded.stock_type, securities.stock_type),
                   name_vi=COALESCE(excluded.name_vi, securities.name_vi),
                   icb_name=COALESCE(excluded.icb_name, securities.icb_name),
                   updated_at=excluded.updated_at""",
            (sym, board, it.get("stockType"), name, it.get("icbName"), stamp),
        )
        saved += 1

    return saved


def refresh_index_securities(db_path, index: str = "VN100") -> dict:
    """Tải và lưu metadata các mã thuộc chỉ số vào securities, không đụng đến lịch sử giá."""
    conn = sqlite3.connect(db_path)

    try:
        ensure_tables(conn)
        items = fetch_index_securities(get_access_token(), index)

        if not items:
            raise SSIError(f"SSI không trả về thành phần hợp lệ cho {index}.")

        rows = save_securities(conn, "HOSE", items)
        conn.commit()

        symbols = [
            str(item["symbol"]).strip().upper()
            for item in items
        ]

        return {
            "status": "OK",
            "rows": rows,
            "symbols": symbols,
            "message": f"Đã lưu metadata {rows} mã thuộc {index}."
        }

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def refresh_securities(db_path, board: str = "HOSE") -> dict:
    """Tải danh mục chứng khoán một sàn (tên, loại, ngành ICB) và lưu vào bảng securities."""
    conn = sqlite3.connect(db_path)
    try:
        ensure_tables(conn)
        try:
            items = fetch_securities(get_access_token(), board)
            if not items:
                status, rows, msg = "EMPTY", 0, "SSI không trả về danh mục chứng khoán."
            else:
                rows = save_securities(conn, board, items)
                status, msg = "OK", f"Đã lưu {rows} chứng khoán sàn {board}."
        except SSIError as e:
            status, rows, msg = "ERROR", 0, str(e)
        conn.execute("INSERT INTO data_update_log (symbol, fetched_at, rows_saved, status, message) VALUES (?,?,?,?,?)",
                     (f"SECURITIES:{board}", now_vn().strftime("%Y-%m-%d %H:%M:%S"), rows, status, msg))
        conn.commit()
        (logger.info if status == "OK" else logger.warning)("SSI danh mục %s: %s %s", board, status, msg)
        return {"symbol": f"SECURITIES:{board}", "rows": rows, "status": status, "message": msg}
    finally:
        conn.close()


def last_trading_dates(conn: sqlite3.Connection) -> dict:
    """Ngày giao dịch gần nhất đã lưu của từng mã (dùng để cập nhật gia tăng)."""
    out = {}
    for sym, d in conn.execute("SELECT symbol, MAX(trading_date) FROM price_history GROUP BY symbol"):
        try:
            out[sym] = datetime.strptime(str(d)[:10].replace("-", "/"), "%Y/%m/%d").date()
        except ValueError:
            continue
    return out


def refresh_symbols(db_path, symbols, days: int = 60, incremental: bool = False, progress=None) -> list[dict]:
    """Cập nhật giá cho danh sách mã. Mỗi mã có kết quả riêng, một mã lỗi không làm hỏng các mã khác.

    incremental=True: mã đã có dữ liệu chỉ tải từ ngày cuối đã lưu (cộng OVERLAP_DAYS), giúp cập nhật rổ 100 mã nhanh hơn.
    progress(done, total, symbol, status) được gọi sau mỗi mã để giao diện hiện thanh tiến độ."""
    symbols = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))
    results: list[dict] = []
    conn = sqlite3.connect(db_path)
    try:
        ensure_tables(conn)

        def log(sym, rows, status, msg):
            conn.execute("INSERT INTO data_update_log (symbol, fetched_at, rows_saved, status, message) VALUES (?,?,?,?,?)",
                         (sym, now_vn().strftime("%Y-%m-%d %H:%M:%S"), rows, status, msg))
            conn.commit()
            (logger.info if status == "OK" else logger.warning)("SSI %s: %s %s", sym, status, msg)
            results.append({"symbol": sym, "rows": rows, "status": status, "message": msg})

        try:
            token = get_access_token()
        except SSIError as e:
            log("*", 0, "ERROR", str(e))
            return results
        last = last_trading_dates(conn) if incremental else {}
        for i, sym in enumerate(symbols):
            if i:
                time.sleep(MIN_INTERVAL)
            if not SYMBOL_RE.match(sym):
                log(sym, 0, "ERROR", "Mã không hợp lệ.")
                if progress:
                    progress(i + 1, len(symbols), sym, "ERROR")
                continue
            try:
                span = days
                if sym in last:
                    span = max(min((now_vn().date() - last[sym]).days + OVERLAP_DAYS, MAX_DAYS), OVERLAP_DAYS)
                candles = fetch_ohlc(token, sym, span)
                if not candles:
                    log(sym, 0, "EMPTY", "SSI không trả về dữ liệu cho mã này.")
                    continue
                n = save_candles(conn, sym, candles)
                conn.commit()
                log(sym, n, "OK", f"Đã lưu {n} phiên.")
            except (SSIError, sqlite3.Error) as e:
                conn.rollback()
                log(sym, 0, "ERROR", str(e))
            finally:
                if progress:
                    progress(i + 1, len(symbols), sym, results[-1]["status"] if results else "")
    finally:
        conn.close()
    return results