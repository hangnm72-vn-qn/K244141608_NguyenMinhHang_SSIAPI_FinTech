import sqlite3
import pandas as pd

from risk_engine import compute_risk

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "data" / "portfolio_risk_advisor.db"

symbols = [
    "FPT", "VNM", "HPG", "MBB", "VCB",
    "ACB", "TCB", "CTG", "SSI", "MWG",
    "VIC", "VHM", "GAS", "KBC", "REE"
]
# 1. Đọc dữ liệu giá từ SQLite (chỉ đọc, không chỉnh sửa CSDL)
conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)

placeholders = ",".join("?" for _ in symbols)

sql = f"""
SELECT symbol, trading_date, close, volume
FROM price_history
WHERE symbol IN ({placeholders})
ORDER BY trading_date
"""

print("DEBUG - Số mã:", len(symbols))
print("DEBUG - Số dấu ?: ", sql.count("?"))
print("DEBUG - SQL:", sql)
print("DEBUG - Số tham số:", len(symbols))

prices = pd.read_sql_query(
    sql,
    conn,
    params=tuple(symbols)
)

conn.close()

if prices.empty:
    raise ValueError("Không tìm thấy dữ liệu giá.")

# 2. Lấy giá đóng cửa mới nhất của từng mã
latest = (
    prices.sort_values("trading_date")
    .groupby("symbol")
    .tail(1)
    .set_index("symbol")["close"]
)

missing = [s for s in symbols if s not in latest.index]

if missing:
    raise ValueError(f"Thiếu giá mới nhất của các mã: {missing}")

# 3. Tạo danh mục giả lập: mỗi mã nắm giữ 100 cổ phiếu
portfolio = pd.DataFrame({
    "symbol": symbols,
    "quantity": [100] * len(symbols),
    "return_pct": [0.0] * len(symbols)
})

portfolio["market_value"] = (
    portfolio["quantity"] *
    portfolio["symbol"].map(latest)
)

total_value = float(portfolio["market_value"].sum())

portfolio["weight"] = (
    portfolio["market_value"] / total_value * 100
)

# 4. Chạy Risk Engine
result = compute_risk(
    portfolio=portfolio,
    prices=prices,
    total_value=total_value
)

if not result:
    raise ValueError("Risk Engine không trả về kết quả.")

# 5. Hiển thị kết quả
print("\n===== DANH MỤC GIẢ LẬP =====")
print(portfolio.to_string(index=False))

print("\n===== TỔNG QUAN RỦI RO =====")
for key in [
    "hhi", "effective_n", "top_symbol", "top_weight",
    "n_assets", "volatility", "mdd",
    "var95_pct", "var95_vnd", "observations",
    "start_date", "end_date", "reliability", "overall"
]:
    print(f"{key}: {result.get(key)}")

print("\n===== ĐÓNG GÓP RỦI RO TỪNG MÃ =====")
print(result["per_asset"].to_string(index=False))

print("\n===== MA TRẬN TƯƠNG QUAN =====")
print(result["corr"])

print("\n===== KIỂM TRA TỰ ĐỘNG =====")
print("Số mã:", result["n_assets"])
print("Số phiên quan sát:", result["observations"])
print("Tổng trọng số:", portfolio["weight"].sum())

risk_share = result["per_asset"]["risk_share"]
print("Tổng tỷ trọng đóng góp rủi ro:", risk_share.sum())

assert result["n_assets"] == 15
assert result["observations"] >= 20
assert len(result["corr"]) == 15
assert result["corr"].shape == (15, 15)
assert len(result["per_asset"]) == 15
assert not result["excluded"]

assert abs(portfolio["weight"].sum() - 100) < 1e-6
assert abs(risk_share.sum() - 100) < 1e-4

print("\nTEST 10.3: PASS")
