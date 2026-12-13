"""AQI Watch: Yearly Calendar-Strip Heatmap Web App (Blue & White Theme).

Interactive Streamlit web application showing 24 to 72-hour PM2.5 risk
forecasts and daily PM2.5 levels for Ortigas station, Mandaluyong City
(OpenAQ location 3015285) using stacked yearly Mon-Sun calendar heatmaps.
Designed for residents, schools, and local government.

Reads exported CSV outputs from the AQI Watch notebook pipeline, or launches
immediately with built-in placeholder data (14 Aug 2024 to 23 Nov 2026) when
CSVs are not yet present:
  - evaluation/replay_forecasts.csv        (3-class Logistic Regression forecasts)
  - data/model_ready_hourly.csv            (optional: actual targets & PM2.5)
  - ensemble_binary/alert_predictions.csv  (optional: 24h warning ensemble votes)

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

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# Brand palette (Blue & White AQI Watch identity)
# ---------------------------------------------------------------------------

NAVY = "#082047"
NAVY_DEEP = "#04122B"
STEEL = "#4A7EC7"
ELECTRIC = "#2563EB"
CYAN_GLOW = "#38BDF8"
PAGE_BG = "#F3F7FD"
MUTED = "#4D6484"
BORDER = "rgba(74, 126, 199, 0.22)"
EMPTY_CELL = "#EFF2F6"

# ---------------------------------------------------------------------------
# Domain constants (DENR DAO 2020-14)
# ---------------------------------------------------------------------------

LOCAL_TZ = "Asia/Manila"
CLASS_NAMES = ["Good", "Fair", "Unhealthy or worse"]
CLASS_TO_CODE = {name: idx for idx, name in enumerate(CLASS_NAMES)}
CODE_TO_CLASS = {idx: name for idx, name in enumerate(CLASS_NAMES)}
VOTER_COLS = ["Linear SVM", "Nearest centroid", "LightGBM"]
HORIZONS = [24, 48, 72]
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Continuous color stops: (value_ug_m3, (r, g, b))
CONTINUOUS_STOPS: dict[str, list[tuple[float, tuple[int, int, int]]]] = {
    "Blue-to-Red (DENR)": [
        (0.0, (226, 241, 252)),
        (10.0, (148, 210, 247)),
        (18.0, (56, 165, 232)),
        (24.5, (14, 118, 188)),
        (25.5, (250, 224, 112)),
        (31.0, (245, 166, 35)),
        (35.5, (232, 93, 42)),
        (45.0, (186, 28, 28)),
        (58.0, (118, 12, 18)),
    ],
    "Blue & white scale": [
        (0.0, (235, 243, 255)),
        (15.0, (186, 214, 250)),
        (25.0, (107, 158, 224)),
        (35.0, (37, 99, 235)),
        (48.0, (11, 42, 91)),
        (58.0, (4, 18, 43)),
    ],
    "Classic DENR (Green-Red)": [
        (0.0, (218, 247, 232)),
        (15.0, (110, 218, 165)),
        (24.5, (26, 158, 108)),
        (25.5, (253, 228, 132)),
        (34.5, (238, 155, 28)),
        (35.5, (228, 86, 65)),
        (50.0, (148, 20, 24)),
    ],
}

# Discrete palettes: code -> (legend_label, hex_bg, hex_fg)
DISCRETE_PALETTES: dict[str, dict[str, dict[int, tuple[str, str, str]]]] = {
    "Blue-to-Red (DENR)": {
        "3class": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("Good (0 to 25 ug/m3)", "#38A5E8", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F5B041", "#1B2631"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#C0392B", "#FFFFFF"),
        },
        "combined": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("Good (0 to 25 ug/m3)", "#38A5E8", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F5B041", "#1B2631"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#D35400", "#FFFFFF"),
            4: ("24h ensemble warning (>= 2/3)", "#8E1616", "#FFFFFF"),
        },
        "warning": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("No warning (< 2/3 votes)", "#38A5E8", "#FFFFFF"),
            2: ("Warning flagged (>= 2/3)", "#8E1616", "#FFFFFF"),
        },
    },
    "Blue & white scale": {
        "3class": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("Good (0 to 25 ug/m3)", "#CFE2FA", "#082047"),
            2: ("Fair (25.1 to 35 ug/m3)", "#4A7EC7", "#FFFFFF"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#082047", "#FFFFFF"),
        },
        "combined": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("Good (0 to 25 ug/m3)", "#CFE2FA", "#082047"),
            2: ("Fair (25.1 to 35 ug/m3)", "#4A7EC7", "#FFFFFF"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#1A4782", "#FFFFFF"),
            4: ("24h ensemble warning (>= 2/3)", "#04122B", "#FFFFFF"),
        },
        "warning": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("No warning (< 2/3 votes)", "#CFE2FA", "#082047"),
            2: ("Warning flagged (>= 2/3)", "#082047", "#FFFFFF"),
        },
    },
    "Classic DENR (Green-Red)": {
        "3class": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("Good (0 to 25 ug/m3)", "#2F9E73", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F2B632", "#1A2530"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#C93B32", "#FFFFFF"),
        },
        "combined": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("Good (0 to 25 ug/m3)", "#2F9E73", "#FFFFFF"),
            2: ("Fair (25.1 to 35 ug/m3)", "#F2B632", "#1A2530"),
            3: ("Unhealthy+ (> 35 ug/m3)", "#D9532F", "#FFFFFF"),
            4: ("24h ensemble warning (>= 2/3)", "#8B1A1A", "#FFFFFF"),
        },
        "warning": {
            0: ("No data", EMPTY_CELL, "#8B9EB8"),
            1: ("No warning (< 2/3 votes)", "#2F9E73", "#FFFFFF"),
            2: ("Warning flagged (>= 2/3)", "#8B1A1A", "#FFFFFF"),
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


# ---------------------------------------------------------------------------
# Color interpolation & HTML helpers
# ---------------------------------------------------------------------------


def _html_block(markup: str) -> None:
    """Render HTML cleanly without Markdown treating indented lines as code blocks."""
    cleaned = "\n".join(line.lstrip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def value_to_hex(val: float, palette_name: str) -> str:
    """Linearly interpolate a continuous PM2.5 value to a hex color."""
    if pd.isna(val):
        return EMPTY_CELL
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
    """Build a CSS linear-gradient string matching the continuous stops."""
    stops = CONTINUOUS_STOPS[palette_name]
    lo, hi = stops[0][0], stops[-1][0]
    parts = []
    for v, (r, g, b) in stops:
        pct = (v - lo) / max(hi - lo, 1e-9) * 100.0
        parts.append(f"rgb({r},{g},{b}) {pct:.1f}%")
    return f"linear-gradient(90deg, {', '.join(parts)})"


def active_discrete_palette(layer: str, palette_name: str) -> dict[int, tuple[str, str, str]]:
    group = DISCRETE_PALETTES[palette_name]
    if layer == "Combined (LR + 24h warning)":
        return group["combined"]
    if layer == "24h warning ensemble":
        return group["warning"]
    return group["3class"]


def contrast_text(hex_color: str) -> str:
    """Return dark navy or white for readable text over a hex background."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return NAVY if lum > 158 else "#FFFFFF"


def stretch_kwargs() -> dict[str, Any]:
    """Return the non-deprecated full-width kwarg for the installed Streamlit version."""
    ver_parts = []
    for part in getattr(st, "__version__", "1.0").split(".")[:2]:
        digits = "".join(ch for ch in part if ch.isdigit())
        ver_parts.append(int(digits) if digits else 0)
    if tuple(ver_parts) >= (1, 50):
        return {"width": "stretch"}
    return {"use_container_width": True}


# ---------------------------------------------------------------------------
# Theme CSS & Hero
# ---------------------------------------------------------------------------


def inject_theme_css() -> None:
    """Apply the fluid blue-and-white glassmorphism theme."""
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Oswald:wght@700&family=Space+Grotesk:wght@500;600;700&family=Inter:wght@400;500;600;700&display=swap');

        @keyframes fadeSlideUp {{
            from {{ opacity: 0; transform: translateY(8px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}
        @keyframes pulseBeacon {{
            0%, 100% {{ transform: scale(1); box-shadow: 0 0 0 0 rgba(56, 189, 248, 0.65); }}
            50% {{ transform: scale(1.16); box-shadow: 0 0 0 6px rgba(56, 189, 248, 0); }}
        }}
        @keyframes gradientShift {{
            0% {{ background-position: 0% 50%; }}
            50% {{ background-position: 100% 50%; }}
            100% {{ background-position: 0% 50%; }}
        }}

        .stApp {{
            background-color: {PAGE_BG};
            background-image:
                radial-gradient(circle at 10% 8%, rgba(56, 189, 248, 0.14), transparent 34%),
                radial-gradient(circle at 90% 12%, rgba(74, 126, 199, 0.16), transparent 36%),
                radial-gradient(rgba(74, 126, 199, 0.12) 1.2px, transparent 1.2px);
            background-size: 100% 100%, 100% 100%, 24px 24px;
            background-attachment: fixed;
            color: {NAVY};
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }}

        section[data-testid="stSidebar"] {{
            background: linear-gradient(180deg, rgba(235, 243, 255, 0.95) 0%, rgba(247, 250, 255, 0.97) 100%);
            border-right: 1px solid {BORDER};
        }}
        section[data-testid="stSidebar"] h1,
        section[data-testid="stSidebar"] h2,
        section[data-testid="stSidebar"] h3,
        section[data-testid="stSidebar"] label {{
            color: {NAVY} !important;
        }}

        .block-container {{
            padding-top: 1.25rem;
            padding-bottom: 2.8rem;
            max-width: 1260px;
        }}

        /* Hero banner */
        .hero-shell {{
            position: relative;
            overflow: hidden;
            background: linear-gradient(135deg, rgba(255,255,255,0.95) 0%, rgba(238,245,255,0.90) 100%);
            backdrop-filter: blur(14px);
            border: 1px solid rgba(74, 126, 199, 0.26);
            border-radius: 24px;
            padding: 20px 28px 22px 28px;
            margin-bottom: 16px;
            box-shadow: 0 14px 34px rgba(8, 32, 71, 0.07);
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
            background-image: radial-gradient(rgba(74, 126, 199, 0.30) 2.2px, transparent 2.2px);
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
            background-image: radial-gradient(rgba(37, 99, 235, 0.26) 2.2px, transparent 2.2px);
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
            margin-bottom: 6px;
        }}
        .hero-pill {{
            display: inline-flex;
            align-items: center;
            gap: 7px;
            background: rgba(74, 126, 199, 0.13);
            color: {NAVY};
            border: 1px solid rgba(74, 126, 199, 0.30);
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
            color: #FFFFFF;
            border: none;
            box-shadow: 0 4px 12px rgba(37, 99, 235, 0.24);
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
            font-size: clamp(40px, 5.8vw, 66px);
            font-weight: 700;
            letter-spacing: 2px;
            line-height: 0.94;
            margin: 0;
            background: linear-gradient(135deg, {NAVY_DEEP} 0%, {NAVY} 55%, {STEEL} 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            text-transform: uppercase;
        }}
        .hero-ribbon {{
            display: inline-block;
            margin-top: 10px;
            padding: 7px 20px;
            border-radius: 10px;
            background: linear-gradient(90deg, {NAVY}, {STEEL}, {ELECTRIC});
            background-size: 200% 200%;
            animation: gradientShift 9s ease infinite;
            color: #FFFFFF;
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11.5px;
            font-weight: 600;
            letter-spacing: 0.9px;
            text-transform: uppercase;
        }}
        .hero-meta {{
            margin-top: 8px;
            font-size: 12.5px;
            color: {MUTED};
        }}

        /* KPI cards */
        .kpi-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
            gap: 11px;
            margin: 8px 0 14px 0;
        }}
        .kpi-card {{
            background: rgba(255, 255, 255, 0.92);
            border: 1px solid {BORDER};
            border-radius: 14px;
            padding: 12px 16px;
            box-shadow: 0 3px 12px rgba(8, 32, 71, 0.04);
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }}
        .kpi-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(37, 99, 235, 0.11);
        }}
        .kpi-label {{
            font-size: 10.5px;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.7px;
            color: {MUTED};
        }}
        .kpi-value {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 26px;
            font-weight: 700;
            color: {NAVY};
            line-height: 1.18;
            margin-top: 3px;
        }}
        .kpi-sub {{
            font-size: 11px;
            color: {MUTED};
            margin-top: 1px;
        }}

        /* Yearly calendar-strip heatmap card (matches reference format) */
        .hm-card {{
            background: #FFFFFF;
            border: 1px solid rgba(74, 126, 199, 0.24);
            border-radius: 20px;
            padding: 24px 28px 20px 28px;
            box-shadow: 0 14px 36px rgba(8, 32, 71, 0.07);
            animation: fadeSlideUp 0.35s ease-out;
            margin-bottom: 12px;
        }}
        .hm-header {{
            margin-bottom: 18px;
        }}
        .hm-title {{
            font-family: 'Space Grotesk', sans-serif !important;
            font-size: 22px !important;
            font-weight: 700 !important;
            color: {NAVY} !important;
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
            font-size: 13px;
            color: {MUTED};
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
            font-size: 12px;
            font-weight: 700;
            color: {NAVY};
            margin-bottom: 5px;
            text-align: center;
        }}
        .cbar-track {{
            height: 14px;
            border-radius: 3px;
            border: 1px solid rgba(8, 32, 71, 0.14);
            width: 100%;
        }}
        .cbar-ticks {{
            position: relative;
            height: 28px;
            margin-top: 3px;
            font-size: 10px;
            color: {MUTED};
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
            background: {MUTED};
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
            font-size: 12px;
            font-weight: 500;
            color: {NAVY};
        }}
        .dleg-swatch {{
            width: 14px;
            height: 14px;
            border-radius: 2px;
            border: 1px solid rgba(8, 32, 71, 0.14);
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
            margin-bottom: 26px;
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
            gap: 2px;
            margin-bottom: 5px;
        }}
        .hm-year-label {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 14px;
            font-weight: 700;
            color: {NAVY_DEEP};
            text-align: left;
            padding-right: 8px;
        }}
        .hm-month-label {{
            font-size: 11.5px;
            font-weight: 500;
            color: {NAVY};
            white-space: nowrap;
            overflow: visible;
        }}
        .hm-day-row {{
            position: relative;
            z-index: 1;
            display: grid;
            align-items: center;
            gap: 2px;
            margin-bottom: 2px;
        }}
        .hm-day-row:hover {{
            z-index: 40;
        }}
        .hm-dow-label {{
            font-size: 11px;
            color: {MUTED};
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
        .hm-box {{
            width: 100%;
            height: 100%;
            border-radius: 2px;
            transition: transform 0.12s ease, box-shadow 0.12s ease, outline 0.12s ease;
        }}
        .hm-cell-valid {{
            cursor: pointer;
        }}
        .hm-cell-valid:hover .hm-box {{
            transform: scale(1.42);
            outline: 1.5px solid {NAVY_DEEP};
            box-shadow: 0 3px 10px rgba(8, 32, 71, 0.28);
            border-radius: 3px;
        }}
        .hm-cell-empty:hover .hm-box {{
            outline: 1.2px solid #94A3B8;
        }}
        .hm-tip {{
            position: absolute;
            bottom: calc(100% + 10px);
            left: 50%;
            transform: translateX(-50%) translateY(4px);
            width: max-content;
            min-width: 185px;
            max-width: 265px;
            background: rgba(4, 18, 43, 0.96);
            color: #F8FAFC;
            border: 1px solid rgba(56, 189, 248, 0.42);
            border-radius: 10px;
            padding: 9px 11px;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            font-size: 11.5px;
            line-height: 1.42;
            text-align: left;
            box-shadow: 0 12px 28px rgba(4, 18, 43, 0.36);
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
        .hm-cell:hover .hm-tip {{
            opacity: 1;
            visibility: visible;
            transform: translateX(-50%) translateY(0);
        }}
        .hm-cell:hover .hm-tip.tip-l,
        .hm-cell:hover .hm-tip.tip-r {{
            transform: translateX(0) translateY(0);
        }}
        .hm-tip-date {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 12px;
            font-weight: 700;
            color: #FFFFFF;
            margin-bottom: 4px;
            border-bottom: 1px solid rgba(148, 163, 184, 0.24);
            padding-bottom: 3px;
        }}
        .hm-tip-status {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-weight: 600;
            color: #E0F2FE;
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
            color: #CBD5E1;
            font-size: 11px;
        }}
        .hm-tip-note {{
            color: #93C5FD;
            font-size: 10.5px;
            margin-top: 4px;
            font-style: italic;
        }}
        .hm-tip-sep {{
            border-top: 1px dashed rgba(148, 163, 184, 0.32);
            margin: 6px 0 4px 0;
            padding-top: 4px;
        }}
        .hm-tip-kicker {{
            font-size: 9.5px;
            font-weight: 700;
            letter-spacing: 0.6px;
            text-transform: uppercase;
            color: #7DD3FC;
            margin-bottom: 2px;
        }}
        .hm-cell-pad {{
            width: 100%;
            aspect-ratio: 1 / 1;
            background: transparent;
        }}
        .hm-footnote {{
            font-size: 11.5px;
            color: {MUTED};
            margin-top: 10px;
            border-top: 1px solid rgba(74, 126, 199, 0.14);
            padding-top: 10px;
        }}

        /* Outlook, advisories, 24h capsule strip */
        .section-kicker {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 1.2px;
            text-transform: uppercase;
            color: {STEEL};
            margin: 18px 0 2px 0;
        }}
        .section-title {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 20px;
            font-weight: 700;
            color: {NAVY};
            margin: 0 0 8px 0;
        }}
        .outlook-grid {{
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 12px;
            margin: 12px 0 6px 0;
        }}
        .outlook-card {{
            border-radius: 14px;
            padding: 13px 17px;
            border: 1px solid rgba(8, 32, 71, 0.10);
            transition: transform 0.18s ease, box-shadow 0.18s ease;
        }}
        .outlook-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 8px 18px rgba(8, 32, 71, 0.12);
        }}
        .outlook-h {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.8px;
            text-transform: uppercase;
            opacity: 0.82;
        }}
        .outlook-status {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 19px;
            font-weight: 700;
            margin-top: 2px;
        }}
        .outlook-sub {{
            font-size: 11.5px;
            opacity: 0.85;
            margin-top: 2px;
        }}
        .adv-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
            gap: 12px;
            margin: 8px 0 14px 0;
        }}
        .adv-card {{
            background: rgba(255, 255, 255, 0.92);
            border: 1px solid {BORDER};
            border-top: 4px solid {STEEL};
            border-radius: 14px;
            padding: 14px 16px;
            box-shadow: 0 4px 14px rgba(8, 32, 71, 0.04);
        }}
        .adv-role {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 12.5px;
            font-weight: 700;
            letter-spacing: 0.6px;
            text-transform: uppercase;
            color: {NAVY};
            margin-bottom: 5px;
        }}
        .adv-body {{
            font-size: 13px;
            line-height: 1.48;
            color: {MUTED};
        }}
        .hour-strip {{
            display: grid;
            grid-template-columns: repeat(24, minmax(0, 1fr));
            gap: 4px;
            background: #FFFFFF;
            border: 1px solid {BORDER};
            border-radius: 12px;
            padding: 9px;
            margin: 6px 0 12px 0;
        }}
        .hour-caption {{
            font-size: 12px;
            font-weight: 600;
            color: {MUTED};
            margin: 10px 0 4px 0;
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
            border-radius: 6px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-family: 'Space Grotesk', sans-serif;
            font-size: 11px;
            font-weight: 700;
            border: 1px solid rgba(8, 32, 71, 0.07);
            transition: transform 0.14s ease, box-shadow 0.14s ease;
            cursor: pointer;
        }}
        .hour-cell:hover .hour-box {{
            transform: translateY(-2px) scale(1.08);
            box-shadow: 0 4px 10px rgba(8, 32, 71, 0.18);
        }}
        .hour-cell:hover .hm-tip {{
            opacity: 1;
            visibility: visible;
            transform: translateX(-50%) translateY(0);
        }}
        .hour-cell:hover .hm-tip.tip-l,
        .hour-cell:hover .hm-tip.tip-r {{
            transform: translateX(0) translateY(0);
        }}
        .stDownloadButton > button {{
            background: linear-gradient(90deg, {STEEL}, {ELECTRIC});
            color: #FFFFFF;
            border: none;
            border-radius: 10px;
            font-family: 'Space Grotesk', sans-serif;
            font-weight: 600;
        }}
        div[data-testid="stPlotlyChart"] {{
            background: #FFFFFF;
            border: 1px solid {BORDER};
            border-radius: 16px;
            padding: 8px 12px 4px 12px;
            box-shadow: 0 4px 14px rgba(8, 32, 71, 0.04);
        }}
        @media (max-width: 780px) {{
            .hm-subrow {{ flex-wrap: wrap; align-items: flex-start; }}
            .cbar-wrap {{ flex: 1 1 100%; }}
            .hour-strip {{ grid-template-columns: repeat(12, minmax(0, 1fr)); }}
            .outlook-grid {{ grid-template-columns: 1fr; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero(is_demo: bool) -> None:
    badge = "Placeholder Data Mode" if is_demo else "Saved Snapshot Loaded"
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
# Data loading & full-span placeholder generator (2024-2026)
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


def load_alert_predictions(source: Any) -> pd.DataFrame:
    df = read_csv_cached(source).copy()
    required = ["period", "horizon", "issue_hour", "unhealthy", "Majority vote"] + VOTER_COLS
    validate_columns(df, required, "alert_predictions.csv")
    df["issue_ts"] = parse_manila_ts(df["issue_hour"])
    df["horizon"] = pd.to_numeric(df["horizon"], errors="coerce").astype("Int64")
    for col in ["unhealthy", "Majority vote"] + VOTER_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
    df = df.dropna(subset=["issue_ts", "horizon"]).reset_index(drop=True)
    return df


def _pm25_to_class(val: float) -> str:
    if val <= 25.0:
        return "Good"
    if val <= 35.0:
        return "Fair"
    return "Unhealthy or worse"


@st.cache_data(show_spinner=False)
def generate_placeholder_data(
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate synthetic 2024-2026 hourly data matching the Ortigas study span.

    Covers 14 Aug 2024 to 23 Nov 2026 (Asia/Manila) with:
      - Cool/dry season lift (Jan to Apr) and cleaner rainy season (Jun to Oct)
      - Diurnal peak at 08:00 and trough near 16:00
      - Simulated New Year 2025, New Year 2026, and Sept 1, 2026 haze spikes
      - Simulated May 2026 outage gap
      - Chronological split matching the paper (test set starting Aug 20, 2026)
    """
    rng = np.random.default_rng(seed)
    full_range = pd.date_range("2024-08-14 00:00", "2026-11-23 23:00", freq="h", tz=LOCAL_TZ)
    n_total = len(full_range)

    doy = full_range.dayofyear.values
    hours = full_range.hour.values
    # Seasonal wave peaking in Feb-Mar (amihan/dry) and dipping in Jul-Sep
    seasonal = 4.6 * np.cos((doy - 52) * 2 * np.pi / 365.25)
    diurnal = 3.1 * np.cos((hours - 8) * np.pi / 12.0)

    # AR(1) multi-day weather persistence
    noise = np.zeros(n_total)
    for i in range(1, n_total):
        noise[i] = 0.955 * noise[i - 1] + rng.normal(0.0, 2.05)

    pm25 = 16.0 + seasonal + diurnal + noise

    # Known episodic spikes referenced in the study
    for center_str, width_h, amp in [
        ("2025-01-01 03:00", 12, 42.0),
        ("2025-02-07 10:00", 18, 17.0),
        ("2025-03-09 09:00", 18, 16.0),
        ("2026-01-01 04:00", 13, 44.0),
        ("2026-02-20 09:00", 18, 16.5),
        ("2026-09-01 12:00", 18, 41.0),
    ]:
        dh = (full_range - pd.Timestamp(center_str, tz=LOCAL_TZ)).total_seconds() / 3600.0
        pm25 += amp * np.exp(-0.5 * (dh / width_h) ** 2)

    pm25 = np.clip(pm25, 4.0, 92.0)
    s_pm24 = pd.Series(pm25, index=full_range).rolling(24, min_periods=18).mean().bfill().round(2)

    targets = {
        h: s_pm24.shift(-h).map(lambda v: _pm25_to_class(v) if pd.notna(v) else np.nan)
        for h in HORIZONS
    }

    outage = (full_range >= "2026-05-10 00:00") & (full_range <= "2026-05-17 23:00")
    keep = targets[72].notna() & (~outage)
    ts = full_range[keep]
    pm24_vals = s_pm24[keep].values
    n = len(ts)
    test_start = pd.Timestamp("2026-08-20 00:00", tz=LOCAL_TZ)
    gap_start = test_start - pd.Timedelta(hours=72)
    splits = np.where(ts >= test_start, "test", "train")
    not_in_gap = ~((ts >= gap_start) & (ts < test_start))

    ts = ts[not_in_gap]
    pm24_vals = pm24_vals[not_in_gap]
    splits = splits[not_in_gap]
    n = len(ts)
    iso = [t.isoformat() for t in ts]

    ready_df = pd.DataFrame({
        "datetime_local": iso,
        "issue_ts": ts,
        "split": splits,
        "pm25_24h": pm24_vals,
        "risk_class": [_pm25_to_class(v) for v in pm24_vals],
        "target_24h": targets[24].loc[ts].values,
        "target_48h": targets[48].loc[ts].values,
        "target_72h": targets[72].loc[ts].values,
        "pm25_interpolated": (rng.random(n) < 0.04).astype(int),
    }).reset_index(drop=True)

    # Simulated Logistic Regression predictions across all hours (test-only mirrors repo export)
    replay_dict: dict[str, Any] = {"datetime_local": iso, "issue_ts": ts}
    for h in HORIZONS:
        shifted_vals = s_pm24.shift(-h).loc[ts].values
        pred_sig = 0.80 * shifted_vals + 0.20 * 16.5 + rng.normal(0.0, 2.0, size=n)
        pred_sig = np.minimum(pred_sig, 34.5)
        replay_dict[f"Logistic Regression {h}h"] = [_pm25_to_class(v) for v in pred_sig]
    replay_df = pd.DataFrame(replay_dict).reset_index(drop=True)

    actual_24_vals = s_pm24.shift(-24).loc[ts].values
    unhealthy_24 = (actual_24_vals > 35.0).astype(int)
    svm_v = ((actual_24_vals > 32.0) | (rng.random(n) < 0.022)).astype(int)
    cen_v = ((actual_24_vals > 33.0) | (rng.random(n) < 0.026)).astype(int)
    lgb_v = ((actual_24_vals > 36.5) | (rng.random(n) < 0.014)).astype(int)
    maj_v = ((svm_v + cen_v + lgb_v) >= 2).astype(int)
    periods = np.where(splits == "test", "Test", "Validation 1")

    alerts_df = pd.DataFrame({
        "period": periods,
        "horizon": pd.Series([24] * n, dtype="Int64"),
        "issue_hour": iso,
        "issue_ts": ts,
        "target_hour": [(t + pd.Timedelta(hours=24)).isoformat() for t in ts],
        "unhealthy": unhealthy_24,
        "Linear SVM": svm_v,
        "Nearest centroid": cen_v,
        "LightGBM": lgb_v,
        "Majority vote": maj_v,
    }).reset_index(drop=True)

    return replay_df, ready_df, alerts_df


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
    is_demo: bool = False,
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

    if replay_df is not None and (period_filter in ("All available", "Test only") or is_demo):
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
        if period_filter == "Test only":
            sub_alert = sub_alert[sub_alert["period"] == "Test"]
        elif period_filter == "Training / Validation":
            sub_alert = sub_alert[sub_alert["period"] != "Test"]
        alert_keep = ["issue_ts", "period", "unhealthy", "Majority vote"] + VOTER_COLS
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

    if "Majority vote" in merged.columns:
        has_mv = merged["Majority vote"].notna()
        merged["warning_flag"] = merged["Majority vote"].where(has_mv, np.nan).astype(float)
        merged["vote_sum"] = merged[VOTER_COLS].sum(axis=1, min_count=1).where(has_mv, np.nan).astype(float)
    else:
        merged["warning_flag"] = np.nan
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


SHORT_TIPS: dict[str, str] = {
    "Good": "Safe for routine outdoor activities.",
    "Fair": "Sensitive groups should pace outdoor exertion.",
    "Unhealthy or worse": "Limit prolonged outdoor exposure.",
    "24h ensemble warning": "Early watch: plan for possible poor air.",
    "Warning flagged": "Early watch: plan for possible poor air.",
    "No warning": "No warning watch active.",
    "No data": "No data available.",
}


def _format_share_pct(good: int, fair: int, unh: int) -> str:
    """Format hourly counts as rounded percentages of the day (non-zero classes only)."""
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
    has_pm25 = hourly_df["pm25_24h"].notna().any()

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
        pm_mean = float(grp["pm25_24h"].mean()) if has_pm25 and grp["pm25_24h"].notna().any() else np.nan
        pm_max = float(grp["pm25_24h"].max()) if has_pm25 and grp["pm25_24h"].notna().any() else np.nan

        if layer in ("Daily Mean PM2.5 (ug/m3)", "Daily Max PM2.5 (ug/m3)"):
            metric_val = pm_mean if layer.startswith("Daily Mean") else pm_max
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
                label = "24h ensemble warning"
            elif pd.notna(pred_code):
                z_val = int(pred_code) + 1
                label = CODE_TO_CLASS[int(pred_code)]
            else:
                z_val = 0
                label = "No data"
        elif layer == "24h warning ensemble":
            metric_val = np.nan
            if grp["warning_flag"].notna().any():
                z_val = 2 if warn_hours > 0 else 1
                label = "Warning flagged" if warn_hours > 0 else "No warning"
            else:
                z_val = 0
                label = "No data"
        else:
            metric_val = np.nan
            z_val = int(actual_code) + 1 if pd.notna(actual_code) else 0
            label = CODE_TO_CLASS[int(actual_code)] if pd.notna(actual_code) else "No data"

        tip_parts = [f"{day.strftime('%a, %b %d, %Y')}"]
        if pd.notna(pm_mean):
            tip_parts.append(f"PM2.5 24h: mean {pm_mean:.1f}, max {pm_max:.1f} ug/m3")
        tip_parts.append(f"Status: {label} ({n_hours}h)")
        if pred_good + pred_fair + pred_unh > 0:
            tip_parts.append(f"LR: {pred_good}h Good, {pred_fair}h Fair, {pred_unh}h Unhealthy+")
        if act_good + act_fair + act_unh > 0:
            tip_parts.append(f"Actual: {act_good}h Good, {act_fair}h Fair, {act_unh}h Unhealthy+")
        if has_warnings and grp["warning_flag"].notna().any():
            tip_parts.append(f"24h warnings (>= 2/3 votes): {warn_hours}h")

        cov_pct = min(100, round(n_hours / 24.0 * 100))
        warn_scored = int(grp["warning_flag"].notna().sum()) if has_warnings else 0
        warn_pct = round(warn_hours / warn_scored * 100) if warn_scored > 0 else 0

        today_manila = pd.Timestamp.now(tz=LOCAL_TZ).date()
        is_past = day < today_manila
        pred_prefix = "Predicted" if is_past else "Forecast"
        pred_share = _format_share_pct(pred_good, pred_fair, pred_unh)
        pred_single = (pred_good > 0) + (pred_fair > 0) + (pred_unh > 0) == 1

        # Public-friendly headline & lines (class + share of day in %, no internal model jargon)
        tip_status = label
        pub_lines = []
        if pd.notna(pm_mean):
            pub_lines.append(f"PM2.5: <b>{pm_mean:.1f}</b> avg &middot; <b>{pm_max:.1f}</b> peak ug/m3")

        if layer in ("Daily Mean PM2.5 (ug/m3)", "Daily Max PM2.5 (ug/m3)"):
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
                pub_lines.append(f"{pred_prefix}: {pred_share}")
        elif layer == "24h warning ensemble":
            if warn_scored > 0:
                if warn_hours > 0:
                    tip_status = f"{pred_prefix} Warning {warn_pct}%"
                else:
                    tip_status = f"{pred_prefix} Clear 100%"
        elif layer == "Observed target (actual)":
            share_txt = _format_share_pct(act_good, act_fair, act_unh)
            if (act_good > 0) + (act_fair > 0) + (act_unh > 0) == 1:
                tip_status = f"Actual {share_txt}"
            elif share_txt:
                tip_status = f"Actual {label}"
                pub_lines.append(f"Actual: {share_txt}")
        else:
            if layer == "Combined (LR + 24h warning)" and warn_hours > 0 and (pd.isna(pred_code) or int(pred_code) < 2):
                tip_status = f"{pred_prefix} Warning {warn_pct}%"
                if pred_share:
                    pub_lines.append(f"{pred_prefix}: {pred_share}")
            elif pred_single and pred_share:
                tip_status = f"{pred_prefix} {pred_share}"
            else:
                tip_status = f"{pred_prefix} {label}"
                if pred_share:
                    pub_lines.append(f"{pred_prefix}: {pred_share}")
                if layer == "Combined (LR + 24h warning)" and warn_hours > 0:
                    pub_lines.append(f"Early warning: <b>{warn_pct}%</b> of day")

        if n_hours < 24:
            pub_lines.append(f"Data coverage: {cov_pct}% of day")

        short_note = SHORT_TIPS.get(label, "")
        pub_html = "".join(f'<div class="hm-tip-line">{ln}</div>' for ln in pub_lines)
        if short_note:
            pub_html += f'<div class="hm-tip-note">{html.escape(short_note)}</div>'

        # Technical evaluation lines (shown only when sidebar toggle is enabled)
        eval_lines = [f"Coverage: {n_hours}/24h ({cov_pct}%)"]
        if pred_good + pred_fair + pred_unh > 0:
            eval_lines.append(f"LR: {pred_good}h Good &middot; {pred_fair}h Fair &middot; {pred_unh}h Unhealthy+")
        if act_good + act_fair + act_unh > 0:
            eval_lines.append(f"Actual: {act_good}h Good &middot; {act_fair}h Fair &middot; {act_unh}h Unhealthy+")
        if warn_scored > 0:
            eval_lines.append(f"24h warnings (&ge;2/3): <b>{warn_hours}h</b> ({warn_pct}%)")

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
            "pm_mean": pm_mean,
            "pm_max": pm_max,
            "tooltip": " &#10;".join(html.escape(p) for p in tip_parts),
            "tip_date": day.strftime("%a, %b %d, %Y"),
            "tip_status": tip_status,
            "tip_public": pub_html,
            "tip_eval": eval_html,
        })

    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Stacked yearly calendar-strip heatmap renderer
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


def render_yearly_heatmap_card(
    daily_lookup: dict[date, dict[str, Any]],
    years: list[int],
    layer: str,
    palette_name: str,
    horizon: int,
    is_demo: bool,
    show_eval: bool = False,
) -> None:
    """Render stacked Mon-Sun yearly strip heatmaps with a top-right legend bar."""
    is_continuous = layer in ("Daily Mean PM2.5 (ug/m3)", "Daily Max PM2.5 (ug/m3)")
    year_span = f"{years[0]}" if len(years) == 1 else f"{years[0]}-{years[-1]}"

    if is_continuous:
        kind = "Mean" if layer.startswith("Daily Mean") else "Max"
        title_txt = f"AQI Watch: Ortigas Station Daily {kind} PM2.5 Heatmap ({year_span})"
        sub_txt = (
            f"Daily {kind.lower()} of trailing 24-hour PM2.5 &middot; "
            f"Ortigas, Mandaluyong City &middot; DENR DAO No. 2020-14 Breakpoints"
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
            f'<div class="cbar-title">Daily {kind} PM2.5 (ug/m3)</div>'
            f'<div class="cbar-track" style="background:{css_gradient_for(palette_name)};"></div>'
            f'<div class="cbar-ticks">{tick_html}</div>'
            f'</div>'
        )
    else:
        title_txt = f"AQI Watch: Ortigas Station Predicted Risk Heatmap ({year_span})"
        if layer == "24h warning ensemble":
            sub_txt = (
                f"{horizon}-hour early warning ensemble &middot; "
                f"Ortigas, Mandaluyong City &middot; &ge;2 of 3 models voting unhealthy"
            )
        else:
            sub_txt = (
                f"{horizon}-hour forecast horizon &middot; "
                f"Ortigas, Mandaluyong City &middot; DENR DAO No. 2020-14 Classes"
            )
        dpal = active_discrete_palette(layer, palette_name)
        items = "".join(
            f'<span class="dleg-item">'
            f'<span class="dleg-swatch" style="background:{bg};"></span>'
            f'{html.escape(lbl)}</span>'
            for _, (lbl, bg, _) in sorted(dpal.items())
        )
        legend_html = f'<div class="dleg-wrap">{items}</div>'

    year_blocks: list[str] = []
    dpal_lookup = None if is_continuous else active_discrete_palette(layer, palette_name)

    for yr in years:
        jan1 = date(yr, 1, 1)
        dec31 = date(yr, 12, 31)
        grid_start = jan1 - timedelta(days=jan1.weekday())
        grid_end = dec31 + timedelta(days=(6 - dec31.weekday()))
        n_weeks = ((grid_end - grid_start).days + 1) // 7
        col_template = f"48px repeat({n_weeks}, minmax(11px, 1fr))"

        # Place each month abbreviation over the column containing its 1st day
        month_col: dict[int, str] = {}
        for m in range(1, 13):
            first_d = date(yr, m, 1)
            w_idx = (first_d - grid_start).days // 7
            month_col.setdefault(w_idx, calendar.month_abbr[m])

        month_cells = [f'<div class="hm-year-label">{yr}</div>']
        for w in range(n_weeks):
            lbl = month_col.get(w, "")
            month_cells.append(f'<div class="hm-month-label">{lbl}</div>')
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

                info = daily_lookup.get(cur)
                if info is None:
                    d_str = html.escape(cur.strftime("%a, %b %d, %Y"))
                    row_cells.append(
                        f'<div class="hm-cell hm-cell-empty">'
                        f'<div class="hm-box" style="background:{EMPTY_CELL};"></div>'
                        f'<div class="hm-tip{cls_str}">'
                        f'<div class="hm-tip-date">{d_str}</div>'
                        f'<div class="hm-tip-line">No data available</div>'
                        f'</div></div>'
                    )
                else:
                    if is_continuous:
                        bg = value_to_hex(info["metric_val"], palette_name)
                    else:
                        bg = dpal_lookup[int(info["z"])][1]  # type: ignore[index]
                    row_cells.append(
                        f'<div class="hm-cell hm-cell-valid">'
                        f'<div class="hm-box" style="background:{bg};"></div>'
                        f'<div class="hm-tip{cls_str}">'
                        f'<div class="hm-tip-date">{html.escape(info["tip_date"])}</div>'
                        f'<div class="hm-tip-status">'
                        f'<span class="hm-tip-dot" style="background:{bg};"></span>'
                        f'{info["tip_status"]}'
                        f'</div>'
                        f'{info["tip_public"]}'
                        f'{info["tip_eval"] if show_eval else ""}'
                        f'</div></div>'
                    )
            day_rows.append(
                f'<div class="hm-day-row" style="grid-template-columns:{col_template};">'
                f'{"".join(row_cells)}</div>'
            )

        year_blocks.append(f'<div class="hm-year-block">{month_row}{"".join(day_rows)}</div>')

    foot = (
        "Note: Placeholder synthetic series shown for layout preview (pre-deployment Jan 1 to Aug 13, 2024 "
        "and post-Nov 23, 2026 appear in light grey). Hover any square for daily PM2.5 and forecast details."
        if is_demo
        else "Note: Light grey squares indicate missing observations, excluded gap hours, or dates outside the "
        "selected period. Hover any square for daily PM2.5 and forecast details."
    )

    _html_block(
        f"""
        <div class="hm-card">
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
    is_demo: bool,
) -> None:
    cards_html = []
    for h in HORIZONS:
        if layer_key in ("Daily Mean PM2.5 (ug/m3)", "Daily Max PM2.5 (ug/m3)"):
            h_layer = "Combined (LR + 24h warning)" if (h == 24 and alerts_df is not None and replay_df is not None) else (
                "Logistic Regression (3-class)" if replay_df is not None else "Observed target (actual)"
            )
        elif layer_key == "Combined (LR + 24h warning)" and h != 24:
            h_layer = "Logistic Regression (3-class)"
        else:
            h_layer = layer_key

        hdf = build_hourly_view(replay_df, ready_df, alerts_df, h, date_basis, period_filter, is_demo=is_demo)
        dpal = active_discrete_palette(h_layer, palette_name)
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
                sub = f"{row['n_hours']} scored hour(s)"
                if h == 24 and row["warn_hours"] > 0:
                    sub += f" · {row['warn_hours']}h warning"
        _, bg, fg = dpal[code]
        cards_html.append(
            f'<div class="outlook-card" style="background:{bg};color:{fg};">'
            f'<div class="outlook-h">{h}-Hour Horizon</div>'
            f'<div class="outlook-status">{html.escape(label)}</div>'
            f'<div class="outlook-sub">{html.escape(sub)}</div>'
            f'</div>'
        )
    _html_block(f'<div class="outlook-grid">{"".join(cards_html)}</div>')


def render_advisories(status_label: str) -> None:
    guide = ADVISORIES.get(status_label, ADVISORIES["No data"])
    cards = [
        f'<div class="adv-card" style="border-top-color:{border_hex};">'
        f'<div class="adv-role">{role}</div>'
        f'<div class="adv-body">{html.escape(guide[role])}</div>'
        f'</div>'
        for role, border_hex in [("Residents", STEEL), ("Schools", ELECTRIC), ("Local Government", NAVY)]
    ]
    _html_block(f'<div class="adv-grid">{"".join(cards)}</div>')


def render_hourly_capsules(
    day_df: pd.DataFrame,
    date_basis: str,
    layer: str,
    palette_name: str,
    show_eval: bool = False,
) -> None:
    is_continuous = layer in ("Daily Mean PM2.5 (ug/m3)", "Daily Max PM2.5 (ug/m3)")
    dpal = None if is_continuous else active_discrete_palette(layer, palette_name)
    ts_col = "target_ts" if date_basis == "Target date" else "issue_ts"
    by_hour = {int(row[ts_col].hour): row for _, row in day_df.iterrows()}

    cells = []
    for hr in range(24):
        row = by_hour.get(hr)
        if row is None:
            bg, fg = EMPTY_CELL, "#8B9EB8"
            tip = f"{hr:02d}:00 | No data"
        else:
            if is_continuous:
                bg = value_to_hex(row["pm25_24h"], palette_name)
                fg = contrast_text(bg)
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
                elif layer == "24h warning ensemble":
                    code = (2 if row["warning_flag"] == 1 else 1) if pd.notna(row["warning_flag"]) else 0
                else:
                    code = int(row["actual_code"]) + 1 if pd.notna(row["actual_code"]) else 0
                _, bg, fg = dpal[code]  # type: ignore[index]

            if is_continuous:
                hr_status = _pm25_to_class(row["pm25_24h"]) if pd.notna(row["pm25_24h"]) else "No data"
            elif layer == "Observed target (actual)":
                hr_status = str(row["actual_class"]) if pd.notna(row["actual_class"]) else "No data"
            elif layer == "24h warning ensemble":
                hr_status = ("Warning flagged" if row["warning_flag"] == 1 else "No warning") if pd.notna(row["warning_flag"]) else "No data"
            elif layer == "Combined (LR + 24h warning)" and row["warning_flag"] == 1 and (pd.isna(row["pred_code"]) or int(row["pred_code"]) < 2):
                hr_status = "24h ensemble warning"
            else:
                hr_status = str(row["pred_class"]) if pd.notna(row["pred_class"]) else "No data"

            parts = [f"Status: {hr_status}"]
            if pd.notna(row["pm25_24h"]):
                parts.append(f"24h PM2.5: {row['pm25_24h']:.1f} ug/m3")
            if show_eval:
                parts.append(f"Issued: {row['issue_ts'].strftime('%Y-%m-%d %H:%M')}")
                parts.append(f"Target: {row['target_ts'].strftime('%Y-%m-%d %H:%M')}")
                if pd.notna(row["pred_class"]):
                    parts.append(f"LR: {row['pred_class']}")
                if pd.notna(row["actual_class"]):
                    parts.append(f"Actual: {row['actual_class']}")
                if pd.notna(row["warning_flag"]):
                    parts.append(f"Votes: {int(row['vote_sum'])}/3")
            tip = " | ".join(parts)

        hr_12 = "12 AM" if hr == 0 else ("12 PM" if hr == 12 else (f"{hr} AM" if hr < 12 else f"{hr - 12} PM"))
        h_pos = " tip-l" if hr < 4 else (" tip-r" if hr > 19 else "")
        h_body = "".join(
            f'<div class="hm-tip-line">{html.escape(seg)}</div>'
            for seg in tip.split(" | ")
        ) if row is not None else '<div class="hm-tip-line">No data</div>'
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


def build_pm25_trend(day_df: pd.DataFrame, date_basis: str) -> go.Figure | None:
    if "pm25_24h" not in day_df.columns or day_df["pm25_24h"].isna().all():
        return None
    ts_col = "target_ts" if date_basis == "Target date" else "issue_ts"
    ordered = day_df.sort_values(ts_col)
    x_labels = ordered[ts_col].dt.strftime("%H:%M")
    y_vals = ordered["pm25_24h"]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=y_vals,
            mode="lines+markers",
            line=dict(color=ELECTRIC, width=3, shape="spline"),
            marker=dict(size=6, color=NAVY, line=dict(color="#FFFFFF", width=1.4)),
            fill="tozeroy",
            fillcolor="rgba(56, 189, 248, 0.16)",
            hovertemplate="<b>%{x}</b><br>24h PM2.5: %{y:.2f} ug/m3<extra></extra>",
        )
    )
    fig.add_hline(y=25, line_dash="dot", line_color=STEEL, annotation_text="Fair (25 ug/m3)", annotation_position="top left")
    fig.add_hline(y=35, line_dash="dot", line_color="#C0392B", annotation_text="Unhealthy+ (35 ug/m3)", annotation_position="top left")
    y_max = max(42.0, float(y_vals.max()) + 6.0)
    fig.update_layout(
        height=220,
        margin=dict(l=12, r=12, t=18, b=10),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        dragmode=False,
        xaxis=dict(showgrid=False, title=None, tickfont=dict(size=11, color=MUTED)),
        yaxis=dict(range=[0, y_max], gridcolor="rgba(74,126,199,0.14)", title="ug/m3", tickfont=dict(size=11, color=MUTED)),
        showlegend=False,
        hoverlabel=dict(bgcolor=NAVY_DEEP, font_color="#FFFFFF"),
    )
    return fig


# ---------------------------------------------------------------------------
# Sidebar data source selector
# ---------------------------------------------------------------------------


def load_inputs_from_sidebar() -> tuple[
    pd.DataFrame | None, pd.DataFrame | None, pd.DataFrame | None, bool
]:
    st.sidebar.header("Data Source")
    default_folder = discover_default_folder()
    has_local = (
        (Path(default_folder) / "evaluation" / "replay_forecasts.csv").exists()
        or (Path(default_folder) / "data" / "model_ready_hourly.csv").exists()
    )
    mode = st.sidebar.radio(
        "Load data from",
        ["Demo placeholder data", "Local folder", "Upload files"],
        index=1 if has_local else 0,
    )

    if mode == "Demo placeholder data":
        replay_df, ready_df, alerts_df = generate_placeholder_data()
        st.sidebar.caption("Using synthetic sample data (14 Aug 2024 to 23 Nov 2026). Switch modes once your CSVs are ready.")
        return replay_df, ready_df, alerts_df, True

    replay_df = ready_df = alerts_df = None
    replay_src = ready_src = alerts_src = None

    if mode == "Local folder":
        folder_str = st.sidebar.text_input(
            "AQI_Watch folder path",
            value=default_folder,
            help="Folder containing data/, evaluation/, and ensemble_binary/ subfolders.",
        )
        folder = Path(folder_str).expanduser()
        if (folder / "evaluation" / "replay_forecasts.csv").exists():
            replay_src = folder / "evaluation" / "replay_forecasts.csv"
        if (folder / "data" / "model_ready_hourly.csv").exists():
            ready_src = folder / "data" / "model_ready_hourly.csv"
        if (folder / "ensemble_binary" / "alert_predictions.csv").exists():
            alerts_src = folder / "ensemble_binary" / "alert_predictions.csv"
    else:
        replay_src = st.sidebar.file_uploader("evaluation/replay_forecasts.csv", type="csv")
        ready_src = st.sidebar.file_uploader("data/model_ready_hourly.csv (optional)", type="csv")
        alerts_src = st.sidebar.file_uploader("ensemble_binary/alert_predictions.csv (optional)", type="csv")

    for label, src, loader, slot in [
        ("replay_forecasts.csv", replay_src, load_replay_forecasts, "replay"),
        ("model_ready_hourly.csv", ready_src, load_model_ready, "ready"),
        ("alert_predictions.csv", alerts_src, load_alert_predictions, "alerts"),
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

    st.sidebar.caption(
        "\n".join([
            f"- `model_ready_hourly.csv`: {'Loaded' if ready_df is not None else 'Not found'}",
            f"- `replay_forecasts.csv`: {'Loaded' if replay_df is not None else 'Not found'}",
            f"- `alert_predictions.csv`: {'Loaded' if alerts_df is not None else 'Not found (optional)'}",
        ])
    )
    return replay_df, ready_df, alerts_df, False


# ---------------------------------------------------------------------------
# Main app
# ---------------------------------------------------------------------------


def main() -> None:
    st.set_page_config(
        page_title="AQI Watch | Yearly PM2.5 Heatmap",
        layout="wide",
    )
    inject_theme_css()

    replay_df, ready_df, alerts_df, is_demo = load_inputs_from_sidebar()
    render_hero(is_demo=is_demo)

    if replay_df is None and ready_df is None and alerts_df is None:
        st.info("Select Demo placeholder data, Local folder, or Upload files in the sidebar to begin.")
        return

    st.sidebar.divider()
    st.sidebar.header("Heatmap Controls")

    layer_options = []
    if replay_df is not None or alerts_df is not None:
        layer_options.append("Predicted Risk")
    if ready_df is not None:
        layer_options.append("Actual PM2.5")

    display_choice = st.sidebar.selectbox("Display layer", layer_options, index=0)
    is_pm_layer = display_choice == "Actual PM2.5"

    horizon = st.sidebar.selectbox(
        "Forecast horizon",
        HORIZONS,
        format_func=lambda h: f"{h} hours ahead",
        disabled=is_pm_layer,
    )

    period_filter = st.sidebar.radio(
        "Period",
        ["All available", "Test only", "Training / Validation"],
        index=0,
    )

    if is_pm_layer:
        effective_layer = "Daily Mean PM2.5 (ug/m3)"
    elif not is_demo and period_filter == "Training / Validation" and alerts_df is not None:
        effective_layer = "24h warning ensemble"
        st.sidebar.caption(
            "Logistic Regression forecasts cover the test set only; showing the warning ensemble for Training / Validation."
        )
    elif replay_df is not None and alerts_df is not None and horizon == 24:
        effective_layer = "Combined (LR + 24h warning)"
    elif replay_df is not None:
        effective_layer = "Logistic Regression (3-class)"
        if alerts_df is not None and horizon != 24:
            st.sidebar.caption(
                "Ensemble warning votes apply to the 24-hour horizon; showing Logistic Regression for this horizon."
            )
    else:
        effective_layer = "24h warning ensemble"

    palette_name = st.sidebar.radio(
        "Color scale",
        ["Blue-to-Red (DENR)", "Blue & white scale", "Classic DENR (Green-Red)"],
        index=0,
    )
    date_basis = st.sidebar.radio(
        "Place each record on its",
        ["Target date", "Issue date"],
        index=1 if is_pm_layer else 0,
    )

    agg_rule = st.sidebar.radio(
        "Daily class rule",
        ["Worst hour (peak risk)", "Most frequent class (mode)"],
        index=0,
        disabled=(is_pm_layer or effective_layer == "24h warning ensemble"),
    )

    hourly_df = build_hourly_view(
        replay_df, ready_df, alerts_df, horizon, date_basis, period_filter, is_demo=is_demo
    )
    if hourly_df.empty:
        st.warning("No rows available for the selected filters.")
        return

    daily_df = aggregate_daily(hourly_df, effective_layer, agg_rule)
    all_years = sorted({d.year for d in daily_df["cal_date"]})
    year_choice = st.sidebar.multiselect("Years to show", options=all_years, default=all_years)
    years_to_show = sorted(year_choice) if year_choice else all_years

    show_eval = st.sidebar.checkbox(
        "Show technical evaluation details",
        value=False,
        help="Adds raw hourly counts, Logistic Regression vs. actual labels, and ensemble votes to hover tooltips.",
    )

    vis_daily = daily_df[daily_df["cal_date"].map(lambda d: d.year in years_to_show)].copy()
    vis_hourly = hourly_df[hourly_df["cal_date"].map(lambda d: d.year in years_to_show)].copy()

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
            ("Warning Days", f"{int((vis_daily['z'] == 2).sum()):,}", ">= 2 of 3 voters"),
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

    daily_lookup = {row["cal_date"]: row for row in vis_daily.to_dict(orient="records")}
    render_yearly_heatmap_card(
        daily_lookup=daily_lookup,
        years=years_to_show,
        layer=effective_layer,
        palette_name=palette_name,
        horizon=horizon,
        is_demo=is_demo,
        show_eval=show_eval,
    )

    # Day inspector
    _html_block(
        '<div class="section-kicker">Day Inspector</div>'
        '<div class="section-title">Inspect Any Day, 24-72h Outlook &amp; Guidance</div>'
    )
    available_dates = sorted(vis_daily["cal_date"].tolist())
    default_day = date(2026, 9, 1) if date(2026, 9, 1) in daily_lookup else available_dates[-1]

    col_d1, col_d2 = st.columns([1.4, 2.6])
    with col_d1:
        picked_date = st.date_input(
            "Jump to date",
            value=default_day,
            min_value=available_dates[0],
            max_value=available_dates[-1],
        )
    if picked_date not in daily_lookup:
        nearest = min(available_dates, key=lambda d: abs((d - picked_date).days))
        st.caption(f"No data on {picked_date.strftime('%Y-%m-%d')}. Showing nearest available day: {nearest.strftime('%Y-%m-%d')}.")
        selected_day = nearest
    else:
        selected_day = picked_date

    with col_d2:
        info_sel = daily_lookup[selected_day]
        pm_txt = f" | Mean {info_sel['pm_mean']:.1f}, Max {info_sel['pm_max']:.1f} ug/m3" if pd.notna(info_sel["pm_mean"]) else ""
        st.markdown(f"**{selected_day.strftime('%A, %B %d, %Y')}**  \nStatus: **{info_sel['label']}**{pm_txt} ({info_sel['n_hours']}h)")

    render_horizon_outlook(
        replay_df, ready_df, alerts_df, selected_day, date_basis, period_filter,
        effective_layer, agg_rule, palette_name, is_demo=is_demo,
    )

    render_advisories(daily_lookup[selected_day]["label"])

    day_df = vis_hourly[vis_hourly["cal_date"] == selected_day].copy()
    render_hourly_capsules(day_df, date_basis, effective_layer, palette_name, show_eval=show_eval)

    trend_fig = build_pm25_trend(day_df, date_basis)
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
        if day_df["warning_flag"].notna().any():
            for voter in VOTER_COLS:
                table_df[voter] = day_df[voter].astype("Int64")
            table_df["Majority vote"] = np.where(day_df["warning_flag"] == 1, "Warning", "No")
        st.dataframe(table_df, **stretch_kwargs(), hide_index=True)

    export_cols = [
        "cal_date", "label", "n_hours", "pm_mean", "pm_max",
        "pred_good", "pred_fair", "pred_unh", "act_unh", "warn_hours",
    ]
    st.download_button(
        "Download daily heatmap CSV",
        data=vis_daily[export_cols].to_csv(index=False).encode("utf-8"),
        file_name="aqi_watch_yearly_heatmap.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    main()
