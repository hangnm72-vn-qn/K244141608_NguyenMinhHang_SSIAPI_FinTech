
import pandas as pd
from risk_engine import compute_risk, price_matrix

portfolio = pd.DataFrame({
    "symbol": ["FPT", "VNM"],
    "quantity": [100, 100],
    "weight": [60.0, 40.0],
    "return_pct": [5.0, 3.0]
})

dates = pd.bdate_range("2026-10-01", periods=10)

fpt_close = [
    100, 102, 0, 105, -10,
    108, 110, float("nan"), 113, 115
]

vnm_close = [
    80, 81, 82, 0, 84,
    85, -5, 87, 88, 90
]

prices = pd.DataFrame({
    "symbol": ["FPT"] * 10 + ["VNM"] * 10,
    "trading_date": list(dates.strftime("%Y/%m/%d")) * 2,
    "close": fpt_close + vnm_close,
    "volume": [1000000] * 10 + [800000] * 10
})

# Kiểm tra ma trận giá sau khi làm sạch
matrix = price_matrix(prices, ["FPT", "VNM"])

print("\n===== MA TRẬN GIÁ SAU LÀM SẠCH =====")
print(matrix)

result = compute_risk(
    portfolio=portfolio,
    prices=prices,
    total_value=10000000
)

print("\n===== TEST 11.7 =====")
print("Số mã danh mục:", result["n_assets"])
print("Số phiên quan sát:", result["observations"])
print("Mã bị loại:", result["excluded"])
print("Biến động:", result["volatility"])
print("VaR 95%:", result["var95_pct"])
print("MDD:", result["mdd"])

print("\n===== ĐÓNG GÓP RỦI RO =====")
print(result["per_asset"].to_string(index=False))

# Không được tồn tại giá <= 0 sau khi làm sạch
assert not (matrix.stack() <= 0).any()

# Giá không hợp lệ phải trở thành NaN
assert pd.isna(matrix.loc[dates[2].strftime("%Y/%m/%d"), "FPT"])
assert pd.isna(matrix.loc[dates[4].strftime("%Y/%m/%d"), "FPT"])
assert pd.isna(matrix.loc[dates[3].strftime("%Y/%m/%d"), "VNM"])

# Hai mã vẫn có dữ liệu hợp lệ để phân tích
assert result["n_assets"] == 2
assert result["excluded"] == []
assert result["observations"] > 0

assert not pd.isna(result["volatility"])
assert not pd.isna(result["var95_pct"])

assert abs(result["per_asset"]["risk_share"].sum() - 100) < 1e-4

print("\nTEST 11.7: PASS")
