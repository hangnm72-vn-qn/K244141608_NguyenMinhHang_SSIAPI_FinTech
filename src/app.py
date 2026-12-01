"""The Market Atlas | Portfolio Risk Advisor.

Công cụ phân tích học thuật, không phải khuyến nghị đầu tư và không đặt lệnh giao dịch.
"""
import os
import sqlite3
from html import escape as esc
from pathlib import Path
from string import Template

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import logging

import portfolio_store as store
import risk_engine as eng
import ssi_client
import universe as univ

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

st.set_page_config(page_title="The Market Atlas | Portfolio Risk Advisor", page_icon="🧭",
                   layout="wide", initial_sidebar_state="expanded")

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DB_PATH = Path(
    os.getenv(
        "ATLAS_DB_PATH",
        str(PROJECT_ROOT / "data" / "portfolio_risk_advisor.db")
    )
)

# ------------------------------------------------------------------ 1. MÀU SẮC
# Phong cách: atlas trình bày theo chuẩn tài chính. Nền trung tính, thanh bên xanh hải đồ đậm, số liệu dùng font số cố định,
# giữ các nét atlas (thước tỷ lệ, lưới kinh tuyến, đường đồng mức) và thang màu độ cao (đồng bằng -> núi cao).
# Thang độ cao cũng là thang mức rủi ro: Thấp = đồng bằng, Trung bình = vùng đồi, Cao = núi cao.
LIGHT = dict(page="#F2F5F7", sidebar="#0D2230", surface="#FFFFFF", surface_alt="#F6F8FA",
             ink="#12222D", muted="#546873", line="#D3DCE2", grid="#E6ECF0",
             ocean="#0E5E7E", on_ocean="#FFFFFF", ocean_soft="#E1EEF4",
             low="#4E9B69", mid="#D8A23C", high="#BE4F38", peak="#76392C",
             ink0="#25673A", ink1="#765010", ink2="#8F3320",
             positive="#1D7547", negative="#B2392A", graticule="rgba(14,94,126,.075)",
             sb_bg="#0D2230", sb_ink="#E6EEF2", sb_muted="#97AEBB", sb_line="#22404F", sb_active="#163648", sb_accent="#58B6D4")
DARK = dict(page="#0B1922", sidebar="#07131A", surface="#10242F", surface_alt="#142D3A",
            ink="#E6EEF2", muted="#98AFBB", line="#243F4D", grid="#1B3340",
            ocean="#5DB9D7", on_ocean="#06212C", ocean_soft="#15384A",
            low="#76BC88", mid="#E2B35A", high="#E5775B", peak="#BA6A50",
            ink0="#A9DDB4", ink1="#F0CB80", ink2="#F5A58F",
            positive="#7CC18F", negative="#F08C76", graticule="rgba(93,185,215,.09)",
            sb_bg="#07131A", sb_ink="#E6EEF2", sb_muted="#8FA7B4", sb_line="#1D3643", sb_active="#112B38", sb_accent="#5DB9D7")

st.session_state.setdefault("atlas_theme", "Sáng")
IS_DARK = st.session_state.atlas_theme == "Tối"
C = DARK if IS_DARK else LIGHT

LEVELS = [
    {"name": "Thấp", "terrain": "Đồng bằng", "color": C["low"], "ink": C["ink0"], "glyph": "●"},
    {"name": "Trung bình", "terrain": "Vùng đồi", "color": C["mid"], "ink": C["ink1"], "glyph": "◆"},
    {"name": "Cao", "terrain": "Núi cao", "color": C["high"], "ink": C["ink2"], "glyph": "▲"},
]


def tint(hex_color, alpha):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


CONTOUR = (
    "<svg xmlns='http://www.w3.org/2000/svg' width='560' height='220' viewBox='0 0 560 220' fill='none' "
    f"stroke='{C['ocean'].replace('#', '%23')}' stroke-width='1.1' stroke-opacity='{0.40 if IS_DARK else 0.26}'>"
    "<path d='M395 108c0-34 30-60 66-58s72 26 70 62-32 62-70 60-66-30-66-64z'/>"
    "<path d='M414 108c0-24 22-42 48-41s54 18 52 43-24 44-52 43-48-21-48-45z'/>"
    "<path d='M433 109c0-14 13-26 30-25s36 12 34 28-16 29-35 28-29-14-29-31z'/>"
    "<path d='M451 110c0-6 6-11 13-10s15 6 14 12-7 12-15 12-12-7-12-14z'/>"
    "<path d='M250 190c30-24 70-16 98 6s62 28 96 8'/><path d='M230 168c34-28 80-20 112 6s70 32 108 10'/>"
    "<path d='M300 40c26 14 52 10 74-6'/><path d='M284 58c30 18 62 14 88-6'/></svg>"
)

CSS = Template("""
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600;700&family=Newsreader:ital,opsz,wght@0,6..72,400..700;1,6..72,400..600&display=swap');
:root{color-scheme:$scheme;--ui:'IBM Plex Sans','Segoe UI',system-ui,sans-serif;--num:'IBM Plex Sans','Segoe UI',system-ui,sans-serif;
--mono:'IBM Plex Mono',ui-monospace,Consolas,monospace;--serif:'Newsreader',Georgia,'Times New Roman',serif;
--page:$page;--sidebar:$sidebar;--surface:$surface;--alt:$surface_alt;--ink:$ink;--muted:$muted;--line:$line;--grid:$grid;
--ocean:$ocean;--on-ocean:$on_ocean;--soft:$ocean_soft;--low:$low;--mid:$mid;--high:$high;--peak:$peak;--graticule:$graticule;
--sb-bg:$sb_bg;--sb-ink:$sb_ink;--sb-muted:$sb_muted;--sb-line:$sb_line;--sb-active:$sb_active;--sb-accent:$sb_accent;}
html,body,.stApp,[data-testid="stAppViewContainer"]{background:var(--page);color:var(--ink);font-family:var(--ui);}
[data-testid="stHeader"]{background:transparent;}
[data-testid="stMainBlockContainer"]{max-width:1600px;width:100%;padding-top:1.1rem;padding-bottom:2.5rem;}
h1,h2,h3,.serif{font-family:var(--serif);color:var(--ink);}
.stMarkdown p,[data-testid="stWidgetLabel"] p,.stCaption,.side-status{word-break:normal!important;overflow-wrap:normal!important;hyphens:none;}
[data-testid="stWidgetLabel"] p{white-space:normal;line-height:1.35;}
.stMarkdown p,label,[data-testid="stWidgetLabel"] p,.stCheckbox p,.stToggle p,.stRadio p{color:var(--ink);}
[data-testid="stCaptionContainer"],.stCaption{color:var(--muted)!important;}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;flex:0 0 8px;}
/* masthead: viền thước tỷ lệ + lưới kinh tuyến mờ + đường đồng mức */
.hero{position:relative;overflow:hidden;background-color:var(--surface);border:1px solid var(--line);border-radius:6px;padding:1.5rem 1.7rem 1.05rem;margin-bottom:1.5rem;
 background-image:url("data:image/svg+xml,$contour"),linear-gradient(var(--graticule) 1px,transparent 1px),linear-gradient(90deg,var(--graticule) 1px,transparent 1px);
 background-repeat:no-repeat,repeat,repeat;background-position:right center,-1px -1px,-1px -1px;background-size:auto 100%,44px 44px,44px 44px;}
.hero::before{content:"";position:absolute;left:0;right:0;top:0;height:6px;
 background:repeating-linear-gradient(90deg,var(--ink) 0,var(--ink) 20px,var(--surface) 20px,var(--surface) 40px);}
.hero-eyebrow{font-size:.72rem;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--ocean);margin:.2rem 0 .45rem;}
.hero h1{font-family:var(--serif);font-size:2.05rem;font-weight:600;letter-spacing:-.015em;margin:0 0 .25rem;padding:0;line-height:1.15;}
.hero p{font-family:var(--ui);font-style:normal;font-size:1rem;color:var(--muted);margin:0;max-width:72ch;}
.statusbar{display:flex;flex-wrap:wrap;margin-top:1.05rem;padding-top:.7rem;border-top:1px solid var(--line);font-family:var(--mono);font-size:.76rem;color:var(--muted);row-gap:.35rem;}
.stat{display:inline-flex;align-items:center;gap:.45rem;padding-right:1.1rem;margin-right:1.1rem;border-right:1px solid var(--line);}
.stat:last-child{border-right:0;margin-right:0;padding-right:0;}
.stat b{color:var(--ink);font-weight:600;}
.stat.warn{color:$ink1;}
.hero-intro{display:flex;align-items:center;gap:.9rem;margin-top:.95rem;padding-top:.85rem;border-top:1px dashed var(--line);}
.hero-intro-icon{flex:0 0 40px;width:40px;height:40px;display:flex;align-items:center;justify-content:center;border-radius:50%;background:var(--soft);color:var(--ocean);}
.hero-intro-icon svg{width:24px;height:24px;}
.hero-intro-copy{min-width:0;}
.hero-intro-kicker{display:none;}
.hero-intro-title{font-family:var(--serif);font-size:1.28rem;font-weight:600;line-height:1.25;color:var(--ink);}
.hero-intro-title span{color:var(--ocean);}
.hero-intro-desc{font-size:.9rem;line-height:1.5;color:var(--muted);margin-top:.1rem;}
/* tiêu đề mục: đường kẻ mảnh với đoạn nhấn như dấu mốc trên bản đồ */
.sec{position:relative;margin:2.1rem 0 .85rem;padding-top:.9rem;border-top:1px solid var(--line);}
.sec::before{content:"";position:absolute;left:0;top:-1px;width:44px;height:3px;background:var(--ocean);}
.sec h2{font-family:var(--serif);font-size:1.4rem;font-weight:600;letter-spacing:-.01em;margin:0;padding:0;line-height:1.25;}
.sec p{color:var(--muted);margin:.2rem 0 0;font-size:.94rem;max-width:none;width:100%;}
/* thẻ chỉ số */
.kpi{background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--ocean);border-radius:6px;padding:.8rem 1.05rem .75rem;height:140px;
 box-sizing:border-box;display:flex;flex-direction:column;justify-content:space-between;overflow:hidden;}
.kpi-label{color:var(--muted);font-size:.8rem;font-weight:600;letter-spacing:.03em;line-height:1.25;}
.kpi-value{font-family:var(--num);font-size:1.7rem;font-weight:600;line-height:1.1;white-space:nowrap;letter-spacing:-.015em;
 font-variant-numeric:lining-nums tabular-nums;font-feature-settings:"lnum","tnum";}
.kpi-value.pos::before,.kpi-value.neg::before{font-size:.55em;vertical-align:.22em;margin-right:.3rem;}
.kpi-value.pos::before{content:"\\25B2";}.kpi-value.neg::before{content:"\\25BC";}
.kpi-note{color:var(--muted);font-size:.84rem;line-height:1.35;}
.pos{color:$positive!important;}.neg{color:$negative!important;}
/* thang rủi ro theo địa hình: như thước tỷ lệ trên bản đồ */
.gauge{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:1.1rem 1.4rem 1.05rem;}
.gauge-head{display:flex;align-items:flex-end;justify-content:space-between;gap:1rem;flex-wrap:wrap;margin-bottom:1.35rem;}
.gauge-eyebrow{font-size:.72rem;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin-bottom:.15rem;}
.gauge-level{font-family:var(--serif);font-size:1.85rem;font-weight:600;line-height:1.1;}
.gauge-terrain{font-size:.82rem;font-weight:600;color:var(--ink);border:1px solid var(--line);background:var(--alt);border-radius:3px;padding:.2rem .6rem;}
.gauge-track{position:relative;height:12px;border-radius:2px;
 background:linear-gradient(90deg,var(--low) 0%,var(--low) 30%,var(--mid) 36%,var(--mid) 63%,var(--high) 69%,var(--high) 88%,var(--peak) 100%);}
.gauge-pin{position:absolute;top:-9px;width:4px;height:30px;margin-left:-2px;border-radius:1px;background:var(--ink);box-shadow:0 0 0 2px var(--surface);}
.gauge-pin::before{content:"";position:absolute;top:-6px;left:-5px;border:7px solid transparent;border-top:8px solid var(--ink);border-bottom:0;}
.gauge-ticks{height:7px;margin-top:3px;border-right:1px solid var(--muted);opacity:.7;
 background:repeating-linear-gradient(90deg,var(--muted) 0,var(--muted) 1px,transparent 1px,transparent 10%);}
.gauge-scale{display:flex;justify-content:space-between;margin-top:.4rem;color:var(--muted);font-size:.84rem;}
.gauge-scale span{width:33.3%;}.gauge-scale span:nth-child(2){text-align:center;}.gauge-scale span:last-child{text-align:right;}
.readouts{display:grid;grid-template-columns:repeat(3,1fr);margin-top:1.05rem;padding-top:.95rem;border-top:1px solid var(--line);}
.readouts>div{padding-left:1.1rem;border-left:1px solid var(--line);}.readouts>div:first-child{padding-left:0;border-left:0;}
.readout-label{color:var(--muted);font-size:.8rem;font-weight:600;letter-spacing:.03em;}
.readout-value{font-family:var(--num);font-size:1.4rem;font-weight:600;font-variant-numeric:lining-nums tabular-nums;margin-top:.1rem;}
.lvl{display:inline-block;border-radius:3px;padding:.05rem .5rem;font-size:.74rem;font-weight:600;letter-spacing:.02em;margin-left:.5rem;vertical-align:middle;}
/* thẻ điểm cần chú ý: cột mức độ bên trái, nội dung bên phải */
.insight,.note{display:grid;grid-template-columns:200px 1fr;column-gap:1.1rem;align-items:start;background:var(--surface);border:1px solid var(--line);
 border-left:4px solid;border-radius:6px;padding:.8rem 1.1rem;margin:.5rem 0;}
.insight-top,.note-top{grid-column:1;grid-row:1 / span 2;font-size:.78rem;font-weight:600;letter-spacing:.03em;line-height:1.5;padding-top:.1rem;}
.insight-title,.note-title{grid-column:2;font-family:var(--ui);font-size:1rem;font-weight:600;line-height:1.35;}
.insight-detail,.note-detail{grid-column:2;color:var(--muted);font-size:.92rem;line-height:1.5;margin-top:.15rem;}
.callout{border-left:4px solid var(--ocean);background:var(--soft);border-radius:0 6px 6px 0;padding:.75rem 1.1rem;margin:.2rem 0 .9rem;font-size:1rem;line-height:1.5;}
.empty{border:1.5px dashed var(--line);border-radius:6px;padding:1.5rem 1.4rem;background:var(--surface);}
.empty h3{margin:0 0 .3rem;font-size:1.35rem;}.empty p{color:var(--muted);margin:0;}
.footer{color:var(--muted);font-size:.82rem;line-height:1.6;border-top:1px solid var(--line);margin-top:2.5rem;padding-top:.9rem;}
/* widget gốc của Streamlit (để chế độ tối đồng bộ) */
[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,
[data-testid="stDateInput"] input,
[data-baseweb="input"] input,
[data-baseweb="base-input"] input,
[data-baseweb="textarea"] textarea,
[data-baseweb="select"] > div,
[data-baseweb="input"] > div,
[data-baseweb="base-input"]{background-color:var(--surface)!important;
 border-color:var(--line)!important;color:var(--ink)!important;-webkit-text-fill-color:var(--ink)!important;
 box-shadow:none!important;}
[data-testid="stTextInput"] input::placeholder,
[data-testid="stNumberInput"] input::placeholder,
[data-baseweb="input"] input::placeholder,
textarea::placeholder{color:var(--muted)!important;-webkit-text-fill-color:var(--muted)!important;opacity:1!important;}
input,textarea{color:var(--ink)!important;-webkit-text-fill-color:var(--ink)!important;}
input:-webkit-autofill,input:-webkit-autofill:hover,input:-webkit-autofill:focus{
 -webkit-box-shadow:0 0 0 1000px var(--surface) inset!important;
 -webkit-text-fill-color:var(--ink)!important;caret-color:var(--ink)!important;}
[data-testid="stTextInput"] [data-baseweb="input"],
[data-testid="stNumberInput"] [data-baseweb="input"]{background:var(--surface)!important;border:1px solid var(--line)!important;}
[data-testid="stTextInput"] [data-baseweb="input"]:focus-within,
[data-testid="stNumberInput"] [data-baseweb="input"]:focus-within{border-color:var(--ocean)!important;box-shadow:0 0 0 1px var(--ocean)!important;}
[data-baseweb="popover"] [role="listbox"],[data-baseweb="menu"]{background:var(--surface)!important;color:var(--ink)!important;}
[data-baseweb="tag"]{background:var(--soft)!important;}[data-baseweb="tag"] span{color:var(--ink)!important;}
[data-testid="stNumberInput"] button{background:var(--alt)!important;color:var(--ink)!important;}
.stButton>button,[data-testid="stBaseButton-secondary"]{background:var(--surface);color:var(--ink);border:1px solid var(--line);
 border-radius:8px;font-weight:600;min-height:2.5rem;}
.stButton>button:hover{border-color:var(--ocean);color:var(--ocean);}
[data-testid="stBaseButton-primary"],.stButton>button[kind="primary"]{background:var(--ocean);color:var(--on-ocean);border:1px solid var(--ocean);}
[data-testid="stBaseButton-primary"]:hover{filter:brightness(1.08);color:var(--on-ocean);}
[data-testid="stBaseButton-primary"] p{color:var(--on-ocean)!important;}
[data-testid="stExpander"]{background:var(--surface);border:1px solid var(--line)!important;border-radius:10px;}
[data-testid="stExpander"] summary,[data-testid="stExpander"] summary p{color:var(--ink);font-weight:600;}
[data-testid="stAlert"]{background:var(--alt)!important;border:1px solid var(--line);border-radius:8px;}
[data-testid="stAlert"] *{color:var(--ink)!important;}
[data-testid="stMetric"]{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:.7rem .9rem;}
[data-testid="stMetric"] label,[data-testid="stMetricLabel"] p{color:var(--muted)!important;}
[data-testid="stMetricValue"],[data-testid="stMetricValue"] *{color:var(--ink)!important;font-family:var(--num)!important;font-size:1.6rem!important;font-weight:650!important;font-variant-numeric:lining-nums tabular-nums;white-space:nowrap;}
[data-testid="stTable"]{max-width:100%;overflow-x:auto;}
[data-testid="stTable"] table{border-collapse:collapse;width:max-content;min-width:100%;table-layout:auto;}
[data-testid="stTable"] th,[data-testid="stTable"] td{
 white-space:nowrap!important;word-break:keep-all!important;overflow-wrap:normal!important;
}
.chart-legend{display:flex;flex-wrap:wrap;align-items:center;gap:.55rem 1.35rem;width:100%;
 margin:-.2rem 0 1rem;padding:.25rem .4rem .1rem;color:var(--muted);}
.chart-legend-item{display:inline-flex;align-items:center;gap:.55rem;white-space:nowrap;flex:0 0 auto;
 font-size:.94rem;line-height:1.4;}
.chart-legend-swatch{display:inline-block;width:14px;height:14px;border-radius:2px;flex:0 0 14px;}
.chart-legend-swatch.line{width:26px;height:0;border-top:3px solid;border-radius:0;flex:0 0 26px;}
/* Khung biểu đồ: đồng bộ nền với Plotly theo chủ đề Atlas */
div[data-testid="stVerticalBlockBorderWrapper"]:has([data-testid="stPlotlyChart"]) {
    background: var(--surface) !important;
    border: 1px solid var(--line) !important;
    border-radius: 12px !important;
    padding: .65rem !important;
}
div[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:10px;overflow:hidden;}

/* ép màu widget gốc theo bảng màu atlas (kể cả khi trình duyệt/hệ thống đang ở chế độ tối) */
[data-testid="stAppDeployButton"],.stDeployButton{display:none!important;}
[data-testid="stExpander"] details,[data-testid="stExpander"] details>summary,[data-testid="stExpander"] details[open]>summary,
[data-testid="stExpander"] details>summary:hover{background:var(--alt)!important;color:var(--ink)!important;}
[data-testid="stExpander"] details>div{background:var(--surface)!important;}
[data-testid="stExpander"] summary svg{fill:var(--ink)!important;color:var(--ink)!important;}
[data-testid="stMultiSelect"] [data-baseweb="tag"],[data-testid="stMultiSelect"] [data-baseweb="tag"] div{background-color:var(--soft)!important;}
[data-baseweb="popover"] ul,[data-baseweb="popover"] li,[data-baseweb="menu"],[data-baseweb="menu"] li{background:var(--surface)!important;color:var(--ink)!important;}
[data-baseweb="popover"] li:hover,[data-baseweb="menu"] li:hover,[data-baseweb="menu"] li[aria-selected="true"]{background:var(--soft)!important;}
[data-testid="stNumberInput"] button,[data-testid="stNumberInput"] button:disabled,[data-testid="stNumberInputStepUp"],[data-testid="stNumberInputStepDown"]{
 background:var(--alt)!important;color:var(--ink)!important;border-color:var(--line)!important;}
[data-testid="stNumberInput"] button:disabled{opacity:.45;}
[data-testid="stNumberInput"] button svg{fill:var(--ink)!important;}
label[data-baseweb="checkbox"]>span:first-of-type{background:var(--surface)!important;border:2px solid var(--muted)!important;border-radius:4px;}
label[data-baseweb="checkbox"]:has(input:checked)>span:first-of-type{background:var(--ocean)!important;border-color:var(--ocean)!important;}
label[data-baseweb="checkbox"] svg{fill:var(--on-ocean)!important;}
[data-testid="stSidebar"] label[data-baseweb="checkbox"]>div:first-of-type{background:var(--line)!important;}
[data-testid="stSidebar"] label[data-baseweb="checkbox"]:has(input:checked)>div:first-of-type{background:var(--ocean)!important;}
[data-testid="stAlertContainer"],[data-testid="stAlert"]{background:var(--alt)!important;border:1px solid var(--line)!important;border-radius:8px;}
[data-testid="stAlertContainer"] *{color:var(--ink)!important;}
[data-testid="stSlider"] [data-testid="stTickBarMin"],[data-testid="stSlider"] [data-testid="stTickBarMax"]{color:var(--muted)!important;}
.stButton>button:disabled,[data-testid="stBaseButton-secondary"]:disabled{background:var(--alt)!important;color:var(--muted)!important;opacity:.7;}

/* thanh bên: màu xanh hải đồ đậm như màn hình giao dịch */
[data-testid="stSidebar"]{background:var(--sb-bg)!important;border-right:0;}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label,[data-testid="stSidebar"] span,[data-testid="stSidebar"] li{color:var(--sb-ink)!important;}
[data-testid="stSidebar"] hr{border-color:var(--sb-line)!important;margin:.9rem 0;}
[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button,[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg{color:var(--sb-ink)!important;fill:var(--sb-ink)!important;}
.brand{display:flex;gap:.75rem;align-items:center;margin:.3rem 0 .2rem;}
.brand-name{font-family:var(--serif);font-size:1.3rem;font-weight:600;line-height:1.1;color:var(--sb-ink)!important;}
.brand-sub{font-size:.68rem;font-weight:600;letter-spacing:.16em;text-transform:uppercase;color:var(--sb-muted)!important;margin-top:.2rem;}
.side-label{font-size:.68rem;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--sb-muted)!important;margin:.15rem 0 .45rem;}
.side-status{font-size:.82rem;line-height:1.55;color:var(--sb-muted)!important;}
.side-status *{color:var(--sb-muted)!important;}
[data-testid="stSidebar"] label[data-baseweb="radio"]{padding:.5rem .75rem;border-radius:4px;margin:0 0 .1rem;width:100%;}
[data-testid="stSidebar"] label[data-baseweb="radio"]>div:first-child{display:none;}
[data-testid="stSidebar"] label[data-baseweb="radio"]:hover{background:var(--sb-active);}
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked){background:var(--sb-active);box-shadow:inset 3px 0 0 var(--sb-accent);}
[data-testid="stSidebar"] label[data-baseweb="radio"]:has(input:checked) p{font-weight:600;}
[data-testid="stSidebar"] label[data-baseweb="checkbox"]>div:first-of-type{background:var(--sb-line)!important;}
[data-testid="stSidebar"] label[data-baseweb="checkbox"]:has(input:checked)>div:first-of-type{background:var(--sb-accent)!important;}
[data-testid="stSidebar"] .stButton>button,[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]{background:transparent!important;border:1px solid var(--sb-line)!important;color:var(--sb-ink)!important;border-radius:4px;}
[data-testid="stSidebar"] .stButton>button:hover{border-color:var(--sb-accent)!important;color:var(--sb-accent)!important;}
[data-testid="stSidebar"] .stButton>button p{color:inherit!important;}
/* nút, ô nhập, khung: góc vuông hơn cho cảm giác tài chính */
.stButton>button,[data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-primary"]{border-radius:4px;}
[data-testid="stExpander"],[data-testid="stMetric"],[data-testid="stAlertContainer"],[data-testid="stAlert"]{border-radius:6px;}
div[data-testid="stVerticalBlockBorderWrapper"]:has([data-testid="stPlotlyChart"]){border-radius:6px!important;}
[data-testid="stMetric"]{border-top:3px solid var(--ocean);}
/* bảng dữ liệu: dày đặc, số dùng font cố định, đầu bảng nhỏ */
.tbl-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:6px;background:var(--surface);margin:.4rem 0 1.2rem;}
.tbl{border-collapse:collapse;width:100%;font-size:.9rem;color:var(--ink);}
.tbl th{background:var(--alt);color:var(--muted);text-align:left;font-size:.72rem;font-weight:600;letter-spacing:.05em;text-transform:uppercase;
 padding:.6rem .9rem;border-bottom:2px solid var(--line);white-space:nowrap;}
.tbl td{padding:.5rem .9rem;border-bottom:1px solid var(--line);white-space:nowrap;background:var(--surface);color:var(--ink);}
.tbl tbody tr:nth-child(even) td{background:var(--alt);}
.tbl tbody tr:hover td{background:var(--soft);}
.tbl tbody tr:last-child td{border-bottom:0;}
.tbl .num{text-align:right;font-family:var(--mono);font-size:.86rem;font-variant-numeric:tabular-nums;}
.tbl th.num{text-align:right;font-family:var(--ui);font-size:.72rem;}
.tbl td.rowh{font-weight:600;}
.tbl td.pos{color:$positive;}.tbl td.neg{color:$negative;}
.syminfo{display:flex;flex-wrap:wrap;gap:.3rem 1.1rem;align-items:baseline;background:var(--alt);border:1px solid var(--line);border-left:3px solid var(--ocean);
 border-radius:4px;padding:.55rem .85rem;margin:.2rem 0 .8rem;font-size:.9rem;color:var(--muted);}
.syminfo b{color:var(--ink);font-weight:600;}
.syminfo-sym{font-family:var(--mono);font-weight:600;color:var(--ink);}
.syminfo-sector{border:1px solid var(--line);border-radius:3px;padding:0 .45rem;font-size:.8rem;color:var(--ink);background:var(--surface);}
.purpose{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:.2rem 0 1.4rem;}
.purpose-card{background:var(--surface);border:1px solid var(--line);border-top:3px solid var(--line);border-radius:6px;padding:.95rem 1.15rem;}
.purpose-card h3{font-family:var(--serif);font-size:1.15rem;font-weight:600;margin:0 0 .4rem;padding:0;}
.purpose-card p,.purpose-card li{color:var(--muted);font-size:.93rem;line-height:1.5;margin:.15rem 0;}
.purpose-card ul,.purpose-card ol{margin:.25rem 0 0 1.15rem;padding:0;}
.purpose-card b{color:var(--ink);}
@media (max-width:960px){.purpose{grid-template-columns:1fr;}.insight,.note{grid-template-columns:1fr;}.insight-top,.note-top{grid-row:auto;margin-bottom:.2rem;}.insight-title,.insight-detail,.note-title,.note-detail{grid-column:1;}}
@media (max-width:760px){.readouts{grid-template-columns:1fr;}.readouts>div{padding-left:0;border-left:0;border-top:1px solid var(--line);padding-top:.6rem;margin-top:.6rem;}.readouts>div:first-child{border-top:0;margin-top:0;padding-top:0;}
 .hero{background-image:none;}.hero h1{font-size:1.65rem;}.hero-intro{align-items:flex-start;gap:.8rem;}}
""")

# Màu riêng cho các thành phần nhập liệu
INPUT_BG = "#FFFFFF" if not IS_DARK else "#20343D"
INPUT_TEXT = "#24343B" if not IS_DARK else "#F1F5F4"
INPUT_BORDER = "#C9D5D1" if not IS_DARK else "#49616A"
INPUT_FOCUS = "#1F6F8B" if not IS_DARK else "#55B6D1"
INPUT_OPTION_HOVER = "#E8F0ED" if not IS_DARK else "#304B55"

INPUT_FIX = f"""
/* ===== Ô nhập liệu: nền/chữ/viền theo chủ đề Atlas, không phụ thuộc theme hệ thống ===== */
/* Khung ngoài */
[data-baseweb="input"],
[data-baseweb="base-input"],
[data-baseweb="textarea"],
[data-baseweb="select"] > div,
[data-testid="stDateInputField"],
[data-testid="stNumberInputContainer"] {{
    background: {INPUT_BG} !important;
    background-color: {INPUT_BG} !important;
    border-color: {INPUT_BORDER} !important;
    border-radius: 8px !important;
    box-shadow: none !important;
}}
[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"] > div {{
    border: 1px solid {INPUT_BORDER} !important;
}}
/* Mọi lớp bên trong khung (baseweb hay chèn div nền tối ở lớp con) */
[data-baseweb="input"] div,
[data-baseweb="base-input"] div,
[data-baseweb="textarea"] div,
[data-baseweb="select"] div,
[data-baseweb="select"] > div > div {{
    background-color: {INPUT_BG} !important;
    color: {INPUT_TEXT} !important;
}}
/* Phần tử nhập thực sự */
input, textarea,
[data-baseweb="input"] input,
[data-baseweb="base-input"] input,
[data-baseweb="textarea"] textarea,
[data-baseweb="select"] input {{
    background: {INPUT_BG} !important;
    background-color: {INPUT_BG} !important;
    color: {INPUT_TEXT} !important;
    -webkit-text-fill-color: {INPUT_TEXT} !important;
    caret-color: {INPUT_FOCUS} !important;
    border: none !important;
}}
[data-baseweb="textarea"] textarea {{ font-size: 14px !important; }}
input::placeholder, textarea::placeholder {{
    color: {C["muted"]} !important;
    -webkit-text-fill-color: {C["muted"]} !important;
    opacity: 1 !important;
}}
input:disabled, textarea:disabled {{
    background: {C["surface_alt"]} !important;
    -webkit-text-fill-color: {C["muted"]} !important;
    opacity: .7 !important;
}}
input:-webkit-autofill, input:-webkit-autofill:hover, input:-webkit-autofill:focus {{
    -webkit-box-shadow: 0 0 0 1000px {INPUT_BG} inset !important;
    -webkit-text-fill-color: {INPUT_TEXT} !important;
}}
/* Nhận diện và định dạng riêng Selectbox của Streamlit */
[data-testid="stSelectbox"] {{
    color: {INPUT_TEXT} !important;
}}

[data-testid="stSelectbox"] [data-baseweb="select"],
[data-testid="stSelectbox"] [data-baseweb="select"] > div {{
    background: {INPUT_BG} !important;
    background-color: {INPUT_BG} !important;
    color: {INPUT_TEXT} !important;
    border-color: {INPUT_BORDER} !important;
}}

[data-testid="stSelectbox"] [data-baseweb="select"] span {{
    color: {INPUT_TEXT} !important;
    -webkit-text-fill-color: {INPUT_TEXT} !important;
}}

[data-testid="stSelectbox"] [data-baseweb="select"] svg {{
    fill: {INPUT_TEXT} !important;
    color: {INPUT_TEXT} !important;
}}
/* Chữ và biểu tượng trong ô chọn */
[data-baseweb="select"] span,
[data-baseweb="select"] [value] {{
    color: {INPUT_TEXT} !important;
    -webkit-text-fill-color: {INPUT_TEXT} !important;
}}
[data-baseweb="select"] svg {{
    fill: {INPUT_TEXT} !important;
    color: {INPUT_TEXT} !important;
}}
/* Nút tăng giảm của ô số */
[data-testid="stNumberInput"] button,
[data-testid="stNumberInputStepUp"],
[data-testid="stNumberInputStepDown"] {{
    background: {C["surface_alt"]} !important;
    color: {INPUT_TEXT} !important;
    border-color: {INPUT_BORDER} !important;
}}
[data-testid="stNumberInput"] button svg {{ fill: {INPUT_TEXT} !important; }}
/* Focus */
[data-baseweb="input"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"]:focus-within > div {{
    border-color: {INPUT_FOCUS} !important;
    box-shadow: 0 0 0 1px {INPUT_FOCUS} !important;
}}
/* Thẻ đã chọn trong multiselect */
[data-baseweb="tag"], [data-baseweb="tag"] div {{
    background-color: {C["ocean_soft"]} !important;
    color: {INPUT_TEXT} !important;
}}
[data-baseweb="tag"] span {{ color: {INPUT_TEXT} !important; -webkit-text-fill-color: {INPUT_TEXT} !important; }}
/* Danh sách thả xuống: popover nằm ngoài khung ứng dụng nên phải ép toàn bộ lớp con */
[data-baseweb="popover"],
[data-baseweb="popover"] *,
[data-baseweb="layer"] [role="listbox"],
[data-baseweb="layer"] [role="listbox"] *,
[data-testid="stSelectboxVirtualDropdown"],
[data-testid="stSelectboxVirtualDropdown"] * {{
    background-color: {INPUT_BG} !important;
    color: {INPUT_TEXT} !important;
    -webkit-text-fill-color: {INPUT_TEXT} !important;
    border-color: {INPUT_BORDER} !important;
}}
[data-baseweb="popover"] > div {{
    border: 1px solid {INPUT_BORDER} !important;
    border-radius: 8px !important;
    box-shadow: 0 8px 24px rgba(0,0,0,.18) !important;
}}
[data-baseweb="popover"] svg {{ fill: {INPUT_TEXT} !important; }}
[data-baseweb="popover"] li:hover,
[data-baseweb="popover"] li:hover *,
[data-baseweb="popover"] [role="option"]:hover,
[data-baseweb="popover"] [role="option"]:hover *,
[data-baseweb="popover"] li[aria-selected="true"],
[data-baseweb="popover"] li[aria-selected="true"] *,
[data-baseweb="popover"] [role="option"][aria-selected="true"],
[data-baseweb="popover"] [role="option"][aria-selected="true"] *,
[data-testid="stSelectboxVirtualDropdown"] li:hover,
[data-testid="stSelectboxVirtualDropdown"] li:hover * {{
    background-color: {INPUT_OPTION_HOVER} !important;
}}
/* Nhãn */
[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label {{ color: {C["ink"]} !important; }}
/* Thanh bên luôn nền tối: giữ nút bấm trong suốt, không bị ép nền trắng */
[data-testid="stSidebar"] [data-baseweb="input"],
[data-testid="stSidebar"] [data-baseweb="select"] > div {{ background: {INPUT_BG} !important; }}
"""

st.markdown(
    "<style>"
    + CSS.substitute(
        **C,
        contour=CONTOUR,
        scheme="dark" if IS_DARK else "light"
    )
    + INPUT_FIX
    + "</style>",
    unsafe_allow_html=True
)

# ------------------------------------------------------------------ 2. DỮ LIỆU
# Toàn bộ truy cập SQLite nằm trong portfolio_store.py (có kiểm thử riêng); app chỉ gọi lại.
@st.cache_data(ttl=30)
def load_data():
    if not DB_PATH.exists():
        st.error(f"Không tìm thấy database tại {DB_PATH}. Hãy chạy test_connection.py để tạo và nạp dữ liệu.")
        st.stop()
    return store.load_tables(DB_PATH)


@st.cache_data(ttl=30)
def load_extra():
    """Danh mục chứng khoán có ngành ICB và danh sách mã của vũ trụ theo dõi."""
    return store.load_securities(DB_PATH), store.get_universe(DB_PATH)

def add_to_holding(symbol, qty, price):
    return store.add_to_holding(DB_PATH, symbol, qty, price)


def sell_from_holding(symbol, qty, price):
    return store.sell_from_holding(DB_PATH, symbol, qty, price)


def set_holding(symbol, qty, avg_cost):
    return store.set_holding(DB_PATH, symbol, qty, avg_cost)


def remove_holding(symbol):
    return store.remove_holding(DB_PATH, symbol)


# ------------------------------------------------------------------ 3. THÀNH PHẦN GIAO DIỆN
def money(v):
    return "—" if pd.isna(v) else f"{v:,.0f} ₫"

def money_short(v):
    """Số tiền gọn cho thẻ chỉ số: 5,33 tỷ ₫ thay vì 5,330,170,000 ₫ (số đầy đủ để ở dòng ghi chú)."""
    if pd.isna(v):
        return "—"
    a, sign = abs(v), "-" if v < 0 else ""
    if a >= 1e9:
        return f"{sign}{a / 1e9:,.2f} tỷ ₫"
    if a >= 1e6:
        return f"{sign}{a / 1e6:,.1f} triệu ₫"
    return money(v)


def pct(v, d=2, signed=False):
    return "—" if pd.isna(v) else f"{v:+.{d}f}%" if signed else f"{v:.{d}f}%"


def render(markup):
    """Gộp HTML thành một dòng để Markdown không hiểu nhầm phần thụt lề là khối mã."""
    st.markdown(" ".join(line.strip() for line in markup.strip().splitlines()), unsafe_allow_html=True)


def lvl_chip(level):
    if level is None:
        return ""
    L = LEVELS[level]
    return f'<span class="lvl" style="background:{tint(L["color"], .22)};color:{L["ink"]}">{L["glyph"]} {L["name"]}</span>'


def section(title, caption=""):
    render(f'<div class="sec"><h2>{esc(title)}</h2>{f"<p>{esc(caption)}</p>" if caption else ""}</div>')


def kpi(label, value, note="", tone=""):
    render(f'<div class="kpi"><div class="kpi-label">{esc(label)}</div><div class="kpi-value {tone}">{value}</div>'
           f'<div class="kpi-note">{note}</div></div>')


def callout(text):
    render(f'<div class="callout">{text}</div>')


def empty_state(title, text):
    render(f'<div class="empty"><h3>{esc(title)}</h3><p>{text}</p></div>')


NOTE_TONES = {"good": ("●", "low", "ink0"), "warn": ("◆", "mid", "ink1"), "info": ("■", "ocean", "ocean")}


def note_card(point):
    glyph, color_key, ink_key = NOTE_TONES.get(point["tone"], NOTE_TONES["info"])
    render(f'<div class="note" style="border-left-color:{C[color_key]}">'
           f'<div class="note-top" style="color:{C[ink_key]}">{glyph} {esc(point["kind"])}</div>'
           f'<div class="note-title">{esc(point["title"])}</div>'
           f'<div class="note-detail">{esc(point["detail"])}</div></div>')


def insight_card(item):
    L = LEVELS[item["level"]]
    render(f'<div class="insight" style="border-left-color:{L["color"]}">'
           f'<div class="insight-top" style="color:{L["ink"]}">{L["glyph"]} {L["name"]} · {esc(item["tag"])}</div>'
           f'<div class="insight-title">{esc(item["title"])}</div>'
           f'<div class="insight-detail">{esc(item["detail"])}</div></div>')



def data_status():
    latest = prices["trading_date"].max() if not prices.empty else None
    last = log.iloc[0] if not log.empty else None

    if last is None:
        conn_text, conn_color = "Chưa có lần cập nhật SSI nào được ghi nhận", C["muted"]
    elif last["status"] == "OK":
        conn_text, conn_color = "Kết nối SSI: lần gần nhất thành công", C["low"]
    else:
        conn_text, conn_color = "Kết nối SSI: lần gần nhất gặp lỗi", C["high"]

    when = last["fetched_at"] if last is not None else None

    # Đếm số ngày làm việc kể từ phiên có dữ liệu giá gần nhất
    stale = None
    if latest is not None:
        today = pd.Timestamp(ssi_client.now_vn().date())
        next_day = latest.normalize() + pd.Timedelta(days=1)

        age = len(pd.bdate_range(start=next_day, end=today)) if next_day <= today else 0
        stale = age if age >= 1 else None

    return latest, when, conn_text, conn_color, stale


def flash(kind, text):
    """Thông báo giữ qua lần tải lại trang (st.rerun xóa mọi thông báo đã vẽ nên phải lưu rồi vẽ lại ở lượt sau)."""
    st.session_state.setdefault("_flash", []).append((kind, text))


def show_flash():
    shown = {"success": st.success, "warning": st.warning, "error": st.error, "info": st.info}
    for kind, text in st.session_state.pop("_flash", []):
        shown.get(kind, st.info)(text)


def symbol_info_bar(info):
    """Dòng thông tin dưới ô chọn mã: tên, ngành, giá đóng cửa gần nhất, số phiên đã có."""
    parts = [f'<span class="syminfo-sym">{esc(info["symbol"])}</span>']
    if info["name"]:
        parts.append(esc(info["name"]))
    if info["sector"]:
        parts.append(f'<span class="syminfo-sector">{esc(info["sector"])}</span>')
    if info["last_close"] is not None:
        parts.append(f'Giá gần nhất <b>{info["last_close"]:,.0f} ₫</b> ({info["last_date"]:%d/%m/%Y}) · {info["sessions"]} phiên')
    else:
        parts.append("Chưa có giá trong database; sẽ tải từ SSI khi ghi nhận")
    render('<div class="syminfo">' + "".join(f"<span>{p}</span>" for p in parts) + "</div>")


def hero(title, subtitle, overview_intro=False):
    """Masthead: viền thước tỷ lệ, tiêu đề, và thanh trạng thái dữ liệu (phiên giá, thời điểm cập nhật, kết nối)."""
    latest, when, conn_text, conn_color, stale = data_status()
    stats = [f'<span class="stat">Giá đến phiên <b>{latest:%d/%m/%Y}</b></span>' if latest is not None
             else '<span class="stat">Chưa có dữ liệu giá</span>']
    if when:
        stats.append(f'<span class="stat">Cập nhật <b>{pd.Timestamp(when):%d/%m/%Y %H:%M}</b> (UTC+7)</span>')
    stats.append(f'<span class="stat"><span class="dot" style="background:{conn_color}"></span>{conn_text}</span>')
    if stale:
        stats.append(f'<span class="stat warn">{LEVELS[1]["glyph"]} Giá đã cũ {stale} ngày</span>')

    intro = ""
    if overview_intro:
        intro = (
            '<div class="hero-intro">'
            '<div class="hero-intro-icon" aria-hidden="true">'
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
            '<circle cx="12" cy="12" r="9.2"/><circle cx="12" cy="12" r="6.2" opacity=".45"/>'
            f'<path d="m15.5 8.5-2.2 4.8-4.8 2.2 2.2-4.8z" fill="{C["high"]}" stroke="{C["high"]}"/>'
            '</svg></div>'
            '<div class="hero-intro-copy">'
            '<div class="hero-intro-kicker">THE MARKET ATLAS</div>'
            '<div class="hero-intro-title">Thấu hiểu danh mục, <span>làm chủ rủi ro.</span></div>'
            '<div class="hero-intro-desc">Một góc nhìn rõ ràng hơn về danh mục đầu tư, nơi dữ liệu thị trường trở thành cơ sở để nhận diện và đánh giá rủi ro.</div>'
            '</div></div>'
        )
    render(f'<div class="hero"><div class="hero-eyebrow">The Market Atlas · Báo cáo rủi ro danh mục</div>'
           f'<h1>{esc(title)}</h1><p>{esc(subtitle)}</p><div class="statusbar">{"".join(stats)}</div>{intro}</div>')


def gauge(r):
    lvl = r["overall"]
    L = LEVELS[lvl] if lvl is not None else None
    head = (f'<div><div class="gauge-eyebrow">Mức rủi ro tổng thể</div>'
            f'<span class="gauge-level" style="color:{L["ink"]}">Rủi ro {L["name"].lower()}</span></div>'
            f'<span class="gauge-terrain">Địa hình: {L["terrain"]}</span>') if L else '<div><div class="gauge-eyebrow">Mức rủi ro tổng thể</div><span class="gauge-level">Chưa đủ dữ liệu</span></div>'
    lv = r["levels"]

    def readout(label, val, key):
        return (f'<div><div class="readout-label">{label}</div><div class="readout-value">{val}{lvl_chip(lv[key])}</div></div>')
    render(
        f'<div class="gauge"><div class="gauge-head">{head}</div>'
        f'<div class="gauge-track"><div class="gauge-pin" style="left:{min(max(r["gauge"] * 100, 1.5), 98.5):.1f}%"></div></div>'
        '<div class="gauge-ticks"></div>'
        '<div class="gauge-scale"><span>Thấp · đồng bằng</span><span>Trung bình · vùng đồi</span><span>Cao · núi cao</span></div>'
        '<div class="readouts">'
        + readout("Tập trung (HHI)", f'{r["hhi"]:,.0f}', "hhi")
        + readout("Biến động quy năm", pct(r["volatility"], 1), "volatility")
        + readout("Sụt giảm tối đa", pct(r["mdd"], 1), "drawdown")
        + '</div></div>')


def style_fig(fig, height=360, title=None):
    """Chuẩn hóa biểu đồ để vừa khung Streamlit, không cắt nhãn/trục/chú giải."""
    fig.update_layout(
        autosize=True, width=None, height=height,
        margin=dict(l=58, r=28, t=66 if title else 24, b=58),
        paper_bgcolor=C["surface"], plot_bgcolor=C["surface"],
        font=dict(family="IBM Plex Sans, Segoe UI, Arial, sans-serif", size=14, color=C["ink"]),
        title=dict(text=title, x=0.02, xanchor="left", y=0.98, yanchor="top",
                   font=dict(family="Newsreader, Georgia, serif", size=19, color=C["ink"])) if title else None,
        legend=dict(font=dict(color=C["muted"], size=13), bgcolor="rgba(0,0,0,0)",
                    orientation="h", y=1.02, yanchor="bottom", x=0.02, xanchor="left"),
        hoverlabel=dict(bgcolor=C["surface_alt"], font_color=C["ink"], font_size=14),
        uniformtext_minsize=11, uniformtext_mode="hide",
    )
    fig.update_xaxes(gridcolor=C["grid"], linecolor=C["line"], zerolinecolor=C["line"], showline=True, ticks="outside",
                     tickcolor=C["line"], tickfont=dict(color=C["muted"], size=12, family="IBM Plex Mono, Consolas, monospace"), automargin=True,
                     title_font=dict(size=13, color=C["muted"]))
    fig.update_yaxes(gridcolor=C["grid"], linecolor=C["line"], zerolinecolor=C["line"], showline=False,
                     tickfont=dict(color=C["muted"], size=12, family="IBM Plex Mono, Consolas, monospace"), automargin=True,
                     title_font=dict(size=13, color=C["muted"]))
    return fig



def show(fig):
    """Vẽ biểu đồ trong khung riêng, đồng bộ với giao diện Atlas."""
    legend_items = []

    if fig.layout.showlegend is not False:
        for trace in fig.data:
            if trace.type == "pie":
                vals = np.asarray(list(trace.values), dtype=float)
                cols_ = list(trace.marker.colors)

                for k, (lab, val) in enumerate(zip(list(trace.labels), vals)):
                    legend_items.append(
                        f'<span class="chart-legend-item">'
                        f'<span class="chart-legend-swatch" '
                        f'style="background:{esc(str(cols_[k % len(cols_)]))}" '
                        f'aria-hidden="true"></span>'
                        f'<span><b>{esc(str(lab))}</b> {val / vals.sum():.1%}</span>'
                        f'</span>'
                    )
                continue

            if trace.showlegend is False or not trace.name:
                continue

            color = None
            marker = getattr(trace, "marker", None)

            if marker is not None:
                color = getattr(marker, "color", None)
                if isinstance(color, (list, tuple, np.ndarray)):
                    color = color[0] if len(color) else None

            line = getattr(trace, "line", None)
            line_color = getattr(line, "color", None) if line is not None else None

            if not color:
                color = line_color
            if not color:
                color = C["ocean"]

            is_line = trace.type in ("scatter", "scattergl") and line_color is not None
            swatch_class = (
                "chart-legend-swatch line" if is_line
                else "chart-legend-swatch"
            )
            swatch_style = (
                f"border-color:{esc(str(color))}" if is_line
                else f"background:{esc(str(color))}"
            )

            legend_items.append(
                f'<span class="chart-legend-item">'
                f'<span class="{swatch_class}" style="{swatch_style}" '
                f'aria-hidden="true"></span>'
                f'<span>{esc(str(trace.name))}</span>'
                f'</span>'
            )

    fig.update_layout(autosize=True, width=None, showlegend=False)

    with st.container(border=True):
        st.plotly_chart(
            fig,
            use_container_width=True,
            theme=None,
            config={
                "displayModeBar": False,
                "responsive": True,
                "scrollZoom": False
            }
        )

        if legend_items:
            render(
                '<div class="chart-legend">'
                + ''.join(legend_items)
                + '</div>'
            )

def table(df, formats=None, index_col=None, invert=(), neutral=(), right=()):
    """Bảng HTML thuần: màu lấy từ biến CSS nên đổi sáng/tối cùng giao diện, không phụ thuộc theme của Streamlit.
    `right`: các cột chuỗi mang ý nghĩa số (đã định dạng sẵn) cần căn phải như cột số."""
    formats = formats or {}
    cols = list(df.columns)

    def cell(col, v):
        if v is None or (isinstance(v, float) and np.isnan(v)) or (not isinstance(v, str) and pd.isna(v)):
            return "—", ""
        fmt, tone = formats.get(col), ""
        if isinstance(v, (int, float, np.number)) and fmt:
            try:
                text = fmt.format(v)
            except (ValueError, TypeError):
                text = str(v)
            if "+" in fmt and v != 0 and col not in neutral:
                good = v > 0 if col not in invert else v < 0  # invert: số dương là điều xấu (vd. rủi ro vượt tỷ trọng)
                tone = "pos" if good else "neg"
        else:
            text = str(v) if not isinstance(v, (int, float, np.number)) else f"{v:,}"
        return esc(text), tone

    head = "".join(f'<th class="{"num" if (pd.api.types.is_numeric_dtype(df[c]) or c in right) and c != index_col else ""}">{esc(str(c))}</th>' for c in cols)
    body = []
    for _, row in df.iterrows():
        tds = []
        for c in cols:
            text, tone = cell(c, row[c])
            num = (pd.api.types.is_numeric_dtype(df[c]) or c in right) and c != index_col
            cls = " ".join(x for x in ("num" if num else "", "rowh" if c == index_col else "", tone) if x)
            tds.append(f'<td class="{cls}">{text}</td>')
        body.append("<tr>" + "".join(tds) + "</tr>")
    render(f'<div class="tbl-wrap"><table class="tbl"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>')


def donut(pf):
    palette = [
        C["ocean"], C["low"], C["mid"], C["peak"],
        "#6F8FA3", "#8E7AA6", "#3E9C98", "#B08D6B"
    ]

    fig = go.Figure(
        go.Pie(
            labels=pf["symbol"],
            values=pf["market_value"],
            hole=0.62,
            sort=False,
            marker=dict(
                colors=palette,
                line=dict(color=C["surface"], width=3)
            ),
            textinfo="percent",
            textposition="inside",
            insidetextorientation="auto",
            textfont=dict(color="white", size=13),
            hovertemplate=(
                "<b>%{label}</b><br>"
                "Giá trị: %{value:,.0f} ₫<br>"
                "Tỷ trọng: %{percent}"
                "<extra></extra>"
            )
        )
    )

    fig = style_fig(fig, 380, "Cơ cấu theo giá trị thị trường")
    fig.update_layout(margin=dict(l=30, r=30, t=60, b=10))
    return fig


def weight_vs_risk(per):
    per = per.sort_values("weight", ascending=False)
    fig = go.Figure()

    fig.add_bar(
        x=per["symbol"],
        y=per["weight"],
        name="Tỷ trọng vốn (%)",
        marker_color=C["ocean"],
        hovertemplate="%{x}: %{y:.1f}% vốn<extra></extra>"
    )
    fig.add_bar(
        x=per["symbol"],
        y=per["risk_share"],
        name="Đóng góp rủi ro (%)",
        marker_color=C["high"],
        hovertemplate="%{x}: %{y:.1f}% rủi ro<extra></extra>"
    )

    fig.update_layout(barmode="group", yaxis_title="%", bargap=0.35)
    return style_fig(fig, 390, "Tiền nằm ở đâu và rủi ro nằm ở đâu")

# ------------------------------------------------------------------ 4. TẢI + TÍNH TOÁN
holdings, prices, log, data_warnings = load_data()
securities, universe_syms = load_extra()
portfolio, summary = eng.compute_positions(holdings, prices)

THR_MODES = ["Theo rổ thị trường", "Mặc định cố định"]


@st.cache_data(ttl=300, show_spinner=False)
def calibrated_thresholds(_prices, n_rows, last_date, symbols_key, k):
    """Ngưỡng biến động và sụt giảm hiệu chỉnh từ rổ cổ phiếu (tham số bắt đầu bằng _ không bị băm)."""
    return eng.calibrate_thresholds(_prices, k=k, symbols=list(symbols_key) or None)


thr_mode = st.session_state.get("thr_mode", THR_MODES[0])
calibration = None
if not portfolio.empty and not prices.empty:
    calibration = calibrated_thresholds(prices, len(prices), str(prices["trading_date"].max()), tuple(universe_syms), len(portfolio))
thr_override = ({"volatility": calibration["volatility"], "drawdown": calibration["drawdown"]}
                if calibration and thr_mode == THR_MODES[0] else None)
risk = (eng.compute_risk(
    portfolio,
    prices,
    summary.get("portfolio_value"),
    thr_override
) if not portfolio.empty else {})
sector = eng.sector_breakdown(portfolio, securities) if not portfolio.empty else {}
insights = eng.build_insights(portfolio, risk, today=ssi_client.now_vn().date(),
                              latest_price_date=prices["trading_date"].max() if not prices.empty else None,
                              sector=sector)

PAGES = ["Tổng quan", "Phân tích rủi ro", "Điều cần chú ý", "Danh mục", "Dữ liệu thị trường"]
with st.sidebar:
    render('<div class="brand"><svg width="38" height="38" viewBox="0 0 40 40" fill="none">'
           f'<circle cx="20" cy="20" r="17" stroke="{C["sb_accent"]}" stroke-width="1.6"/>'
           f'<circle cx="20" cy="20" r="11" stroke="{C["sb_muted"]}" stroke-width="1" opacity=".6"/>'
           f'<path d="M20 4 L23.2 20 L20 36 L16.8 20 Z" fill="{C["high"]}"/>'
           f'<path d="M4 20 L20 16.8 L36 20 L20 23.2 Z" fill="{C["sb_accent"]}" opacity=".7"/></svg>'
           '<div><div class="brand-name">The Market Atlas</div><div class="brand-sub">Portfolio Risk Advisor</div></div></div>')
    st.divider()
    page = st.radio("Điều hướng", PAGES, label_visibility="collapsed")
    st.divider()
    render('<div class="side-label">Giao diện</div>')
    if st.toggle("Hải đồ đêm (nền tối)", value=IS_DARK, key="theme_toggle") != IS_DARK:
        st.session_state.atlas_theme = "Sáng" if IS_DARK else "Tối"
        st.rerun()
    st.divider()
    render('<div class="side-label">Ngưỡng cảnh báo</div>')
    st.radio("Ngưỡng cảnh báo", THR_MODES, key="thr_mode", label_visibility="collapsed")
    if calibration and thr_mode == THR_MODES[0]:
        m = calibration["meta"]
        render(f'<div class="side-status">Hiệu chỉnh từ {m["n_symbols"]} mã, {m["observations"]} phiên.</div>')
    elif thr_mode == THR_MODES[0]:
        render('<div class="side-status">Rổ chưa đủ 20 mã có 60 phiên chung nên đang dùng ngưỡng mặc định.</div>')
    st.divider()
    _, _when, _txt, _col, _ = data_status()
    render(f'<div class="side-label">Nguồn dữ liệu</div><div class="side-status"><span class="dot" style="background:{_col}"></span>{_txt}<br>'
           f'SSI FastConnect (giá + danh mục) · SQLite cục bộ<br>{"Cập nhật " + f"{pd.Timestamp(_when):%d/%m %H:%M}" if _when else "Chưa có log cập nhật"}</div>')
    
    if st.button("Tải lại từ database", use_container_width=True):
        st.cache_data.clear()
        st.rerun()


# ------------------------------------------------------------------ 5. CÁC TRANG
def need_data():
    for w in data_warnings:
        st.caption("Chất lượng dữ liệu: " + w)
    if holdings.empty:
        empty_state("Danh mục đang trống", "Vào trang <b>Danh mục</b> để thêm cổ phiếu đầu tiên. Hệ thống sẽ tự tải giá từ SSI nếu mã chưa có dữ liệu.")
        return True
    if portfolio.empty or not risk:
        empty_state("Chưa có giá cho các mã trong danh mục", "Vào <b>Dữ liệu thị trường</b>, lưu vũ trụ rồi bấm <b>Đồng bộ vũ trụ</b> để tải lịch sử giá.")
        return True
    if summary.get("missing_symbols"):
        st.warning("Chưa có giá cho: " + ", ".join(summary["missing_symbols"]) + ". Các mã này chưa được tính vào kết quả.")
    return False


def purpose_card():
    """Mục tiêu sử dụng và đối tượng người dùng (yêu cầu của đề), hiển thị ngay đầu trang Tổng quan."""
    render(
        '<div class="purpose">'
        '<div class="purpose-card"><h3>Mục tiêu sử dụng</h3>'
        '<p>Giúp nhà đầu tư đọc nhanh <b>sức khỏe rủi ro</b> của một danh mục cổ phiếu niêm yết: mức rủi ro hiện tại, '
        'rủi ro đến từ mã hoặc ngành nào, và điều cần chú ý để quản lý danh mục tốt hơn.</p>'
        '<p>Dùng để học tập, phân tích và tự đánh giá. <b>Không</b> đưa khuyến nghị mua bán và không đặt lệnh.</p></div>'
        '<div class="purpose-card"><h3>Dành cho ai</h3><ul>'
        '<li><b>Nhà đầu tư cá nhân</b> nắm giữ vài đến vài chục cổ phiếu trên HOSE, muốn hiểu cấu trúc rủi ro.</li>'
        '<li><b>Sinh viên, người học tài chính</b> cần ví dụ minh họa HHI, VaR, sụt giảm, đóng góp rủi ro.</li>'
        '<li><b>Người hướng dẫn</b> cần công cụ trình bày rủi ro danh mục bằng dữ liệu thật.</li></ul></div>'
        '<div class="purpose-card"><h3>Cách sử dụng</h3><ol>'
        '<li><b>Dữ liệu thị trường:</b> cập nhật giá và danh mục chứng khoán từ SSI.</li>'
        '<li><b>Danh mục:</b> nhập cổ phiếu, số lượng và giá vốn.</li>'
        '<li><b>Tổng quan, Phân tích rủi ro, Điều cần chú ý:</b> đọc kết quả và thử đổi tỷ trọng.</li></ol>'
        '<p>Chưa phù hợp để lướt sóng ngắn hạn hay định giá cổ phiếu.</p></div></div>')


def page_overview():
    hero(
        "Tổng quan danh mục",
        "Rủi ro đang ở mức nào, đến từ đâu và nên chú ý điều gì.",
        overview_intro=True
    )
    purpose_card()

    if need_data():
        return

    section("Danh mục đang ở mức rủi ro nào?",
            "Mức tổng thể lấy theo chỉ báo xấu nhất trong ba chỉ báo: tập trung, biến động và sụt giảm.")
    gauge(risk)
    if risk["reliability"] != "Tạm đủ":
        st.caption(f"Độ tin cậy dữ liệu: {risk['reliability'].lower()} (mới có {risk['observations']} phiên lợi suất). "
                   "Biến động và sụt giảm chỉ mang tính tham khảo.")

    
    st.write("")
    k = st.columns(4, gap="medium")

    with k[0]:
        kpi(
            "Giá trị thị trường",
            money_short(summary["total_value"]),
            money(summary["total_value"])
        )

    with k[1]:
        tone = "pos" if summary["total_profit"] >= 0 else "neg"
        kpi(
            "Lãi / lỗ chưa thực hiện",
            money_short(summary["total_profit"]),
            f"{money(summary['total_profit'])}<br>{pct(summary['total_return'], 2, True)} so với vốn",
            tone
        )

    with k[2]:
        kpi(
            "Số mã hiệu dụng",
            f"{risk['effective_n']:.1f}",
            f"Trên tổng số {risk['n_assets']} mã cổ phiếu.<br>Chỉ số càng gần số mã thực tế, danh mục càng cân bằng."
        )

    with k[3]:
        kpi(
            "VaR 95% · 1 phiên",
            money_short(risk["var95_vnd"]),
            f"{money(risk['var95_vnd'])}<br>Ước tính mức lỗ theo phân phối chuẩn"
        )

    section("Rủi ro chủ yếu đến từ đâu?", "So sánh phần vốn mỗi mã chiếm với phần rủi ro biến động mà mã đó gây ra.")
    per = risk["per_asset"]
    if risk["n_assets"] < 2 or per["risk_share"].isna().all():
        if risk["n_assets"] >= 2 and not risk.get("cross_reliable", True):
            callout(f"Số phiên quan sát (<b>{risk['observations']}</b>) chưa lớn hơn số mã (<b>{risk['n_assets']}</b>) nên chưa thể "
                    "chia rủi ro theo từng mã một cách đáng tin. Hãy cập nhật thêm dữ liệu giá.")
        else:
            callout(
                f"Danh mục hiện chỉ có <b>{esc(risk['top_symbol'])}</b>, "
                "nên chưa thể so sánh đóng góp rủi ro giữa các cổ phiếu."
            )
        show(donut(portfolio))

    elif risk["observations"] < eng.OBS_MINIMUM:
        callout(
            f"Dữ liệu hiện chỉ có <b>{risk['observations']} phiên quan sát</b>, "
            f"chưa đạt mức tối thiểu {eng.OBS_MINIMUM} phiên để đánh giá "
            "đóng góp rủi ro đáng tin cậy. Biểu đồ so sánh tạm thời được ẩn."
        )
        show(donut(portfolio))

    else:
        top = per.sort_values("risk_share").iloc[-1]

        callout(
            f"<b>{esc(top['symbol'])}</b> đóng góp "
            f"<b>{top['risk_share']:.0f}%</b> rủi ro biến động của danh mục "
            f"trong khi chiếm {top['weight']:.0f}% giá trị."
        )

        c1, c2 = st.columns([1.35, 1], gap="medium")

        with c1:
            show(weight_vs_risk(per))

        with c2:
            show(donut(portfolio))

    section("Nên chú ý điều gì?", "Ba điểm đáng xem trước. Danh sách đầy đủ ở trang Điều cần chú ý.")
    for it in insights[:3]:
        insight_card(it)



def page_risk():
    hero(
        "Phân tích rủi ro",
        "Mức tập trung, nguồn gây biến động, sụt giảm, tương quan và thanh khoản."
    )

    if need_data():
        return

    # Kiểm tra dữ liệu Risk Engine trước khi truy cập
    if not risk or "per_asset" not in risk:
        callout(
            "Chưa có đủ dữ liệu danh mục và giá cổ phiếu "
            "để phân tích rủi ro."
        )
        return

    gauge(risk)

    per = risk["per_asset"].copy()
    observations = risk.get("observations", 0)

    # 1. ĐÓNG GÓP RỦI RO
    def format_liquidity(value):
        if pd.isna(value):
            return "—"
        if 0 < value < 0.001:
            return "<0,001"
        return f"{value:,.3f}"

    section(
        "Rủi ro đến từ cổ phiếu nào?",
        "So sánh tỷ trọng vốn và mức đóng góp rủi ro của từng mã."
    )

    if observations < eng.OBS_MINIMUM:
        callout(
            f"Dữ liệu hiện chỉ có <b>{observations} phiên quan sát</b>, "
            f"chưa đạt mức tối thiểu {eng.OBS_MINIMUM} phiên. "
            "Bảng và biểu đồ đóng góp rủi ro tạm thời được ẩn "
            "để tránh đưa ra kết luận thiếu tin cậy."
        )

    elif per["risk_share"].isna().all():
        callout("Chưa đủ số phiên hợp lệ để chia rủi ro theo từng mã: số phiên cần lớn hơn số mã đang nắm giữ."
                if not risk.get("cross_reliable", True) else "Chưa đủ dữ liệu hợp lệ để tính đóng góp rủi ro.")

    else:
        per = per.sort_values("risk_share", ascending=False)

        shown = per.rename(columns={
            "symbol": "Mã CK",
            "weight": "Tỷ trọng (%)",
            "volatility": "Biến động quy năm (%)",
            "risk_share": "Đóng góp rủi ro (%)",
            "risk_gap": "Chênh lệch so với tỷ trọng (điểm %)",
            "liquidity_days": "Phiên để thoát vị thế"
        })

        shown["Phiên để thoát vị thế"] = (
            shown["Phiên để thoát vị thế"].map(format_liquidity)
        )

        show_cols = ["Mã CK", "Tỷ trọng (%)"]
        table(
            shown[show_cols + [
                "Biến động quy năm (%)",
                "Đóng góp rủi ro (%)",
                "Chênh lệch so với tỷ trọng (điểm %)",
                "Phiên để thoát vị thế"
            ]],
            {
                "Tỷ trọng (%)": "{:.1f}",
                "Biến động quy năm (%)": "{:.1f}",
                "Đóng góp rủi ro (%)": "{:.1f}",
                "Chênh lệch so với tỷ trọng (điểm %)": "{:+.1f}",
            },
            "Mã CK",
            invert={"Chênh lệch so với tỷ trọng (điểm %)"},
            right={"Phiên để thoát vị thế"},
        )

        if (per["risk_share"] < 0).any():
            callout(
                "Một số cổ phiếu có đóng góp rủi ro âm. "
                "Điều này có thể cho thấy chúng đang giúp bù trừ "
                "một phần biến động của danh mục."
            )

        show(weight_vs_risk(per))

    # 2. MỨC ĐỘ TẬP TRUNG
    section(
        "Mức tập trung",
        "HHI là tổng bình phương tỷ trọng, thang từ 0 đến 10.000. "
        "Giá trị càng cao, danh mục càng tập trung."
    )

    a, b, c = st.columns(3, gap="medium")

    with a:
        kpi(
            "HHI",
            f"{risk['hhi']:,.0f}" + lvl_chip(risk["levels"]["hhi"]),
            "Ngưỡng tham khảo: 1.500 trung bình, 2.500 cao"
        )

    with b:
        kpi(
            "Số mã hiệu dụng",
            f"{risk['effective_n']:.1f}",
            f"Trên tổng {risk['n_assets']} mã đang nắm giữ"
        )

    with c:
        kpi(
            "Mã lớn nhất",
            f"{risk['top_weight']:.1f}%",
            f"{esc(risk['top_symbol'])} chiếm tỷ trọng cao nhất"
        )

    # 2b. TẬP TRUNG THEO NGÀNH (nhóm API danh mục chứng khoán)
    section("Tập trung theo ngành",
            "Các mã cùng ngành thường biến động cùng chiều. Ngành lấy từ danh mục chứng khoán SSI (phân loại ICB).")
    if not sector:
        st.info("Chưa có dữ liệu ngành. Vào Dữ liệu thị trường và bấm Tải danh mục chứng khoán để lấy ngành ICB.")
    else:
        sec_tbl = sector["table"].rename(columns={"sector": "Ngành (ICB)", "weight": "Tỷ trọng tổng danh mục (%)",
                                                  "n_assets": "Số mã", "symbols": "Các mã"})
        table(sec_tbl, {"Tỷ trọng tổng danh mục (%)": "{:.1f}", "Số mã": "{:,.0f}"}, "Ngành (ICB)")
        sa, sb_ = st.columns(2, gap="medium")
        with sa:
            kpi("HHI theo ngành", f"{sector['hhi']:,.0f}" + lvl_chip(eng.level_of(sector["hhi"], *risk["thresholds"]["hhi"])),
                f"{sector['n_sectors']} ngành · lớn nhất: {esc(sector['top_sector'])}")
        with sb_:
            kpi("Ngành lớn nhất", f"{sector['top_weight']:.1f}%", f"{esc(sector['top_sector'])} trong tổng danh mục")
        if sector["unmapped"]:
            st.caption("Chưa có ngành cho: " + ", ".join(sector["unmapped"]))

    # 3. BIẾN ĐỘNG VÀ SỤT GIẢM
    section(
        "Biến động và sụt giảm",
        "Các chỉ số được tính từ chuỗi lợi suất với tỷ trọng danh mục hiện tại."
    )

    if observations < 2:
        callout(
            "Chưa đủ dữ liệu lợi suất để tính biến động, "
            "sụt giảm tối đa và VaR."
        )

    else:
        a, b, c = st.columns(3, gap="medium")

        with a:
            kpi(
                "Biến động quy năm",
                pct(risk["volatility"], 1)
                + lvl_chip(risk["levels"]["volatility"]),
                "Độ lệch chuẩn lợi suất ngày × √252"
            )

        with b:
            kpi(
                "Sụt giảm tối đa",
                pct(risk["mdd"], 1)
                + lvl_chip(risk["levels"]["drawdown"]),
                "Mức giảm sâu nhất từ đỉnh trong giai đoạn quan sát"
            )

        with c:
            kpi(
                "VaR 95% một phiên",
                pct(risk["var95_pct"], 2),
                f"Khoảng {money_short(risk['var95_vnd'])} "
                "theo giá trị hiện tại"
            )

        if risk.get("start_date") is not None:
            st.caption(
                f"Giai đoạn {risk['start_date']:%d/%m/%Y} "
                f"đến {risk['end_date']:%d/%m/%Y}, "
                f"{observations} phiên lợi suất. "
                f"Độ tin cậy: {risk['reliability'].lower()}."
            )

        if observations < eng.OBS_MINIMUM:
            callout(
                "Các chỉ số trên chỉ mang tính tham khảo sơ bộ "
                "do số phiên quan sát chưa đạt mức tối thiểu."
            )

        vi = risk["value_index"]
        dd = risk["drawdown"]

        if len(vi) and len(dd):
            fig = make_subplots(
                rows=2,
                cols=1,
                shared_xaxes=True,
                row_heights=[0.6, 0.4],
                vertical_spacing=0.08
            )

            fig.add_scatter(
                x=vi.index,
                y=vi.values * 100,
                mode="lines",
                name="Chỉ số giá trị (đầu kỳ = 100)",
                line=dict(color=C["ocean"], width=3),
                row=1,
                col=1
            )

            fig.add_scatter(
                x=dd.index,
                y=dd.values * 100,
                mode="lines",
                name="Sụt giảm từ đỉnh (%)",
                fill="tozeroy",
                line=dict(color=C["high"], width=2),
                fillcolor=tint(C["high"], 0.25),
                row=2,
                col=1
            )

            show(
                style_fig(
                    fig,
                    460,
                    "Giá trị danh mục và mức sụt giảm từ đỉnh"
                )
            )

    # 4. TƯƠNG QUAN
    section(
        "Tương quan giữa các mã",
        "Tương quan cho biết mức độ biến động cùng chiều hoặc ngược chiều "
        "giữa lợi suất các cổ phiếu."
    )

    corr = risk.get("corr", pd.DataFrame())

    if observations < eng.OBS_MINIMUM:
        callout(
            "Chưa hiển thị ma trận tương quan vì chuỗi dữ liệu "
            "chưa đạt 20 phiên quan sát."
        )

    elif corr.empty:
        callout("Chưa đủ dữ liệu để xây dựng ma trận tương quan.")

    else:
        fig_corr = go.Figure(
            data=go.Heatmap(
                z=corr.values,
                x=corr.columns,
                y=corr.index,
                zmin=-1,
                zmax=1,
                colorscale="RdBu",
                colorbar=dict(title="Tương quan"),
                text=corr.round(2).values,
                texttemplate="%{text:.2f}",
                hovertemplate=(
                    "%{y} – %{x}: %{z:.2f}<extra></extra>"
                )
            )
        )

        show(
            style_fig(
                fig_corr,
                max(350, 55 * len(corr) + 100),
                "Ma trận tương quan lợi suất"
            )
        )

    
    # 5. THANH KHOẢN
    section(
        "Thanh khoản danh mục",
        "Ước tính số phiên cần thiết để bán hết vị thế "
        "nếu khối lượng giao dịch tham gia không vượt quá "
        f"{eng.PARTICIPATION_RATE:.0%} thanh khoản bình quân."
    )

    st.caption(
    "Phiên để thoát vị thế là số phiên giao dịch ước tính để bán hết "
    "số cổ phiếu đang nắm giữ, giả định khối lượng bán mỗi phiên "
    "không vượt quá 10% khối lượng giao dịch bình quân 10 phiên gần nhất. "
    "Đây là ước tính thanh khoản, không đảm bảo khả năng khớp lệnh."
    )

    liquidity = per[
        ["symbol", "quantity", "liquidity_days"]
    ].copy()

    liquidity = liquidity.rename(columns={
        "symbol": "Mã CK",
        "quantity": "Số lượng nắm giữ",
        "liquidity_days": "Phiên để thoát vị thế"
    })

    liquidity["Phiên để thoát vị thế"] = (
        liquidity["Phiên để thoát vị thế"].map(format_liquidity)
    )

    table(
        liquidity,
        {
            "Số lượng nắm giữ": "{:,.0f}"
        },
        "Mã CK",
        right={"Phiên để thoát vị thế"},
    )

    # 5b. NGƯỠNG CẢNH BÁO VÀ CƠ SỞ
    section("Ngưỡng cảnh báo và cơ sở",
            "Mỗi mức Thấp, Trung bình, Cao được xác định bằng ngưỡng dưới đây. Cơ sở cho thấy ngưỡng đến từ dữ liệu hay từ quy ước.")
    T_ = risk["thresholds"]
    using_cal = bool(calibration and thr_mode == THR_MODES[0])
    basis = eng.THRESHOLD_BASIS

    def b_(key):
        return basis[key][1] if using_cal and basis[key][1] else basis[key][0]
    thr_rows = pd.DataFrame([
        ["Tập trung (HHI)", f"{T_['hhi'][0]:,.0f}", f"{T_['hhi'][1]:,.0f}", b_("hhi")],
        ["Biến động quy năm (%)", f"{T_['volatility'][0]:.1f}", f"{T_['volatility'][1]:.1f}", b_("volatility")],
        ["Sụt giảm tối đa (%)", f"{T_['drawdown'][0]:.1f}", f"{T_['drawdown'][1]:.1f}", b_("drawdown")],
        ["Thanh khoản (phiên)", f"{T_['liquidity_days'][0]:.0f}", f"{T_['liquidity_days'][1]:.0f}", b_("liquidity_days")],
    ], columns=["Chỉ báo", "Trung bình từ", "Cao từ", "Cơ sở"])
    table(thr_rows, None, "Chỉ báo")
    if using_cal:
        m = calibration["meta"]
        st.caption(f"Hiệu chỉnh từ {m['n_symbols']} mã, {m['observations']} phiên chung "
                   f"({m['start']:%d/%m/%Y} đến {m['end']:%d/%m/%Y}), so với {m['draws']:,} danh mục ngẫu nhiên cân bằng gồm "
                   f"{m['k']} mã (hạt giống {m['seed']}, kết quả tái lập được). Mẫu ngắn nên ngưỡng sẽ thay đổi khi có thêm dữ liệu.")
    elif calibration is None:
        st.caption("Rổ cổ phiếu chưa đủ lớn (cần ít nhất 20 mã có 60 phiên chung) nên đang dùng ngưỡng mặc định. "
                   "Mở rộng vũ trụ ở trang Dữ liệu thị trường để hiệu chỉnh từ dữ liệu.")
    else:
        st.caption("Đang dùng ngưỡng mặc định theo lựa chọn ở thanh bên.")

    # 6. GIỚI HẠN PHƯƠNG PHÁP
    section("Phương pháp và giới hạn")

    st.markdown(
        f"""
- **HHI:** Tổng bình phương tỷ trọng các cổ phiếu, dùng để đánh giá mức độ tập trung.
- **Biến động quy năm:** Độ lệch chuẩn lợi suất ngày nhân với √252.
- **Đóng góp rủi ro:** RC<sub>i</sub> = w<sub>i</sub> · (Σw)<sub>i</sub> / σ², với Σ là ma trận hiệp phương sai.
  Tổng đóng góp của các mã bằng 100% khi tính toán hợp lệ.
- **VaR 95%:** 1,645 × độ lệch chuẩn lợi suất ngày × giá trị danh mục, giả định phân phối chuẩn.
- **Thanh khoản:** Số lượng nắm giữ / ({eng.PARTICIPATION_RATE:.0%} × khối lượng bình quân {eng.LIQUIDITY_WINDOW} phiên gần nhất).
- **Dữ liệu thiếu:** giá thiếu tối đa {eng.MAX_FILL} phiên liên tiếp được giữ bằng giá phiên trước; thiếu dài hơn thì ngày đó bị loại. Mã có dưới {eng.COVERAGE_MIN:.0%} số phiên của mã dài nhất, hoặc ngừng cập nhật, bị loại khỏi phép tính và được báo rõ.
- **Ngưỡng:** HHI theo quy ước. Biến động và sụt giảm hiệu chỉnh từ phân vị 33 và 67 của các danh mục ngẫu nhiên cùng số mã (khi rổ đủ lớn), nếu không thì dùng ngưỡng cố định.

**Giới hạn:** Chuỗi dữ liệu ngắn (dưới {eng.OBS_RELIABLE} phiên) làm cho biến động, sụt giảm và VaR kém tin cậy.
Tỷ trọng hiện tại được áp lên lịch sử giá nên kết quả không phản ánh các lần mua bán trước đây.
Ngưỡng hiệu chỉnh phụ thuộc rổ và giai đoạn dữ liệu đã nạp; ngưỡng quy ước chưa kiểm định thống kê. Chưa tính tiền mặt, phí và thuế.
Đây là công cụ phân tích học thuật, không phải khuyến nghị đầu tư.
        """,
        unsafe_allow_html=True,
    )


def page_attention():
    hero("Điều cần chú ý", "Các điểm đáng xem xét trong danh mục, và thử điều chỉnh tỷ trọng để thấy rủi ro thay đổi ra sao.")
    if need_data():
        return
    section("Nên chú ý điều gì?", "Xếp từ mức cao xuống thấp. Đây là gợi ý theo ngưỡng thử nghiệm, không phải lời khuyên mua bán.")
    for it in insights:
        insight_card(it)

    section("Thử điều chỉnh tỷ trọng", "Mô phỏng thuần túy, không đặt lệnh và không thay đổi danh mục thật.")
    held = portfolio["symbol"].tolist()
    candidates = [s for s in sorted(prices["symbol"].unique()) if s not in held]
    extra = st.multiselect("Thêm mã vào mô phỏng (đã có giá trong database)", candidates)
    names = held + extra
    if len(names) < 2:
        st.info("Cần ít nhất hai mã để mô phỏng. Thêm mã ở trang Danh mục hoặc chọn thêm mã có sẵn dữ liệu giá.")
        return
    cur_w = dict(zip(portfolio["symbol"], portfolio["weight"]))
    cols = st.columns(min(len(names), 4), gap="medium")
    target = {}
    for i, s in enumerate(names):
        with cols[i % len(cols)]:
            target[s] = st.slider(f"{s} (%)", 0, 100, int(round(cur_w.get(s, 0))), key=f"sim_{s}_{int(round(cur_w.get(s, 0)))}")
    total = sum(target.values())
    if total <= 0:
        st.warning("Hãy đặt ít nhất một thanh lớn hơn 0%.")
        return
    st.caption(f"Tổng các thanh trượt là {total}%, hệ thống tự quy về 100%.")
    tv = summary["total_value"]
    before = eng.scenario_metrics(prices, cur_w, tv)
    after = eng.scenario_metrics(prices, target, tv)
    rows = [("HHI", "hhi", "{:,.0f}"), ("Tỷ trọng mã lớn nhất (%)", "top_weight", "{:.1f}"),
            ("Biến động quy năm (%)", "volatility", "{:.1f}"), ("Sụt giảm tối đa (%)", "mdd", "{:.1f}"),
            ("VaR 95% một phiên (₫)", "var95_vnd", "{:,.0f}")]
    def fmt(v, f, signed=False):
        return "—" if pd.isna(v) else (f"{v:+{f}}" if signed else f"{v:{f}}")
    fm = {"hhi": ",.0f", "top_weight": ".1f", "volatility": ".1f", "mdd": ".1f", "var95_vnd": ",.0f"}
    df = pd.DataFrame([{"Chỉ tiêu": lbl, "Hiện tại": fmt(before.get(k, np.nan), fm[k]), "Mô phỏng": fmt(after.get(k, np.nan), fm[k]),
                        "Chênh lệch": fmt(after.get(k, np.nan) - before.get(k, np.nan), fm[k], True)} for lbl, k, _ in rows])
    table(df, None, "Chỉ tiêu", right={"Hiện tại", "Mô phỏng", "Chênh lệch"})
    n_w = pd.Series(target, dtype=float)
    n_w = n_w / n_w.sum() * 100
    fig = go.Figure()
    fig.add_bar(x=names, y=[cur_w.get(n, 0) for n in names], name="Hiện tại", marker_color=C["ocean"])
    fig.add_bar(x=names, y=[n_w[n] for n in names], name="Mô phỏng", marker_color=C["mid"])
    fig.update_layout(barmode="group", yaxis_title="Tỷ trọng (%)", bargap=0.35)
    show(style_fig(fig, 360, "Tỷ trọng trước và sau"))

    ex = eng.explain_scenario(cur_w, target, before, after, prices, tv, risk.get("thresholds"))
    section("Nhận định về kịch bản này", "Giải thích kết quả mô phỏng và những điều nên cân nhắc trước khi điều chỉnh danh mục thật.")
    if ex["verdict"]:
        callout(esc(ex["verdict"]))
    for kind in ("Kết quả", "Cân nhắc", "Lưu ý"):
        group = [p for p in ex["points"] if p["kind"] == kind]
        if group:
            st.markdown(f"**{kind}**")
            for p in group:
                note_card(p)
    trades = ex["trades"]
    if not trades.empty and (trades["change"].abs() > 1).any():
        st.markdown("**Mức dịch chuyển ước tính để đạt tỷ trọng mô phỏng**")
        t = trades.copy()
        t["Hướng"] = np.where(t["change"] > 1, "Mua thêm", np.where(t["change"] < -1, "Bán bớt", "Giữ nguyên"))
        t = t[["symbol", "Hướng", "current_value", "target_value", "change", "shares"]]
        t.columns = ["Mã CK", "Hướng", "Giá trị hiện tại (₫)", "Giá trị mô phỏng (₫)", "Chênh lệch (₫)", "Số cp xấp xỉ (lô 100)"]
        table(t, {"Giá trị hiện tại (₫)": "{:,.0f}", "Giá trị mô phỏng (₫)": "{:,.0f}", "Chênh lệch (₫)": "{:+,.0f}",
                  "Số cp xấp xỉ (lô 100)": "{:+,.0f}"}, "Mã CK",
              neutral={"Chênh lệch (₫)", "Số cp xấp xỉ (lô 100)"})
        st.caption("Ước tính theo giá đóng cửa gần nhất, chưa gồm phí và thuế. Đây không phải lệnh giao dịch.")
    with st.expander("Cách đọc các chỉ tiêu trong bảng so sánh"):
        st.markdown(
            "- **HHI** giảm: vốn được chia đều hơn giữa các mã, ít phụ thuộc vào một mã.\n"
            "- **Biến động quy năm** giảm: giá trị danh mục dao động ít hơn; có thể giảm nhờ mã biến động thấp hơn hoặc mã ít cùng chiều với nhau.\n"
            "- **Sụt giảm tối đa** ít âm hơn: đợt giảm sâu nhất trong dữ liệu đã lưu nhẹ hơn.\n"
            "- **VaR 95%** giảm: mức lỗ một phiên ước tính ở kịch bản xấu (5% trường hợp) nhỏ hơn.\n"
            "- Giảm rủi ro thường đi kèm đánh đổi (chi phí giao dịch, bỏ lỡ mã tăng mạnh). Quyết định cuối cùng phụ thuộc mục tiêu và khẩu vị rủi ro của bạn.")


def page_portfolio():
    hero("Danh mục", "Xem các vị thế hiện có, rồi cập nhật sổ danh mục khi có giao dịch.")
    show_flash()
    section("Các vị thế đang nắm giữ")
    if portfolio.empty:
        empty_state("Chưa có vị thế nào có giá", "Thêm cổ phiếu ở phần Ghi nhận giao dịch bên dưới.")
    else:
        d = portfolio[["symbol", "quantity", "avg_cost", "current_price", "market_value", "profit_loss", "return_pct", "weight"]].copy()
        d.columns = ["Mã CK", "Số lượng", "Giá vốn", "Giá hiện tại", "Giá trị thị trường", "Lãi / lỗ", "Sinh lời (%)", "Tỷ trọng (%)"]
        table(d, {"Số lượng": "{:,.0f}", "Giá vốn": "{:,.0f}", "Giá hiện tại": "{:,.0f}", "Giá trị thị trường": "{:,.0f}",
                  "Lãi / lỗ": "{:+,.0f}", "Sinh lời (%)": "{:+.2f}", "Tỷ trọng (%)": "{:.1f}"}, "Mã CK")
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            show(donut(portfolio))
        with c2:
            colors = [C["positive"] if x >= 0 else C["negative"] for x in portfolio["profit_loss"]]
            fig = go.Figure(go.Bar(x=portfolio["symbol"], y=portfolio["profit_loss"], marker_color=colors,
                                   hovertemplate="%{x}: %{y:,.0f} ₫<extra></extra>"))
            fig.update_layout(yaxis_title="Lãi / lỗ (₫)")
            show(style_fig(fig, 370, "Lãi / lỗ chưa thực hiện theo mã"))

    section("Ghi nhận giao dịch", "Các thao tác dưới đây chỉ cập nhật sổ danh mục trong database. Ứng dụng không gửi lệnh lên thị trường.")
    available = sorted(prices["symbol"].unique().tolist()) if not prices.empty else []
    with st.expander("Mua mới hoặc mua thêm", expanded=holdings.empty):
        held_syms = holdings["symbol"].tolist() if not holdings.empty else []
        options = sorted(set(universe_syms) | set(held_syms))
        f1, f2, f3 = st.columns([1.6, 1, 1.2], gap="medium")
        if options:
            choice = f1.selectbox("Mã cổ phiếu (gõ mã, tên hoặc ngành để lọc)", options + [univ.OTHER_OPTION], key="add_choice",
                                  format_func=lambda x: "Nhập mã khác..." if x == univ.OTHER_OPTION else univ.symbol_label(x, securities))
            sym = (f1.text_input("Mã khác", placeholder="Ví dụ: VIC", key="add_symbol").strip().upper()
                   if choice == univ.OTHER_OPTION else choice)
        else:
            sym = f1.text_input("Mã cổ phiếu", placeholder="Ví dụ: FPT", key="add_symbol").strip().upper()
            st.caption("Chưa có vũ trụ nên đang nhập mã bằng tay. Lưu vũ trụ ở trang Dữ liệu thị trường để chọn từ danh sách.")
        sym_ok = bool(sym) and bool(store.SYMBOL_RE.match(sym))
        info = univ.symbol_info(sym, securities, prices) if sym_ok else None
        if sym and not sym_ok:
            st.warning("Mã không hợp lệ: chỉ gồm chữ và số, dài 2 đến 10 ký tự.")
        qty = f2.number_input("Số lượng mua", min_value=1, step=100, value=100, key="add_qty")
        default_price = float(info["last_close"]) if info and info["last_close"] else 50000.0
        price = f3.number_input("Giá mua (₫/cp)", min_value=1.0, step=500.0, value=default_price, key=f"add_price_{sym or 'none'}")
        if info:
            symbol_info_bar(info)
            chk = univ.check_symbols([sym], securities)
            if chk["unknown"]:
                st.caption("Mã này không có trong danh mục chứng khoán SSI đã tải. Hệ thống vẫn thử tải giá, nhưng hãy kiểm tra lại mã.")
            elif chk["not_stock"]:
                st.caption(f"{sym} không phải cổ phiếu theo danh mục SSI; các chỉ số rủi ro dành cho cổ phiếu.")
        old = holdings[holdings["symbol"] == sym] if sym and not holdings.empty else pd.DataFrame()
        if not old.empty:
            oq, oc = int(old.iloc[0]["quantity"]), float(old.iloc[0]["avg_cost"])
            newc = (oq * oc + qty * price) / (oq + qty)
            m1, m2, m3 = st.columns(3)
            m1.metric("Đang có", f"{oq:,} cp")
            m2.metric("Sau khi mua", f"{oq + qty:,} cp")
            m3.metric("Giá vốn bình quân mới", f"{newc:,.0f} ₫")
        elif sym_ok:
            st.caption("Mã mới: giá mua lần này là giá vốn ban đầu.")
        if st.button("Ghi nhận mua", type="primary", use_container_width=True):
            if not sym:
                st.error("Nhập mã cổ phiếu.")
            else:
                ok = sym in available
                if not ok:
                    with st.spinner(f"Chưa có giá của {sym}, đang tải từ SSI..."):
                        res = ssi_client.refresh_symbols(DB_PATH, [sym], 90)
                    ok = bool(res) and res[0]["status"] == "OK"
                    if not ok:
                        st.error(f"Không thể thêm {sym}: " + (res[0]["message"] if res else "không có phản hồi") +
                                 " Cần có giá để định giá vị thế.")
                if ok:
                    try:
                        r = add_to_holding(sym, qty, price)
                        st.cache_data.clear()
                        flash("success", f"Đã ghi nhận mua {qty:,} cp {sym}. Tổng {r['total']:,} cp, giá vốn bình quân {r['avg']:,.0f} ₫.")
                        st.rerun()
                    except (sqlite3.Error, ValueError) as e:
                        st.error(f"Không thể ghi nhận: {e}")

    current = sorted(holdings["symbol"].tolist()) if not holdings.empty else []
    if current:
        with st.expander("Bán bớt hoặc bán hết"):
            s1, s2, s3 = st.columns([1.6, 1, 1.2], gap="medium")
            s = s1.selectbox("Mã cần bán", current, key="sell_symbol",
                             format_func=lambda x: univ.symbol_label(x, securities))
            pos = holdings[holdings["symbol"] == s].iloc[0]
            q_have, avg = int(pos["quantity"]), float(pos["avg_cost"])
            last = prices[prices["symbol"] == s]["close"]
            sq = s2.number_input("Số lượng bán", 1, q_have, min(100, q_have), step=100, key=f"sell_qty_{s}")
            sp = s3.number_input("Giá bán (₫/cp)", min_value=1.0, step=500.0,
                                 value=float(last.iloc[-1]) if len(last) else avg, key=f"sell_price_{s}")
            pnl = (sp - avg) * sq
            m1, m2, m3 = st.columns(3)
            m1.metric("Còn lại", f"{q_have - sq:,} cp")
            m2.metric("Giá trị bán", f"{sq * sp:,.0f} ₫")
            m3.metric("Lãi / lỗ thực hiện", f"{pnl:+,.0f} ₫")
            confirm = True
            if sq == q_have:
                st.warning(f"Bạn đang bán toàn bộ {s}. Mã sẽ được gỡ khỏi danh mục hiện tại, lịch sử giá vẫn được giữ.")
                confirm = st.checkbox(f"Xác nhận bán hết {s}", key=f"confirm_sell_{s}")
            if st.button("Ghi nhận bán", disabled=not confirm, use_container_width=True):
                try:
                    sell_from_holding(s, sq, sp)
                    st.cache_data.clear()
                    flash("success", f"Đã ghi nhận bán {sq:,} cp {s}. Lãi / lỗ thực hiện {pnl:+,.0f} ₫.")
                    st.rerun()
                except (sqlite3.Error, ValueError) as e:
                    st.error(f"Không thể ghi nhận: {e}")
        with st.expander("Sửa hoặc xóa vị thế nhập sai"):
            s = st.selectbox("Mã", current, key="edit_symbol")
            pos = holdings[holdings["symbol"] == s].iloc[0]
            st.caption("Chỉ dùng để sửa dữ liệu nhập sai. Giao dịch thật hãy dùng phần Mua hoặc Bán để có nhật ký và lãi lỗ thực hiện.")
            e1, e2 = st.columns(2, gap="medium")
            eq = e1.number_input("Tổng số lượng", min_value=1, step=100, value=int(pos["quantity"]), key=f"eq_{s}")
            ec = e2.number_input("Giá vốn bình quân (₫)", min_value=1.0, step=500.0, value=float(pos["avg_cost"]), key=f"ec_{s}")
            b1, b2 = st.columns(2, gap="medium")
            if b1.button("Lưu chỉnh sửa", use_container_width=True):
                try:
                    set_holding(s, eq, ec)
                    st.cache_data.clear()
                    st.rerun()
                except (sqlite3.Error, ValueError) as e:
                    st.error(f"Không thể lưu: {e}")
            sure = b2.checkbox(f"Xác nhận xóa {s} khỏi danh mục", key=f"del_ok_{s}")
            if b2.button("Xóa vị thế", disabled=not sure, use_container_width=True):
                try:
                    remove_holding(s)
                    st.cache_data.clear()
                    st.rerun()
                except (sqlite3.Error, ValueError) as e:
                    st.error(f"Không thể xóa: {e}")

    section("Nhật ký giao dịch", "Chỉ gồm các giao dịch ghi nhận qua ứng dụng này.")
    tx = store.load_transactions(DB_PATH)
    if tx.empty:
        st.info("Chưa có giao dịch nào được ghi nhận. Vị thế nhập từ trước không có lịch sử hồi tố.")
    else:
        tx["transaction_type"] = tx["transaction_type"].map({"BUY": "Mua", "SELL": "Bán"})
        tx.columns = ["Thời gian (UTC+7)", "Mã CK", "Loại", "Số lượng", "Giá (₫)", "Lãi / lỗ thực hiện (₫)"]
        table(tx, {"Số lượng": "{:,.0f}", "Giá (₫)": "{:,.0f}", "Lãi / lỗ thực hiện (₫)": "{:+,.0f}"}, "Thời gian (UTC+7)")


def page_market():
    hero("Dữ liệu thị trường", "Đồng bộ vũ trụ cổ phiếu từ SSI, kiểm tra chất lượng dữ liệu và xem lịch sử giá.")
    show_flash()
    section("Vũ trụ cổ phiếu và đồng bộ dữ liệu",
            "Vũ trụ là danh sách mã dùng để chọn cổ phiếu khi nhập danh mục và để hiệu chỉnh ngưỡng cảnh báo. "
            "Có thể tải trực tiếp thành phần VN100 từ SSI hoặc dán danh sách mã thủ công, sau đó lưu và đồng bộ giá.")
    if not ssi_client.credentials_configured():
        st.warning("Chưa có SSI_API_KEY / SSI_API_SECRET. Tạo tệp .env theo mẫu .env.example rồi chạy lại ứng dụng.")
    uni_text_revision = st.session_state.get("uni_text_revision", 0)
    
    uni_text = st.text_area("Danh sách mã (cách nhau bằng dấu phẩy, khoảng trắng hoặc xuống dòng)",
                            value=", ".join(universe_syms), height=110,
                            key=f"uni_text_{len(universe_syms)}_{uni_text_revision}")
    bc1, bc2, bc3, bc4 = st.columns([1.2, 1.35, 1, 1.3], gap="medium")
    days_sync = bc1.selectbox(
    "Số ngày tải cho mã chưa có dữ liệu",
    [60, 120, 250, 365],
    index=2,
    key="days_sync",
    label_visibility="collapsed",
    format_func=lambda d: f"Mã mới: tải {d} ngày gần nhất"
    )
    if bc2.button("Tải VN100 từ SSI", use_container_width=True):
        if not ssi_client.credentials_configured():
            st.error("Chưa có khóa SSI nên không thể tải VN100. Hãy kiểm tra tệp .env.")
        else:
            try:
                with st.spinner("Đang lấy thành phần VN100 và thông tin doanh nghiệp từ SSI..."):
                    meta_result = ssi_client.refresh_index_securities(DB_PATH, index="VN100")
                    symbols = meta_result["symbols"]
                    valid, invalid = store.parse_symbols(", ".join(symbols))
                    if not valid or invalid or len(valid) != len(symbols) or len(valid) != 100:
                        raise ValueError("Danh sách VN100 trả về không đủ 100 mã hợp lệ; Universe hiện tại không bị thay đổi.")
                    n_saved = store.set_universe(DB_PATH, ", ".join(valid))
                st.session_state["uni_text_revision"] = uni_text_revision + 1
                flash("success", f"Đã lưu {n_saved} mã VN100 và cập nhật metadata {meta_result['rows']} mã từ SSI. Bấm Đồng bộ vũ trụ để tải dữ liệu giá.")
                st.cache_data.clear()
                st.rerun()
            except (ssi_client.SSIError, sqlite3.Error, ValueError) as e:
                st.error(f"Không thể tải VN100 từ SSI: {e}")
    if bc3.button("Lưu vũ trụ", use_container_width=True):
        try:
            valid, _ = store.parse_symbols(uni_text)
            n_saved = store.set_universe(DB_PATH, uni_text)
            chk = univ.check_symbols(valid, securities)
            flash("success", f"Đã lưu {n_saved} mã. Bấm Đồng bộ vũ trụ để tải giá và ngành.")
            if chk["unknown"]:
                flash("warning", "Không có trong danh mục chứng khoán SSI đã tải: " + ", ".join(chk["unknown"][:15])
                      + (" ..." if len(chk["unknown"]) > 15 else "") + ". Hãy kiểm tra lại mã (vẫn được lưu).")
            if chk["not_stock"]:
                flash("warning", "Không phải cổ phiếu theo danh mục SSI: " + ", ".join(chk["not_stock"][:15]))
            if not chk["checked"]:
                flash("info", "Chưa có danh mục chứng khoán để đối chiếu mã. Đồng bộ vũ trụ sẽ tải danh mục này.")
            st.cache_data.clear()
            st.rerun()
        except (sqlite3.Error, ValueError) as e:
            st.error(f"Không thể lưu: {e}")
    if bc4.button("Đồng bộ vũ trụ", type="primary", use_container_width=True):
        if not universe_syms:
            st.error("Hãy lưu danh sách mã của vũ trụ trước.")
        elif not ssi_client.credentials_configured():
            st.error("Chưa có khóa SSI nên không thể đồng bộ. Tạo tệp .env theo mẫu .env.example.")
        else:
            bar = st.progress(0.0, text="Đang chuẩn bị...")
            if univ.securities_need_refresh(securities, ssi_client.now_vn()):
                bar.progress(0.02, text="Tải danh mục chứng khoán (tên, ngành ICB)...")
                r_sec = ssi_client.refresh_securities(DB_PATH, "HOSE")
                flash("success" if r_sec["status"] == "OK" else "warning", f"Danh mục chứng khoán: {r_sec['message']}")
            cb = lambda done, total, sym, status: bar.progress(0.05 + 0.95 * done / total, text=f"Tải giá {done}/{total} · {sym}")
            res_u = ssi_client.refresh_symbols(DB_PATH, universe_syms, days_sync, incremental=True, progress=cb)
            okc, emp, err = (sum(r["status"] == k for r in res_u) for k in ("OK", "EMPTY", "ERROR"))
            flash("success" if not err and not emp else "warning",
                  f"Đồng bộ giá xong: {okc} mã thành công, {emp} không có dữ liệu, {err} lỗi.")
            for r in [r for r in res_u if r["status"] != "OK"][:5]:
                flash("info", f"{r['symbol']}: {r['message']}")
            st.cache_data.clear()
            st.rerun()
    if universe_syms:
        desc = univ.describe_universe(universe_syms, securities, prices, eng.OBS_RELIABLE)
        v1, v2, v3 = st.columns(3, gap="medium")
        with v1:
            kpi("Mã trong vũ trụ", f"{len(desc)}", f"{int((desc['sessions'] > 0).sum())} mã đã có giá")
        with v2:
            kpi(f"Đủ {eng.OBS_RELIABLE} phiên", f"{int((desc['status'] == univ.STATUS_OK).sum())}",
                "Cần đủ để tính biến động đáng tin cậy")
        with v3:
            kpi("Có ngành ICB", f"{int(desc['sector'].notna().sum())}", "Đồng bộ để lấy tên và ngành")
        with st.expander("Danh sách mã trong vũ trụ và độ phủ dữ liệu", expanded=bool((desc["status"] != univ.STATUS_OK).any())):
            lst = desc.rename(columns={"symbol": "Mã CK", "name": "Tên công ty", "sector": "Ngành (ICB)", "sessions": "Số phiên",
                                       "last_date": "Phiên gần nhất", "status": "Trạng thái"}).copy()
            lst["Phiên gần nhất"] = lst["Phiên gần nhất"].dt.strftime("%d/%m/%Y")
            table(lst, {"Số phiên": "{:,.0f}"}, "Mã CK")
    else:
        st.info("Chưa có vũ trụ. Dán danh sách mã rồi bấm Lưu vũ trụ. Chưa lưu thì hệ thống dùng mọi mã đã có giá để hiệu chỉnh ngưỡng.")

    with st.expander("Cập nhật giá cho một số mã cụ thể"):
        held = holdings["symbol"].tolist() if not holdings.empty else []
        known = sorted(set(held) | set(prices["symbol"].unique() if not prices.empty else []))
        u1, u2 = st.columns([2, 1], gap="medium")
        chosen = u1.multiselect("Mã cần cập nhật", known, default=held)
        extra = u1.text_input("Mã khác (cách nhau bằng dấu phẩy)", placeholder="Ví dụ: VNM, HPG").upper()
        days = u2.selectbox("Khoảng thời gian", [30, 60, 90, 120, 250, 365], index=1, key="days_adhoc",
                            format_func=lambda d: f"{d} ngày gần nhất")
        if st.button("Cập nhật giá từ SSI"):
            targets = list(dict.fromkeys(chosen + [x.strip() for x in extra.split(",") if x.strip()]))
            if not targets:
                st.error("Chọn ít nhất một mã.")
            else:
                with st.spinner(f"Đang tải {len(targets)} mã..."):
                    res = ssi_client.refresh_symbols(DB_PATH, targets, days)
                st.cache_data.clear()
                for r in res:
                    (st.success if r["status"] == "OK" else st.error)(f"{r['symbol']}: {r['message']}")

    if not log.empty:
        with st.expander("Nhật ký cập nhật gần đây"):
            lg = log[["fetched_at", "symbol", "status", "rows_saved", "message"]].copy()
            lg.columns = ["Thời gian (UTC+7)", "Mã", "Kết quả", "Số phiên lưu", "Ghi chú"]
            table(lg.head(15), None, "Thời gian (UTC+7)")

    if prices.empty:
        empty_state("Chưa có lịch sử giá", "Lưu vũ trụ rồi bấm Đồng bộ vũ trụ ở trên để tải dữ liệu.")
        return
    section("Chất lượng dữ liệu", "Số phiên đã lưu và độ mới của từng mã.")
    q = prices.groupby("symbol").agg(sessions=("close", "size"), first=("trading_date", "min"), last=("trading_date", "max")).reset_index()
    newest = prices["trading_date"].max()
    q["lag"] = (newest - q["last"]).dt.days
    q["first"], q["last"] = q["first"].dt.strftime("%d/%m/%Y"), q["last"].dt.strftime("%d/%m/%Y")
    q.columns = ["Mã CK", "Số phiên", "Từ ngày", "Đến ngày", "Chậm hơn mã mới nhất (ngày)"]
    table(q, {"Số phiên": "{:,.0f}", "Chậm hơn mã mới nhất (ngày)": "{:,.0f}"}, "Mã CK")
    if (q["Số phiên"] < eng.OBS_MINIMUM).any():
        st.caption(f"Mã có dưới {eng.OBS_MINIMUM} phiên chưa đủ để tính biến động đáng tin cậy.")

    section("Lịch sử giá")
    sel = st.selectbox("Mã cổ phiếu", sorted(prices["symbol"].unique()))
    sp = prices[prices["symbol"] == sel].sort_values("trading_date")
    last, first = sp.iloc[-1], sp.iloc[0]
    a, b, c = st.columns(3, gap="medium")
    chg = (last["close"] / first["close"] - 1) * 100 if first["close"] else np.nan
    a.metric("Đóng cửa gần nhất", money(last["close"]))
    b.metric("Thay đổi trong giai đoạn", pct(chg, 2, True))
    c.metric("Khối lượng bình quân 10 phiên", f"{sp['volume'].tail(10).mean():,.0f}")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.72, 0.28], vertical_spacing=0.05)
    fig.add_trace(go.Candlestick(x=sp["trading_date"], open=sp["open"], high=sp["high"], low=sp["low"], close=sp["close"],
                                 increasing=dict(line=dict(color=C["positive"]), fillcolor=C["positive"]),
                                 decreasing=dict(line=dict(color=C["negative"]), fillcolor=C["negative"]), name="Giá"), row=1, col=1)
    fig.add_bar(x=sp["trading_date"], y=sp["volume"], name="Khối lượng", marker_color=C["ocean"], row=2, col=1)
    fig.update_layout(xaxis_rangeslider_visible=False, showlegend=False)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    show(style_fig(fig, 500, f"{sel}: giá và khối lượng"))


{"Tổng quan": page_overview, "Phân tích rủi ro": page_risk, "Điều cần chú ý": page_attention,
 "Danh mục": page_portfolio, "Dữ liệu thị trường": page_market}[page]()

render('<div class="footer"><b>The Market Atlas</b> · Portfolio Risk Advisor<br>'
       'Nguồn dữ liệu: SSI FastConnect API (giá OHLC và danh mục chứng khoán), lưu trong SQLite. Mốc thời gian theo UTC+7.<br>'
       'Công cụ phân tích học thuật, không phải khuyến nghị đầu tư. Ứng dụng không đặt, sửa hay hủy lệnh giao dịch.</div>')