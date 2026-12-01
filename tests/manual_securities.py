
from ssi_client import get_access_token, fetch_securities

SELECTED_SYMBOLS = [
    "FPT", "VNM", "HPG", "MBB", "VCB",
    "ACB", "TCB", "CTG", "SSI", "MWG",
    "VIC", "VHM", "GAS", "KBC", "REE"
]

token = get_access_token()
securities = fetch_securities(token, "HOSE")

stocks = {
    item["symbol"]: item
    for item in securities
    if item.get("stockType") == "Stock"
}

print("KIỂM TRA DANH SÁCH 15 MÃ HOSE")
print("-" * 55)

valid_symbols = []

for symbol in SELECTED_SYMBOLS:
    item = stocks.get(symbol)

    if item:
        valid_symbols.append(symbol)
        print(
            f"[OK] {symbol} - "
            f"{item.get('symbolNameVi')} - "
            f"{item.get('icbName')}"
        )
    else:
        print(f"[NOT FOUND] {symbol}")

print("-" * 55)
print("Số mã hợp lệ:", len(valid_symbols))
print("Số mã không tìm thấy:", len(SELECTED_SYMBOLS) - len(valid_symbols))
