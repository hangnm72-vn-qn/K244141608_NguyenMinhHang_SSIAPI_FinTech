"""Streamlit và Plotly giả lập để chạy app.py ngoài trình duyệt, ghi lại HTML và biểu đồ được vẽ."""
import os
import runpy
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]


class Obj(dict):
    """Giống đối tượng trace của Plotly: khóa dữ liệu (kể cả 'values', 'items') được ưu tiên hơn phương thức dict."""
    def __getattribute__(self, k):
        if not k.startswith("__") and dict.__contains__(self, k):
            v = dict.__getitem__(self, k)
            return Obj(v) if isinstance(v, dict) else v
        return dict.__getattribute__(self, k)

    def __getattr__(self, k):
        return None


def _merge(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _merge(dst[k], v)
        else:
            dst[k] = v


class Figure:
    def __init__(self, data=None):
        self.data, self._l = [], {}
        if data is not None:
            self.data.append(data)

    def add_trace(self, t, **kw): self.data.append(t); return self
    @staticmethod
    def _norm(kw):
        kw = dict(kw)
        if "marker_color" in kw:
            kw.setdefault("marker", {})["color"] = kw.pop("marker_color")
        return kw

    def add_bar(self, **kw): self.data.append(Obj(type="bar", **self._norm(kw))); return self
    def add_scatter(self, **kw): self.data.append(Obj(type="scatter", **self._norm(kw))); return self
    def update_layout(self, **kw): _merge(self._l, kw); return self

    @property
    def layout(self): return Obj(self._l)
    def update_xaxes(self, **kw): return self
    def update_yaxes(self, **kw): return self


class PageResult(SimpleNamespace):
    pass


class StopApp(Exception):
    pass


def run_app(page, workdir, dark=False, sim=False, selects=None, clicks=(), texts=None, flash_in=None):
    """Chạy app.py trong thư mục workdir (đã có portfolio_risk_advisor.db) và trả về kết quả ghi nhận."""
    workdir = Path(workdir)
    shutil.copy(ROOT / "src" / "app.py", workdir / "app.py")
    os.environ["ATLAS_DB_PATH"] = str(workdir / "portfolio_risk_advisor.db")   # app đọc database ở thư mục tạm
    blocks, figs, msgs = [], [], {"error": [], "warning": [], "info": [], "success": [], "caption": []}

    class SS(dict):
        __getattr__ = dict.get
        def __setattr__(s, k, v): s[k] = v

    st = MagicMock()
    st.session_state = SS()
    if dark:
        st.session_state["atlas_theme"] = "Tối"
    if flash_in:
        st.session_state["_flash"] = list(flash_in)
    cd = lambda *a, **k: a[0] if a and callable(a[0]) else (lambda fn: fn)
    cd.clear = lambda: None
    st.cache_data = cd
    st.columns = lambda n, **k: [st for _ in range(n if isinstance(n, int) else len(n))]
    st.radio.return_value = page
    st.toggle.return_value = dark
    st.button.side_effect = lambda label, *a, **k: label in clicks
    st.checkbox.return_value = False
    st.multiselect.return_value = []
    st.text_input.side_effect = lambda label, *a, **k: (lambda v: "" if v is None else v)(pick(label, texts))
    st.text_area.side_effect = lambda label, *a, **k: (lambda v: k.get("value", "") if v is None else v)(pick(label, texts))
    def pick(label, mapping):
        for key, val in (mapping or {}).items():
            if label.startswith(key):
                return val
        return None

    def selectbox(label, opts, *a, **k):
        opts = list(opts)
        chosen = pick(label, selects)
        if chosen is not None:
            return chosen(opts) if callable(chosen) else chosen
        idx = k.get("index", 0)
        return opts[idx] if opts and idx is not None and idx < len(opts) else (opts[0] if opts else None)
    st.selectbox.side_effect = selectbox
    st.slider.side_effect = lambda label, lo, hi, v, **k: (min(100, v + 30) if label.startswith("FPT") else max(0, v - 15)) if sim else v
    st.number_input.side_effect = lambda label, *a, **k: k.get("value", a[2] if len(a) > 2 else 1)
    st.markdown.side_effect = lambda s, **k: blocks.append(s)
    st.plotly_chart.side_effect = lambda fig, **k: (figs.append(fig), blocks.append(f'<div class="fig" data-i="{len(figs) - 1}"></div>'))
    for kind in msgs:
        getattr(st, kind).side_effect = (lambda kind: lambda s, *a, **k: msgs[kind].append(str(s)))(kind)
    st.stop.side_effect = StopApp

    go = SimpleNamespace(Figure=Figure, **{n: (lambda t: (lambda **kw: Obj(type=t, **kw)))(t)
                                          for n, t in [("Pie", "pie"), ("Bar", "bar"), ("Scatter", "scatter"),
                                                        ("Candlestick", "candlestick"), ("Heatmap", "heatmap")]})
    sub = SimpleNamespace(make_subplots=lambda **kw: Figure())
    saved = {m: sys.modules.get(m) for m in ("streamlit", "plotly", "plotly.graph_objects", "plotly.subplots")}
    import types
    plotly = types.ModuleType("plotly")
    plotly.graph_objects, plotly.subplots = go, sub
    sys.modules.update({"streamlit": st, "plotly": plotly, "plotly.graph_objects": go, "plotly.subplots": sub})
    try:
        g = runpy.run_path(str(workdir / "app.py"), run_name="__main__")
    except StopApp:
        g = {}
    finally:
        for m, v in saved.items():
            if v is None:
                sys.modules.pop(m, None)
            else:
                sys.modules[m] = v
    return PageResult(blocks=blocks, html="\n".join(blocks), figs=figs, msgs=msgs, g=g, st=st)
