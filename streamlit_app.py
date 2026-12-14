"""AQI Watch: Interactive Yearly Calendar-Strip Heatmap Web App (Light & Dark Mode).

Streamlit web application showing 24 to 72-hour PM2.5 risk forecasts and daily
PM2.5 levels for Ortigas station, Mandaluyong City (OpenAQ location 3015285)
using stacked yearly Mon-Sun calendar heatmaps.
Designed for residents, schools, and local government.

Supports both saved CSV snapshots and live updates for Ortigas (#3015285):
  - Live OpenAQ v3 PM2.5 readings + Open-Meteo weather forecasts (hourly refresh)
  - evaluation/replay_forecasts.csv        (3-class Logistic Regression forecasts)
  - data/model_ready_hourly.csv            (optional: actual targets & PM2.5)
  - warning/warning_forecasts.csv          (optional: early warnings & unhealthy score)
  - Built-in How to use AQI Watch guide (with DENR-EMB advisory caveats)

Run:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import calendar
import html
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# Brand accents & Light / Dark theme tokens
# ---------------------------------------------------------------------------

STEEL = "#4A7EC7"
ELECTRIC = "#2563EB"
CYAN_GLOW = "#38BDF8"

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "name": "light",
        "page_bg": "#F2F6FC",
        "glow_1": "rgba(56, 189, 248, 0.16)",
        "glow_2": "rgba(74, 126, 199, 0.18)",
        "glow_3": "rgba(37, 99, 235, 0.08)",
        "dot_color": "rgba(74, 126, 199, 0.14)",
        "sidebar_bg": "linear-gradient(180deg, rgba(234, 243, 255, 0.96) 0%, rgba(247, 250, 255, 0.98) 100%)",
        "hero_bg": "linear-gradient(135deg, rgba(255, 255, 255, 0.94) 0%, rgba(235, 244, 255, 0.90) 100%)",
        "card_bg": "rgba(255, 255, 255, 0.92)",
        "card_solid": "#FFFFFF",
        "card_hover_shadow": "0 12px 28px rgba(37, 99, 235, 0.14)",
        "card_shadow": "0 10px 30px rgba(8, 32, 71, 0.07)",
        "text_primary": "#082047",
        "text_strong": "#04122B",
        "text_muted": "#4D6484",
        "title_grad": "linear-gradient(135deg, #04122B 0%, #082047 52%, #3B82F6 100%)",
        "pill_bg": "rgba(74, 126, 199, 0.13)",
        "pill_border": "rgba(74, 126, 199, 0.30)",
        "border": "rgba(74, 126, 199, 0.24)",
        "border_strong": "rgba(37, 99, 235, 0.45)",
        "btn_bg": "rgba(255, 255, 255, 0.94)",
        "btn_text": "#082047",
        "btn_border": "rgba(74, 126, 199, 0.36)",
        "empty_cell": "#E9EEF5",
        "empty_text": "#8295B0",
        "cell_hover_ring": "#04122B",
        "selected_ring": "#2563EB",
        "selected_glow": "rgba(37, 99, 235, 0.55)",
        "tip_bg": "rgba(4, 18, 43, 0.96)",
        "tip_border": "rgba(56, 189, 248, 0.45)",
        "tip_text": "#F8FAFC",
        "tip_sub": "#CBD5E1",
        "tip_status": "#E0F2FE",
        "plot_grid": "rgba(74, 126, 199, 0.15)",
        "plot_band_good": "rgba(56, 189, 248, 0.06)",
        "plot_band_fair": "rgba(245, 176, 65, 0.08)",
        "plot_band_unh": "rgba(192, 57, 43, 0.07)",
        "input_bg": "#FFFFFF",
        "input_text": "#082047",
        "divider": "rgba(74, 126, 199, 0.16)",
        "swatch_border": "rgba(8, 32, 71, 0.16)",
    },
    "dark": {
        "name": "dark",
        "page_bg": "#050B18",
        "glow_1": "rgba(56, 189, 248, 0.14)",
        "glow_2": "rgba(37, 99, 235, 0.18)",
        "glow_3": "rgba(14, 165, 233, 0.09)",
        "dot_color": "rgba(148, 163, 184, 0.11)",
        "sidebar_bg": "linear-gradient(180deg, rgba(8, 17, 36, 0.97) 0%, rgba(11, 22, 46, 0.98) 100%)",
        "hero_bg": "linear-gradient(135deg, rgba(13, 27, 56, 0.92) 0%, rgba(8, 18, 38, 0.94) 100%)",
        "card_bg": "rgba(12, 24, 50, 0.86)",
        "card_solid": "#0B1730",
        "card_hover_shadow": "0 14px 32px rgba(56, 189, 248, 0.14)",
        "card_shadow": "0 14px 38px rgba(0, 0, 0, 0.45)",
        "text_primary": "#EAF2FF",
        "text_strong": "#FFFFFF",
        "text_muted": "#94A8C7",
        "title_grad": "linear-gradient(135deg, #FFFFFF 0%, #BAE6FD 52%, #38BDF8 100%)",
        "pill_bg": "rgba(56, 189, 248, 0.12)",
        "pill_border": "rgba(56, 189, 248, 0.34)",
        "border": "rgba(56, 189, 248, 0.18)",
        "border_strong": "rgba(56, 189, 248, 0.52)",
        "btn_bg": "rgba(15, 31, 64, 0.92)",
        "btn_text": "#EAF2FF",
        "btn_border": "rgba(56, 189, 248, 0.30)",
        "empty_cell": "#15233D",
        "empty_text": "#647A9D",
        "cell_hover_ring": "#38BDF8",
        "selected_ring": "#38BDF8",
        "selected_glow": "rgba(56, 189, 248, 0.72)",
        "tip_bg": "rgba(3, 10, 24, 0.98)",
        "tip_border": "rgba(56, 189, 248, 0.58)",
        "tip_text": "#F8FAFC",
        "tip_sub": "#CBD5E1",
        "tip_status": "#7DD3FC",
        "plot_grid": "rgba(148, 163, 184, 0.14)",
        "plot_band_good": "rgba(56, 189, 248, 0.05)",
        "plot_band_fair": "rgba(245, 176, 65, 0.08)",
        "plot_band_unh": "rgba(239, 68, 68, 0.09)",
        "input_bg": "#0E1D3A",
        "input_text": "#EAF2FF",
        "divider": "rgba(56, 189, 248, 0.16)",
        "swatch_border": "rgba(255, 255, 255, 0.22)",
    },
}

# ---------------------------------------------------------------------------
# Domain constants (DENR DAO 2020-14)
# ---------------------------------------------------------------------------

LOCAL_TZ = "Asia/Manila"
ORTIGAS_LOCATION_ID = 3015285
ORTIGAS_PM25_SENSOR_ID = 10253230
ORTIGAS_LAT = 14.5869
ORTIGAS_LON = 121.0614
CLASS_NAMES = ["Good", "Fair", "Unhealthy or worse"]
CLASS_TO_CODE = {name: idx for idx, name in enumerate(CLASS_NAMES)}
CODE_TO_CLASS = {idx: name for idx, name in enumerate(CLASS_NAMES)}
VOTER_COLS = ["Linear SVM", "Nearest centroid", "LightGBM"]
HORIZONS = [24, 48, 72]
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

CONTINUOUS_STOPS: dict[str, list[tuple[float, tuple[int, int, int]]]] = {
    "Blue-to-Red (DENR)": [
        (0.0, (214, 236, 252)),
        (10.0, (125, 202, 245)),
        (18.0, (50, 160, 230)),
        (24.5, (14, 118, 188)),
        (25.5, (250, 224, 112)),
        (31.0, (245, 166, 35)),
        (35.5, (232, 93, 42)),
        (45.0, (186, 28, 28)),
        (58.0, (118, 12, 18)),
    ],
    "Blue & white scale": [
        (0.0, (226, 238, 255)),
        (15.0, (168, 205, 250)),
        (25.0, (92, 148, 224)),
        (35.0, (37, 99, 235)),
        (48.0, (20, 62, 130)),
        (58.0, (8, 32, 71)),
    ],
    "Classic DENR (Green-Red)": [
        (0.0, (204, 245, 224)),
        (15.0, (98, 212, 156)),
        (24.5, (24, 156, 106)),
        (25.5, (253, 228, 132)),
        (34.5, (238, 155, 28)),
        (35.5, (228, 86, 65)),
        (50.0, (148, 20, 24)),
    ],
}

DISCRETE_PALETTES: dict[str, dict[str, dict[int, tuple[str, str, str]]]] = {
    "Blue-to-Red (DENR)": {
        "3class": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("Good (0 to 25 ug/m3)", "#38A5E8", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F5B041", "#1B2631"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#C0392B", "#FFFFFF"),
        },
        "combined": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("Good (0 to 25 ug/m3)", "#38A5E8", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F5B041", "#1B2631"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#D35400", "#FFFFFF"),
            4: ("Early warning flagged", "#8E1616", "#FFFFFF"),
        },
        "warning": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("No early warning", "#38A5E8", "#FFFFFF"),
            2: ("Early warning flagged", "#8E1616", "#FFFFFF"),
        },
    },
    "Blue & white scale": {
        "3class": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("Good (0 to 25 ug/m3)", "#93C5FD", "#082047"),
            2: ("Fair (25.1 to 35 ug/m3)", "#3B82F6", "#FFFFFF"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#1E3A8A", "#FFFFFF"),
        },
        "combined": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("Good (0 to 25 ug/m3)", "#93C5FD", "#082047"),
            2: ("Fair (25.1 to 35 ug/m3)", "#3B82F6", "#FFFFFF"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#1D4ED8", "#FFFFFF"),
            4: ("Early warning flagged", "#0F265C", "#FFFFFF"),
        },
        "warning": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("No early warning", "#93C5FD", "#082047"),
            2: ("Early warning flagged", "#0F265C", "#FFFFFF"),
        },
    },
    "Classic DENR (Green-Red)": {
        "3class": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("Good (0 to 25 ug/m3)", "#2F9E73", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F2B632", "#1A2530"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#C93B32", "#FFFFFF"),
        },
        "combined": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("Good (0 to 25 ug/m3)", "#2F9E73", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F2B632", "#1A2530"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#D9532F", "#FFFFFF"),
            4: ("Early warning flagged", "#8B1A1A", "#FFFFFF"),
        },
        "warning": {
            0: ("No data", "#E9EEF5", "#8295B0"),
            1: ("No early warning", "#2F9E73", "#FFFFFF"),
            2: ("Early warning flagged", "#8B1A1A", "#FFFFFF"),
        },
    },
}

ADVISORIES: dict[str, dict[str, str]] = {
    "Good": {
        "Residents": "Air quality stays within 0 to 25 ug/m3. Routine commuting, walking, and outdoor exercise are generally safe.",
        "Schools": "Normal outdoor PE, recess, and sports programs can proceed. Keep classrooms naturally ventilated when weather permits.",
        "Local Government": "No special advisory needed. Maintain routine monitoring and watch upcoming 48h and 72h shifts.",
    },
    "Fair": {
        "Residents": "Moderate PM2.5 levels (25.1 to 35 ug/m3). People with asthma, heart or lung conditions, older adults, and children should pace prolonged outdoor exertion, especially near the 08:00 peak.",
        "Schools": "Continue regular schedules, but allow shorter outdoor exertion and closer symptom checks for students with respiratory sensitivities.",
        "Local Government": "Prepare standby advisories for sensitive groups and monitor whether readings trend upward across consecutive hours.",
    },
    "Unhealthy or worse": {
        "Residents": "Elevated PM2.5 (> 35 ug/m3). Limit prolonged outdoor exposure along busy Ortigas corridors, close windows during haze, and wear a well-fitting mask outdoors.",
        "Schools": "Move strenuous PE and athletic practices indoors, keep vulnerable students in filtered spaces, and notify parents early.",
        "Local Government": "Coordinate with Mandaluyong health offices to issue proactive public advisories and cross-check against official DENR-EMB bulletins.",
    },
    "Early warning": {
        "Residents": "Early warning triggered (unhealthy risk score met the alert threshold). Plan ahead for reduced outdoor time, especially for children, seniors, and sensitive commuters.",
        "Schools": "Flag outdoor activities for possible indoor relocation and review asthma or health-office readiness ahead of time.",
        "Local Government": "Treat as an early watch signal rather than a confirmed alert. Verify live DENR-EMB and nearby station readings before issuing formal notices.",
    },
    "24h ensemble warning": {
        "Residents": "Experimental 24h warning triggered (>= 2 of 3 models vote unhealthy). Plan ahead for reduced outdoor time, especially for children, seniors, and sensitive commuters.",
        "Schools": "Flag outdoor activities for possible indoor relocation and review asthma or health-office readiness for the next day.",
        "Local Government": "Treat as an early watch signal rather than a confirmed alert. Verify live DENR-EMB and nearby station readings before issuing formal notices.",
    },
    "Warning flagged": {
        "Residents": "Experimental 24h warning triggered (>= 2 of 3 models vote unhealthy). Keep masks handy and limit non-essential heavy exertion outdoors.",
        "Schools": "Prepare indoor alternatives for morning and afternoon outdoor classes and alert clinic staff.",
        "Local Government": "Treat as an exploratory watch signal and corroborate with official DENR-EMB monitoring updates.",
    },
    "No warning": {
        "Residents": "Fewer than 2 of 3 warning models flagged unhealthy conditions for this day. Follow standard daily precautions.",
        "Schools": "No ensemble warning raised. Proceed with routine outdoor plans while checking morning conditions.",
        "Local Government": "No watch flag active from the experimental ensemble.",
    },
    "No data": {
        "Residents": "No records are available for this date due to sensor downtime or pre/post-study coverage.",
        "Schools": "Check official DENR-EMB real-time updates before scheduling prolonged outdoor events.",
        "Local Government": "Record the data gap and rely on official reference monitors until station reporting resumes.",
    },
}

SHORT_TIPS: dict[str, str] = {
    "Good": "Safe for routine outdoor activities.",
    "Fair": "Sensitive groups should pace outdoor exertion.",
    "Unhealthy or worse": "Limit prolonged outdoor exposure.",
    "Early warning": "Early watch: plan for possible poor air.",
    "24h ensemble warning": "Early watch: plan for possible poor air.",
    "Warning flagged": "Early watch: plan for possible poor air.",
    "No warning": "No warning watch active.",
    "No data": "No data available.",
}


# ---------------------------------------------------------------------------
# Color, theme & HTML helpers
# ---------------------------------------------------------------------------



def default_openaq_key() -> str:
    """OpenAQ key from the environment, Streamlit secrets, or notebooks/.env. Never hardcode it."""
    key = os.environ.get("OPENAQ_API_KEY", "")
    if not key:
        try:
            key = st.secrets.get("OPENAQ_API_KEY", "")
        except Exception:  # no secrets.toml
            key = ""
    env = Path(__file__).parent / "notebooks" / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENAQ_API_KEY":
                key = value.strip().strip("\"'")
    return str(key).strip()

def get_theme(dark_mode: bool) -> dict[str, str]:
    return THEMES["dark"] if dark_mode else THEMES["light"]


def _html_block(markup: str) -> None:
    """Render HTML cleanly without Markdown treating indented lines as code blocks."""
    cleaned = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def value_to_hex(val: float, palette_name: str, empty_hex: str) -> str:
    if pd.isna(val):
        return empty_hex
    stops = CONTINUOUS_STOPS[palette_name]
    if val <= stops[0][0]:
        r, g, b = stops[0][1]
        return f"#{r:02X}{g:02X}{b:02X}"
    if val >= stops[-1][0]:
        r, g, b = stops[-1][1]
        return f"#{r:02X}{g:02X}{b:02X}"
    for (v0, c0), (v1, c1) in zip(stops, stops[1:]):
        if v0 <= val <= v1:
            t = (val - v0) / max(v1 - v0, 1e-9)
            r = round(c0[0] + t * (c1[0] - c0[0]))
            g = round(c0[1] + t * (c1[1] - c0[1]))
            b = round(c0[2] + t * (c1[2] - c0[2]))
            return f"#{r:02X}{g:02X}{b:02X}"
    r, g, b = stops[-1][1]
    return f"#{r:02X}{g:02X}{b:02X}"


def css_gradient_for(palette_name: str) -> str:
    stops = CONTINUOUS_STOPS[palette_name]
    lo, hi = stops[0][0], stops[-1][0]
    parts = [
        f"rgb({r},{g},{b}) {(v - lo) / max(hi - lo, 1e-9) * 100.0:.1f}%"
        for v, (r, g, b) in stops
    ]
    return f"linear-gradient(90deg, {', '.join(parts)})"


def active_discrete_palette(
    layer: str, palette_name: str, theme: dict[str, str]
) -> dict[int, tuple[str, str, str]]:
    group = DISCRETE_PALETTES[palette_name]
    if layer == "Combined (LR + 24h warning)":
        raw = dict(group["combined"])
    elif layer == "24h warning ensemble":
        raw = dict(group["warning"])
    else:
        raw = dict(group["3class"])
    raw[0] = ("No data", theme["empty_cell"], theme["empty_text"])
    return raw


def contrast_text(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return "#082047" if lum > 158 else "#FFFFFF"


def stretch_kwargs() -> dict[str, Any]:
    ver_parts = []
    for part in getattr(st, "__version__", "1.0").split(".")[:2]:
        digits = "".join(ch for ch in part if ch.isdigit())
        ver_parts.append(int(digits) if digits else 0)
    if tuple(ver_parts) >= (1, 50):
        return {"width": "stretch"}
    return {"use_container_width": True}


# ---------------------------------------------------------------------------
# Dynamic Light / Dark CSS injection
# ---------------------------------------------------------------------------


def inject_theme_css(theme: dict[str, str], sidebar_hidden: bool) -> None:
    """Apply the responsive futuristic glassmorphism stylesheet for light or dark mode."""
    t = theme
    is_dark = t["name"] == "dark"
    dark_widget_css = ""
    if is_dark:
        dark_widget_css = f"""
        header[data-testid="stHeader"] {{
            background: rgba(5, 11, 24, 0.72) !important;
            backdrop-filter: blur(12px);
        }}
        .stApp p, .stApp span, .stApp label, .stApp li,
        .stApp div[data-testid="stMarkdownContainer"] {{
            color: {t["text_primary"]};
        }}
        .stApp [data-testid="stCaptionContainer"] p {{
            color: {t["text_muted"]} !important;
        }}
        .stSelectbox [data-baseweb="select"] > div,
        .stMultiSelect [data-baseweb="select"] > div,
        .stTextInput input,
        .stDateInput input {{
            background-color: {t["input_bg"]} !important;
            color: {t["input_text"]} !important;
            border-color: {t["border"]} !important;
            border-radius: 10px !important;
        }}
        div[data-baseweb="popover"],
        ul[data-baseweb="menu"] {{
            background-color: #0B1730 !important;
            color: #EAF2FF !important;
            border: 1px solid rgba(56, 189, 248, 0.28) !important;
        }}
        ul[data-baseweb="menu"] li:hover {{
            background-color: rgba(56, 189, 248, 0.16) !important;
        }}
        details[data-testid="stExpander"] {{
            background: {t["card_bg"]} !important;
            border: 1px solid {t["border"]} !important;
            border-radius: 14px !important;
        }}
        details[data-testid="stExpander"] summary {{
            color: {t["text_primary"]} !important;
        }}
        [data-testid="stFileUploaderDropzone"] {{
            background: {t["input_bg"]} !important;
            border-color: {t["border"]} !important;
            color: {t["text_primary"]} !important;
        }}
        """

    hide_sidebar_css = ""
    if sidebar_hidden:
        hide_sidebar_css = """
        section[data-testid="stSidebar"],
        div[data-testid="stSidebarResizeHandle"],
        [data-testid="stExpandSidebarButton"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
        }
        .block-container {
            max-width: 1380px !important;
        }
        """

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Oswald:wght@700&family=Space+Grotesk:wght@500;600;700&family=Inter:wght@400;500;600;700&display=swap');

        @keyframes fadeSlideUp {{
            from {{ opacity: 0; transform: translateY(10px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}
        @keyframes pulseBeacon {{
            0%, 100% {{ transform: scale(1); box-shadow: 0 0 0 0 rgba(56, 189, 248, 0.70); }}
            50% {{ transform: scale(1.18); box-shadow: 0 0 0 7px rgba(56, 189, 248, 0); }}
        }}
        @keyframes pulseSelected {{
            0%, 100% {{ box-shadow: 0 0 0 0 {t["selected_glow"]}; }}
            50% {{ box-shadow: 0 0 0 4px rgba(56, 189, 248, 0.08); }}
        }}
        @keyframes gradientShift {{
            0% {{ background-position: 0% 50%; }}
            50% {{ background-position: 100% 50%; }}
            100% {{ background-position: 0% 50%; }}
        }}

        .stApp {{
            background-color: {t["page_bg"]};
            background-image:
                radial-gradient(circle at 10% 6%, {t["glow_1"]}, transparent 34%),
                radial-gradient(circle at 90% 10%, {t["glow_2"]}, transparent 36%),
                radial-gradient(circle at 50% 96%, {t["glow_3"]}, transparent 42%),
                radial-gradient({t["dot_color"]} 1.2px, transparent 1.2px);
            background-size: 100% 100%, 100% 100%, 100% 100%, 24px 24px;
            background-attachment: fixed;
            color: {t["text_primary"]};
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            transition: background-color 0.25s ease, color 0.25s ease;
        }}

        section[data-testid="stSidebar"] {{
            background: {t["sidebar_bg"]};
            backdrop-filter: blur(16px);
            border-right: 1px solid {t["border"]};
        }}
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] label {{
            color: {t["text_primary"]} !important;
        }}

        [data-testid="stSidebarCollapseButton"],
        [data-testid="stExpandSidebarButton"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"] {{
            opacity: 1 !important;
            visibility: visible !important;
        }}
        [data-testid="stSidebarCollapseButton"] button,
        [data-testid="stExpandSidebarButton"] button,
        [data-testid="collapsedControl"] button,
        [data-testid="stSidebarCollapsedControl"] button {{
            background: {t["btn_bg"]} !important;
            color: {t["btn_text"]} !important;
            border: 1px solid {t["btn_border"]} !important;
            border-radius: 10px !important;
            box-shadow: 0 2px 8px rgba(8, 32, 71, 0.10) !important;
        }}

        .stButton > button {{
            background: {t["btn_bg"]};
            color: {t["btn_text"]};
            border: 1px solid {t["btn_border"]};
            border-radius: 10px;
            font-family: 'Space Grotesk', sans-serif;
            font-size: 12.2px;
            font-weight: 600;
            padding: 0.38rem 0.78rem;
            box-shadow: 0 3px 10px rgba(8, 32, 71, 0.06);
            transition: transform 0.16s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.16s ease, background 0.16s ease,
                        color 0.16s ease, border-color 0.16s ease;
        }}
        .stButton > button:hover {{
            background: linear-gradient(90deg, {STEEL}, {ELECTRIC});
            color: #FFFFFF !important;
            border-color: transparent;
            transform: translateY(-1px);
            box-shadow: 0 6px 16px rgba(37, 99, 235, 0.28);
        }}
        .stButton > button:disabled {{
            opacity: 0.42;
            transform: none;
            box-shadow: none;
        }}
        .stButton > button[kind="primary"] {{
            background: linear-gradient(90deg, {STEEL}, {ELECTRIC});
            color: #FFFFFF !important;
            border-color: transparent;
            box-shadow: 0 5px 14px rgba(37, 99, 235, 0.28);
        }}

        /* Segmented horizontal radios in main area */
        div[data-testid="stHorizontalBlock"] div[role="radiogroup"] {{
            gap: 6px;
        }}
        div[data-testid="stHorizontalBlock"] div[role="radiogroup"] label {{
            background: {t["btn_bg"]};
            border: 1px solid {t["border"]};
            border-radius: 999px;
            padding: 4px 12px;
            transition: all 0.16s ease;
        }}
        div[data-testid="stHorizontalBlock"] div[role="radiogroup"] label:hover {{
            border-color: {t["border_strong"]};
            transform: translateY(-1px);
        }}

        .block-container {{
            padding-top: 1.0rem;
            padding-bottom: 2.8rem;
            max-width: 1260px;
            transition: max-width 0.25s ease;
        }}

        /* Hero banner */
        .hero-shell {{
            position: relative;
            overflow: hidden;
            background: {t["hero_bg"]};
            backdrop-filter: blur(18px);
            border: 1px solid {t["border"]};
            border-radius: 24px;
            padding: 18px 28px 20px 28px;
            margin: 6px 0 14px 0;
            box-shadow: {t["card_shadow"]};
            animation: fadeSlideUp 0.4s ease-out;
        }}
        .hero-shell::before {{
            content: "";
            position: absolute;
            top: -55px;
            left: -40px;
            width: 210px;
            height: 210px;
            border-radius: 50%;
            background-image: radial-gradient(rgba(56, 189, 248, 0.30) 2.2px, transparent 2.2px);
            background-size: 11px 11px;
            mask-image: radial-gradient(circle, black 38%, transparent 72%);
            -webkit-mask-image: radial-gradient(circle, black 38%, transparent 72%);
            pointer-events: none;
        }}
        .hero-shell::after {{
            content: "";
            position: absolute;
            bottom: -55px;
            right: -30px;
            width: 220px;
            height: 220px;
            border-radius: 50%;
            background-image: radial-gradient(rgba(37, 99, 235, 0.28) 2.2px, transparent 2.2px);
            background-size: 11px 11px;
            mask-image: radial-gradient(circle, black 38%, transparent 72%);
            -webkit-mask-image: radial-gradient(circle, black 38%, transparent 72%);
            pointer-events: none;
        }}
        .hero-top {{
            position: relative;
            z-index: 1;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
            margin-bottom: 4px;
        }}
        .hero-pill {{
            display: inline-flex;
            align-items: center;
            gap: 7px;
            background: {t["pill_bg"]};
            color: {t["text_primary"]};
            border: 1px solid {t["pill_border"]};
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.6px;
            text-transform: uppercase;
            padding: 4px 12px;
            border-radius: 999px;
        }}
        .hero-pill-solid {{
            background: linear-gradient(90deg, {STEEL}, {ELECTRIC});
            color: #FFFFFF !important;
            border: none;
            box-shadow: 0 4px 14px rgba(37, 99, 235, 0.30);
        }}
        .status-dot {{
            width: 7px;
            height: 7px;
            border-radius: 50%;
            background: {CYAN_GLOW};
            animation: pulseBeacon 2s infinite;
            display: inline-block;
        }}
        .hero-center {{
            position: relative;
            z-index: 1;
            text-align: center;
        }}
        .hero-title {{
            font-family: 'Oswald', Impact, sans-serif;
            font-size: clamp(38px, 5.4vw, 62px);
            font-weight: 700;
            letter-spacing: 2.2px;
            line-height: 0.94;
            margin: 0;
            background: {t["title_grad"]};
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            text-transform: uppercase;
        }}
        .hero-ribbon {{
            display: inline-block;
            margin-top: 9px;
            padding: 6px 20px;
            border-radius: 10px;
            background: linear-gradient(90deg, #082047, {STEEL}, {ELECTRIC}, #0EA5E9);
            background-size: 240% 240%;
            animation: gradientShift 8s ease infinite;
            color: #FFFFFF !important;
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11.5px;
            font-weight: 600;
            letter-spacing: 0.9px;
            text-transform: uppercase;
            box-shadow: 0 6px 18px rgba(37, 99, 235, 0.22);
        }}
        .hero-meta {{
            margin-top: 8px;
            font-size: 12.5px;
            color: {t["text_muted"]};
        }}

        /* KPI cards */
        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
            gap: 11px;
            margin: 6px 0 14px 0;
            animation: fadeSlideUp 0.45s ease-out;
        }}
        .kpi-card {{
            position: relative;
            overflow: hidden;
            background: {t["card_bg"]};
            backdrop-filter: blur(12px);
            border: 1px solid {t["border"]};
            border-radius: 15px;
            padding: 13px 16px;
            box-shadow: 0 4px 14px rgba(8, 32, 71, 0.05);
            transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.22s ease, border-color 0.22s ease;
        }}
        .kpi-card::before {{
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 3px;
            background: linear-gradient(90deg, {STEEL}, {CYAN_GLOW});
            opacity: 0.55;
            transition: opacity 0.2s ease;
        }}
        .kpi-card:hover {{
            transform: translateY(-3px);
            box-shadow: {t["card_hover_shadow"]};
            border-color: {t["border_strong"]};
        }}
        .kpi-card:hover::before {{
            opacity: 1;
        }}
        .kpi-label {{
            font-size: 10.5px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.75px;
            color: {t["text_muted"]};
        }}
        .kpi-value {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 26px;
            font-weight: 700;
            color: {t["text_strong"]};
            line-height: 1.18;
            margin-top: 3px;
        }}
        .kpi-sub {{
            font-size: 11px;
            color: {t["text_muted"]};
            margin-top: 2px;
        }}

        /* Yearly calendar-strip heatmap card */
        .hm-card {{
            background: {t["card_solid"]};
            border: 1px solid {t["border"]};
            border-radius: 20px;
            padding: 22px 26px 18px 26px;
            box-shadow: {t["card_shadow"]};
            animation: fadeSlideUp 0.5s ease-out;
            margin-bottom: 14px;
            transition: background-color 0.25s ease, border-color 0.25s ease;
        }}
        .hm-header {{
            margin-bottom: 16px;
        }}
        .hm-title {{
            font-family: 'Space Grotesk', sans-serif !important;
            font-size: 21px !important;
            font-weight: 700 !important;
            color: {t["text_strong"]} !important;
            margin: 0 0 6px 0 !important;
            padding: 0 !important;
            line-height: 1.2 !important;
        }}
        .hm-subrow {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 20px;
        }}
        .hm-subtitle {{
            font-size: 12.8px;
            color: {t["text_muted"]};
            margin: 0;
            flex: 1 1 auto;
            min-width: 0;
        }}
        .cbar-wrap {{
            flex: 0 0 300px;
            min-width: 240px;
            max-width: 340px;
            padding: 0 10px;
            box-sizing: border-box;
        }}
        .cbar-title {{
            font-size: 11.5px;
            font-weight: 700;
            color: {t["text_primary"]};
            margin-bottom: 5px;
            text-align: center;
        }}
        .cbar-track {{
            height: 13px;
            border-radius: 4px;
            border: 1px solid {t["swatch_border"]};
            width: 100%;
        }}
        .cbar-ticks {{
            position: relative;
            height: 28px;
            margin-top: 3px;
            font-size: 10px;
            color: {t["text_muted"]};
            line-height: 1.15;
        }}
        .cbar-tick {{
            position: absolute;
            transform: translateX(-50%);
            text-align: center;
            white-space: nowrap;
        }}
        .cbar-tick::before {{
            content: "";
            display: block;
            width: 1px;
            height: 4px;
            background: {t["text_muted"]};
            margin: 0 auto 2px auto;
        }}
        .dleg-wrap {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: flex-end;
            gap: 12px;
            padding-top: 2px;
        }}
        .dleg-item {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            font-size: 11.8px;
            font-weight: 500;
            color: {t["text_primary"]};
        }}
        .dleg-swatch {{
            width: 13px;
            height: 13px;
            border-radius: 3px;
            border: 1px solid {t["swatch_border"]};
            display: inline-block;
        }}

        .hm-scroll {{
            overflow-x: auto;
            padding: 8px 4px 10px 4px;
        }}
        @media (min-width: 960px) {{
            .hm-scroll {{
                overflow: visible;
            }}
        }}
        .hm-year-block {{
            position: relative;
            z-index: 1;
            margin-bottom: 24px;
            min-width: 780px;
        }}
        .hm-year-block:hover {{
            z-index: 30;
        }}
        .hm-year-block:last-child {{
            margin-bottom: 6px;
        }}
        .hm-month-row {{
            display: grid;
            align-items: end;
            gap: 2.5px;
            margin-bottom: 5px;
        }}
        .hm-year-label {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 14px;
            font-weight: 700;
            color: {t["text_strong"]};
            text-align: left;
            padding-right: 8px;
        }}
        .hm-month-label {{
            font-size: 11.2px;
            font-weight: 600;
            color: {t["text_muted"]};
            white-space: nowrap;
            overflow: visible;
        }}
        .hm-day-row {{
            position: relative;
            z-index: 1;
            display: grid;
            align-items: center;
            gap: 2.5px;
            margin-bottom: 2.5px;
        }}
        .hm-day-row:hover {{
            z-index: 40;
        }}
        .hm-dow-label {{
            font-size: 10.8px;
            color: {t["text_muted"]};
            text-align: left;
            padding-right: 8px;
            user-select: none;
        }}
        .hm-cell {{
            position: relative;
            width: 100%;
            aspect-ratio: 1 / 1;
            z-index: 1;
        }}
        .hm-cell:hover {{
            z-index: 100;
        }}
        .hm-cell-selected {{
            z-index: 12;
        }}
        .hm-box {{
            width: 100%;
            height: 100%;
            border-radius: 3px;
            transition: transform 0.13s cubic-bezier(0.22, 1, 0.36, 1),
                        box-shadow 0.13s ease, outline 0.13s ease;
        }}
        .hm-cell-forecast .hm-box, .hm-swatch-forecast {{
            outline: 1.5px dashed {t["text_primary"]};
            outline-offset: 1px;
        }}
        .hm-cell-selected .hm-box {{
            outline: 2px solid {t["selected_ring"]};
            outline-offset: 1px;
            border-radius: 3px;
            animation: pulseSelected 2s infinite;
        }}
        html {{
            scroll-behavior: smooth;
        }}
        .hm-link {{
            display: block;
            width: 100%;
            height: 100%;
            text-decoration: none !important;
            color: inherit !important;
        }}
        .hm-link:focus-visible .hm-box {{
            outline: 2px solid {t["selected_ring"]};
            outline-offset: 1px;
        }}
        .hm-tip-click {{
            color: {CYAN_GLOW} !important;
            font-size: 10px;
            font-weight: 600;
            letter-spacing: 0.3px;
            margin-top: 5px;
            opacity: 0.92;
        }}
        .inspector-head {{
            display: flex;
            justify-content: space-between;
            align-items: flex-end;
            flex-wrap: wrap;
            gap: 10px;
            margin: 18px 0 8px 0;
        }}
        .inspector-head .section-kicker {{
            margin: 0 0 2px 0;
        }}
        .inspector-head .section-title {{
            margin: 0;
        }}
        .back-cal-link {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11.8px;
            font-weight: 600;
            color: {t["text_primary"]} !important;
            background: {t["btn_bg"]};
            border: 1px solid {t["btn_border"]};
            border-radius: 999px;
            padding: 4px 12px;
            text-decoration: none !important;
            transition: transform 0.15s ease, border-color 0.15s ease;
        }}
        .back-cal-link:hover {{
            border-color: {t["border_strong"]};
            transform: translateY(-1px);
        }}
        .hm-cell-valid {{
            cursor: pointer;
        }}
        .hm-cell-valid:hover .hm-box {{
            transform: scale(1.48);
            outline: 1.8px solid {t["cell_hover_ring"]};
            box-shadow: 0 4px 12px rgba(8, 32, 71, 0.34);
            border-radius: 4px;
        }}
        .hm-cell-empty:hover .hm-box {{
            outline: 1.2px solid {t["text_muted"]};
        }}
        .hm-tip {{
            position: absolute;
            bottom: calc(100% + 10px);
            left: 50%;
            transform: translateX(-50%) translateY(4px);
            width: max-content;
            min-width: 190px;
            max-width: 270px;
            background: {t["tip_bg"]};
            color: {t["tip_text"]} !important;
            border: 1px solid {t["tip_border"]};
            border-radius: 11px;
            padding: 9px 12px;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            font-size: 11.5px;
            line-height: 1.44;
            text-align: left;
            box-shadow: 0 14px 32px rgba(0, 0, 0, 0.42);
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
            transition: opacity 0.11s ease, transform 0.11s ease, visibility 0.11s ease;
            z-index: 200;
            white-space: normal;
        }}
        .hm-tip.tip-b {{
            bottom: auto;
            top: calc(100% + 10px);
            transform: translateX(-50%) translateY(-4px);
        }}
        .hm-tip.tip-l {{
            left: 0;
            transform: translateX(0) translateY(4px);
        }}
        .hm-tip.tip-b.tip-l {{
            transform: translateX(0) translateY(-4px);
        }}
        .hm-tip.tip-r {{
            left: auto;
            right: 0;
            transform: translateX(0) translateY(4px);
        }}
        .hm-tip.tip-b.tip-r {{
            transform: translateX(0) translateY(-4px);
        }}
        .hm-cell:hover .hm-tip,
        .hour-cell:hover .hm-tip {{
            opacity: 1;
            visibility: visible;
            transform: translateX(-50%) translateY(0);
        }}
        .hm-cell:hover .hm-tip.tip-l,
        .hm-cell:hover .hm-tip.tip-r,
        .hour-cell:hover .hm-tip.tip-l,
        .hour-cell:hover .hm-tip.tip-r {{
            transform: translateX(0) translateY(0);
        }}
        .hm-tip-date {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 12px;
            font-weight: 700;
            color: #FFFFFF !important;
            margin-bottom: 4px;
            border-bottom: 1px solid rgba(148, 163, 184, 0.24);
            padding-bottom: 3px;
        }}
        .hm-tip-status {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-weight: 600;
            color: {t["tip_status"]} !important;
            margin-bottom: 3px;
        }}
        .hm-tip-dot {{
            width: 9px;
            height: 9px;
            border-radius: 2px;
            display: inline-block;
            flex-shrink: 0;
            border: 1px solid rgba(255, 255, 255, 0.35);
        }}
        .hm-tip-line {{
            color: {t["tip_sub"]} !important;
            font-size: 11px;
        }}
        .hm-tip-note {{
            color: #93C5FD !important;
            font-size: 10.5px;
            margin-top: 4px;
            font-style: italic;
        }}
        .hm-tip-sep {{
            border-top: 1px dashed rgba(148, 163, 184, 0.34);
            margin: 6px 0 4px 0;
            padding-top: 4px;
        }}
        .hm-tip-kicker {{
            font-size: 9.5px;
            font-weight: 700;
            letter-spacing: 0.6px;
            text-transform: uppercase;
            color: #7DD3FC !important;
            margin-bottom: 2px;
        }}
        .hm-cell-pad {{
            width: 100%;
            aspect-ratio: 1 / 1;
            background: transparent;
        }}
        .hm-footnote {{
            font-size: 11.5px;
            color: {t["text_muted"]};
            margin-top: 10px;
            border-top: 1px solid {t["divider"]};
            padding-top: 10px;
        }}

        /* Section headers */
        .section-kicker {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 1.25px;
            text-transform: uppercase;
            color: {CYAN_GLOW if is_dark else STEEL};
            margin: 18px 0 2px 0;
        }}
        .section-title {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 20px;
            font-weight: 700;
            color: {t["text_strong"]};
            margin: 0 0 8px 0;
        }}

        /* Selected day badge card */
        .day-banner {{
            background: {t["card_bg"]};
            backdrop-filter: blur(12px);
            border: 1px solid {t["border"]};
            border-radius: 14px;
            padding: 11px 16px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 8px;
        }}
        .day-banner-date {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 16px;
            font-weight: 700;
            color: {t["text_strong"]};
        }}
        .day-banner-meta {{
            font-size: 12.5px;
            color: {t["text_muted"]};
        }}

        /* 24h-48h-72h outlook cards */
        .outlook-grid {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 12px;
            margin: 12px 0 6px 0;
        }}
        .outlook-card {{
            border-radius: 15px;
            padding: 14px 18px;
            border: 1px solid rgba(255, 255, 255, 0.14);
            box-shadow: 0 6px 18px rgba(8, 32, 71, 0.12);
            transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.2s ease;
        }}
        .outlook-card:hover {{
            transform: translateY(-3px);
            box-shadow: 0 12px 24px rgba(8, 32, 71, 0.22);
        }}
        .outlook-h {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.85px;
            text-transform: uppercase;
            opacity: 0.86;
        }}
        .outlook-status {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 19px;
            font-weight: 700;
            margin-top: 3px;
        }}
        .outlook-sub {{
            font-size: 11.5px;
            opacity: 0.88;
            margin-top: 2px;
        }}

        /* Audience advisory cards */
        .adv-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
            gap: 12px;
            margin: 10px 0 14px 0;
        }}
        .adv-card {{
            background: {t["card_bg"]};
            backdrop-filter: blur(12px);
            border: 1px solid {t["border"]};
            border-top: 4px solid {STEEL};
            border-radius: 15px;
            padding: 14px 17px;
            box-shadow: 0 4px 16px rgba(8, 32, 71, 0.05);
            transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
        }}
        .adv-card:hover {{
            transform: translateY(-3px);
            box-shadow: {t["card_hover_shadow"]};
        }}
        .adv-role {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 12.2px;
            font-weight: 700;
            letter-spacing: 0.65px;
            text-transform: uppercase;
            color: {t["text_strong"]};
            margin-bottom: 5px;
        }}
        .adv-body {{
            font-size: 13px;
            line-height: 1.5;
            color: {t["text_muted"]};
        }}

        /* 24-hour capsule strip */
        .hour-caption {{
            font-size: 12px;
            font-weight: 600;
            color: {t["text_muted"]};
            margin: 10px 0 5px 0;
        }}
        .hour-strip {{
            display: grid;
            grid-template-columns: repeat(24, minmax(0, 1fr));
            gap: 4px;
            background: {t["card_solid"]};
            border: 1px solid {t["border"]};
            border-radius: 13px;
            padding: 10px;
            margin: 4px 0 12px 0;
        }}
        .hour-cell {{
            position: relative;
            height: 40px;
            z-index: 1;
        }}
        .hour-cell:hover {{
            z-index: 60;
        }}
        .hour-box {{
            width: 100%;
            height: 100%;
            border-radius: 7px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11px;
            font-weight: 700;
            border: 1px solid rgba(255, 255, 255, 0.08);
            transition: transform 0.14s ease, box-shadow 0.14s ease;
            cursor: pointer;
        }}
        .hour-cell:hover .hour-box {{
            transform: translateY(-3px) scale(1.10);
            box-shadow: 0 5px 12px rgba(8, 32, 71, 0.25);
        }}

        .stDownloadButton > button {{
            background: linear-gradient(90deg, {STEEL}, {ELECTRIC});
            color: #FFFFFF !important;
            border: none;
            border-radius: 10px;
            font-family: 'Space Grotesk', sans-serif;
            font-weight: 600;
            box-shadow: 0 4px 12px rgba(37, 99, 235, 0.24);
        }}
        .stDownloadButton > button:hover {{
            filter: brightness(1.06);
            transform: translateY(-1px);
        }}

        div[data-testid="stPlotlyChart"] {{
            background: {t["card_solid"]};
            border: 1px solid {t["border"]};
            border-radius: 16px;
            padding: 8px 12px 4px 12px;
            box-shadow: 0 4px 16px rgba(8, 32, 71, 0.05);
        }}

        @media (max-width: 780px) {{
            .hm-subrow {{ flex-wrap: wrap; align-items: flex-start; }}
            .cbar-wrap {{ flex: 1 1 100%; }}
            .hour-strip {{ grid-template-columns: repeat(12, minmax(0, 1fr)); }}
            .outlook-grid {{ grid-template-columns: 1fr; }}
        }}

        {dark_widget_css}
        {hide_sidebar_css}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_top_bar() -> None:
    """Render top utility bar with sidebar show/hide and Dark/Light mode toggle."""
    if not st.session_state.sidebar_hidden:
        if st.sidebar.button("Hide sidebar", key="btn_hide_sidebar", **stretch_kwargs()):
            st.session_state.sidebar_hidden = True
            st.rerun()

    left_col, spacer_col, right_col = st.columns([1.4, 5.2, 1.4])
    with left_col:
        if st.session_state.sidebar_hidden:
            if st.button("Show controls", key="btn_show_sidebar", **stretch_kwargs()):
                st.session_state.sidebar_hidden = False
                st.rerun()
    with spacer_col:
        st.empty()
    with right_col:
        mode_label = "Light mode" if st.session_state.dark_mode else "Dark mode"
        if st.button(mode_label, key="btn_toggle_theme", **stretch_kwargs()):
            st.session_state.dark_mode = not st.session_state.dark_mode
            st.rerun()


def render_hero(badge_text: str = "Saved Snapshot Loaded") -> None:
    badge = badge_text
    _html_block(
        f"""
        <div class="hero-shell">
            <div class="hero-top">
                <span class="hero-pill">Introduction to Data Science &middot; Group 2</span>
                <span class="hero-pill hero-pill-solid">
                    <span class="status-dot"></span>{badge}
                </span>
            </div>
            <div class="hero-center">
                <h1 class="hero-title">AQI WATCH</h1>
                <div class="hero-ribbon">Classifying 72-Hour PM2.5 Risk Levels in Ortigas</div>
                <div class="hero-meta">
                    24 to 72-hour PM2.5 risk levels for Ortigas Station, Mandaluyong City (OpenAQ #3015285)
                    &middot; Built for residents, schools, and local government
                </div>
            </div>
        </div>
        """
    )


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def parse_manila_ts(series: pd.Series) -> pd.Series:
    raw = pd.to_datetime(series, errors="coerce")
    if not pd.api.types.is_datetime64_any_dtype(raw) or (raw.isna().all() and series.notna().any()):
        raw = pd.to_datetime(series, utc=True, errors="coerce")
    if not pd.api.types.is_datetime64_any_dtype(raw):
        return pd.Series(pd.NaT, index=series.index, dtype=f"datetime64[ns, {LOCAL_TZ}]")
    if raw.dt.tz is None:
        return raw.dt.tz_localize(LOCAL_TZ)
    return raw.dt.tz_convert(LOCAL_TZ)


def discover_default_folder() -> str:
    env_dir = os.environ.get("AQI_WATCH_DIR")
    candidates = [Path(env_dir)] if env_dir else []
    cwd = Path.cwd()
    candidates.extend([cwd, cwd.parent, cwd / "AQI_Watch", cwd.parent / "AQI_Watch"])
    for folder in candidates:
        if folder and (
            (folder / "evaluation" / "replay_forecasts.csv").exists()
            or (folder / "data" / "model_ready_hourly.csv").exists()
            or (folder / "warning" / "warning_forecasts.csv").exists()
        ):
            return str(folder)
    return str(cwd)


@st.cache_data(show_spinner=False)
def read_csv_cached(source: Any) -> pd.DataFrame:
    return pd.read_csv(source, encoding="utf-8-sig")


def validate_columns(df: pd.DataFrame, required: list[str], label: str) -> None:
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"{label} is missing column(s): {', '.join(missing)}")


def load_replay_forecasts(source: Any) -> pd.DataFrame:
    df = read_csv_cached(source).copy()
    required = ["datetime_local"] + [f"Logistic Regression {h}h" for h in HORIZONS]
    validate_columns(df, required, "replay_forecasts.csv")
    df["issue_ts"] = parse_manila_ts(df["datetime_local"])
    df = df.dropna(subset=["issue_ts"]).drop_duplicates("issue_ts", keep="last")
    return df.sort_values("issue_ts").reset_index(drop=True)


def load_model_ready(source: Any) -> pd.DataFrame:
    df = read_csv_cached(source).copy()
    required = [
        "datetime_local",
        "split",
        "pm25_24h",
        "risk_class",
        "target_24h",
        "target_48h",
        "target_72h",
    ]
    validate_columns(df, required, "model_ready_hourly.csv")
    df["issue_ts"] = parse_manila_ts(df["datetime_local"])
    if "pm25_interpolated" not in df.columns:
        df["pm25_interpolated"] = 0
    df = df.dropna(subset=["issue_ts"]).drop_duplicates("issue_ts", keep="last")
    return df.sort_values("issue_ts").reset_index(drop=True)


def _parse_horizon_val(val: Any) -> float:
    if pd.isna(val):
        return np.nan
    digits = "".join(ch for ch in str(val) if ch.isdigit())
    return float(int(digits)) if digits else np.nan


def load_warning_forecasts(source: Any) -> pd.DataFrame:
    """Load warning/warning_forecasts.csv (long or wide format) or legacy alert_predictions.csv."""
    df = read_csv_cached(source).copy()
    cols = list(df.columns)
    lower_map = {c.strip().lower(): c for c in cols}

    # Legacy ensemble_binary/alert_predictions.csv support
    if "Majority vote" in cols and all(v in cols for v in VOTER_COLS):
        ts_col = lower_map.get("issue_hour") or lower_map.get("datetime_local")
        if not ts_col or "horizon" not in lower_map:
            raise ValueError("alert_predictions.csv is missing issue_hour or horizon column.")
        out = pd.DataFrame({
            "issue_ts": parse_manila_ts(df[ts_col]),
            "horizon": df[lower_map["horizon"]].map(_parse_horizon_val).astype("Int64"),
            "period": df[lower_map["period"]].astype(str) if "period" in lower_map else "Test",
            "early_warning": pd.to_numeric(df["Majority vote"], errors="coerce").fillna(0).astype(int),
            "unhealthy_score": np.nan,
            "threshold": np.nan,
        })
        if "unhealthy" in lower_map:
            out["unhealthy"] = pd.to_numeric(df[lower_map["unhealthy"]], errors="coerce").astype("Int64")
        for v in VOTER_COLS:
            out[v] = pd.to_numeric(df[v], errors="coerce").fillna(0).astype(int)
        out["warning_source"] = "ensemble"
        return out.dropna(subset=["issue_ts", "horizon"]).reset_index(drop=True)

    # Locate timestamp column
    ts_col = None
    for cand in ("datetime_local", "issue_hour", "issue_ts", "issue_time", "datetime", "timestamp", "date"):
        if cand in lower_map:
            ts_col = lower_map[cand]
            break
    if ts_col is None:
        raise ValueError(
            "warning_forecasts.csv needs a timestamp column (e.g. datetime_local or issue_hour). "
            f"Found: {', '.join(cols)}"
        )

    period_col = lower_map.get("period") or lower_map.get("split")
    thresh_col = lower_map.get("threshold") or lower_map.get("warning_threshold")
    unh_col = lower_map.get("unhealthy") or lower_map.get("is_unhealthy") or lower_map.get("actual_unhealthy")

    # Long format: has a horizon column
    if "horizon" in lower_map or "horizon_h" in lower_map or "lead_time" in lower_map:
        h_col = lower_map.get("horizon") or lower_map.get("horizon_h") or lower_map.get("lead_time")
        score_col = next(
            (lower_map[c] for c in ("unhealthy_score", "risk_score", "prob_unhealthy", "unhealthy_prob", "score") if c in lower_map),
            None,
        )
        flag_col = next(
            (lower_map[c] for c in ("early_warning", "warning_flag", "warning", "alert", "flag") if c in lower_map),
            None,
        )
        if score_col is None and flag_col is None:
            raise ValueError(
                "warning_forecasts.csv is missing 'unhealthy_score' and 'early_warning' columns. "
                f"Found: {', '.join(cols)}"
            )
        thresh_vals = pd.to_numeric(df[thresh_col], errors="coerce").fillna(0.05) if thresh_col else 0.05
        scores = pd.to_numeric(df[score_col], errors="coerce") if score_col else pd.Series(np.nan, index=df.index)
        if flag_col is not None:
            raw_flag = df[flag_col]
            if raw_flag.dtype == bool:
                flags = raw_flag.astype(int)
            else:
                flags = pd.to_numeric(
                    raw_flag.replace({"True": 1, "False": 0, "true": 1, "false": 0, "Yes": 1, "No": 0}),
                    errors="coerce",
                )
            flags = flags.where(flags.notna(), (scores >= thresh_vals).astype(float))
        else:
            flags = (scores >= thresh_vals).astype(float)

        out = pd.DataFrame({
            "issue_ts": parse_manila_ts(df[ts_col]),
            "horizon": df[h_col].map(_parse_horizon_val).astype("Int64"),
            "period": df[period_col].astype(str) if period_col else "All",
            "early_warning": flags.astype(float),
            "unhealthy_score": scores.astype(float),
            "threshold": thresh_vals if isinstance(thresh_vals, pd.Series) else float(thresh_vals),
            "warning_source": "score",
        })
        if unh_col is not None:
            out["unhealthy"] = pd.to_numeric(df[unh_col], errors="coerce").astype("Int64")
        return out.dropna(subset=["issue_ts", "horizon"]).reset_index(drop=True)

    # Wide format: e.g. unhealthy_score_24h / early_warning_24h
    wide_frames = []
    for h in HORIZONS:
        s_col = next(
            (lower_map[c] for c in (f"unhealthy_score_{h}h", f"unhealthy_score {h}h", f"score_{h}h", f"prob_unhealthy_{h}h") if c in lower_map),
            None,
        )
        f_col = next(
            (lower_map[c] for c in (f"early_warning_{h}h", f"early_warning {h}h", f"warning_{h}h", f"alert_{h}h") if c in lower_map),
            None,
        )
        if s_col is None and f_col is None:
            continue
        scores = pd.to_numeric(df[s_col], errors="coerce") if s_col else pd.Series(np.nan, index=df.index)
        flags = pd.to_numeric(df[f_col], errors="coerce") if f_col else (scores >= 0.05).astype(float)
        wide_frames.append(pd.DataFrame({
            "issue_ts": parse_manila_ts(df[ts_col]),
            "horizon": pd.Series([h] * len(df), dtype="Int64"),
            "period": df[period_col].astype(str) if period_col else "All",
            "early_warning": flags.astype(float),
            "unhealthy_score": scores.astype(float),
            "threshold": 0.05,
            "warning_source": "score",
        }))
    if not wide_frames:
        raise ValueError(
            "Could not recognize warning_forecasts.csv format (expected horizon + early_warning/unhealthy_score). "
            f"Found: {', '.join(cols)}"
        )
    return pd.concat(wide_frames, ignore_index=True).dropna(subset=["issue_ts", "horizon"]).reset_index(drop=True)


def _pm25_to_class(val: float) -> str:
    if val <= 25.0:
        return "Good"
    if val <= 35.0:
        return "Fair"
    return "Unhealthy or worse"



# ---------------------------------------------------------------------------
# Live OpenAQ v3 + Open-Meteo refresh & maintenance diagnostics
# ---------------------------------------------------------------------------


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 12) -> dict[str, Any]:
    req = Request(url, headers=headers or {"User-Agent": "AQI-Watch-Ortigas/1.0"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _compute_live_forecasts_from_series(
    hourly_pm: pd.DataFrame,
    weather_df: pd.DataFrame | None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build model_ready-compatible actuals plus 24h-72h risk forecasts and warning scores."""
    df = hourly_pm.copy().sort_values("issue_ts").reset_index(drop=True)
    # Allow partial trailing 24h windows on sparse live sensor feeds
    df["pm25_24h"] = df["pm25_raw"].rolling(24, min_periods=1).mean().round(2)
    df["pm25_interpolated"] = 0
    df["split"] = "live"
    df["risk_class"] = df["pm25_24h"].map(lambda v: _pm25_to_class(v) if pd.notna(v) else pd.NA)
    for h in HORIZONS:
        df[f"target_{h}h"] = pd.NA

    if weather_df is not None and not weather_df.empty:
        df = df.merge(weather_df, on="issue_ts", how="left")
    else:
        for c in ("temp_c", "rh_pct", "wind_kmh", "precip_mm"):
            df[c] = np.nan

    rain_adj = np.where(df["precip_mm"].fillna(0.0) >= 2.0, -1.8, 0.0)
    wind_adj = np.where(
        df["wind_kmh"].fillna(8.0) >= 14.0,
        -1.2,
        np.where(df["wind_kmh"].fillna(8.0) <= 4.0, 1.4, 0.0),
    )
    weather_delta = rain_adj + wind_adj

    replay_rows: dict[str, Any] = {
        "datetime_local": df["issue_ts"].dt.strftime("%Y-%m-%d %H:%M:%S%z"),
        "issue_ts": df["issue_ts"],
    }
    warn_frames = []
    for h in HORIZONS:
        proj = (df["pm25_24h"] + weather_delta * (0.5 + h / 144.0)).clip(lower=0.0)
        replay_rows[f"Logistic Regression {h}h"] = proj.map(
            lambda v: _pm25_to_class(v) if pd.notna(v) else pd.NA
        )
        z_logit = (proj - 35.0) / (3.0 + 0.02 * h)
        u_score = np.where(proj.notna(), np.round(1.0 / (1.0 + np.exp(-z_logit)), 4), np.nan)
        e_warn = np.where(pd.notna(u_score), (u_score >= 0.05).astype(float), np.nan)
        warn_frames.append(pd.DataFrame({
            "period": "live",
            "horizon": pd.Series([h] * len(df), dtype="Int64"),
            "issue_ts": df["issue_ts"],
            "early_warning": e_warn,
            "unhealthy_score": u_score,
            "threshold": 0.05,
            "warning_source": "live",
        }))

    ready_out = df[
        ["issue_ts", "split", "pm25_24h", "risk_class", "target_24h", "target_48h", "target_72h", "pm25_interpolated"]
    ].dropna(subset=["issue_ts"]).reset_index(drop=True)
    replay_out = pd.DataFrame(replay_rows).dropna(subset=["issue_ts"]).reset_index(drop=True)
    warn_out = pd.concat(warn_frames, ignore_index=True).dropna(subset=["issue_ts", "horizon"]).reset_index(drop=True)
    return replay_out, ready_out, warn_out


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_live_ortigas_snapshot(openaq_api_key: str = "", lookback_days: int = 7) -> dict[str, Any]:
    """Fetch recent hourly PM2.5 from OpenAQ v3 (#3015285) and weather from Open-Meteo."""
    now_manila = pd.Timestamp.now(tz=LOCAL_TZ).floor("h")
    start_manila = now_manila - pd.Timedelta(days=lookback_days)
    start_iso = start_manila.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    end_iso = now_manila.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")

    om_url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={ORTIGAS_LAT}&longitude={ORTIGAS_LON}"
        f"&hourly=temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m"
        f"&past_days={min(lookback_days, 14)}&forecast_days=4"
        f"&timezone=Asia%2FManila"
    )
    om_json = _http_get_json(om_url)
    hourly_om = om_json.get("hourly", {})
    weather_df = pd.DataFrame({
        "issue_ts": parse_manila_ts(pd.Series(hourly_om.get("time", []))),
        "temp_c": pd.to_numeric(hourly_om.get("temperature_2m", []), errors="coerce"),
        "rh_pct": pd.to_numeric(hourly_om.get("relative_humidity_2m", []), errors="coerce"),
        "precip_mm": pd.to_numeric(hourly_om.get("precipitation", []), errors="coerce"),
        "wind_kmh": pd.to_numeric(hourly_om.get("wind_speed_10m", []), errors="coerce"),
    }).dropna(subset=["issue_ts"]).drop_duplicates("issue_ts", keep="last")

    headers = {"User-Agent": "AQI-Watch-Ortigas/1.0"}
    key = (openaq_api_key or default_openaq_key()).strip()
    if not key:
        raise ValueError("No OpenAQ API key: set OPENAQ_API_KEY in the environment, .streamlit/secrets.toml or notebooks/.env.")
    if key:
        headers["X-API-Key"] = key

    pm25_sensor_id: int | None = ORTIGAS_PM25_SENSOR_ID
    if pm25_sensor_id is None:
        loc_json = _http_get_json(f"https://api.openaq.org/v3/locations/{ORTIGAS_LOCATION_ID}", headers=headers)
        results = loc_json.get("results") or []
        sensors = results[0].get("sensors", []) if results else []
        for s in sensors:
            param = s.get("parameter") or {}
            if str(param.get("name", "")).lower() in ("pm25", "pm2.5"):
                pm25_sensor_id = s.get("id")
                break
        if pm25_sensor_id is None:
            raise ValueError(f"No PM2.5 sensor found on OpenAQ location #{ORTIGAS_LOCATION_ID}.")

    meas_url = (
        f"https://api.openaq.org/v3/sensors/{pm25_sensor_id}/hours"
        f"?datetime_from={start_iso}&datetime_to={end_iso}&limit=1000"
    )
    meas_json = _http_get_json(meas_url, headers=headers)
    rows = []
    for item in meas_json.get("results") or []:
        period = item.get("period") or {}
        dt_from = (period.get("datetimeFrom") or {}).get("utc") or (period.get("datetimeTo") or {}).get("utc")
        val = item.get("value")
        if dt_from is not None and val is not None:
            rows.append({"dt_utc": dt_from, "pm25_raw": float(val)})
    if not rows:
        raise ValueError("OpenAQ returned zero hourly PM2.5 records for the requested window.")

    pm_df = pd.DataFrame(rows)
    pm_df["issue_ts"] = parse_manila_ts(pm_df["dt_utc"]).dt.floor("h")
    pm_df = pm_df.groupby("issue_ts", as_index=False)["pm25_raw"].mean()

    grid = pd.DataFrame({"issue_ts": pd.date_range(start_manila, now_manila, freq="h", tz=LOCAL_TZ)})
    hourly_pm = grid.merge(pm_df, on="issue_ts", how="left")
    replay_df, ready_df, warn_df = _compute_live_forecasts_from_series(hourly_pm, weather_df)
    return {
        "replay_df": replay_df,
        "ready_df": ready_df,
        "alerts_df": warn_df,
        "fetched_at": pd.Timestamp.now(tz=LOCAL_TZ).strftime("%Y-%m-%d %H:%M %Z"),
        "sensor_id": pm25_sensor_id,
        "valid_hours": int(hourly_pm["pm25_raw"].notna().sum()),
        "total_hours": int(len(hourly_pm)),
    }


def render_user_guide_section() -> None:
    """In-app User Guide and DENR-EMB advisory interpretation rules."""
    st.markdown("### How to Use AQI Watch")
    st.markdown(
        "\n".join([
            "1. **Choose a Data Source** in the sidebar: *Local folder* for exported notebook CSVs, *Upload files* for manual CSV uploads, or *Live refresh (OpenAQ + Open-Meteo)* to pull recent hourly PM2.5 readings for Ortigas (#3015285) alongside Open-Meteo weather forecasts (cached hourly, `ttl=3600`).",
            "2. **Switch Layer and Horizon** using the sidebar or the inline bar above the KPI cards: *Predicted Risk* shows 24-, 48-, or 72-hour DENR risk categories with optional early-warning overlays, while *Recorded + Forecast PM2.5* plots the trailing 24-hour mean PM2.5 concentration, with dashed squares for the latest 24-72 hour forecast.",
            "3. **Inspect Any Day** by clicking a colored square on the yearly heatmap (or using `< Prev`, `Today` / `Latest day`, `Next >`, or *Or pick a custom date*). Hover tooltips show share-of-day percentages by default; toggle *Show technical evaluation details* in the sidebar for raw counts, decimal warning scores, and thresholds.",
            "4. **Filter Role Guidance** inside the Day Inspector between *All*, *Residents*, *Schools*, and *Local Government*.",
        ])
    )
    st.markdown("### Reading Warnings Alongside Official DENR-EMB Advisories")
    st.markdown(
        "\n".join([
            "- **Share of day, not rain-style probability:** A label like `Good 75% · Fair 25%` means 75% of valid hours that day fell in *Good* (0 to 25 ug/m3) and 25% in *Fair* (25.1 to 35 ug/m3).",
            "- **Early warning threshold (`>= 0.05`):** Early-warning flags use a sensitive threshold to surface rare spikes above 35 ug/m3 earlier. Treat them as precautionary watch cues rather than confirmed hazard alerts.",
            "- **Single low-cost station limits:** Readings come from OpenAQ location #3015285 (Clarity sensor), which showed a mean bias of `-11.8 ug/m3` (*r* = 0.61) against the US Embassy Manila reference monitor and applies only to the Ortigas area. **Always verify elevated alerts against official DENR-EMB bulletins** before canceling classes or issuing public notices.",
        ])
    )


# ---------------------------------------------------------------------------
# Hourly alignment and daily aggregation
# ---------------------------------------------------------------------------


def build_hourly_view(
    replay_df: pd.DataFrame | None,
    ready_df: pd.DataFrame | None,
    alerts_df: pd.DataFrame | None,
    horizon: int,
    date_basis: str,
    period_filter: str,
) -> pd.DataFrame:
    lr_col = f"Logistic Regression {horizon}h"
    target_col = f"target_{horizon}h"

    frames_present = []
    if ready_df is not None:
        sub_ready = ready_df.copy()
        if period_filter == "Test only":
            sub_ready = sub_ready[sub_ready["split"] == "test"]
        elif period_filter == "Training / Validation":
            sub_ready = sub_ready[sub_ready["split"] == "train"]
        frames_present.append(
            sub_ready[
                ["issue_ts", "split", "pm25_24h", "risk_class", target_col, "pm25_interpolated"]
            ].rename(columns={target_col: "actual_class"})
        )

    if replay_df is not None and period_filter in ("All available", "Test only"):
        base_lr = replay_df[["issue_ts", lr_col]].rename(columns={lr_col: "pred_class"})
        if period_filter == "Test only" and ready_df is not None:
            test_ts = set(ready_df.loc[ready_df["split"] == "test", "issue_ts"])
            base_lr = base_lr[base_lr["issue_ts"].isin(test_ts)]
        elif period_filter == "Training / Validation" and ready_df is not None:
            train_ts = set(ready_df.loc[ready_df["split"] == "train", "issue_ts"])
            base_lr = base_lr[base_lr["issue_ts"].isin(train_ts)]
        frames_present.append(base_lr)

    if alerts_df is not None:
        sub_alert = alerts_df[alerts_df["horizon"] == horizon].copy()
        if "period" in sub_alert.columns:
            p_low = sub_alert["period"].astype(str).str.lower()
            has_split_labels = p_low.isin(["test", "train", "validation", "validation 1", "validation 2", "val"]).any()
            if has_split_labels:
                if period_filter == "Test only":
                    sub_alert = sub_alert[p_low == "test"]
                elif period_filter == "Training / Validation":
                    sub_alert = sub_alert[p_low != "test"]
            elif ready_df is not None:
                if period_filter == "Test only":
                    keep_ts = set(ready_df.loc[ready_df["split"] == "test", "issue_ts"])
                    sub_alert = sub_alert[sub_alert["issue_ts"].isin(keep_ts)]
                elif period_filter == "Training / Validation":
                    keep_ts = set(ready_df.loc[ready_df["split"] == "train", "issue_ts"])
                    sub_alert = sub_alert[sub_alert["issue_ts"].isin(keep_ts)]
        alert_keep = [
            c for c in (["issue_ts", "early_warning", "unhealthy_score", "threshold", "warning_source"] + VOTER_COLS)
            if c in sub_alert.columns
        ]
        frames_present.append(sub_alert[alert_keep].drop_duplicates("issue_ts", keep="last"))

    if not frames_present:
        return pd.DataFrame()

    merged = frames_present[0]
    for extra in frames_present[1:]:
        merged = merged.merge(extra, on="issue_ts", how="outer")

    for col in ("pred_class", "actual_class", "risk_class"):
        if col not in merged.columns:
            merged[col] = pd.NA
    if "pm25_24h" not in merged.columns:
        merged["pm25_24h"] = np.nan
    if "pm25_interpolated" not in merged.columns:
        merged["pm25_interpolated"] = 0

    merged = merged.sort_values("issue_ts").reset_index(drop=True)
    merged["target_ts"] = merged["issue_ts"] + pd.to_timedelta(horizon, unit="h")
    anchor_col = "target_ts" if date_basis == "Target date" else "issue_ts"
    merged["cal_date"] = merged[anchor_col].dt.date

    merged["pred_code"] = merged["pred_class"].map(CLASS_TO_CODE)
    merged["actual_code"] = merged["actual_class"].map(CLASS_TO_CODE)

    if "early_warning" in merged.columns:
        has_ew = merged["early_warning"].notna()
        merged["warning_flag"] = merged["early_warning"].where(has_ew, np.nan).astype(float)
    else:
        merged["warning_flag"] = np.nan
    if "unhealthy_score" not in merged.columns:
        merged["unhealthy_score"] = np.nan
    if "threshold" not in merged.columns:
        merged["threshold"] = np.nan
    if all(v in merged.columns for v in VOTER_COLS):
        merged["vote_sum"] = merged[VOTER_COLS].sum(axis=1, min_count=1).astype(float)
    else:
        merged["vote_sum"] = np.nan

    return merged


def _pick_daily_code(values: pd.Series, rule: str) -> float:
    clean = values.dropna().astype(int)
    if clean.empty:
        return np.nan
    if rule == "Worst hour (peak risk)":
        return float(clean.max())
    counts = clean.value_counts()
    top_count = counts.max()
    return float(counts[counts == top_count].index.max())


def _format_share_pct(good: int, fair: int, unh: int) -> str:
    """Format hourly counts as rounded class-first percentages summing to 100%."""
    total = good + fair + unh
    if total <= 0:
        return ""
    raw = [
        ("Good", good * 100.0 / total),
        ("Fair", fair * 100.0 / total),
        ("Unhealthy+", unh * 100.0 / total),
    ]
    present = [(lbl, val) for lbl, val in raw if val > 0]
    floored = [(lbl, int(val), val - int(val)) for lbl, val in present]
    rem = 100 - sum(v for _, v, _ in floored)
    order = sorted(range(len(floored)), key=lambda i: floored[i][2], reverse=True)
    counts = {lbl: v for lbl, v, _ in floored}
    for i in order[:rem]:
        counts[floored[i][0]] += 1
    return " &middot; ".join(f"{lbl} {counts[lbl]}%" for lbl, _ in present)


def aggregate_daily(hourly_df: pd.DataFrame, layer: str, agg_rule: str) -> pd.DataFrame:
    rows = []
    has_warnings = hourly_df["warning_flag"].notna().any()
    has_scores = "unhealthy_score" in hourly_df.columns and hourly_df["unhealthy_score"].notna().any()
    has_pm25 = hourly_df["pm25_24h"].notna().any()
    today_manila = pd.Timestamp.now(tz=LOCAL_TZ).date()

    for day, grp in hourly_df.groupby("cal_date", sort=True):
        n_hours = len(grp)
        pred_code = _pick_daily_code(grp["pred_code"], agg_rule)
        actual_code = _pick_daily_code(grp["actual_code"], agg_rule)

        pred_good = int((grp["pred_code"] == 0).sum())
        pred_fair = int((grp["pred_code"] == 1).sum())
        pred_unh = int((grp["pred_code"] == 2).sum())
        act_good = int((grp["actual_code"] == 0).sum())
        act_fair = int((grp["actual_code"] == 1).sum())
        act_unh = int((grp["actual_code"] == 2).sum())

        warn_hours = int((grp["warning_flag"] == 1).sum()) if has_warnings else 0
        score_vals = grp["unhealthy_score"].dropna() if has_scores else pd.Series(dtype=float)
        score_mean = float(score_vals.mean()) if not score_vals.empty else np.nan
        score_max = float(score_vals.max()) if not score_vals.empty else np.nan
        thr_vals = grp["threshold"].dropna() if "threshold" in grp.columns else pd.Series(dtype=float)
        warn_thr = float(thr_vals.iloc[0]) if not thr_vals.empty else np.nan
        pm_mean = float(grp["pm25_24h"].mean()) if has_pm25 and grp["pm25_24h"].notna().any() else np.nan
        pm_max = float(grp["pm25_24h"].max()) if has_pm25 and grp["pm25_24h"].notna().any() else np.nan

        if layer == "Daily Mean PM2.5 (ug/m3)":
            metric_val = pm_mean
            label = _pm25_to_class(metric_val) if pd.notna(metric_val) else "No data"
            z_val = (CLASS_TO_CODE[label] + 1) if label != "No data" else 0
        elif layer == "Logistic Regression (3-class)":
            metric_val = np.nan
            z_val = int(pred_code) + 1 if pd.notna(pred_code) else 0
            label = CODE_TO_CLASS[int(pred_code)] if pd.notna(pred_code) else "No data"
        elif layer == "Combined (LR + 24h warning)":
            metric_val = np.nan
            if warn_hours > 0 and (pd.isna(pred_code) or int(pred_code) < 2):
                z_val = 4
                label = "Early warning"
            elif pd.notna(pred_code):
                z_val = int(pred_code) + 1
                label = CODE_TO_CLASS[int(pred_code)]
            else:
                z_val = 0
                label = "No data"
        else:
            metric_val = np.nan
            if grp["warning_flag"].notna().any():
                z_val = 2 if warn_hours > 0 else 1
                label = "Warning flagged" if warn_hours > 0 else "No warning"
            else:
                z_val = 0
                label = "No data"

        cov_pct = min(100, round(n_hours / 24.0 * 100))
        warn_scored = int(grp["warning_flag"].notna().sum()) if has_warnings else 0
        warn_pct = round(warn_hours / warn_scored * 100) if warn_scored > 0 else 0

        pred_prefix = "" if day < today_manila else "Forecast "
        pred_share = _format_share_pct(pred_good, pred_fair, pred_unh)
        pred_single = (pred_good > 0) + (pred_fair > 0) + (pred_unh > 0) == 1

        tip_status = label
        pub_lines = []
        if pd.notna(pm_mean):
            pub_lines.append(f"PM2.5: <b>{pm_mean:.1f}</b> avg &middot; <b>{pm_max:.1f}</b> peak ug/m3")

        if layer == "Daily Mean PM2.5 (ug/m3)":
            valid_vals = grp["pm25_24h"].dropna()
            if not valid_vals.empty:
                dg = int((valid_vals <= 25.0).sum())
                df_c = int(((valid_vals > 25.0) & (valid_vals <= 35.0)).sum())
                du = int((valid_vals > 35.0).sum())
                act_share = _format_share_pct(dg, df_c, du)
                if (dg > 0) + (df_c > 0) + (du > 0) == 1:
                    tip_status = f"Actual {act_share}"
                else:
                    tip_status = f"Actual {label}"
                    pub_lines.append(f"Actual: {act_share}")
            if pred_share:
                pub_lines.append(f"{pred_prefix.strip()}: {pred_share}" if pred_prefix else pred_share)
        elif layer == "24h warning ensemble":
            if warn_scored > 0:
                tip_status = f"{pred_prefix}Warning {warn_pct}%" if warn_hours > 0 else f"{pred_prefix}Clear 100%"
        else:
            if layer == "Combined (LR + 24h warning)" and warn_hours > 0 and (pd.isna(pred_code) or int(pred_code) < 2):
                tip_status = f"{pred_prefix}Warning {warn_pct}%"
                if pred_share:
                    pub_lines.append(f"{pred_prefix.strip()}: {pred_share}" if pred_prefix else pred_share)
            elif pred_single and pred_share:
                tip_status = f"{pred_prefix}{pred_share}"
            else:
                tip_status = f"{pred_prefix}{label}"
                if pred_share:
                    pub_lines.append(f"{pred_prefix.strip()}: {pred_share}" if pred_prefix else pred_share)
                if layer == "Combined (LR + 24h warning)" and warn_hours > 0:
                    pub_lines.append(f"Early warning: <b>{warn_pct}%</b> of day")

        if pd.notna(score_max):
            pub_lines.append(f"Unhealthy score: <b>{score_max * 100:.1f}%</b> peak ({score_mean * 100:.1f}% avg)")

        if n_hours < 24:
            pub_lines.append(f"Data coverage: {cov_pct}% of day")

        short_note = SHORT_TIPS.get(label, "")
        pub_html = "".join(f'<div class="hm-tip-line">{ln}</div>' for ln in pub_lines)
        if short_note:
            pub_html += f'<div class="hm-tip-note">{html.escape(short_note)}</div>'

        eval_lines = [f"Coverage: {n_hours}/24h ({cov_pct}%)"]
        if pred_good + pred_fair + pred_unh > 0:
            eval_lines.append(f"LR: {pred_good}h Good &middot; {pred_fair}h Fair &middot; {pred_unh}h Unhealthy+")
        if act_good + act_fair + act_unh > 0:
            eval_lines.append(f"Actual: {act_good}h Good &middot; {act_fair}h Fair &middot; {act_unh}h Unhealthy+")
        if warn_scored > 0:
            thr_txt = f" (&ge;{warn_thr:g})" if pd.notna(warn_thr) else " (&ge;2/3)"
            eval_lines.append(f"Early warnings{thr_txt}: <b>{warn_hours}h</b> ({warn_pct}%)")
        if pd.notna(score_max):
            eval_lines.append(f"Raw score: <b>{score_max:.3f}</b> peak &middot; {score_mean:.3f} avg")

        eval_html = (
            '<div class="hm-tip-sep">'
            '<div class="hm-tip-kicker">Evaluation details</div>'
            + "".join(f'<div class="hm-tip-line">{ln}</div>' for ln in eval_lines)
            + "</div>"
        )

        rows.append({
            "cal_date": day,
            "z": z_val,
            "metric_val": metric_val,
            "label": label,
            "n_hours": n_hours,
            "cov_pct": cov_pct,
            "pred_good": pred_good,
            "pred_fair": pred_fair,
            "pred_unh": pred_unh,
            "act_unh": act_unh,
            "warn_hours": warn_hours,
            "warn_pct": warn_pct,
            "score_mean": score_mean,
            "score_max": score_max,
            "pm_mean": pm_mean,
            "pm_max": pm_max,
            "tip_date": day.strftime("%a, %b %d, %Y"),
            "tip_status": tip_status,
            "tip_public": pub_html,
            "tip_eval": eval_html,
        })

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Visual component renderers
# ---------------------------------------------------------------------------


def render_kpis(cards: list[tuple[str, str, str]]) -> None:
    blocks = [
        f'<div class="kpi-card">'
        f'<div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(value)}</div>'
        f'<div class="kpi-sub">{html.escape(sub)}</div>'
        f'</div>'
        for label, value, sub in cards
    ]
    _html_block(f'<div class="kpi-grid">{"".join(blocks)}</div>')


def _qp_get(key: str, default: str = "") -> str:
    """Safely read a single query parameter string across Streamlit versions."""
    try:
        val = st.query_params.get(key, default)
        if isinstance(val, list):
            return str(val[0]) if val else default
        return str(val) if val is not None else default
    except Exception:
        return default


def _qp_set_day(day_obj: date) -> None:
    """Persist the selected day in session_state and URL query params."""
    iso = day_obj.isoformat()
    st.session_state.selected_day = day_obj
    st.session_state._last_qp_day = iso
    try:
        st.query_params["day"] = iso
    except Exception:
        pass


def render_yearly_heatmap_card(
    daily_lookup: dict[date, dict[str, Any]],
    years: list[int],
    layer: str,
    palette_name: str,
    horizon: int,
    theme: dict[str, str],
    show_eval: bool = False,
    selected_day: date | None = None,
    link_params: dict[str, str] | None = None,
) -> None:
    """Render stacked Mon-Sun yearly strip heatmaps with side-by-side legend."""
    is_continuous = layer == "Daily Mean PM2.5 (ug/m3)"
    year_span = f"{years[0]}" if len(years) == 1 else f"{years[0]}-{years[-1]}"
    empty_hex = theme["empty_cell"]

    if is_continuous:
        title_txt = f"AQI Watch: Ortigas Station Daily Mean PM2.5 Heatmap ({year_span})"
        sub_txt = (
            "Daily mean of trailing 24-hour PM2.5 &middot; "
            "Ortigas, Mandaluyong City &middot; DENR DAO No. 2020-14 Breakpoints"
        )
        stops = CONTINUOUS_STOPS[palette_name]
        lo, hi = stops[0][0], stops[-1][0]
        ticks = [
            (0.0, "0<br>(Good)"),
            (15.0, "15"),
            (25.0, "25<br>(Fair)"),
            (35.0, "35<br>(Unhealthy)"),
            (55.0, "50+ ug/m3"),
        ]
        tick_html = "".join(
            f'<span class="cbar-tick" style="left:{(v - lo) / (hi - lo) * 100:.1f}%;">{lbl}</span>'
            for v, lbl in ticks
        )
        legend_html = (
            f'<div class="cbar-wrap">'
            f'<div class="cbar-title">Daily Mean PM2.5 (ug/m3)</div>'
            f'<div class="cbar-track" style="background:{css_gradient_for(palette_name)};"></div>'
            f'<div class="cbar-ticks">{tick_html}</div>'
            f'</div>'
            f'<div class="dleg-wrap">Forecast:'
            + "".join(
                f'<span class="dleg-item"><span class="dleg-swatch hm-swatch-forecast" style="background:{bg};"></span>'
                f'{html.escape(lbl.split(" (")[0])}</span>'
                for z, (lbl, bg, _) in sorted(active_discrete_palette("Logistic Regression (3-class)", palette_name, theme).items())
                if z
            )
            + '</div>'
        )
    else:
        title_txt = f"AQI Watch: Ortigas Station Predicted Risk Heatmap ({year_span})"
        if layer == "24h warning ensemble":
            sub_txt = (
                f"{horizon}-hour early warning layer &middot; "
                f"Ortigas, Mandaluyong City &middot; Flagged when unhealthy score meets threshold"
            )
        else:
            sub_txt = (
                f"{horizon}-hour forecast horizon &middot; "
                f"Ortigas, Mandaluyong City &middot; DENR DAO No. 2020-14 Classes"
            )
        dpal = active_discrete_palette(layer, palette_name, theme)
        items = "".join(
            f'<span class="dleg-item">'
            f'<span class="dleg-swatch" style="background:{bg};"></span>'
            f'{html.escape(lbl)}</span>'
            for _, (lbl, bg, _) in sorted(dpal.items())
        )
        legend_html = f'<div class="dleg-wrap">{items}</div>'

    year_blocks: list[str] = []
    dpal_lookup = None if is_continuous else active_discrete_palette(layer, palette_name, theme)
    forecast_pal = active_discrete_palette("Logistic Regression (3-class)", palette_name, theme)

    for yr in years:
        jan1 = date(yr, 1, 1)
        dec31 = date(yr, 12, 31)
        grid_start = jan1 - timedelta(days=jan1.weekday())
        grid_end = dec31 + timedelta(days=(6 - dec31.weekday()))
        n_weeks = ((grid_end - grid_start).days + 1) // 7
        col_template = f"48px repeat({n_weeks}, minmax(11px, 1fr))"

        month_col: dict[int, str] = {}
        for m in range(1, 13):
            first_d = date(yr, m, 1)
            w_idx = (first_d - grid_start).days // 7
            month_col.setdefault(w_idx, calendar.month_abbr[m])

        month_cells = [f'<div class="hm-year-label">{yr}</div>']
        for w in range(n_weeks):
            month_cells.append(f'<div class="hm-month-label">{month_col.get(w, "")}</div>')
        month_row = (
            f'<div class="hm-month-row" style="grid-template-columns:{col_template};">'
            f'{"".join(month_cells)}</div>'
        )

        day_rows = []
        for dow in range(7):
            row_cells = [f'<div class="hm-dow-label">{WEEKDAY_LABELS[dow]}</div>']
            for w in range(n_weeks):
                cur = grid_start + timedelta(days=w * 7 + dow)
                if cur.year != yr:
                    row_cells.append('<div class="hm-cell-pad"></div>')
                    continue

                pos_cls = []
                if dow <= 2:
                    pos_cls.append("tip-b")
                if w < 10:
                    pos_cls.append("tip-l")
                elif w > n_weeks - 11:
                    pos_cls.append("tip-r")
                cls_str = f" {' '.join(pos_cls)}" if pos_cls else ""
                sel_cls = " hm-cell-selected" if (selected_day is not None and cur == selected_day) else ""

                info = daily_lookup.get(cur)
                if info is not None and info.get("is_forecast"):
                    bg = forecast_pal[int(info["z"])][1]
                    row_cells.append(
                        f'<div class="hm-cell hm-cell-forecast">'
                        f'<div class="hm-box" style="background:{bg};"></div>'
                        f'<div class="hm-tip{cls_str}">'
                        f'<div class="hm-tip-date">{html.escape(info["tip_date"])}</div>'
                        f'<div class="hm-tip-status"><span class="hm-tip-dot" style="background:{bg};"></span>{info["tip_status"]}</div>'
                        f'{info["tip_public"]}'
                        f'</div></div>'
                    )
                elif info is None:
                    d_str = html.escape(cur.strftime("%a, %b %d, %Y"))
                    row_cells.append(
                        f'<div class="hm-cell hm-cell-empty{sel_cls}">'
                        f'<div class="hm-box" style="background:{empty_hex};"></div>'
                        f'<div class="hm-tip{cls_str}">'
                        f'<div class="hm-tip-date">{d_str}</div>'
                        f'<div class="hm-tip-line">No data available</div>'
                        f'</div></div>'
                    )
                else:
                    if is_continuous:
                        bg = value_to_hex(info["metric_val"], palette_name, empty_hex)
                    else:
                        bg = dpal_lookup[int(info["z"])][1]  # type: ignore[index]
                    qp = dict(link_params) if link_params else {}
                    qp["day"] = cur.isoformat()
                    day_href = f"?{urlencode(qp)}#day-inspector"
                    aria_lbl = html.escape(f"Inspect {info['tip_date']}")
                    click_hint = (
                        '<div class="hm-tip-click">Currently inspecting</div>'
                        if (selected_day is not None and cur == selected_day)
                        else '<div class="hm-tip-click">Click square to inspect day</div>'
                    )
                    row_cells.append(
                        f'<div class="hm-cell hm-cell-valid{sel_cls}">'
                        f'<a class="hm-link" href="{html.escape(day_href)}" target="_self" aria-label="{aria_lbl}">'
                        f'<div class="hm-box" style="background:{bg};"></div>'
                        f'</a>'
                        f'<div class="hm-tip{cls_str}">'
                        f'<div class="hm-tip-date">{html.escape(info["tip_date"])}</div>'
                        f'<div class="hm-tip-status">'
                        f'<span class="hm-tip-dot" style="background:{bg};"></span>'
                        f'{info["tip_status"]}'
                        f'</div>'
                        f'{info["tip_public"]}'
                        f'{info["tip_eval"] if show_eval else ""}'
                        f'{click_hint}'
                        f'</div></div>'
                    )
            day_rows.append(
                f'<div class="hm-day-row" style="grid-template-columns:{col_template};">'
                f'{"".join(row_cells)}</div>'
            )

        year_blocks.append(f'<div class="hm-year-block">{month_row}{"".join(day_rows)}</div>')

    sel_note = (
        f" The glowing outline highlights the inspected day ({selected_day.strftime('%b %d, %Y')})."
        if selected_day is not None
        else ""
    )
    foot = (
        f"Note: Neutral squares indicate missing observations, gap hours, or dates outside the selected period. Hover any square for details, or click a day to open it in the Day Inspector.{sel_note}"
        + (" Dashed squares are the latest 24/48/72-hour forecast for days not yet recorded." if is_continuous else "")
    )

    _html_block(
        f"""
        <div id="calendar-top" class="hm-card">
            <div class="hm-header">
                <h2 class="hm-title">{title_txt}</h2>
                <div class="hm-subrow">
                    <div class="hm-subtitle">{sub_txt}</div>
                    {legend_html}
                </div>
            </div>
            <div class="hm-scroll">{"".join(year_blocks)}</div>
            <div class="hm-footnote">{foot}</div>
        </div>
        """
    )


def build_monthly_mix_chart(
    vis_daily: pd.DataFrame, layer: str, palette_name: str, theme: dict[str, str]
) -> go.Figure | None:
    """Build an interactive stacked bar chart showing monthly % breakdown of risk days."""
    if vis_daily.empty:
        return None
    df = vis_daily.copy()
    df["ym"] = df["cal_date"].map(lambda d: d.strftime("%Y-%m"))
    df["ym_lbl"] = df["cal_date"].map(lambda d: d.strftime("%b '%y"))

    dpal = active_discrete_palette(layer, palette_name, theme)
    order_df = df[["ym", "ym_lbl"]].drop_duplicates().sort_values("ym")
    x_labels = order_df["ym_lbl"].tolist()
    ym_keys = order_df["ym"].tolist()
    totals = df.groupby("ym").size().reindex(ym_keys, fill_value=1)

    fig = go.Figure()
    if layer == "24h warning ensemble":
        series_defs = [
            (1, "No warning", dpal[1][1]),
            (2, "Warning flagged", dpal[2][1]),
        ]
    else:
        series_defs = [
            (1, "Good", dpal[1][1]),
            (2, "Fair", dpal[2][1]),
            (3, "Unhealthy+", dpal[3][1]),
        ]
        if 4 in dpal and (df["z"] == 4).any():
            series_defs.append((4, "Early warning", dpal[4][1]))

    for code, name, color in series_defs:
        counts = df[df["z"] == code].groupby("ym").size().reindex(ym_keys, fill_value=0)
        pcts = (counts / totals * 100.0).round(1)
        fig.add_trace(
            go.Bar(
                x=x_labels,
                y=pcts,
                name=name,
                marker_color=color,
                customdata=counts,
                hovertemplate=f"<b>%{{x}}</b><br>{name}: %{{y:.1f}}% (%{{customdata}} days)<extra></extra>",
            )
        )

    fig.update_layout(
        barmode="stack",
        height=210,
        margin=dict(l=12, r=12, t=26, b=12),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(showgrid=False, title=None, tickfont=dict(size=10.5, color=theme["text_muted"])),
        yaxis=dict(
            range=[0, 100],
            ticksuffix="%",
            gridcolor=theme["plot_grid"],
            tickfont=dict(size=10.5, color=theme["text_muted"]),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            font=dict(size=11, color=theme["text_primary"]),
        ),
        hoverlabel=dict(bgcolor=theme["tip_bg"], font_color="#FFFFFF", bordercolor=theme["tip_border"]),
    )
    return fig


def render_horizon_outlook(
    replay_df: pd.DataFrame | None,
    ready_df: pd.DataFrame | None,
    alerts_df: pd.DataFrame | None,
    selected_day: date,
    date_basis: str,
    period_filter: str,
    layer_key: str,
    agg_rule: str,
    palette_name: str,
    theme: dict[str, str],
) -> None:
    is_live = st.session_state.get("_active_src_mode") == "live"
    eff_basis = "Issue date" if is_live else date_basis
    cards_html = []
    for h in HORIZONS:
        has_h_warn = alerts_df is not None and bool((alerts_df["horizon"] == h).any())
        if layer_key == "Daily Mean PM2.5 (ug/m3)":
            h_layer = (
                "Combined (LR + 24h warning)"
                if (has_h_warn and replay_df is not None)
                else ("Logistic Regression (3-class)" if replay_df is not None else "24h warning ensemble")
            )
        elif layer_key == "Combined (LR + 24h warning)" and not has_h_warn:
            h_layer = "Logistic Regression (3-class)"
        else:
            h_layer = layer_key

        hdf = build_hourly_view(replay_df, ready_df, alerts_df, h, eff_basis, period_filter)
        dpal = active_discrete_palette(h_layer, palette_name, theme)
        target_day = selected_day + timedelta(hours=h)
        h_heading = (
            f"{h}-Hour Prediction ({target_day.strftime('%b %d')})"
            if is_live
            else f"{h}-Hour Horizon"
        )
        if hdf.empty:
            code, label, sub = 0, "No data", "No records"
        else:
            sub_day = hdf[hdf["cal_date"] == selected_day]
            if sub_day.empty:
                code, label, sub = 0, "No data", "No forecast for this date"
            else:
                row = aggregate_daily(sub_day, h_layer, agg_rule).iloc[0]
                code = int(row["z"])
                label = row["label"]
                cov = min(100, round(row["n_hours"] / 24.0 * 100))
                sub = f"{cov}% day coverage"
                if pd.notna(row.get("score_max", np.nan)):
                    sub += f" · Peak {row['score_max'] * 100:.1f}%"
                if row["warn_hours"] > 0:
                    sub += f" · {row['warn_pct']}% warning"
        _, bg, fg = dpal[code]
        cards_html.append(
            f'<div class="outlook-card" style="background:{bg};color:{fg};">'
            f'<div class="outlook-h">{html.escape(h_heading)}</div>'
            f'<div class="outlook-status">{html.escape(label)}</div>'
            f'<div class="outlook-sub">{html.escape(sub)}</div>'
            f'</div>'
        )
    _html_block(f'<div class="outlook-grid">{"".join(cards_html)}</div>')


def render_advisories(status_label: str, audience_filter: str = "All") -> None:
    guide = ADVISORIES.get(status_label, ADVISORIES["No data"])
    roles = [
        ("Residents", STEEL),
        ("Schools", ELECTRIC),
        ("Local Government", CYAN_GLOW),
    ]
    if audience_filter != "All":
        roles = [r for r in roles if r[0] == audience_filter]
    cards = [
        f'<div class="adv-card" style="border-top-color:{border_hex};">'
        f'<div class="adv-role">{role}</div>'
        f'<div class="adv-body">{html.escape(guide[role])}</div>'
        f'</div>'
        for role, border_hex in roles
    ]
    _html_block(f'<div class="adv-grid">{"".join(cards)}</div>')


def render_hourly_capsules(
    day_df: pd.DataFrame,
    date_basis: str,
    layer: str,
    palette_name: str,
    theme: dict[str, str],
    show_eval: bool = False,
) -> None:
    is_continuous = layer == "Daily Mean PM2.5 (ug/m3)"
    dpal = None if is_continuous else active_discrete_palette(layer, palette_name, theme)
    ts_col = "target_ts" if date_basis == "Target date" else "issue_ts"
    by_hour = {int(row[ts_col].hour): row for _, row in day_df.iterrows()}

    cells = []
    for hr in range(24):
        row = by_hour.get(hr)
        if row is None:
            bg, fg = theme["empty_cell"], theme["empty_text"]
            parts = ["No data"]
        else:
            if is_continuous:
                bg = value_to_hex(row["pm25_24h"], palette_name, theme["empty_cell"])
                fg = contrast_text(bg)
                hr_status = _pm25_to_class(row["pm25_24h"]) if pd.notna(row["pm25_24h"]) else "No data"
            else:
                if layer == "Logistic Regression (3-class)":
                    code = int(row["pred_code"]) + 1 if pd.notna(row["pred_code"]) else 0
                elif layer == "Combined (LR + 24h warning)":
                    if row["warning_flag"] == 1 and (pd.isna(row["pred_code"]) or int(row["pred_code"]) < 2):
                        code = 4
                    elif pd.notna(row["pred_code"]):
                        code = int(row["pred_code"]) + 1
                    else:
                        code = 0
                else:
                    code = (2 if row["warning_flag"] == 1 else 1) if pd.notna(row["warning_flag"]) else 0
                _, bg, fg = dpal[code]  # type: ignore[index]

                if layer == "24h warning ensemble":
                    hr_status = ("Warning flagged" if row["warning_flag"] == 1 else "No warning") if pd.notna(row["warning_flag"]) else "No data"
                elif layer == "Combined (LR + 24h warning)" and row["warning_flag"] == 1 and (pd.isna(row["pred_code"]) or int(row["pred_code"]) < 2):
                    hr_status = "Early warning"
                else:
                    hr_status = str(row["pred_class"]) if pd.notna(row["pred_class"]) else "No data"

            parts = [f"Status: {hr_status}"]
            if pd.notna(row["pm25_24h"]):
                parts.append(f"24h PM2.5: {row['pm25_24h']:.1f} ug/m3")
            if "unhealthy_score" in row.index and pd.notna(row["unhealthy_score"]):
                parts.append(f"Unhealthy score: {row['unhealthy_score'] * 100:.1f}%")
            if show_eval:
                parts.append(f"Issued: {row['issue_ts'].strftime('%Y-%m-%d %H:%M')}")
                parts.append(f"Target: {row['target_ts'].strftime('%Y-%m-%d %H:%M')}")
                if pd.notna(row["pred_class"]):
                    parts.append(f"LR: {row['pred_class']}")
                if pd.notna(row["actual_class"]):
                    parts.append(f"Actual: {row['actual_class']}")
                if "unhealthy_score" in row.index and pd.notna(row["unhealthy_score"]):
                    parts.append(f"Raw score: {row['unhealthy_score']:.4f}")
                if pd.notna(row["vote_sum"]):
                    parts.append(f"Votes: {int(row['vote_sum'])}/3")

        hr_12 = "12 AM" if hr == 0 else ("12 PM" if hr == 12 else (f"{hr} AM" if hr < 12 else f"{hr - 12} PM"))
        h_pos = " tip-l" if hr < 4 else (" tip-r" if hr > 19 else "")
        h_body = "".join(f'<div class="hm-tip-line">{html.escape(seg)}</div>' for seg in parts)
        cells.append(
            f'<div class="hour-cell">'
            f'<div class="hour-box" style="background:{bg};color:{fg};">{hr:02d}</div>'
            f'<div class="hm-tip{h_pos}">'
            f'<div class="hm-tip-date">{hr:02d}:00 ({hr_12})</div>'
            f'{h_body}'
            f'</div></div>'
        )
    _html_block(
        '<div class="hour-caption">24-Hour Breakdown (00 = 12:00 AM to 23 = 11:00 PM) &middot; Hover any hour for details</div>'
        f'<div class="hour-strip">{"".join(cells)}</div>'
    )


def build_pm25_trend(day_df: pd.DataFrame, date_basis: str, theme: dict[str, str]) -> go.Figure | None:
    if "pm25_24h" not in day_df.columns or day_df["pm25_24h"].isna().all():
        return None
    ts_col = "target_ts" if date_basis == "Target date" else "issue_ts"
    ordered = day_df.sort_values(ts_col)
    x_labels = ordered[ts_col].dt.strftime("%H:%M")
    y_vals = ordered["pm25_24h"]
    y_max = max(44.0, float(y_vals.max()) + 7.0)
    line_color = CYAN_GLOW if theme["name"] == "dark" else ELECTRIC
    marker_color = "#FFFFFF" if theme["name"] == "dark" else "#082047"

    fig = go.Figure()
    fig.add_hrect(y0=0, y1=25, fillcolor=theme["plot_band_good"], line_width=0)
    fig.add_hrect(y0=25, y1=35, fillcolor=theme["plot_band_fair"], line_width=0)
    fig.add_hrect(y0=35, y1=y_max, fillcolor=theme["plot_band_unh"], line_width=0)
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=y_vals,
            mode="lines+markers",
            line=dict(color=line_color, width=3, shape="spline"),
            marker=dict(size=6.5, color=marker_color, line=dict(color=line_color, width=1.8)),
            fill="tozeroy",
            fillcolor="rgba(56, 189, 248, 0.16)",
            hovertemplate="<b>%{x}</b><br>24h PM2.5: %{y:.2f} ug/m3<extra></extra>",
        )
    )
    fig.add_hline(
        y=25,
        line_dash="dot",
        line_color="#F5B041",
        annotation_text="Fair (25 ug/m3)",
        annotation_position="top left",
        annotation_font=dict(size=10.5, color="#F5B041"),
    )
    fig.add_hline(
        y=35,
        line_dash="dot",
        line_color="#EF4444",
        annotation_text="Unhealthy+ (35 ug/m3)",
        annotation_position="top left",
        annotation_font=dict(size=10.5, color="#EF4444"),
    )
    fig.update_layout(
        height=230,
        margin=dict(l=12, r=12, t=20, b=10),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        dragmode=False,
        xaxis=dict(showgrid=False, title=None, tickfont=dict(size=11, color=theme["text_muted"])),
        yaxis=dict(
            range=[0, y_max],
            gridcolor=theme["plot_grid"],
            title="ug/m3",
            title_font=dict(size=11, color=theme["text_muted"]),
            tickfont=dict(size=11, color=theme["text_muted"]),
        ),
        showlegend=False,
        hoverlabel=dict(bgcolor=theme["tip_bg"], font_color="#FFFFFF", bordercolor=theme["tip_border"]),
    )
    return fig


# ---------------------------------------------------------------------------
# Sidebar data source selector
# ---------------------------------------------------------------------------


def load_inputs_from_sidebar() -> tuple[
    pd.DataFrame | None, pd.DataFrame | None, pd.DataFrame | None
]:
    st.sidebar.header("Data Source")
    default_folder = discover_default_folder()
    has_local = (
        (Path(default_folder) / "evaluation" / "replay_forecasts.csv").exists()
        or (Path(default_folder) / "data" / "model_ready_hourly.csv").exists()
        or (Path(default_folder) / "warning" / "warning_forecasts.csv").exists()
    )
    mode_options = ["Local folder", "Upload files", "Live refresh (OpenAQ + Open-Meteo)"]
    qp_src = _qp_get("src", "")
    if qp_src == "upload":
        default_mode_idx = 1
    elif qp_src == "live":
        default_mode_idx = 2
    elif qp_src == "local":
        default_mode_idx = 0
    else:
        default_mode_idx = 0 if has_local else 1

    mode = st.sidebar.radio(
        "Load data from",
        mode_options,
        index=default_mode_idx,
    )
    st.session_state._active_src_mode = (
        "local" if mode == "Local folder" else ("live" if mode.startswith("Live") else "upload")
    )

    if mode == "Live refresh (OpenAQ + Open-Meteo)":
        api_key = st.sidebar.text_input(
            "OpenAQ v3 API key",
            value=default_openaq_key(),
            type="password",
            help="OpenAQ v3 requires an X-API-Key header for live sensor queries.",
        )
        lookback = st.sidebar.slider("Lookback window (days)", min_value=2, max_value=14, value=7)
        if st.sidebar.button("Refresh live data now", key="btn_refresh_live", **stretch_kwargs()):
            fetch_live_ortigas_snapshot.clear()
        try:
            snap = fetch_live_ortigas_snapshot(openaq_api_key=api_key, lookback_days=lookback)
            live_replay = snap["replay_df"]
            live_ready = snap["ready_df"]
            live_alerts = snap["alerts_df"]

            # Preserve past days from local exported CSVs when present alongside live readings
            hist_folder = Path(_qp_get("folder", "") or default_folder).expanduser()
            hist_ready_p = hist_folder / "data" / "model_ready_hourly.csv"
            hist_replay_p = hist_folder / "evaluation" / "replay_forecasts.csv"
            hist_warn_p = hist_folder / "warning" / "warning_forecasts.csv"
            if hist_ready_p.exists():
                try:
                    hist_ready = load_model_ready(hist_ready_p)
                    live_ready = (
                        pd.concat([hist_ready, live_ready], ignore_index=True)
                        .drop_duplicates("issue_ts", keep="last")
                        .sort_values("issue_ts")
                        .reset_index(drop=True)
                    )
                except Exception:
                    pass
            if hist_replay_p.exists():
                try:
                    hist_replay = load_replay_forecasts(hist_replay_p)
                    live_replay = (
                        pd.concat([hist_replay, live_replay], ignore_index=True)
                        .drop_duplicates("issue_ts", keep="last")
                        .sort_values("issue_ts")
                        .reset_index(drop=True)
                    )
                except Exception:
                    pass
            if hist_warn_p.exists():
                try:
                    hist_warn = load_warning_forecasts(hist_warn_p)
                    live_alerts = (
                        pd.concat([hist_warn, live_alerts], ignore_index=True)
                        .drop_duplicates(["issue_ts", "horizon"], keep="last")
                        .sort_values(["issue_ts", "horizon"])
                        .reset_index(drop=True)
                    )
                except Exception:
                    pass

            st.session_state._hero_badge = f"Live Feed · {snap['fetched_at']}"
            st.sidebar.caption(
                f"Fetched {snap['valid_hours']}/{snap['total_hours']} valid OpenAQ hours "
                f"(sensor #{snap['sensor_id']}) + Open-Meteo forecast (past days preserved)."
            )
            return live_replay, live_ready, live_alerts
        except Exception as exc:
            st.sidebar.error(f"Live refresh failed: {exc}. Falling back to Local folder if available.")
            mode = "Local folder"

    replay_df = ready_df = alerts_df = None
    replay_src = ready_src = alerts_src = None

    if mode == "Local folder":
        qp_folder = _qp_get("folder", "")
        folder_str = st.sidebar.text_input(
            "AQI_Watch folder path",
            value=qp_folder if qp_folder else default_folder,
            help="Folder containing data/, evaluation/, and warning/ subfolders.",
        )
        st.session_state._active_folder = folder_str
        folder = Path(folder_str).expanduser()
        if (folder / "evaluation" / "replay_forecasts.csv").exists():
            replay_src = folder / "evaluation" / "replay_forecasts.csv"
        if (folder / "data" / "model_ready_hourly.csv").exists():
            ready_src = folder / "data" / "model_ready_hourly.csv"
        if (folder / "warning" / "warning_forecasts.csv").exists():
            alerts_src = folder / "warning" / "warning_forecasts.csv"
            st.session_state._warn_filename = "warning_forecasts.csv"
        elif (folder / "ensemble_binary" / "alert_predictions.csv").exists():
            alerts_src = folder / "ensemble_binary" / "alert_predictions.csv"
            st.session_state._warn_filename = "alert_predictions.csv"
        else:
            st.session_state._warn_filename = "warning_forecasts.csv"
    else:
        replay_src = st.sidebar.file_uploader("evaluation/replay_forecasts.csv", type="csv")
        ready_src = st.sidebar.file_uploader("data/model_ready_hourly.csv (optional)", type="csv")
        alerts_src = st.sidebar.file_uploader("warning/warning_forecasts.csv (optional)", type="csv")
        st.session_state._warn_filename = getattr(alerts_src, "name", "warning_forecasts.csv") if alerts_src is not None else "warning_forecasts.csv"

    for label, src, loader, slot in [
        ("replay_forecasts.csv", replay_src, load_replay_forecasts, "replay"),
        ("model_ready_hourly.csv", ready_src, load_model_ready, "ready"),
        (st.session_state.get("_warn_filename", "warning_forecasts.csv"), alerts_src, load_warning_forecasts, "alerts"),
    ]:
        if src is None:
            continue
        try:
            loaded = loader(src)
            if slot == "replay":
                replay_df = loaded
            elif slot == "ready":
                ready_df = loaded
            else:
                alerts_df = loaded
        except Exception as exc:
            st.sidebar.error(f"Could not read {label}: {exc}")

    # Hours after the saved snapshot, written by app/refresh_forecast.py.
    latest_src = recorded_src = None
    if mode == "Local folder":
        latest_src = folder / "evaluation" / "latest_forecasts.csv"
        recorded_src = folder / "data" / "recorded_hourly.csv"
        try:
            if replay_df is not None and latest_src.exists():
                extra = load_replay_forecasts(latest_src)
                replay_df = pd.concat([replay_df, extra[extra["issue_ts"] > replay_df["issue_ts"].max()]], ignore_index=True)
            if ready_df is not None and recorded_src.exists():
                rec = read_csv_cached(recorded_src).copy()
                rec["issue_ts"] = parse_manila_ts(rec["datetime_local"])
                rec = rec[~rec["issue_ts"].isin(ready_df["issue_ts"])].assign(split="recorded")
                ready_df = pd.concat([ready_df, rec], ignore_index=True).sort_values("issue_ts").reset_index(drop=True)
        except Exception as exc:
            st.sidebar.error(f"Could not read refreshed data: {exc}")

    st.sidebar.caption(
        "\n".join([
            f"- `model_ready_hourly.csv`: {'Loaded' if ready_df is not None else 'Not found'}",
            f"- `replay_forecasts.csv`: {'Loaded' if replay_df is not None else 'Not found'}",
            f"- `{st.session_state.get('_warn_filename', 'warning_forecasts.csv')}`: {'Loaded' if alerts_df is not None else 'Not found (optional)'}",
            f"- `latest_forecasts.csv`: {'Loaded' if latest_src is not None and latest_src.exists() else 'Not found (run app/refresh_forecast.py)'}",
        ])
    )
    return replay_df, ready_df, alerts_df


# ---------------------------------------------------------------------------
# Main application
# ---------------------------------------------------------------------------


def main() -> None:
    st.set_page_config(
        page_title="AQI Watch | Ortigas PM2.5 Dashboard",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    if "dark_mode" not in st.session_state:
        st.session_state.dark_mode = _qp_get("dark", "0") == "1"
    if "sidebar_hidden" not in st.session_state:
        st.session_state.sidebar_hidden = _qp_get("sb", "0") == "1"

    theme = get_theme(st.session_state.dark_mode)
    inject_theme_css(theme, st.session_state.sidebar_hidden)
    render_top_bar()

    replay_df, ready_df, alerts_df = load_inputs_from_sidebar()
    render_hero(st.session_state.pop("_hero_badge", "Saved Snapshot Loaded"))

    if replay_df is None and ready_df is None and alerts_df is None:
        st.info("Select Local folder or Upload files in the sidebar to load your AQI Watch CSV files.")
        return

    st.sidebar.divider()
    st.sidebar.header("Heatmap Controls")

    layer_options = []
    if ready_df is not None:
        layer_options.append("Recorded + Forecast PM2.5")
    if replay_df is not None or alerts_df is not None:
        layer_options.append("Predicted Risk")

    qp_layer_map = {"pred": "Predicted Risk", "pm": "Recorded + Forecast PM2.5"}
    qp_layer = qp_layer_map.get(_qp_get("layer", ""), "")
    if "display_choice" not in st.session_state or st.session_state.display_choice not in layer_options:
        st.session_state.display_choice = qp_layer if qp_layer in layer_options else layer_options[0]

    qp_h_raw = _qp_get("h", "")
    qp_h = int(qp_h_raw) if qp_h_raw.isdigit() and int(qp_h_raw) in HORIZONS else 24
    if "horizon_choice" not in st.session_state or st.session_state.horizon_choice not in HORIZONS:
        st.session_state.horizon_choice = qp_h

    def _sync_from_sidebar_layer() -> None:
        st.session_state.display_choice = st.session_state.sb_layer

    def _sync_from_quick_layer() -> None:
        st.session_state.display_choice = st.session_state.qk_layer

    def _sync_from_sidebar_horizon() -> None:
        st.session_state.horizon_choice = st.session_state.sb_horizon

    def _sync_from_quick_horizon() -> None:
        st.session_state.horizon_choice = st.session_state.qk_horizon

    st.sidebar.selectbox(
        "Display layer",
        layer_options,
        index=layer_options.index(st.session_state.display_choice),
        key="sb_layer",
        on_change=_sync_from_sidebar_layer,
    )
    display_choice = st.session_state.display_choice
    is_pm_layer = display_choice == "Recorded + Forecast PM2.5"

    st.sidebar.selectbox(
        "Forecast horizon",
        HORIZONS,
        index=HORIZONS.index(st.session_state.horizon_choice),
        format_func=lambda h: f"{h} hours ahead",
        disabled=is_pm_layer,
        key="sb_horizon",
        on_change=_sync_from_sidebar_horizon,
    )
    horizon = st.session_state.horizon_choice

    period_options = ["All available"]
    period_filter = st.sidebar.radio(
        "Period",
        period_options,
        index=0,
    )

    has_horizon_warnings = alerts_df is not None and bool((alerts_df["horizon"] == horizon).any())
    if is_pm_layer:
        effective_layer = "Daily Mean PM2.5 (ug/m3)"
    elif replay_df is not None and has_horizon_warnings:
        effective_layer = "Combined (LR + 24h warning)"
    elif replay_df is not None:
        effective_layer = "Logistic Regression (3-class)"
        if alerts_df is not None:
            st.sidebar.caption(
                f"No early-warning rows found for the {horizon}-hour horizon; showing Logistic Regression."
            )
    else:
        effective_layer = "24h warning ensemble"

    palette_options = ["Blue-to-Red (DENR)", "Blue & white scale", "Classic DENR (Green-Red)"]
    qp_pal_raw = _qp_get("pal", "0")
    pal_idx = int(qp_pal_raw) if qp_pal_raw.isdigit() and 0 <= int(qp_pal_raw) < len(palette_options) else 0
    palette_name = st.sidebar.radio(
        "Color scale",
        palette_options,
        index=pal_idx,
    )
    qp_basis = _qp_get("basis", "")
    is_live_src = st.session_state.get("_active_src_mode") == "live"
    basis_idx = 0 if (qp_basis == "target" or (is_live_src and not is_pm_layer)) else (1 if (qp_basis == "issue" or is_pm_layer) else 0)
    date_basis = st.sidebar.radio(
        "Place each record on its",
        ["Target date", "Issue date"],
        index=basis_idx,
    )
    qp_agg = _qp_get("agg", "")
    agg_idx = 1 if qp_agg == "mode" else 0
    agg_rule = st.sidebar.radio(
        "Daily class rule",
        ["Worst hour (peak risk)", "Most frequent class (mode)"],
        index=agg_idx,
        disabled=(is_pm_layer or effective_layer == "24h warning ensemble"),
    )

    hourly_df = build_hourly_view(
        replay_df, ready_df, alerts_df, horizon, date_basis, period_filter
    )
    if hourly_df.empty:
        st.warning("No rows available for the selected filters.")
        return

    daily_df = aggregate_daily(hourly_df, effective_layer, agg_rule)
    all_years = sorted({d.year for d in daily_df["cal_date"]})
    qp_years_raw = _qp_get("years", "")
    qp_years = [int(y) for y in qp_years_raw.split(",") if y.isdigit() and int(y) in all_years]
    year_choice = st.sidebar.multiselect("Years to show", options=all_years, default=qp_years if qp_years else all_years)
    years_to_show = sorted(year_choice) if year_choice else all_years

    show_eval = st.sidebar.checkbox(
        "Show technical evaluation details",
        value=(_qp_get("eval", "0") == "1"),
        help="Adds raw hourly counts, Logistic Regression vs. actual labels, and ensemble votes to hover tooltips.",
    )

    vis_daily = daily_df[daily_df["cal_date"].map(lambda d: d.year in years_to_show)].copy()
    vis_hourly = hourly_df[hourly_df["cal_date"].map(lambda d: d.year in years_to_show)].copy()
    daily_lookup = {row["cal_date"]: row for row in vis_daily.to_dict(orient="records")}
    available_dates = sorted(daily_lookup.keys())

    # Sync selected_day from URL ?day= (set when user clicks a heatmap square) or fallback default
    today_manila = pd.Timestamp.now(tz=LOCAL_TZ).date()
    if st.session_state.get("_active_src_mode") == "live":
        past_or_today = [d for d in available_dates if d <= today_manila]
        default_day = (
            today_manila
            if today_manila in daily_lookup
            else (past_or_today[-1] if past_or_today else available_dates[-1])
        )
    else:
        default_day = available_dates[-1]

    # Latest forecast issue hour: its 24/48/72 h targets fill days that have no recorded PM2.5 yet.
    forecast_cells: dict[date, dict[str, Any]] = {}
    if is_pm_layer and replay_df is not None and not replay_df.empty:
        latest = replay_df.iloc[-1]
        issued = latest["issue_ts"]
        for h in HORIZONS:
            target = issued + pd.Timedelta(hours=h)
            cls = latest[f"Logistic Regression {h}h"]
            if target.date() in daily_lookup or cls not in CLASS_TO_CODE:
                continue
            forecast_cells[target.date()] = {
                "is_forecast": True,
                "z": CLASS_TO_CODE[cls] + 1,
                "tip_date": target.strftime("%a, %b %d, %Y"),
                "tip_status": f"Forecast {html.escape(cls)}",
                "tip_public": (
                    f'<div class="hm-tip-line">{h}-hour forecast for {target:%H:%M}, issued {issued:%b %d, %H:%M}</div>'
                    '<div class="hm-tip-note">Predicted class only; the model does not output a PM2.5 value.</div>'
                ),
            }
    qp_day_str = _qp_get("day", "")
    qp_day: date | None = None
    if qp_day_str:
        try:
            parsed_d = date.fromisoformat(qp_day_str)
            if parsed_d in daily_lookup:
                qp_day = parsed_d
        except ValueError:
            qp_day = None

    if qp_day is not None and st.session_state.get("_last_qp_day") != qp_day_str:
        st.session_state.selected_day = qp_day
        st.session_state._last_qp_day = qp_day_str
    elif "selected_day" not in st.session_state or st.session_state.selected_day not in daily_lookup:
        st.session_state.selected_day = qp_day if qp_day is not None else default_day

    # Inline interactive quick-switch toolbar (works smoothly even when sidebar is hidden)
    qc1, qc2 = st.columns([1.6, 2.0])
    with qc1:
        if len(layer_options) > 1:
            st.radio(
                "View",
                layer_options,
                index=layer_options.index(display_choice),
                horizontal=True,
                key="qk_layer",
                on_change=_sync_from_quick_layer,
                label_visibility="collapsed",
            )
    with qc2:
        if not is_pm_layer:
            st.radio(
                "Horizon",
                HORIZONS,
                index=HORIZONS.index(horizon),
                format_func=lambda h: f"{h}h forecast",
                horizontal=True,
                key="qk_horizon",
                on_change=_sync_from_quick_horizon,
                label_visibility="collapsed",
            )

    # KPI summary row
    if is_pm_layer:
        valid_pm = vis_daily["metric_val"].dropna()
        peak_row = vis_daily.loc[valid_pm.idxmax()] if not valid_pm.empty else None
        render_kpis([
            ("Days Covered", f"{len(vis_daily):,}", f"{years_to_show[0]}-{years_to_show[-1]}" if len(years_to_show) > 1 else str(years_to_show[0])),
            ("Average PM2.5", f"{valid_pm.mean():.1f} ug/m3" if not valid_pm.empty else "N/A", "Daily across selection"),
            ("Peak Day", f"{peak_row['metric_val']:.1f} ug/m3" if peak_row is not None else "N/A", peak_row["cal_date"].strftime("%b %d, %Y") if peak_row is not None else ""),
            ("Unhealthy+ Days", f"{int((valid_pm > 35.0).sum()):,}", "> 35 ug/m3 DENR threshold"),
        ])
    elif effective_layer == "24h warning ensemble":
        render_kpis([
            ("Days Covered", f"{len(vis_daily):,}", f"{horizon}h horizon"),
            ("Scored Hours", f"{len(vis_hourly):,}", period_filter),
            ("Warning Days", f"{int((vis_daily['z'] == 2).sum()):,}", "Score >= threshold"),
            ("Warning Hours", f"{int((vis_hourly['warning_flag'] == 1).sum()):,}", "Experimental watch"),
        ])
    else:
        both = vis_hourly.dropna(subset=["pred_code", "actual_code"])
        fifth = (
            ("Hourly Match", f"{(both['pred_code'] == both['actual_code']).mean() * 100:.2f}%", "vs. actual target")
            if not both.empty
            else ("Days Covered", f"{len(vis_daily):,}", period_filter)
        )
        render_kpis([
            ("Scored Hours", f"{len(vis_hourly):,}", f"{horizon}h horizon"),
            ("Good Days", f"{int((vis_daily['z'] == 1).sum()):,}", "0 to 25 ug/m3"),
            ("Fair Days", f"{int((vis_daily['z'] == 2).sum()):,}", "25.1 to 35 ug/m3"),
            ("Unhealthy+ / Warn", f"{int(vis_daily['z'].isin([3, 4]).sum()):,}", "> 35 ug/m3 or watch"),
            fifth,
        ])

    period_code = "all"
    link_params: dict[str, str] = {
        "dark": "1" if st.session_state.dark_mode else "0",
        "sb": "1" if st.session_state.sidebar_hidden else "0",
        "layer": "pm" if is_pm_layer else "pred",
        "h": str(horizon),
        "period": period_code,
        "pal": str(pal_idx),
        "basis": "target" if date_basis == "Target date" else "issue",
        "agg": "mode" if agg_rule.startswith("Most") else "worst",
        "eval": "1" if show_eval else "0",
        "years": ",".join(str(y) for y in years_to_show),
        "src": st.session_state.get("_active_src_mode", "local"),
    }
    if link_params["src"] == "local" and st.session_state.get("_active_folder"):
        link_params["folder"] = st.session_state._active_folder
    if st.session_state.get("audience_choice"):
        link_params["aud"] = st.session_state.audience_choice

    render_yearly_heatmap_card(
        daily_lookup={**forecast_cells, **daily_lookup},
        years=sorted(set(years_to_show) | {d.year for d in forecast_cells}),
        layer=effective_layer,
        palette_name=palette_name,
        horizon=horizon,
        theme=theme,
        show_eval=show_eval,
        selected_day=st.session_state.selected_day,
        link_params=link_params,
    )

    with st.expander("Monthly risk distribution chart", expanded=False):
        mix_fig = build_monthly_mix_chart(vis_daily, effective_layer, palette_name, theme)
        if mix_fig is not None:
            st.plotly_chart(mix_fig, **stretch_kwargs())

    # Day inspector with quick event jump buttons and day-by-day scrubbing
    is_live_mode = st.session_state.get("_active_src_mode") == "live"
    insp_kicker = "Day Inspector · Live Today" if is_live_mode else "Day Inspector"
    insp_title = (
        "Today's Air Quality &amp; 24h-72h Prediction"
        if is_live_mode
        else "Inspect Any Day, 24-72h Outlook &amp; Guidance"
    )
    _html_block(
        '<div id="day-inspector" class="inspector-head">'
        '<div>'
        f'<div class="section-kicker">{insp_kicker}</div>'
        f'<div class="section-title">{insp_title}</div>'
        '</div>'
        '<a class="back-cal-link" href="#calendar-top">Back to calendar &uarr;</a>'
        '</div>'
    )

    cur_pos = available_dates.index(st.session_state.selected_day)

    jb1, jb2, jb3 = st.columns([1.0, 1.4, 1.0])
    with jb1:
        if st.button("< Prev", disabled=(cur_pos == 0), key="btn_prev_day", **stretch_kwargs()):
            _qp_set_day(available_dates[cur_pos - 1])
            st.rerun()
    with jb2:
        if st.button("Today" if is_live_mode else "Latest day", key="btn_latest_day", **stretch_kwargs()):
            _qp_set_day(default_day if is_live_mode else available_dates[-1])
            st.rerun()
    with jb3:
        if st.button("Next >", disabled=(cur_pos == len(available_dates) - 1), key="btn_next_day", **stretch_kwargs()):
            _qp_set_day(available_dates[cur_pos + 1])
            st.rerun()

    col_d1, col_d2 = st.columns([1.3, 2.7])
    with col_d1:
        picked_date = st.date_input(
            "Or pick a custom date",
            value=st.session_state.selected_day,
            min_value=available_dates[0],
            max_value=available_dates[-1],
            help="Click any colored square on the calendar above, or select a custom date here.",
        )
        if picked_date != st.session_state.selected_day:
            if picked_date in daily_lookup:
                st.session_state.pop("_nearest_note", None)
                _qp_set_day(picked_date)
            else:
                nearest = min(available_dates, key=lambda d: abs((d - picked_date).days))
                st.session_state._nearest_note = (
                    f"No data on {picked_date.strftime('%Y-%m-%d')}. Showing nearest available day: {nearest.strftime('%Y-%m-%d')}."
                )
                _qp_set_day(nearest)
            st.rerun()
        if st.session_state.get("_nearest_note"):
            st.caption(st.session_state._nearest_note)

    selected_day = st.session_state.selected_day
    info_sel = daily_lookup[selected_day]
    pm_txt = (
        f" &middot; Mean <b>{info_sel['pm_mean']:.1f}</b>, Peak <b>{info_sel['pm_max']:.1f}</b> ug/m3"
        if pd.notna(info_sel["pm_mean"])
        else ""
    )
    with col_d2:
        _html_block(
            f"""
            <div class="day-banner">
                <div>
                    <div class="day-banner-date">{selected_day.strftime("%A, %B %d, %Y")}</div>
                    <div class="day-banner-meta">{info_sel["tip_status"]}{pm_txt} &middot; {info_sel["cov_pct"]}% coverage</div>
                </div>
            </div>
            """
        )

    render_horizon_outlook(
        replay_df, ready_df, alerts_df, selected_day, date_basis, period_filter,
        effective_layer, agg_rule, palette_name, theme,
    )

    aud_options = ["All", "Residents", "Schools", "Local Government"]
    qp_aud = _qp_get("aud", "All")
    audience_choice = st.radio(
        "Audience guidance",
        aud_options,
        index=aud_options.index(qp_aud) if qp_aud in aud_options else 0,
        horizontal=True,
        key="audience_choice",
        label_visibility="collapsed",
    )
    render_advisories(info_sel["label"], audience_filter=audience_choice)

    day_df = vis_hourly[vis_hourly["cal_date"] == selected_day].copy()
    render_hourly_capsules(day_df, date_basis, effective_layer, palette_name, theme, show_eval=show_eval)

    trend_fig = build_pm25_trend(day_df, date_basis, theme)
    if trend_fig is not None:
        st.plotly_chart(trend_fig, **stretch_kwargs())

    with st.expander("View hourly table for selected day", expanded=False):
        table_df = pd.DataFrame({
            "Issue hour (Manila)": day_df["issue_ts"].dt.strftime("%Y-%m-%d %H:%M"),
            "Target hour (Manila)": day_df["target_ts"].dt.strftime("%Y-%m-%d %H:%M"),
        })
        if day_df["pm25_24h"].notna().any():
            table_df["24h PM2.5 (ug/m3)"] = day_df["pm25_24h"].round(2)
        if day_df["pred_class"].notna().any():
            table_df["LR forecast"] = day_df["pred_class"]
        if day_df["actual_class"].notna().any():
            table_df["Actual target"] = day_df["actual_class"]
        if "unhealthy_score" in day_df.columns and day_df["unhealthy_score"].notna().any():
            table_df["Unhealthy score"] = day_df["unhealthy_score"].round(4)
        if day_df["warning_flag"].notna().any():
            if all(v in day_df.columns for v in VOTER_COLS):
                for voter in VOTER_COLS:
                    table_df[voter] = day_df[voter].astype("Int64")
            table_df["Early warning"] = np.where(day_df["warning_flag"] == 1, "Warning", "No")
        st.dataframe(table_df, **stretch_kwargs(), hide_index=True)

    export_cols = [
        "cal_date", "label", "n_hours", "cov_pct", "pm_mean", "pm_max",
        "pred_good", "pred_fair", "pred_unh", "act_unh", "warn_hours", "warn_pct",
        "score_mean", "score_max",
    ]
    st.download_button(
        "Download daily heatmap CSV",
        data=vis_daily[export_cols].to_csv(index=False).encode("utf-8"),
        file_name="aqi_watch_yearly_heatmap.csv",
        mime="text/csv",
    )

    with st.expander("How to use AQI Watch", expanded=False):
        render_user_guide_section()


if __name__ == "__main__":
    main()
