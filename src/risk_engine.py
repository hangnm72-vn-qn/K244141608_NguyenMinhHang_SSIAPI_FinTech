"""Lõi tính toán rủi ro danh mục (không phụ thuộc Streamlit để dễ kiểm thử).

Quy ước: tỷ trọng và các chỉ số phần trăm đều tính theo thang 0-100.
Mọi ngưỡng cảnh báo nằm trong THRESHOLDS để giao diện và báo cáo dùng chung một nguồn.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.tseries.offsets import BDay

TRADING_DAYS = 252
Z_95 = 1.645               # phân vị chuẩn một phía 95%
PARTICIPATION_RATE = 0.10  # giả định chỉ bán tối đa 10% khối lượng giao dịch mỗi phiên
LIQUIDITY_WINDOW = 10      # số phiên gần nhất để tính khối lượng bình quân

# (mức "Trung bình", mức "Cao"). Đây là ngưỡng tham khảo của dự án, không phải chuẩn chính thức.
THRESHOLDS = {
    "hhi": (1500.0, 2500.0),         # ngưỡng tập trung theo thông lệ chỉ số HHI (thang 0-10.000)
    "volatility": (20.0, 30.0),      # %/năm
    "drawdown": (5.0, 10.0),         # % sụt giảm tối đa (độ lớn)
    "liquidity_days": (1.0, 3.0),    # số phiên cần để thoát vị thế
}

# Cơ sở của từng ngưỡng, hiển thị trên giao diện. "calibrated" áp dụng khi có đủ dữ liệu rổ để hiệu chỉnh.
THRESHOLD_BASIS = {
    "hhi": ("Quy ước chỉ số HHI: 1.500 và 2.500 (thang 0 đến 10.000).", None),
    "volatility": ("Ngưỡng cố định 20% và 30% mỗi năm (quy ước của dự án).",
                   "Phân vị 33 và 67 của biến động các danh mục ngẫu nhiên cùng số mã, chọn từ rổ cổ phiếu đã nạp."),
    "drawdown": ("Ngưỡng cố định 5% và 10% (quy ước của dự án).",
                 "Phân vị 33 và 67 của sụt giảm tối đa các danh mục ngẫu nhiên cùng số mã, chọn từ rổ cổ phiếu đã nạp."),
    "liquidity_days": ("Quy ước: 1 và 3 phiên để thoát vị thế ở mức tham gia 10% khối lượng.", None),
}


def merge_thresholds(thresholds=None) -> dict:
    T = dict(THRESHOLDS)
    if thresholds:
        T.update({k: v for k, v in thresholds.items() if k in T})
    return T
LOSS_POSITION_PCT = -10.0   # vị thế lỗ từ 10% so với giá vốn thì nhắc chú ý
RISK_GAP_PP = 10.0          # đóng góp rủi ro vượt tỷ trọng từ 10 điểm % thì nhắc chú ý
STALE_DAYS = 4              # dữ liệu giá cũ hơn số ngày lịch này thì cảnh báo
OBS_MINIMUM = 20            # dưới mức này: chuỗi quá ngắn
OBS_RELIABLE = 60           # từ mức này: tạm đủ để tham khảo

MAX_FILL = 2                # giữ giá cũ tối đa 2 phiên liên tiếp khi thiếu giá (đình chỉ giao dịch, lỗi nguồn)
COVERAGE_MIN = 0.5          # mã có ít hơn 50% số phiên của mã dài nhất bị loại để không làm ngắn cả chuỗi
OBS_CALC_MIN = 5            # dưới số phiên này không chia rủi ro theo từng mã (ma trận hiệp phương sai vô nghĩa)

LEVEL_NAMES = ("Thấp", "Trung bình", "Cao")


# ---------------------------------------------------------------- vị thế
def compute_positions(holdings: pd.DataFrame, prices: pd.DataFrame):
    """Ghép danh mục với giá gần nhất. Trả về (bảng vị thế, tóm tắt). `weight` là tỷ trọng trong danh mục cổ phiếu (tổng 100)."""
    if holdings.empty or prices.empty:
        return pd.DataFrame(), {}
    latest = (
        prices.sort_values("trading_date").groupby("symbol").tail(1)
        [["symbol", "close", "trading_date"]]
        .rename(columns={"close": "current_price", "trading_date": "price_date"})
    )
    pf = holdings.merge(latest, on="symbol", how="left")
    missing = pf.loc[pf["current_price"].isna(), "symbol"].tolist()
    pf = pf.dropna(subset=["current_price"]).copy()
    if pf.empty:
        return pf, {"missing_symbols": missing}

    pf["invested_value"] = pf["quantity"] * pf["avg_cost"]
    pf["market_value"] = pf["quantity"] * pf["current_price"]
    pf["profit_loss"] = pf["market_value"] - pf["invested_value"]
    total_value = float(pf["market_value"].sum())
    total_cost = float(pf["invested_value"].sum())
    pf["weight"] = pf["market_value"] / total_value * 100 if total_value else 0.0
    pf["return_pct"] = np.where(pf["invested_value"] != 0,
                                pf["profit_loss"] / pf["invested_value"] * 100, 0.0)
    total_profit = total_value - total_cost
    summary = {
        "total_value": total_value,
        "portfolio_value": total_value,   # giữ khóa cũ để giao diện không phải đổi
        "total_cost": total_cost,
        "total_profit": total_profit,
        "total_return": total_profit / total_cost * 100 if total_cost else 0.0,
        "asset_count": len(pf),
        "latest_date": pf["price_date"].max(),
        "missing_symbols": missing,
    }
    return pf.reset_index(drop=True), summary


# ---------------------------------------------------------------- lợi suất
def price_matrix(prices: pd.DataFrame, symbols) -> pd.DataFrame:
    """Ma trận giá đóng cửa (ngày x mã). Engine tự bảo vệ: ngày về datetime, giá không dương hoặc không phải số thành NaN."""
    if prices is None or prices.empty or "symbol" not in prices:
        return pd.DataFrame()
    sel = prices[prices["symbol"].isin(list(symbols))].copy()
    if sel.empty:
        return pd.DataFrame()
    sel["trading_date"] = pd.to_datetime(sel["trading_date"].astype(str).str[:10].str.replace("-", "/", regex=False),
                                         format="%Y/%m/%d", errors="coerce")
    sel["close"] = pd.to_numeric(sel["close"], errors="coerce")
    sel = sel.dropna(subset=["trading_date"])
    sel.loc[sel["close"] <= 0, "close"] = np.nan
    if sel.empty:
        return pd.DataFrame()
    return sel.pivot_table(index="trading_date", columns="symbol", values="close", aggfunc="last", dropna=False).sort_index()


def return_matrix(matrix: pd.DataFrame, max_fill: int = MAX_FILL) -> pd.DataFrame:
    """Lợi suất đơn giản theo ngày.

    Giá thiếu tối đa `max_fill` phiên liên tiếp được giữ bằng giá phiên trước (cổ phiếu bị đình chỉ hoặc lỗi nguồn),
    không điền lợi suất bằng số bất kỳ. Khoảng thiếu dài hơn để NaN và ngày đó bị loại. Cách này tránh việc một mã
    thiếu giá làm mất cả hai phiên của toàn bộ danh mục (rất tốn khi rổ có 100 mã).
    """
    if matrix.empty:
        return matrix
    m = matrix.ffill(limit=max_fill) if max_fill else matrix
    return (m / m.shift(1) - 1).dropna(how="any")



def select_usable(mat: pd.DataFrame):
    """Chọn mã đủ dữ liệu trong khoảng thời gian chung.
    
    Tránh loại các mã mới bổ sung chỉ vì chúng có lịch sử
    ngắn hơn những mã đã được lưu từ trước.
    """
    if mat is None or mat.empty:
        return [], [], pd.DataFrame(), 0

    keep, excluded = [], []

    # 1. Loại mã không đủ dữ liệu hoặc không còn cập nhật gần đây
    for s in mat.columns:
        col = mat[s]

        if (
            col.count() >= 2
            and col.iloc[-(MAX_FILL + 1):].notna().any()
        ):
            keep.append(s)
        else:
            excluded.append(s)

    if not keep:
        return [], excluded, pd.DataFrame(), 0

    # 2. Xác định khoảng thời gian chung của các mã
    while keep:
        sub = mat[keep]

        first_dates = sub.apply(lambda col: col.first_valid_index())
        last_dates = sub.apply(lambda col: col.last_valid_index())

        common_start = first_dates.max()
        common_end = last_dates.min()

        if pd.isna(common_start) or pd.isna(common_end) or common_start >= common_end:
            excluded.extend(keep)
            return [], excluded, pd.DataFrame(), 0

        common_mat = sub.loc[common_start:common_end]

        # 3. Đánh giá độ bao phủ trong khoảng thời gian chung
        cnt = common_mat.count()
        longest = cnt.max()

        short = [
            s for s in keep
            if cnt[s] < COVERAGE_MIN * longest
        ]

        if not short:
            break

        excluded.extend(short)
        keep = [s for s in keep if s not in short]

    if not keep:
        return [], excluded, pd.DataFrame(), 0

    # 4. Tính lợi suất trên khoảng thời gian chung
    sub = mat.loc[common_start:common_end, keep]

    filled = int(
        (sub.isna() & sub.ffill(limit=MAX_FILL).notna())
        .to_numpy()
        .sum()
    )

    returns = return_matrix(sub)

    return keep, excluded, returns, filled


def _return_stats(returns: pd.DataFrame, w: pd.Series, total_value: float | None):
    """Các chỉ số dựa trên chuỗi lợi suất với tỷ trọng cố định w (tổng = 1)."""
    nan = float("nan")
    out = {
        "volatility": nan, "mdd": nan, "var95_pct": nan, "var95_vnd": nan,
        "risk_share": pd.Series(nan, index=w.index), "asset_vol": pd.Series(nan, index=w.index),
        "corr": pd.DataFrame(), "value_index": pd.Series(dtype=float),
        "drawdown": pd.Series(dtype=float), "observations": int(len(returns)), "cross_reliable": False,
    }
    if len(returns) < 2:
        return out
    cov = returns.cov() * TRADING_DAYS
    wv = w.reindex(cov.columns).to_numpy(dtype=float)
    cm = cov.to_numpy()
    var = float(wv @ cm @ wv)
    out["volatility"] = float(np.sqrt(max(var, 0.0)) * 100)
    out["asset_vol"] = pd.Series(np.sqrt(np.diag(cm)) * 100, index=cov.columns)
    # Chia rủi ro theo từng mã chỉ có nghĩa khi số phiên đủ lớn so với số mã (cov mẫu suy biến nếu phiên <= số mã)
    out["cross_reliable"] = len(returns) >= max(OBS_CALC_MIN, len(cov.columns) + 1)
    if var > 1e-18 and out["cross_reliable"]:  # đóng góp rủi ro: w_i * (Σw)_i / σ²
        out["risk_share"] = pd.Series(wv * (cm @ wv) / var * 100, index=cov.columns)
    out["corr"] = returns.corr()

    rp = pd.Series(returns.to_numpy() @ wv, index=returns.index)
    start = returns.index[0] - BDay(1)
    value_index = pd.concat([pd.Series([1.0], index=[start]), (1 + rp).cumprod()])
    drawdown = value_index / value_index.cummax() - 1
    out["value_index"], out["drawdown"] = value_index, drawdown
    out["mdd"] = float(drawdown.min() * 100)
    daily_sigma = float(rp.std(ddof=1))
    out["var95_pct"] = Z_95 * daily_sigma * 100
    if total_value:
        out["var95_vnd"] = Z_95 * daily_sigma * float(total_value)
    return out


def level_of(value, medium, high):
    """0 = thấp, 1 = trung bình, 2 = cao; None nếu chưa có số liệu."""
    if value is None or pd.isna(value):
        return None
    return 2 if value >= high else 1 if value >= medium else 0


def _gauge_part(value, medium, high):
    """Vị trí 0-1 trên thang địa hình: mỗi mức chiếm một phần ba, nội suy tuyến tính trong mức."""
    if value is None or pd.isna(value) or value <= 0:
        return 0.0
    if value < medium:
        return value / medium / 3
    if value < high:
        return 1 / 3 + (value - medium) / (high - medium) / 3
    return min(2 / 3 + (value - high) / (high * 0.5) / 3, 1.0)


def reliability(observations: int) -> str:
    if observations >= OBS_RELIABLE:
        return "Tạm đủ"
    if observations >= OBS_MINIMUM:
        return "Trung bình"
    return "Thấp"


def liquidity_table(portfolio: pd.DataFrame, prices: pd.DataFrame) -> pd.Series:
    """Số phiên cần để bán hết vị thế nếu chỉ chiếm PARTICIPATION_RATE khối lượng bình quân."""
    days = {}
    for _, row in portfolio.iterrows():
        vol = prices.loc[prices["symbol"] == row["symbol"], ["trading_date", "volume"]]
        avg = vol.sort_values("trading_date").tail(LIQUIDITY_WINDOW)["volume"].mean()
        days[row["symbol"]] = (row["quantity"] / (PARTICIPATION_RATE * avg)
                               if avg and not pd.isna(avg) and avg > 0 else float("nan"))
    return pd.Series(days)


# ---------------------------------------------------------------- rủi ro danh mục
def compute_risk(portfolio: pd.DataFrame, prices: pd.DataFrame, total_value: float | None = None,
                 thresholds: dict | None = None) -> dict:
    """Rủi ro danh mục. `total_value` là giá trị danh mục (để quy VaR ra tiền); `thresholds` ghi đè ngưỡng mặc định."""
    if portfolio.empty or prices.empty:
        return {}
    T = merge_thresholds(thresholds)
    w_pct = portfolio.set_index("symbol")["weight"]
    w_all = w_pct / w_pct.sum()
    hhi = float((w_all ** 2).sum() * 10000)

    mat = price_matrix(prices, w_all.index)
    usable, _, returns, filled = select_usable(mat)
    excluded = [s for s in w_all.index if s not in usable]
    w_use = (w_all[usable] / w_all[usable].sum()) if usable else pd.Series(dtype=float)
    stats = _return_stats(returns, w_use, total_value)

    per = portfolio[["symbol", "quantity", "weight", "return_pct"]].set_index("symbol").copy()
    per["volatility"] = stats["asset_vol"].reindex(per.index)
    per["risk_share"] = stats["risk_share"].reindex(per.index)
    per["risk_gap"] = per["risk_share"] - per["weight"]
    per["liquidity_days"] = liquidity_table(portfolio, prices).reindex(per.index)

    mdd_abs = abs(stats["mdd"]) if not pd.isna(stats["mdd"]) else None
    lv = {
        "hhi": level_of(hhi, *T["hhi"]),
        "volatility": level_of(stats["volatility"], *T["volatility"]),
        "drawdown": level_of(mdd_abs, *T["drawdown"]),
    }
    known = [v for v in lv.values() if v is not None]
    gauge = max([_gauge_part(hhi, *T["hhi"]), _gauge_part(stats["volatility"], *T["volatility"]),
                 _gauge_part(mdd_abs, *T["drawdown"])])
    obs = stats["observations"]
    return {
        "hhi": hhi,
        "effective_n": 10000 / hhi if hhi > 0 else float("nan"),
        "top_symbol": w_pct.idxmax(),
        "top_weight": float(w_pct.max()),
        "n_assets": len(w_all),
        **{k: stats[k] for k in ("volatility", "mdd", "var95_pct", "var95_vnd", "corr",
                                 "value_index", "drawdown", "cross_reliable")},
        "observations": obs,
        "start_date": returns.index.min() if obs else None,
        "end_date": returns.index.max() if obs else None,
        "excluded": excluded,
        "filled_cells": filled,
        "thresholds": T,
        "reliability": reliability(obs),
        "per_asset": per.reset_index(),
        "levels": lv,
        "overall": max(known) if known else None,
        "gauge": gauge,
    }


def scenario_metrics(prices: pd.DataFrame, weights_pct: dict, total_value: float | None = None) -> dict:
    """Tính lại các chỉ số cho một bộ tỷ trọng giả định (không phát sinh giao dịch)."""
    w = pd.Series(weights_pct, dtype=float)
    w = w[w > 0]
    if w.empty:
        return {}
    w = w / w.sum()
    base = {"hhi": float((w ** 2).sum() * 10000), "top_weight": float(w.max() * 100), "weights_pct": w * 100}
    mat = price_matrix(prices, w.index)
    usable, _, returns, _ = select_usable(mat)
    if not usable:
        return base
    wu = w[usable] / w[usable].sum()
    st_ = _return_stats(returns, wu, total_value)
    return {**base, "volatility": st_["volatility"], "mdd": st_["mdd"], "var95_vnd": st_["var95_vnd"],
            "observations": st_["observations"], "asset_vol": st_["asset_vol"],
            "risk_share": st_["risk_share"], "corr": st_["corr"]}


# ---------------------------------------------------------------- ngành (nhóm API danh mục chứng khoán)
UNMAPPED_SECTOR = "Chưa phân ngành"


def sector_breakdown(portfolio: pd.DataFrame, securities: pd.DataFrame | None) -> dict:
    """Tập trung theo ngành ICB, dùng danh mục chứng khoán lấy từ SSI. Trả về {} nếu chưa có dữ liệu ngành.

    Tỷ trọng tính trong danh mục cổ phiếu."""
    if portfolio.empty or securities is None or securities.empty or "icb_name" not in securities:
        return {}
    sec = securities.drop_duplicates("symbol").set_index("symbol")["icb_name"]
    pf = portfolio[["symbol", "weight"]].copy()
    pf["sector"] = pf["symbol"].map(sec).fillna(UNMAPPED_SECTOR).replace("", UNMAPPED_SECTOR)
    tbl = (pf.groupby("sector").agg(weight=("weight", "sum"), n_assets=("symbol", "count"),
                                    symbols=("symbol", lambda x: ", ".join(sorted(x))))
           .reset_index().sort_values("weight", ascending=False).reset_index(drop=True))
    mapped = tbl[tbl["sector"] != UNMAPPED_SECTOR]
    return {"table": tbl, "hhi": float(((tbl["weight"] / 100) ** 2).sum() * 10000), "top_sector": tbl.iloc[0]["sector"],
            "top_weight": float(tbl.iloc[0]["weight"]), "n_sectors": int(len(mapped)),
            "unmapped": pf.loc[pf["sector"] == UNMAPPED_SECTOR, "symbol"].tolist()}


# ---------------------------------------------------------------- hiệu chỉnh ngưỡng từ rổ cổ phiếu
def calibrate_thresholds(prices: pd.DataFrame, k: int = 1, symbols=None, draws: int = 2000, seed: int = 42,
                         min_symbols: int = 20, min_obs: int = OBS_RELIABLE) -> dict | None:
    """Ngưỡng biến động và sụt giảm dựa trên dữ liệu: phân vị 33 và 67 của các danh mục ngẫu nhiên cân bằng gồm k mã.

    Danh mục được so với "danh mục ngẫu nhiên cùng số mã" nên ngưỡng phụ thuộc mức đa dạng hóa (k mã có biến động thấp hơn
    1 mã). Trả về None nếu rổ chưa đủ lớn hoặc chưa đủ phiên chung. Kết quả tái lập được nhờ hạt giống cố định.
    """
    syms = list(symbols) if symbols is not None else sorted(prices["symbol"].unique()) if not prices.empty else []
    mat = price_matrix(prices, syms)
    keep, _, R, _ = select_usable(mat)
    if len(keep) < min_symbols or len(R) < min_obs:
        return None
    n, T_ = len(keep), len(R)
    k = int(min(max(k, 1), n))
    D = int(max(200, min(draws, 4_000_000 // (T_ * k))))
    rng = np.random.default_rng(seed)
    idx = np.array([rng.choice(n, k, replace=False) for _ in range(D)])      # (D, k)
    X = R.to_numpy()
    rp = X[:, idx].mean(axis=2)                                              # (T, D)
    vol = rp.std(axis=0, ddof=1) * np.sqrt(TRADING_DAYS) * 100
    path = np.vstack([np.ones(D), np.cumprod(1 + rp, axis=0)])
    mdd = -(path / np.maximum.accumulate(path, axis=0) - 1).min(axis=0) * 100
    q = [100 / 3, 200 / 3]
    return {
        "volatility": tuple(float(x) for x in np.percentile(vol, q)),
        "drawdown": tuple(float(x) for x in np.percentile(mdd, q)),
        "meta": {"n_symbols": n, "observations": T_, "k": k, "draws": D, "seed": seed,
                 "start": R.index.min(), "end": R.index.max()},
    }


# ---------------------------------------------------------------- điều cần chú ý
def build_insights(portfolio: pd.DataFrame, risk: dict, today=None, latest_price_date=None,
                   sector: dict | None = None) -> list[dict]:
    """Danh sách điểm cần chú ý, xếp theo mức độ giảm dần. Chỉ mô tả; không khuyến nghị mua/bán."""
    if portfolio.empty or not risk:
        return []
    items: list[dict] = []
    T = risk.get("thresholds") or THRESHOLDS

    def add(level, tag, title, detail):
        items.append({"level": level, "tag": tag, "title": title, "detail": detail})

    n = risk["n_assets"]
    top, top_w = risk["top_symbol"], risk["top_weight"]
    if n == 1:
        add(2, "Tập trung", f"Danh mục chỉ có một mã: {top}",
            "Toàn bộ giá trị phụ thuộc vào một cổ phiếu nên mọi biến động riêng của mã này tác động trực tiếp "
            "lên danh mục. Đây là điểm mất cân đối lớn nhất cần xem xét.")
    elif (risk["levels"]["hhi"] or 0) >= 1:
        add(risk["levels"]["hhi"], "Tập trung", f"{top} chiếm {top_w:.1f}% giá trị danh mục",
            f"HHI = {risk['hhi']:,.0f}, tương đương khoảng {risk['effective_n']:.1f} mã có tỷ trọng bằng nhau. "
            "Mức tập trung càng cao thì danh mục càng phụ thuộc vào ít mã.")

    per = risk["per_asset"]
    if n >= 2:
        for _, r in per[per["risk_gap"] >= RISK_GAP_PP].iterrows():
            add(1, "Nguồn rủi ro", f"{r['symbol']} đóng góp {r['risk_share']:.0f}% rủi ro, chiếm {r['weight']:.0f}% giá trị",
                "Mã này đóng góp vào biến động của danh mục nhiều hơn tỷ trọng vốn của nó, do biến động riêng "
                "lớn hoặc tương quan cao với các mã còn lại.")

    if (risk["levels"]["volatility"] or 0) >= 1:
        add(risk["levels"]["volatility"], "Biến động",
            f"Biến động quy năm ước tính {risk['volatility']:.1f}%",
            "Giá trị danh mục có thể dao động mạnh. Cần so sánh với mức chịu đựng rủi ro của nhà đầu tư.")
    if (risk["levels"]["drawdown"] or 0) >= 1:
        add(risk["levels"]["drawdown"], "Sụt giảm",
            f"Sụt giảm tối đa {risk['mdd']:.1f}% trong giai đoạn quan sát",
            "Đây là mức giảm sâu nhất từ đỉnh xuống đáy của giá trị danh mục (giữ tỷ trọng hiện tại) trong dữ liệu đã lưu.")

    for _, r in per.iterrows():
        d = r["liquidity_days"]
        lv = level_of(d, *T["liquidity_days"])
        if lv:
            add(lv, "Thanh khoản", f"Thoát vị thế {r['symbol']} cần khoảng {d:.1f} phiên",
                f"Tính với giả định chỉ chiếm {PARTICIPATION_RATE:.0%} khối lượng giao dịch bình quân "
                f"{LIQUIDITY_WINDOW} phiên gần nhất.")
        if r["return_pct"] <= LOSS_POSITION_PCT:
            add(1, "Vị thế lỗ", f"{r['symbol']} đang lỗ {abs(r['return_pct']):.1f}% so với giá vốn",
                "Nên xem lại lý do nắm giữ và mức lỗ chấp nhận được của vị thế này.")

    if risk["reliability"] != "Tạm đủ":
        add(1, "Dữ liệu", f"Chuỗi dữ liệu mới có {risk['observations']} phiên lợi suất",
            f"Biến động, sụt giảm và VaR cần ít nhất khoảng {OBS_RELIABLE} phiên mới tạm đủ tin cậy. "
            "Hãy coi các con số này là tham khảo.")
    if risk["excluded"]:
        add(1, "Dữ liệu", "Một số mã chưa đủ lịch sử giá: " + ", ".join(risk["excluded"]),
            "Các mã này chưa được đưa vào tính biến động và tương quan. Hãy cập nhật dữ liệu ở trang Dữ liệu thị trường.")
    if today is not None and latest_price_date is not None:
        age = (pd.Timestamp(today).normalize() - pd.Timestamp(latest_price_date).normalize()).days
        if age > STALE_DAYS:
            add(1, "Dữ liệu", f"Giá mới nhất đã cũ {age} ngày", "Hãy cập nhật dữ liệu trước khi đọc kết quả.")

    # --- ngành (dữ liệu danh mục chứng khoán từ SSI)
    if sector and n >= 2 and sector.get("n_sectors", 0) >= 1:
        lv_s = level_of(sector["hhi"], *T["hhi"])
        if (lv_s or 0) >= 1:
            add(lv_s, "Ngành", f"Ngành {sector['top_sector']} chiếm {sector['top_weight']:.0f}% danh mục",
                f"HHI theo ngành = {sector['hhi']:,.0f}. Các mã cùng ngành thường biến động cùng chiều, nên chia đều theo mã "
                "chưa chắc đã đa dạng hóa theo ngành.")
        if sector.get("unmapped"):
            add(0, "Dữ liệu", "Chưa có ngành cho: " + ", ".join(sector["unmapped"]),
                "Hãy cập nhật danh mục chứng khoán ở trang Dữ liệu thị trường.")

    if not risk.get("cross_reliable", True) and n >= 2:
        add(1, "Dữ liệu", "Chưa đủ số phiên để chia rủi ro theo từng mã",
            f"Cần số phiên lớn hơn số mã (tối thiểu {OBS_CALC_MIN}). Đóng góp rủi ro tạm thời không được hiển thị.")
    if risk.get("filled_cells", 0) > 0:
        add(0, "Dữ liệu", f"Đã giữ lại giá cũ cho {risk['filled_cells']} ô thiếu dữ liệu",
            f"Giá thiếu tối đa {MAX_FILL} phiên liên tiếp được giữ bằng giá phiên trước (đình chỉ giao dịch hoặc lỗi nguồn).")

    if not items:
        add(0, "Tổng quan", "Chưa có tín hiệu bất thường theo các ngưỡng hiện tại",
            "Điều này không có nghĩa danh mục không có rủi ro; các ngưỡng chỉ là ngưỡng tham khảo.")
    return sorted(items, key=lambda x: -x["level"])


# ---------------------------------------------------------------- giải thích kịch bản mô phỏng
def _fmt_money(v):
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e9:
        return f"{sign}{a / 1e9:,.2f} tỷ ₫"
    if a >= 1e6:
        return f"{sign}{a / 1e6:,.1f} triệu ₫"
    return f"{sign}{a:,.0f} ₫"


def explain_scenario(current_pct: dict, target_pct: dict, before: dict, after: dict,
                     prices: pd.DataFrame, total_value: float, thresholds: dict | None = None) -> dict:
    """Diễn giải kết quả mô phỏng đổi tỷ trọng bằng quy tắc, không phải khuyến nghị mua/bán.

    Trả về: verdict (kết luận ngắn), tone (good/mixed/bad/neutral), points (các nhận định,
    mỗi mục có kind = Kết quả / Cân nhắc / Lưu ý và tone) và trades (bảng dịch chuyển ước tính).
    """
    T = merge_thresholds(thresholds)
    names = sorted(set(current_pct) | set(target_pct))
    cur = pd.Series(current_pct, dtype=float).reindex(names).fillna(0.0)
    tgt = pd.Series(target_pct, dtype=float).reindex(names).fillna(0.0)
    if cur.sum() <= 0 or tgt.sum() <= 0 or not before or not after:
        return {"verdict": "", "tone": "neutral", "points": [], "trades": pd.DataFrame()}
    cur, tgt = cur / cur.sum() * 100, tgt / tgt.sum() * 100
    moved = float((tgt - cur).abs().sum() / 2)
    if moved < 1:
        return {"verdict": "Tỷ trọng mô phỏng gần như trùng với danh mục hiện tại nên chưa có thay đổi đáng kể. "
                           "Hãy kéo các thanh trượt để thử một kịch bản khác.",
                "tone": "neutral", "points": [], "trades": pd.DataFrame()}

    pts: list[dict] = []

    def add(kind, tone, title, detail):
        pts.append({"kind": kind, "tone": tone, "title": title, "detail": detail})

    def delta(key):
        b, a = before.get(key, float("nan")), after.get(key, float("nan"))
        return (a - b) if not (pd.isna(a) or pd.isna(b)) else float("nan")

    improved, worse = [], []

    def judge(label, d, tol):
        if pd.isna(d) or abs(d) < tol:
            return "gần như không đổi"
        (improved if d < 0 else worse).append(label)
        return "giảm" if d < 0 else "tăng"

    # --- HHI
    d_h = delta("hhi")
    word = judge("mức tập trung", d_h, 50)
    lv_b, lv_a = level_of(before.get("hhi"), *T["hhi"]), level_of(after.get("hhi"), *T["hhi"])
    lvl_txt = "" if lv_b == lv_a else f" (từ mức {LEVEL_NAMES[lv_b].lower()} sang {LEVEL_NAMES[lv_a].lower()})"
    add("Kết quả", "good" if word == "giảm" else "warn" if word == "tăng" else "info",
        f"Mức tập trung {word}: HHI {before['hhi']:,.0f} → {after['hhi']:,.0f}{lvl_txt}",
        f"Mã lớn nhất chiếm {before['top_weight']:.1f}% → {after['top_weight']:.1f}% giá trị. "
        "HHI càng thấp thì danh mục càng ít phụ thuộc vào một vài mã.")

    # --- biến động, kèm lý do
    av = {}
    for src in (before.get("asset_vol"), after.get("asset_vol")):
        if src is not None:
            av.update({k: v for k, v in src.items() if not pd.isna(v)})
    d_v = delta("volatility")
    word = judge("biến động", d_v, 0.5)
    if word != "gần như không đổi":
        diff = tgt - cur
        reason = ""
        if word == "tăng":
            up = diff[diff > 0].sort_values(ascending=False)
            if len(up) and up.index[0] in av:
                reason = (f" Phần lớn do tăng tỷ trọng {up.index[0]}, mã có biến động riêng khoảng "
                          f"{av[up.index[0]]:.0f}%/năm.")
        else:
            down = diff[diff < 0].sort_values()
            if len(down) and down.index[0] in av:
                reason = (f" Phần lớn do giảm tỷ trọng {down.index[0]}, mã có biến động riêng khoảng "
                          f"{av[down.index[0]]:.0f}%/năm.")
        add("Kết quả", "good" if word == "giảm" else "warn",
            f"Biến động quy năm {word}: {before['volatility']:.1f}% → {after['volatility']:.1f}%",
            "Lỗ một phiên ước tính (VaR 95%) đổi từ "
            f"{_fmt_money(before.get('var95_vnd', float('nan')))} sang {_fmt_money(after.get('var95_vnd', float('nan')))}."
            + reason if not pd.isna(before.get("var95_vnd", float("nan"))) else reason.strip())
    else:
        add("Kết quả", "info", "Biến động quy năm gần như không đổi",
            f"{before.get('volatility', float('nan')):.1f}% → {after.get('volatility', float('nan')):.1f}%.")

    # --- sụt giảm tối đa (độ lớn)
    b_m, a_m = before.get("mdd", float("nan")), after.get("mdd", float("nan"))
    if not (pd.isna(b_m) or pd.isna(a_m)):
        word = judge("sụt giảm", abs(a_m) - abs(b_m), 0.3)
        if word != "gần như không đổi":
            add("Kết quả", "good" if word == "giảm" else "warn",
                f"Sụt giảm tối đa {'nhẹ hơn' if word == 'giảm' else 'sâu hơn'}: {b_m:.1f}% → {a_m:.1f}%",
                "Con số này chỉ phản ánh giai đoạn dữ liệu đã lưu, có thể chưa gồm một đợt giảm mạnh thực sự.")

    # --- nguồn rủi ro trong kịch bản
    rs = after.get("risk_share")
    if rs is not None and len(rs.dropna()) >= 2:
        top = rs.dropna().sort_values().index[-1]
        if rs[top] >= 60:
            add("Kết quả", "warn", f"{top} vẫn đóng góp {rs[top]:.0f}% rủi ro biến động",
                "Dù đã đổi tỷ trọng, rủi ro vẫn dồn vào một mã. Giảm tỷ trọng mã này hoặc thêm mã ít tương quan sẽ phân tán rủi ro hơn.")

    # --- kết luận chung
    if improved and not worse:
        tone, verdict = "good", "Kịch bản này giảm rủi ro: " + ", ".join(improved) + " đều cải thiện."
    elif improved and worse:
        tone = "mixed"
        verdict = ("Kịch bản này là một sự đánh đổi: " + ", ".join(improved) + " cải thiện, nhưng "
                   + ", ".join(worse) + " xấu đi. Cần cân nhắc điều nào quan trọng hơn với khẩu vị rủi ro của bạn.")
    elif worse:
        tone, verdict = "bad", "Kịch bản này làm tăng rủi ro: " + ", ".join(worse) + " xấu đi mà không có chỉ tiêu nào cải thiện."
    else:
        tone, verdict = "neutral", "Thay đổi tỷ trọng này không làm các chỉ tiêu rủi ro thay đổi đáng kể."

    # --- bảng dịch chuyển ước tính
    last = (prices.sort_values("trading_date").groupby("symbol")["close"].last()
            if not prices.empty else pd.Series(dtype=float))
    rows = []
    for s in names:
        cv, tv_ = cur[s] / 100 * total_value, tgt[s] / 100 * total_value
        px = float(last.get(s, float("nan")))
        sh = round((tv_ - cv) / px / 100) * 100 if px and not pd.isna(px) else float("nan")
        rows.append({"symbol": s, "current_value": cv, "target_value": tv_, "change": tv_ - cv, "price": px, "shares": sh})
    trades = pd.DataFrame(rows)

    # --- những điều cần cân nhắc
    add("Cân nhắc", "info", f"Cần dịch chuyển khoảng {moved:.1f}% giá trị danh mục ({_fmt_money(moved / 100 * total_value)})",
        "Mỗi lần bán hoặc mua đều phát sinh phí giao dịch, bán còn chịu thuế; các chi phí này chưa nằm trong mô phỏng. "
        + ("Mức điều chỉnh nhỏ như vậy có thể không đủ bù chi phí." if moved < 5 else
           "Có thể chia nhỏ thành nhiều đợt thay vì một lần."))
    if lv_a == 2:
        add("Cân nhắc", "warn", "Mức tập trung vẫn cao sau điều chỉnh",
            f"{after['top_weight']:.1f}% giá trị nằm ở mã lớn nhất. Nhiều nhà đầu tư đặt một mức trần tỷ trọng cho từng mã; "
            "mức trần phù hợp tùy khẩu vị rủi ro của bạn.")
    corr = after.get("corr")
    w_after = after.get("weights_pct")
    if corr is not None and not corr.empty and w_after is not None:
        big = [s for s in corr.columns if w_after.get(s, 0) >= 15]
        pairs = [(a, b, corr.loc[a, b]) for i, a in enumerate(big) for b in big[i + 1:] if corr.loc[a, b] >= 0.7]
        if pairs:
            a, b, c_ = max(pairs, key=lambda x: x[2])
            add("Cân nhắc", "warn", f"{a} và {b} có tương quan cao ({c_:.2f})",
                "Hai mã thường cùng tăng giảm nên việc chia vốn giữa chúng đa dạng hóa kém hơn vẻ ngoài.")
    up_names = [s for s in names if tgt[s] > cur[s] + 1]
    for s in up_names:
        v = prices[prices["symbol"] == s].sort_values("trading_date").tail(LIQUIDITY_WINDOW)["volume"].mean()
        px = float(last.get(s, float("nan")))
        if v and not pd.isna(v) and v > 0 and not pd.isna(px) and px > 0:
            days = (tgt[s] / 100 * total_value / px) / (PARTICIPATION_RATE * v)
            if days >= T["liquidity_days"][0]:
                add("Cân nhắc", "warn", f"Vị thế {s} sau điều chỉnh cần khoảng {days:.1f} phiên để thoát",
                    "Thanh khoản kém hơn làm việc bán ra sau này khó và tốn kém hơn.")
    obs = after.get("observations", 0)
    if obs < OBS_RELIABLE:
        add("Lưu ý", "info", f"Kết luận dựa trên chỉ {obs} phiên lợi suất",
            f"Cần khoảng {OBS_RELIABLE} phiên trở lên mới tạm đủ tin cậy. Hãy cập nhật thêm dữ liệu trước khi dựa vào so sánh này.")
    add("Lưu ý", "info", "Mô phỏng chỉ dựa trên lịch sử giá",
        "Không xét định giá, ngành, kết quả kinh doanh hay tin tức. Quá khứ không đảm bảo tương lai, "
        "đây là công cụ phân tích học thuật, không phải khuyến nghị đầu tư.")
    return {"verdict": verdict, "tone": tone, "points": pts, "trades": trades}