
import sqlite3
import numpy as np
import pandas as pd

DB_PATH = "data/portfolio_risk_advisor.db"

symbols = ["DXG", "MSN", "VPL", "HAG"]

quantities = {
    "DXG": 100,
    "MSN": 50,
    "VPL": 50,
    "HAG": 100,
}

# 1. Đọc dữ liệu giá từ SQLite
with sqlite3.connect(DB_PATH) as conn:
    prices_raw = pd.read_sql_query(
        """
        SELECT symbol, trading_date, close
        FROM price_history
        WHERE symbol IN ('DXG', 'MSN', 'VPL', 'HAG')
        ORDER BY trading_date
        """,
        conn
    )

if prices_raw.empty:
    raise ValueError("Không tìm thấy dữ liệu giá trong database.")

prices_raw["trading_date"] = pd.to_datetime(
    prices_raw["trading_date"],
    format="%Y/%m/%d"
)

prices = prices_raw.pivot(
    index="trading_date",
    columns="symbol",
    values="close"
)

prices = prices.reindex(columns=symbols).sort_index()
prices = prices.ffill(limit=2)

if prices.iloc[-1].isna().any():
    raise ValueError("Thiếu giá mới nhất của một hoặc nhiều mã.")

# 2. Tính lợi suất trên các phiên chung
returns = prices.pct_change(fill_method=None)
returns = returns.dropna(how="any")

if returns.empty:
    raise ValueError("Không đủ dữ liệu để tính toán.")

# 3. Giá trị thị trường và tỷ trọng
latest_prices = prices.iloc[-1]
market_values = pd.Series(quantities) * latest_prices
total_value = market_values.sum()
weights = (market_values / total_value).reindex(symbols)

if total_value <= 0:
    raise ValueError("Tổng giá trị danh mục không hợp lệ.")

# 4. HHI
hhi = (weights ** 2).sum() * 10000

# 5. Biến động danh mục quy năm
portfolio_returns = returns @ weights
annual_volatility = (
    portfolio_returns.std(ddof=1) * np.sqrt(252) * 100
)

# 6. Mức sụt giảm tối đa (MDD)
portfolio_growth = (1 + portfolio_returns).cumprod()
wealth = pd.concat(
    [
        pd.Series([1.0]),
        portfolio_growth.reset_index(drop=True)
    ],
    ignore_index=True
)

drawdown = wealth / wealth.cummax() - 1
mdd = drawdown.min() * 100

# 7. VaR 95% trong một phiên
daily_sigma = portfolio_returns.std(ddof=1)
var_95 = 1.645 * daily_sigma * 100
var_money = 1.645 * daily_sigma * total_value

# 8. Đóng góp rủi ro
cov_matrix = returns.cov().values * 252
w = weights.values

portfolio_variance = w @ cov_matrix @ w

if portfolio_variance > 1e-18:
    risk_contribution = (
        w * (cov_matrix @ w) / portfolio_variance * 100
    )
else:
    risk_contribution = np.zeros(len(symbols))

# 9. Xuất kết quả
print("\n========== KIỂM CHỨNG ĐỘC LẬP ==========")

print("Số phiên lợi suất:", len(returns))
print("Từ ngày:", returns.index.min().strftime("%d/%m/%Y"))
print("Đến ngày:", returns.index.max().strftime("%d/%m/%Y"))

print("\n--- GIÁ TRỊ VÀ TỶ TRỌNG ---")
print("Tổng giá trị thị trường:", f"{total_value:,.0f} VND")

for symbol in symbols:
    print(
        f"{symbol}: "
        f"{market_values[symbol]:,.0f} VND | "
        f"{weights[symbol] * 100:.2f}%"
    )

print("\n--- CÁC CHỈ SỐ RỦI RO ---")
print("HHI:", round(hhi, 2))
print("Biến động năm:", f"{annual_volatility:.2f}%")
print("MDD:", f"{mdd:.2f}%")
print("VaR 95%:", f"{var_95:.2f}%")
print("VaR 95% quy tiền:", f"{var_money:,.0f} VND")

print("\n--- ĐÓNG GÓP RỦI RO ---")
for symbol, contribution in zip(symbols, risk_contribution):
    print(f"{symbol}: {contribution:.2f}%")

print("\n========================================")
