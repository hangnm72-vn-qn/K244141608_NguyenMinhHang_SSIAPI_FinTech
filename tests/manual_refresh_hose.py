from ssi_client import refresh_symbols

symbols = [
    "FPT", "VNM", "HPG", "MBB", "VCB",
    "ACB", "TCB", "CTG", "SSI", "MWG",
    "VIC", "VHM", "GAS", "KBC", "REE"
]

results = refresh_symbols(
    "portfolio_risk_advisor.db",
    symbols,
    days=90
)

print("\nKẾT QUẢ CẬP NHẬT DỮ LIỆU HOSE")
for item in results:
    print(
        item["symbol"],
        "|", item["status"],
        "|", item["rows"], "phiên",
        "|", item["message"]
    )

print("\nTỔNG KẾT")
print("Số mã:", len(results))
print("Thành công:", sum(x["status"] == "OK" for x in results))
print("Không có dữ liệu:", sum(x["status"] == "EMPTY" for x in results))
print("Lỗi:", sum(x["status"] == "ERROR" for x in results))