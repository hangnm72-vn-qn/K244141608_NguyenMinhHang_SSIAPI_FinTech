import numpy as np
import pandas as pd
import pytest

import risk_engine as eng


def make_prices(series: dict, volume=1_000_000):
    rows = []
    for sym, closes in series.items():
        dates = pd.bdate_range("2026-10-01", periods=len(closes))
        for d, c in zip(dates, closes):
            rows.append({"symbol": sym, "trading_date": d, "close": float(c), "volume": volume})
    return pd.DataFrame(rows)


def make_holdings(d):
    return pd.DataFrame([{"symbol": s, "quantity": q, "avg_cost": c} for s, (q, c) in d.items()])


def build(series, hold):
    prices = make_prices(series)
    pf, summ = eng.compute_positions(make_holdings(hold), prices)
    return prices, pf, summ, eng.compute_risk(pf, prices, summ["total_value"])


def test_hhi_equal_weights():
    for n, expected in [(2, 5000), (4, 2500), (10, 1000)]:
        series = {f"S{i}": [100, 101, 102, 101, 103] for i in range(n)}
        hold = {f"S{i}": (100, 100) for i in range(n)}
        _, _, _, risk = build(series, hold)
        assert risk["hhi"] == pytest.approx(expected)
        assert risk["effective_n"] == pytest.approx(n)


def test_risk_shares_sum_to_100_and_follow_vol():
    rng = np.random.default_rng(1)
    base = 100 * np.cumprod(1 + rng.normal(0, 0.01, 40))
    wild = 100 * np.cumprod(1 + rng.normal(0, 0.04, 40))
    _, _, _, risk = build({"AAA": base, "BBB": wild}, {"AAA": (100, 100), "BBB": (100, 100)})
    per = risk["per_asset"].set_index("symbol")
    assert per["risk_share"].sum() == pytest.approx(100)
    assert per.loc["BBB", "risk_share"] > per.loc["AAA", "risk_share"]
    assert per.loc["BBB", "risk_gap"] > 0


def test_single_asset_matches_pandas_vol_and_full_risk_share():
    closes = [100, 102, 101, 105, 103, 108, 107, 110]
    _, _, _, risk = build({"FPT": closes}, {"FPT": (100, 100)})
    r = pd.Series(closes).pct_change().dropna()
    assert risk["volatility"] == pytest.approx(r.std(ddof=1) * np.sqrt(252) * 100)
    assert risk["per_asset"].loc[0, "risk_share"] == pytest.approx(100)


def test_max_drawdown_known_path():
    _, _, _, risk = build({"FPT": [100, 110, 99, 105]}, {"FPT": (10, 100)})
    assert risk["mdd"] == pytest.approx((99 / 110 - 1) * 100)


def test_drawdown_counts_first_day_fall():
    _, _, _, risk = build({"FPT": [100, 90, 95, 96]}, {"FPT": (10, 100)})
    assert risk["mdd"] == pytest.approx(-10.0)


def test_short_missing_day_is_forward_filled():
    prices = make_prices({
        "A": [100, 101, 102, 103, 104, 105],
        "B": [50, 51, 52, 53, 54, 55],
    })

    prices = prices.drop(
        prices[(prices.symbol == "B")].index[2]
    )

    mat = eng.price_matrix(prices, ["A", "B"])
    ret = eng.return_matrix(mat)

    # Không còn giá trị NaN trong ma trận lợi suất
    assert ret.notna().all().all()

    # Phiên thiếu giá ngắn được giữ bằng giá phiên trước
    assert len(ret) == len(mat) - 1

    # Lợi suất của B tại phiên được điền giá phải bằng 0
    assert ret["B"].iloc[1] == 0

def test_short_history_flagged_unreliable():
    _, _, _, risk = build({"FPT": [100, 101, 102, 101]}, {"FPT": (10, 100)})
    assert risk["reliability"] == "Thấp"
    assert eng.reliability(25) == "Trung bình" and eng.reliability(80) == "Tạm đủ"


def test_symbol_without_history_is_excluded_not_crash():
    prices = make_prices({"A": [100, 101, 102, 103], "B": [50]})
    pf, summ = eng.compute_positions(make_holdings({"A": (10, 100), "B": (10, 50)}), prices)
    risk = eng.compute_risk(pf, prices, summ["total_value"])
    assert risk["excluded"] == ["B"]
    assert not np.isnan(risk["volatility"])


def test_holding_without_price_reported_missing():
    prices = make_prices({"A": [100, 101, 102]})
    pf, summ = eng.compute_positions(make_holdings({"A": (10, 100), "ZZZ": (5, 10)}), prices)
    assert summ["missing_symbols"] == ["ZZZ"] and list(pf["symbol"]) == ["A"]


def test_liquidity_days():
    prices = make_prices({"A": [100, 101, 102, 103]}, volume=100_000)
    pf, _ = eng.compute_positions(make_holdings({"A": (50_000, 100)}), prices)
    assert eng.liquidity_table(pf, prices)["A"] == pytest.approx(50_000 / (0.1 * 100_000))


def test_level_and_overall():
    assert [eng.level_of(v, 10, 20) for v in (5, 10, 25)] == [0, 1, 2]
    _, _, _, risk = build({"FPT": [100, 101, 102, 101, 103]}, {"FPT": (10, 100)})
    assert risk["levels"]["hhi"] == 2 and risk["overall"] == 2  # một mã => HHI 10.000
    assert 0 <= risk["gauge"] <= 1


def test_scenario_diversifying_lowers_hhi():
    rng = np.random.default_rng(2)
    series = {s: 100 * np.cumprod(1 + rng.normal(0, 0.015, 40)) for s in "ABC"}
    prices = make_prices(series)
    conc = eng.scenario_metrics(prices, {"A": 90, "B": 5, "C": 5}, 1e9)
    even = eng.scenario_metrics(prices, {"A": 34, "B": 33, "C": 33}, 1e9)
    assert even["hhi"] < conc["hhi"] and even["top_weight"] < conc["top_weight"]


def test_insights_single_stock_flags_concentration_and_data():
    prices, pf, _, risk = build({"FPT": [100, 101, 102, 101]}, {"FPT": (10, 100)})
    tags = [i["tag"] for i in eng.build_insights(pf, risk)]
    assert "Tập trung" in tags and "Dữ liệu" in tags


def test_insights_stale_data():
    prices, pf, _, risk = build({"FPT": list(range(100, 130))}, {"FPT": (10, 100)})
    items = eng.build_insights(pf, risk, today="2027-06-01", latest_price_date=prices["trading_date"].max())
    assert any("cũ" in i["title"] for i in items)


def _scn(series, cur, tgt):
    prices = make_prices(series)
    return prices, eng.scenario_metrics(prices, cur, 1e9), eng.scenario_metrics(prices, tgt, 1e9)


def _walk(seed, sig, n=40):
    rng = np.random.default_rng(seed)
    return 100 * np.cumprod(1 + rng.normal(0, sig, n))


def test_explain_diversifying_is_good_and_has_trades():
    series = {"A": _walk(1, 0.015), "B": _walk(2, 0.015), "C": _walk(3, 0.015)}
    cur, tgt = {"A": 90, "B": 5, "C": 5}, {"A": 34, "B": 33, "C": 33}
    prices, b, a = _scn(series, cur, tgt)
    ex = eng.explain_scenario(cur, tgt, b, a, prices, 1e9)
    assert ex["tone"] in ("good", "mixed") and "tập trung" in ex["verdict"]
    assert ex["trades"].set_index("symbol").loc["A", "change"] < 0
    assert ex["trades"]["change"].sum() == pytest.approx(0, abs=1e-3)
    assert any(p["kind"] == "Lưu ý" for p in ex["points"])


def test_explain_tradeoff_names_the_riskier_asset():
    series = {"CALM": _walk(4, 0.004), "WILD": _walk(5, 0.04), "MID": _walk(6, 0.01)}
    cur, tgt = {"CALM": 80, "WILD": 0, "MID": 20}, {"CALM": 40, "WILD": 40, "MID": 20}
    prices, b, a = _scn(series, cur, tgt)
    ex = eng.explain_scenario(cur, tgt, b, a, prices, 1e9)
    assert ex["tone"] == "mixed"
    assert any("WILD" in p["detail"] for p in ex["points"] if p["title"].startswith("Biến động"))


def test_explain_no_change_is_neutral():
    series = {"A": _walk(1, 0.015), "B": _walk(2, 0.015)}
    cur = {"A": 60, "B": 40}
    prices, b, _ = _scn(series, cur, cur)
    ex = eng.explain_scenario(cur, dict(cur), b, b, prices, 1e9)
    assert ex["tone"] == "neutral" and ex["points"] == []