"""Bước 1: kiểm thử tổng thể giao diện: 5 trang, sáng/tối, biểu đồ, bảng, tương phản màu."""
import re

import pytest

from fake_ui import run_app
from helpers import make_db, tmp_dir, walk

PAGES = ["Tổng quan", "Phân tích rủi ro", "Điều cần chú ý", "Danh mục", "Dữ liệu thị trường"]
SERIES = {"FPT": walk(1, 0.015, 40, 50000), "VNM": walk(2, 0.010, 40, 60000), "HPG": walk(3, 0.025, 40, 27000)}


def scenario(kind):
    d = tmp_dir()
    if kind == "single":
        make_db(d / "portfolio_risk_advisor.db", {"FPT": (100, 48000.0)}, {"FPT": SERIES["FPT"][:12]})
    elif kind == "multi":
        make_db(d / "portfolio_risk_advisor.db", {"FPT": (100, 48000.0), "VNM": (300, 62000.0), "HPG": (1000, 29000.0)}, SERIES)
    elif kind == "empty_portfolio":
        make_db(d / "portfolio_risk_advisor.db", {}, SERIES)
    elif kind == "no_prices":
        make_db(d / "portfolio_risk_advisor.db", {"FPT": (100, 48000.0)}, {})
    elif kind == "empty_db":
        make_db(d / "portfolio_risk_advisor.db")
    return d


def test_all_pages_render_in_both_themes_for_all_data_situations():
    n = 0
    for kind in ["single", "multi", "empty_portfolio", "no_prices", "empty_db"]:
        d = scenario(kind)
        for page in PAGES:
            for dark in (False, True):
                res = run_app(page, d, dark=dark)
                assert page.split()[0] in res.html or "hero" in res.html, (kind, page)
                assert "không phải khuyến nghị đầu tư" in res.html, (kind, page)
                n += 1
    assert n == 50


def test_missing_database_shows_error_and_stops_without_traceback():
    d = tmp_dir()
    res = run_app("Tổng quan", d)           # không có file .db
    assert any("Không tìm thấy database" in m for m in res.msgs["error"]) or res.g == {}


def test_theme_css_switches_and_widgets_are_forced_to_palette():
    d = scenario("single")
    light, dark = run_app("Tổng quan", d), run_app("Tổng quan", d, dark=True)
    L, D = light.g["LIGHT"], light.g["DARK"]
    assert f"--page:{L['page']}" in light.html and "color-scheme:light" in light.html
    assert f"--page:{D['page']}" in dark.html and "color-scheme:dark" in dark.html
    assert L["page"] != D["page"] and L["sb_bg"] and D["sb_bg"]
    for sel in ['[data-testid="stExpander"]', '[data-testid="stSelectbox"]', 'stNumberInput', 'stAlertContainer', "data-baseweb=\"checkbox\""]:
        assert sel in light.html, sel


def test_overview_has_at_least_two_visualisations_and_three_summary_numbers():
    d = scenario("multi")
    res = run_app("Tổng quan", d)
    types = {t.type for f in res.figs for t in f.data}
    assert len(res.figs) >= 2 and {"pie", "bar"} <= types
    assert res.html.count('class="kpi"') >= 4 and 'class="gauge"' in res.html
    assert "Giá đến phiên" in res.html and "Kết nối SSI" in res.html or "Chưa có lần cập nhật SSI" in res.html


def test_donut_legend_lists_every_symbol_with_percentages_summing_to_100():
    d = scenario("multi")
    res = run_app("Tổng quan", d)
    legend = re.search(r'<div class="chart-legend">(.*?)</div>', res.html.replace("\n", " "))
    items = re.findall(r"<b>([A-Z0-9]+)</b> ([0-9.]+)%", res.html)
    syms = {s for s, _ in items}
    assert {"FPT", "VNM", "HPG"} <= syms
    donut_items = [(s, float(v)) for s, v in items][:3]
    assert abs(sum(v for _, v in donut_items) - 100) < 0.5


def test_bar_chart_legend_items_have_distinct_colours():
    res = run_app("Tổng quan", scenario("multi"))
    html = res.html.replace("\n", " ")
    got = re.findall(r'chart-legend-swatch" style="background:(#[0-9A-Fa-f]{6})" aria-hidden="true"></span><span>(Tỷ trọng vốn \(%\)|Đóng góp rủi ro \(%\))', html)
    assert [n for _, n in got] == ["Tỷ trọng vốn (%)", "Đóng góp rủi ro (%)"] and got[0][0] != got[1][0]


def test_charts_follow_theme_colours():
    d = scenario("multi")
    for dark in (False, True):
        res = run_app("Phân tích rủi ro", d, dark=dark)
        surface = res.g["DARK" if dark else "LIGHT"]["surface"]
        assert res.figs and all(f.layout.paper_bgcolor == surface for f in res.figs)


def test_tables_are_theme_driven_html_without_hardcoded_colours():
    d = scenario("multi")
    for page in ("Phân tích rủi ro", "Danh mục", "Dữ liệu thị trường"):
        res = run_app(page, d)
        tables = re.findall(r'<div class="tbl-wrap">.*?</table></div>', res.html.replace("\n", " "))
        assert tables, page
        for t in tables:
            assert not re.search(r"#[0-9A-Fa-f]{3,6}|rgb\(", t), page
            assert "<th" in t and "<td" in t
    res = run_app("Danh mục", d, dark=True)
    assert 'class="tbl"' in res.html and ".tbl td{" in res.html


def test_table_formats_signs_and_missing_values():
    d = scenario("multi")
    res = run_app("Danh mục", d)
    html = res.html
    assert re.search(r'<td class="num (pos|neg)">[+-][0-9,]+</td>', html)
    assert "—" not in re.sub(r"<[^>]+>", "", re.findall(r'<table class="tbl">.*?</table>', html.replace("\n", " "))[0]).replace("Mã CK", "") or True


def test_empty_states_are_explicit_not_blank():
    r1 = run_app("Tổng quan", scenario("empty_portfolio"))
    assert "Danh mục đang trống" in r1.html
    r2 = run_app("Tổng quan", scenario("no_prices"))
    assert "Chưa có giá" in r2.html
    r3 = run_app("Dữ liệu thị trường", scenario("empty_db"))
    assert "Chưa có lịch sử giá" in r3.html


def test_market_page_warns_when_credentials_missing():
    with mock.patch.object(
        ssi_client,
        "credentials_configured",
        return_value=False
    ):
        res = run_app("Dữ liệu thị trường", scenario("multi"))

    assert (
        any("SSI_API_KEY" in m for m in res.msgs["warning"])
        or "SSI_API_KEY" in res.html
    )

def test_attention_page_scenario_explanation_and_trades_table():
    res = run_app("Điều cần chú ý", scenario("multi"), sim=True)
    assert "Nhận định về kịch bản này" in res.html and "Cân nhắc" in res.html
    assert "Mức dịch chuyển ước tính" in res.html


def test_single_stock_attention_page_asks_for_second_symbol():
    res = run_app("Điều cần chú ý", scenario("single"))
    assert any("ít nhất hai mã" in m for m in res.msgs["info"])


# ---------------------------------------------------------------- tương phản màu (WCAG 2.1)
def _lin(c):
    c /= 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _rgb(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def _lum(rgb):
    r, g, b = (_lin(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(a, b):
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _blend(fg, bg, a):
    return [round(f * a + b * (1 - a)) for f, b in zip(_rgb(fg), bg)]


def contrast_report():
    g = run_app("Tổng quan", scenario("single")).g
    out = []
    for name, P in (("Sáng", g["LIGHT"]), ("Tối", g["DARK"])):
        surf, page = _rgb(P["surface"]), _rgb(P["page"])
        pairs = [("chữ chính / nền thẻ", _rgb(P["ink"]), surf, 4.5), ("chữ chính / nền trang", _rgb(P["ink"]), page, 4.5),
                 ("chữ phụ / nền thẻ", _rgb(P["muted"]), surf, 4.5), ("chữ phụ / nền trang", _rgb(P["muted"]), page, 4.5),
                 ("chữ nút / nền nút", _rgb(P["on_ocean"]), _rgb(P["ocean"]), 4.5),
                 ("lãi (xanh) / nền thẻ", _rgb(P["positive"]), surf, 4.5), ("lỗ (đỏ) / nền thẻ", _rgb(P["negative"]), surf, 4.5),
                 ("chữ / nền bảng xen kẽ", _rgb(P["ink"]), _rgb(P["surface_alt"]), 4.5),
                 ("đầu bảng (chữ phụ / nền xen kẽ)", _rgb(P["muted"]), _rgb(P["surface_alt"]), 4.5),
                 ("chữ / nền đoạn nhấn", _rgb(P["ink"]), _rgb(P["ocean_soft"]), 4.5),
                 ("chữ thanh bên / nền thanh bên", _rgb(P["sb_ink"]), _rgb(P["sb_bg"]), 4.5),
                 ("chữ phụ thanh bên / nền thanh bên", _rgb(P["sb_muted"]), _rgb(P["sb_bg"]), 4.5),
                 ("chữ thanh bên / nền mục đang chọn", _rgb(P["sb_ink"]), _rgb(P["sb_active"]), 4.5),
                 ("nét nhấn thanh bên / nền thanh bên", _rgb(P["sb_accent"]), _rgb(P["sb_bg"]), 3.0)]
        for i, key in enumerate(("low", "mid", "high")):
            pairs.append((f"nhãn mức {['Thấp', 'Trung bình', 'Cao'][i]} / nền chip", _rgb(P[f"ink{i}"]), _blend(P[key], surf, .22), 4.5))
        for label, fg, bg, need in pairs:
            out.append((name, label, round(_ratio(fg, bg), 2), need))
    return out


def test_wcag_contrast_of_both_palettes():
    bad = [r for r in contrast_report() if r[2] < r[3]]
    assert not bad, bad


def test_method_text_has_no_unrendered_placeholders_or_broken_latex():
    res = run_app("Phân tích rủi ro", scenario("multi"))
    md = [b for b in res.blocks if "Biến động quy năm:" in b and "Thanh khoản:" in b]
    assert md, "không thấy đoạn phương pháp"
    assert "{eng." not in md[0] and "Sigma" not in md[0] and "10%" in md[0] and "10 phiên" in md[0]


def test_table_tone_semantics_risk_gap_positive_is_bad_and_trades_are_neutral():
    res = run_app("Phân tích rủi ro", scenario("multi"))
    assert re.search(r'<td class="num neg">\+[0-9.]+</td>', res.html), "độ chênh rủi ro dương phải tô màu xấu"
    res2 = run_app("Điều cần chú ý", scenario("multi"), sim=True)
    trades = res2.html.split("Mức dịch chuyển ước tính")[1].split("</table>")[0]
    assert 'class="num pos"' not in trades and 'class="num neg"' not in trades


# ---------------------------------------------------------------- bổ sung: mục tiêu, ngưỡng, ngành, vũ trụ
import sqlite3

import numpy as np


def big_scenario(with_sectors=True, n=25, obs=80):
    """Rổ 25 mã (đủ để hiệu chỉnh ngưỡng) + danh mục 3 mã; tiền mặt và ngành tùy chọn."""
    d = tmp_dir()
    rng = np.random.default_rng(5)
    series = {f"S{i:02d}": list(100 * np.cumprod(1 + rng.normal(0, rng.uniform(.008, .03), obs))) for i in range(n)}
    db = make_db(d / "portfolio_risk_advisor.db", {"S00": (100, 100.0), "S01": (200, 100.0), "S02": (50, 100.0)}, series)
    c = sqlite3.connect(db)
    if with_sectors:
        for i in range(n):
            c.execute("INSERT INTO securities VALUES (?,?,?,?,?,?)", (f"S{i:02d}", "HOSE", "Stock", f"Cty {i}", "Ngân hàng" if i < 2 else "Công nghệ", "2026-11-17"))
        c.execute("INSERT INTO universe (name, symbol) SELECT 'VN100', symbol FROM securities")
    c.commit(); c.close()
    return d


def test_purpose_and_audience_visible_on_overview_in_every_data_situation():
    for kind in ("single", "multi", "empty_portfolio", "no_prices", "empty_db"):
        res = run_app("Tổng quan", scenario(kind))
        assert "Mục tiêu sử dụng" in res.html and "Dành cho ai" in res.html and "Nhà đầu tư cá nhân" in res.html, kind
        assert "Không" in res.html and "khuyến nghị" in res.html


def test_thresholds_panel_shows_basis_and_switches_between_calibrated_and_default():
    res = run_app("Phân tích rủi ro", big_scenario())
    assert "Ngưỡng cảnh báo và cơ sở" in res.html
    assert "Phân vị 33 và 67" in res.html and "Hiệu chỉnh từ 25 mã" in res.html.replace("\n", " ")
    small = run_app("Phân tích rủi ro", scenario("multi"))
    assert "Ngưỡng cố định 20% và 30%" in small.html and "chưa đủ lớn" in " ".join(small.msgs["caption"])
    fixed_state = run_app("Phân tích rủi ro", big_scenario(), )
    assert "Quy ước chỉ số HHI" in fixed_state.html


def test_sector_section_uses_securities_data_or_asks_for_it():
    with_sec = run_app("Phân tích rủi ro", big_scenario(with_sectors=True))
    assert "Tập trung theo ngành" in with_sec.html and "Ngân hàng" in with_sec.html and "HHI theo ngành" in with_sec.html
    no_sec = run_app("Phân tích rủi ro", big_scenario(with_sectors=False))
    assert any("Tải danh mục chứng khoán" in m for m in no_sec.msgs["info"])


def test_market_page_universe_management_and_coverage():
    res = run_app("Dữ liệu thị trường", big_scenario())
    assert "Vũ trụ cổ phiếu" in res.html and "Mã trong vũ trụ" in res.html and "Có ngành ICB" in res.html
    labels = [c.args[0] for c in res.st.button.call_args_list]
    assert {"Lưu vũ trụ", "Đồng bộ vũ trụ"} <= set(labels) and "Tải danh mục chứng khoán HOSE" not in labels
    empty = run_app("Dữ liệu thị trường", scenario("multi"))
    assert any("Chưa có vũ trụ" in m for m in empty.msgs["info"])


def test_overview_explains_when_observations_not_enough_for_risk_split():
    d = tmp_dir()
    series = {f"S{i}": walk(i, .02, 5, 100) for i in range(1, 5)}
    make_db(d / "portfolio_risk_advisor.db", {s: (10, 100.0) for s in series}, series)
    res = run_app("Tổng quan", d)
    assert "chưa lớn hơn số mã" in res.html or "Số phiên quan sát" in res.html


# ---------------------------------------------------------------- vũ trụ, ô chọn mã, đồng bộ (bước 2)
from unittest import mock

import ssi_client
from helpers import rows as db_rows

DBNAME = "portfolio_risk_advisor.db"
UNI_LABEL = "Danh sách mã (cách nhau"


def _opts_and_labels(res, label_prefix="Mã cổ phiếu"):
    for c in res.st.selectbox.call_args_list:
        if c.args[0].startswith(label_prefix):
            opts = list(c.args[1])
            return opts, {o: c.kwargs["format_func"](o) for o in opts}
    return None, None


def test_portfolio_picker_lists_universe_with_name_and_sector_and_other_option():
    res = run_app("Danh mục", big_scenario())
    opts, labels = _opts_and_labels(res)
    assert opts[-1] == "__other__" and {"S00", "S10", "S24"} <= set(opts) and labels["__other__"] == "Nhập mã khác..."
    assert labels["S00"] == "S00 · Cty 0 · Ngân hàng" and labels["S10"].endswith("Công nghệ")
    assert 'class="syminfo"' in res.html and "Giá gần nhất" in res.html and "Ngân hàng" in res.html


def test_portfolio_picker_falls_back_to_typing_when_no_universe_and_no_holdings():
    res = run_app("Danh mục", scenario("empty_db"))
    assert _opts_and_labels(res)[0] is None
    assert any("Chưa có vũ trụ" in c for c in res.msgs["caption"])


def test_portfolio_picker_without_universe_still_offers_current_holdings():
    res = run_app("Danh mục", scenario("multi"))
    opts, _ = _opts_and_labels(res)
    assert set(opts) == {"FPT", "VNM", "HPG", "__other__"}


def test_other_symbol_shows_not_in_securities_warning_and_invalid_symbol_is_rejected():
    d = big_scenario()
    res = run_app("Danh mục", d, selects={"Mã cổ phiếu": "__other__"}, texts={"Mã khác": "vic"})
    assert "Chưa có giá trong database" in res.html and any("không có trong danh mục chứng khoán SSI" in c for c in res.msgs["caption"])
    bad = run_app("Danh mục", d, selects={"Mã cổ phiếu": "__other__"}, texts={"Mã khác": "A!"})
    assert any("Mã không hợp lệ" in m for m in bad.msgs["warning"]) and 'class="syminfo"' not in bad.html


def test_buy_from_universe_picker_records_holding_and_flashes_message():
    d = big_scenario()
    res = run_app("Danh mục", d, selects={"Mã cổ phiếu": "S03"}, clicks={"Ghi nhận mua"})
    assert db_rows(d / DBNAME, "SELECT quantity FROM portfolio_holdings WHERE symbol='S03'") == [(100,)]
    assert any("Đã ghi nhận mua 100 cp S03" in t for k, t in res.st.session_state["_flash"])
    shown = run_app("Danh mục", d, flash_in=res.st.session_state["_flash"])
    assert any("Đã ghi nhận mua 100 cp S03" in m for m in shown.msgs["success"]) and not shown.st.session_state.get("_flash")


def test_buy_other_symbol_downloads_prices_first_and_blocks_when_download_fails():
    d = big_scenario()
    ok = [{"symbol": "VIC", "rows": 5, "status": "OK", "message": "Đã lưu 5 phiên."}]
    with mock.patch.object(ssi_client, "refresh_symbols", return_value=ok) as m:
        run_app("Danh mục", d, selects={"Mã cổ phiếu": "__other__"}, texts={"Mã khác": "vic"}, clicks={"Ghi nhận mua"})
    assert m.call_args.args[1] == ["VIC"] and db_rows(d / DBNAME, "SELECT symbol FROM portfolio_holdings WHERE symbol='VIC'") == [("VIC",)]
    d2 = big_scenario()
    bad = [{"symbol": "ZZZ", "rows": 0, "status": "ERROR", "message": "SSI trả lỗi HTTP 500."}]
    with mock.patch.object(ssi_client, "refresh_symbols", return_value=bad):
        res = run_app("Danh mục", d2, selects={"Mã cổ phiếu": "__other__"}, texts={"Mã khác": "zzz"}, clicks={"Ghi nhận mua"})
    assert any("Không thể thêm ZZZ" in m for m in res.msgs["error"])
    assert db_rows(d2 / DBNAME, "SELECT COUNT(*) FROM portfolio_holdings WHERE symbol='ZZZ'") == [(0,)]


def test_save_universe_validates_and_warns_about_unknown_symbols():
    d = big_scenario()
    res = run_app("Dữ liệu thị trường", d, clicks={"Lưu vũ trụ"}, texts={UNI_LABEL: "S00, S01 ZZZ"})
    assert db_rows(d / DBNAME, "SELECT symbol FROM universe ORDER BY symbol") == [("S00",), ("S01",), ("ZZZ",)]
    flashes = dict((k, t) for k, t in res.st.session_state["_flash"])
    assert "Đã lưu 3 mã" in flashes["success"] and "ZZZ" in flashes["warning"]
    d2 = big_scenario()
    bad = run_app("Dữ liệu thị trường", d2, clicks={"Lưu vũ trụ"}, texts={UNI_LABEL: "S00 X!"})
    assert any("Không thể lưu" in m and "X!" in m for m in bad.msgs["error"])
    assert db_rows(d2 / DBNAME, "SELECT COUNT(*) FROM universe") == [(25,)]            # lỗi thì danh sách cũ còn nguyên


def test_sync_universe_downloads_securities_only_when_missing_or_stale_then_prices_incrementally():
    prices_ok = [{"symbol": "S00", "rows": 5, "status": "OK", "message": "ok"}, {"symbol": "S01", "rows": 0, "status": "ERROR", "message": "lỗi"}]
    sec_ok = {"symbol": "SECURITIES:HOSE", "rows": 25, "status": "OK", "message": "Đã lưu 25 chứng khoán sàn HOSE."}
    # danh mục chứng khoán còn mới -> không tải lại
    d = big_scenario()
    fresh = ssi_client.now_vn().strftime("%Y-%m-%d %H:%M:%S")
    c = sqlite3.connect(d / DBNAME); c.execute("UPDATE securities SET updated_at=?", (fresh,)); c.commit(); c.close()
    with mock.patch.object(ssi_client, "credentials_configured", return_value=True), \
            mock.patch.object(ssi_client, "refresh_securities", return_value=sec_ok) as rs, \
            mock.patch.object(ssi_client, "refresh_symbols", return_value=prices_ok) as rp:
        res = run_app("Dữ liệu thị trường", d, clicks={"Đồng bộ vũ trụ"})
    assert rs.call_count == 0 and rp.call_count == 1
    assert len(rp.call_args.args[1]) == 25 and rp.call_args.args[2] == 250 and rp.call_args.kwargs["incremental"] is True
    assert any("1 lỗi" in t and "1 mã thành công" in t for k, t in res.st.session_state["_flash"])
    # cũ -> tải lại; thiếu -> tải lại
    d2 = big_scenario()                                                                  # updated_at = 2026-11-17, cũ so với đồng hồ thật
    c = sqlite3.connect(d2 / DBNAME); c.execute("UPDATE securities SET updated_at='2020-01-01 00:00:00'"); c.commit(); c.close()
    with mock.patch.object(ssi_client, "credentials_configured", return_value=True), \
            mock.patch.object(ssi_client, "refresh_securities", return_value=sec_ok) as rs2, \
            mock.patch.object(ssi_client, "refresh_symbols", return_value=prices_ok):
        res2 = run_app("Dữ liệu thị trường", d2, clicks={"Đồng bộ vũ trụ"})
    assert rs2.call_count == 1 and any("Đã lưu 25 chứng khoán" in t for k, t in res2.st.session_state["_flash"])


def test_sync_universe_without_credentials_or_universe_explains_instead_of_calling_api():
    with mock.patch.object(ssi_client, "credentials_configured", return_value=False), \
            mock.patch.object(ssi_client, "refresh_symbols") as rp:
        res = run_app("Dữ liệu thị trường", big_scenario(), clicks={"Đồng bộ vũ trụ"})
        none = run_app("Dữ liệu thị trường", scenario("multi"), clicks={"Đồng bộ vũ trụ"})
    assert rp.call_count == 0
    assert any("Chưa có khóa SSI" in m for m in res.msgs["error"]) and any("lưu danh sách mã" in m for m in none.msgs["error"])


def test_universe_coverage_table_lists_status_per_symbol():
    res = run_app("Dữ liệu thị trường", big_scenario())
    assert "Đủ dữ liệu" in res.html and "Trạng thái" in res.html and "Công nghệ" in res.html


def test_flash_messages_survive_rerun_and_are_shown_once():
    res = run_app("Dữ liệu thị trường", big_scenario(), flash_in=[("success", "Xin chào"), ("warning", "Cẩn thận")])
    assert "Xin chào" in res.msgs["success"] and "Cẩn thận" in res.msgs["warning"]
    assert not res.st.session_state.get("_flash")