"""E-Commerce Delivery & Customer Experience Analytics Dashboard.

Commercial-grade Business Intelligence SaaS application built with Streamlit,
Plotly, Pandas, and PostgreSQL (Olist Brazilian E-Commerce dataset).
"""

import datetime
import html
import os
import textwrap

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import psycopg2
import streamlit as st


# ---------------------------------------------------------------------------
# PAGE CONFIGURATION & DESIGN SYSTEM
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Olist BI | E-Commerce Analytics",
    page_icon=":material/analytics:",
    layout="wide",
    initial_sidebar_state="expanded",
)

PALETTE = {
    "bg": "#0B1120",
    "sidebar": "#101827",
    "card": "#151F32",
    "card_hover": "#19253B",
    "border": "#1E293B",
    "border_hover": "#334155",
    "text": "#F8FAFC",
    "text_muted": "#94A3B8",
    "text_dim": "#64748B",
    "blue": "#38BDF8",
    "blue_deep": "#2563EB",
    "cyan": "#22D3EE",
    "violet": "#818CF8",
    "success": "#10B981",
    "warning": "#F59E0B",
    "danger": "#F43F5E",
}

CHART_SEQUENCE = [
    "#38BDF8",
    "#22D3EE",
    "#818CF8",
    "#2563EB",
    "#10B981",
    "#A78BFA",
    "#0EA5E9",
    "#64748B",
]

# Grouped sidebar navigation definition: (group_label, [(page_name, material_icon)])
NAV_GROUPS: list[tuple[str | None, list[tuple[str, str]]]] = [
    (None, [("Overview", ":material/space_dashboard:")]),
    (
        "Analytics",
        [
            ("Revenue", ":material/monitoring:"),
            ("Products", ":material/inventory_2:"),
            ("Customers", ":material/group:"),
            ("Delivery", ":material/local_shipping:"),
            ("Satisfaction", ":material/star:"),
            ("Sellers", ":material/storefront:"),
        ],
    ),
    ("Intelligence", [("Business Insights", ":material/lightbulb:")]),
]

NAV_ITEMS = [page for _, items in NAV_GROUPS for page, _ in items]

# Crisp 16px vector icons for KPI cards
ICONS = {
    "orders": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/>'
        '<path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>'
    ),
    "revenue": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<line x1="12" x2="12" y1="2" y2="22"/>'
        '<path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/></svg>'
    ),
    "customers": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
        '<circle cx="9" cy="7" r="4"/>'
        '<path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>'
    ),
    "aov": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" x2="22" y1="10" y2="10"/></svg>'
    ),
    "rating": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 '
        '5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>'
    ),
    "delivery": (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/>'
        '<path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/>'
        '<circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/></svg>'
    ),
}


def inject_design_system() -> None:
    """Apply Stripe/Linear-inspired dark navy SaaS design tokens and responsive CSS."""
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            -webkit-font-smoothing: antialiased;
        }}
        .stApp {{
            background-color: {PALETTE["bg"]};
            color: {PALETTE["text"]};
        }}
        .block-container {{
            padding: 1.15rem 1.85rem 2.25rem 1.85rem;
            max-width: 100%;
        }}

        /* Sidebar Surface & Navigation */
        section[data-testid="stSidebar"] {{
            background-color: {PALETTE["sidebar"]};
            border-right: 1px solid {PALETTE["border"]};
        }}
        section[data-testid="stSidebar"] > div:first-child {{
            padding-top: 0.9rem;
        }}
        .sidebar-brand {{
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding: 0.25rem 0.1rem 0.85rem 0.1rem;
            border-bottom: 1px solid {PALETTE["border"]};
            margin-bottom: 0.75rem;
        }}
        .sidebar-mark {{
            width: 30px;
            height: 30px;
            border-radius: 8px;
            background-color: rgba(56, 189, 248, 0.12);
            border: 1px solid rgba(56, 189, 248, 0.35);
            color: {PALETTE["blue"]};
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 700;
            font-size: 0.78rem;
            letter-spacing: 0.03em;
            flex-shrink: 0;
        }}
        .sidebar-title {{
            font-size: 0.9rem;
            font-weight: 600;
            color: {PALETTE["text"]};
            line-height: 1.2;
        }}
        .sidebar-sub {{
            font-size: 0.71rem;
            color: {PALETTE["text_muted"]};
        }}
        .nav-group-label {{
            font-size: 0.67rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: {PALETTE["text_dim"]};
            margin: 0.75rem 0 0.28rem 0.2rem;
        }}
        section[data-testid="stSidebar"] div[data-testid="stButton"] {{
            margin-bottom: -0.35rem;
        }}
        section[data-testid="stSidebar"] button[kind="secondary"] {{
            background-color: transparent;
            border: 1px solid transparent;
            border-radius: 8px;
            color: {PALETTE["text_muted"]};
            justify-content: flex-start;
            padding: 0.42rem 0.65rem;
            font-size: 0.84rem;
            font-weight: 500;
            transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;
        }}
        section[data-testid="stSidebar"] button[kind="secondary"]:hover {{
            background-color: rgba(255, 255, 255, 0.04);
            border-color: {PALETTE["border"]};
            color: {PALETTE["text"]};
        }}
        section[data-testid="stSidebar"] button[kind="primary"] {{
            background-color: rgba(56, 189, 248, 0.12);
            border: 1px solid rgba(56, 189, 248, 0.30);
            border-left: 3px solid {PALETTE["blue"]};
            border-radius: 8px;
            color: {PALETTE["text"]};
            justify-content: flex-start;
            padding: 0.42rem 0.65rem;
            font-size: 0.84rem;
            font-weight: 600;
        }}
        /* Keep Apply Filters CTA crisp inside form */
        section[data-testid="stSidebar"] div[data-testid="stFormSubmitButton"] button {{
            background-color: {PALETTE["blue_deep"]};
            border: 1px solid rgba(56, 189, 248, 0.35);
            color: #FFFFFF;
            justify-content: center;
            font-weight: 600;
        }}
        section[data-testid="stSidebar"] div[data-testid="stFormSubmitButton"] button:hover {{
            background-color: #1D4ED8;
            border-color: {PALETTE["blue"]};
        }}
        .sidebar-db-card {{
            background-color: rgba(11, 17, 32, 0.65);
            border: 1px solid {PALETTE["border"]};
            border-radius: 9px;
            padding: 0.6rem 0.72rem;
            font-size: 0.74rem;
            color: {PALETTE["text_muted"]};
            line-height: 1.45;
            margin-top: 0.5rem;
        }}

        /* Top Header Bar */
        .app-header {{
            background-color: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 12px;
            padding: 1rem 1.3rem;
            margin-bottom: 0.75rem;
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 0.9rem;
            box-shadow: 0 2px 10px rgba(2, 6, 23, 0.28);
        }}
        .header-kicker {{
            font-size: 0.69rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: {PALETTE["blue"]};
            margin-bottom: 0.18rem;
        }}
        .header-title {{
            font-size: 1.35rem;
            font-weight: 700;
            color: {PALETTE["text"]};
            letter-spacing: -0.02em;
            line-height: 1.2;
            margin: 0 0 0.15rem 0;
        }}
        .header-sub {{
            font-size: 0.81rem;
            color: {PALETTE["text_muted"]};
            margin: 0;
        }}
        .header-right {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.55rem;
        }}
        .header-date-pill {{
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            padding: 0.36rem 0.72rem;
            border-radius: 8px;
            font-size: 0.75rem;
            font-weight: 500;
            color: {PALETTE["text"]};
            background-color: {PALETTE["bg"]};
            border: 1px solid {PALETTE["border"]};
            font-variant-numeric: tabular-nums;
        }}
        .db-pill {{
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            padding: 0.36rem 0.78rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 500;
            color: {PALETTE["text"]};
            background-color: {PALETTE["bg"]};
            border: 1px solid {PALETTE["border_hover"]};
        }}
        .db-dot {{
            width: 7px;
            height: 7px;
            border-radius: 50%;
            display: inline-block;
        }}
        .db-dot.ok {{ background-color: {PALETTE["success"]}; box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.18); }}
        .db-dot.warn {{ background-color: {PALETTE["warning"]}; box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.18); }}
        .db-dot.err {{ background-color: {PALETTE["danger"]}; box-shadow: 0 0 0 3px rgba(244, 63, 94, 0.18); }}

        /* Active Filter Chips Strip */
        .chips-bar {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.45rem;
            margin-bottom: 1rem;
        }}
        .chips-label {{
            font-size: 0.72rem;
            font-weight: 600;
            color: {PALETTE["text_dim"]};
            text-transform: uppercase;
            letter-spacing: 0.06em;
            margin-right: 0.15rem;
        }}
        .filter-chip {{
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            padding: 0.24rem 0.62rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 500;
            color: #E2E8F0;
            background-color: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]};
        }}
        .filter-chip strong {{
            color: {PALETTE["blue"]};
            font-weight: 600;
        }}

        /* Section Headings */
        .section-heading {{
            margin: 0.15rem 0 0.7rem 0;
        }}
        .section-heading h3 {{
            font-size: 1.04rem;
            font-weight: 600;
            color: {PALETTE["text"]};
            letter-spacing: -0.01em;
            margin: 0 0 0.14rem 0;
        }}
        .section-heading p {{
            font-size: 0.8rem;
            color: {PALETTE["text_muted"]};
            margin: 0;
        }}

        /* KPI Cards */
        .kpi-card {{
            background-color: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 12px;
            padding: 0.95rem 1rem;
            height: 100%;
            box-shadow: 0 2px 10px rgba(2, 6, 23, 0.24);
            transition: border-color 0.16s ease, background-color 0.16s ease, transform 0.16s ease;
        }}
        .kpi-card:hover {{
            border-color: {PALETTE["border_hover"]};
            background-color: {PALETTE["card_hover"]};
            transform: translateY(-1px);
        }}
        .kpi-top {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 0.5rem;
        }}
        .kpi-title {{
            font-size: 0.74rem;
            font-weight: 600;
            color: {PALETTE["text_muted"]};
            letter-spacing: 0.01em;
        }}
        .kpi-icon {{
            width: 28px;
            height: 28px;
            border-radius: 7px;
            display: flex;
            align-items: center;
            justify-content: center;
            background-color: rgba(56, 189, 248, 0.09);
            border: 1px solid rgba(56, 189, 248, 0.20);
        }}
        .kpi-value {{
            font-size: 1.48rem;
            font-weight: 700;
            color: {PALETTE["text"]};
            font-variant-numeric: tabular-nums;
            letter-spacing: -0.02em;
            line-height: 1.18;
            margin-bottom: 0.35rem;
        }}
        .kpi-meta {{
            display: flex;
            flex-direction: column;
            gap: 0.24rem;
        }}
        .kpi-desc {{
            font-size: 0.73rem;
            color: {PALETTE["text_muted"]};
            line-height: 1.3;
        }}
        .kpi-delta {{
            display: inline-block;
            width: fit-content;
            font-size: 0.70rem;
            font-weight: 600;
            padding: 0.14rem 0.45rem;
            border-radius: 6px;
            font-variant-numeric: tabular-nums;
        }}
        .kpi-delta.pos {{ color: {PALETTE["success"]}; background-color: rgba(16, 185, 129, 0.12); }}
        .kpi-delta.neg {{ color: {PALETTE["danger"]}; background-color: rgba(244, 63, 94, 0.12); }}
        .kpi-delta.neutral {{ color: {PALETTE["text_muted"]}; background-color: rgba(148, 163, 184, 0.12); }}

        /* Rounded Chart Containers */
        div[data-testid="stPlotlyChart"] {{
            background-color: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 12px;
            padding: 0.55rem 0.7rem 0.25rem 0.7rem;
            box-shadow: 0 2px 10px rgba(2, 6, 23, 0.22);
            transition: border-color 0.16s ease;
        }}
        div[data-testid="stPlotlyChart"]:hover {{
            border-color: {PALETTE["border_hover"]};
        }}

        /* Insight Cards */
        .insight-card {{
            background-color: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]};
            border-left: 3px solid {PALETTE["blue"]};
            border-radius: 11px;
            padding: 0.95rem 1.1rem;
            margin-bottom: 0.75rem;
            box-shadow: 0 2px 10px rgba(2, 6, 23, 0.22);
            transition: border-color 0.16s ease, background-color 0.16s ease;
        }}
        .insight-card:hover {{
            border-color: {PALETTE["border_hover"]};
            background-color: {PALETTE["card_hover"]};
        }}
        .insight-card.success {{ border-left-color: {PALETTE["success"]}; }}
        .insight-card.warning {{ border-left-color: {PALETTE["warning"]}; }}
        .insight-card.violet {{ border-left-color: {PALETTE["violet"]}; }}
        .insight-card.cyan {{ border-left-color: {PALETTE["cyan"]}; }}
        .insight-tag {{
            font-size: 0.67rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.07em;
            color: {PALETTE["text_dim"]};
            margin-bottom: 0.2rem;
        }}
        .insight-title {{
            font-size: 0.9rem;
            font-weight: 600;
            color: {PALETTE["text"]};
            margin-bottom: 0.28rem;
        }}
        .insight-body {{
            font-size: 0.82rem;
            color: #CBD5E1;
            line-height: 1.5;
        }}

        /* Download Buttons */
        div[data-testid="stDownloadButton"] button {{
            background-color: {PALETTE["card"]};
            border: 1px solid {PALETTE["border_hover"]};
            border-radius: 9px;
            color: {PALETTE["text"]};
            font-size: 0.82rem;
            font-weight: 500;
            padding: 0.55rem 0.85rem;
            transition: border-color 0.15s ease, background-color 0.15s ease;
        }}
        div[data-testid="stDownloadButton"] button:hover {{
            background-color: {PALETTE["card_hover"]};
            border-color: {PALETTE["blue"]};
            color: #FFFFFF;
        }}

        div[data-testid="stMetric"] {{
            background-color: {PALETTE["card"]};
            border: 1px solid {PALETTE["border"]};
            border-radius: 10px;
            padding: 0.78rem 0.95rem;
        }}
        hr {{
            border-color: {PALETTE["border"]};
            margin: 1.15rem 0;
        }}

        /* Empty-State Chart Card */
        .empty-chart-card {{
            background-color: {PALETTE["card"]};
            border: 1px dashed {PALETTE["border_hover"]};
            border-radius: 12px;
            padding: 1.5rem 1.25rem;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            text-align: center;
        }}
        .empty-chart-title {{
            font-size: 0.92rem;
            font-weight: 600;
            color: {PALETTE["text"]};
            margin-bottom: 0.25rem;
        }}
        .empty-chart-msg {{
            font-size: 0.8rem;
            color: {PALETTE["text_muted"]};
            max-width: 320px;
            line-height: 1.45;
        }}

        /* Responsive wrapping for tablet & mobile */
        @media (max-width: 1120px) {{
            .block-container {{
                padding: 1rem 1.15rem 1.75rem 1.15rem;
            }}
            div[data-testid="stHorizontalBlock"] {{
                flex-wrap: wrap;
            }}
            div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
                min-width: 220px;
            }}
        }}
        @media (max-width: 640px) {{
            .block-container {{
                padding: 0.75rem 0.85rem 1.5rem 0.85rem;
            }}
            .app-header {{
                padding: 0.85rem 1rem;
            }}
            .header-title {{
                font-size: 1.15rem;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_section_header(title: str, subtitle: str) -> None:
    """Render a clean section title and descriptive subtitle."""
    st.markdown(
        f"""
        <div class="section-heading">
            <h3>{html.escape(title)}</h3>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_chart_card(title: str, message: str, height: int = 350) -> None:
    """Render a friendly empty-state container matching chart card height."""
    st.markdown(
        f"""
        <div class="empty-chart-card" style="min-height: {height}px;">
            <div class="empty-chart-title">{html.escape(title)}</div>
            <div class="empty-chart-msg">{html.escape(message)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    title: str,
    value: str,
    description: str,
    icon_key: str,
    accent: str = PALETTE["blue"],
    delta_text: str | None = None,
    delta_tone: str = "neutral",
) -> None:
    """Render a proportional SaaS KPI card with icon, metric, description, and optional delta."""
    icon_svg = ICONS.get(icon_key, ICONS["orders"])
    delta_html = (
        f'<span class="kpi-delta {delta_tone}">{html.escape(delta_text)}</span>'
        if delta_text
        else ""
    )
    st.markdown(
    textwrap.dedent(
        f"""
        <div class="kpi-card">
            <div class="kpi-top">
                <span class="kpi-title">{html.escape(title)}</span>
                <span class="kpi-icon" style="color: {accent};">{icon_svg}</span>
            </div>
            <div class="kpi-value">{html.escape(value)}</div>
            <div class="kpi-meta">
                {delta_html}
                <span class="kpi-desc">{html.escape(description)}</span>
            </div>
        </div>
        """
    ),
    unsafe_allow_html=True,
)

def style_plotly_fig(
    fig: go.Figure,
    height: int = 410,
    show_legend: bool = False,
) -> go.Figure:
    """Apply consistent SaaS dark styling, Inter typography, and clean tooltips."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor=PALETTE["card"],
        plot_bgcolor=PALETTE["card"],
        font=dict(
            family="Inter, -apple-system, BlinkMacSystemFont, sans-serif",
            color=PALETTE["text"],
            size=12,
        ),
        title=dict(
            font=dict(size=14, color=PALETTE["text"]),
            x=0.01,
            xanchor="left",
            y=0.96,
        ),
        height=height,
        margin=dict(l=20, r=20, t=54, b=28),
        showlegend=show_legend,
        legend=dict(
            bgcolor="rgba(16, 24, 39, 0.85)",
            bordercolor=PALETTE["border"],
            borderwidth=1,
            font=dict(size=11, color=PALETTE["text_muted"]),
        ),
        hoverlabel=dict(
            bgcolor=PALETTE["bg"],
            bordercolor=PALETTE["blue"],
            font=dict(color=PALETTE["text"], size=12),
        ),
    )
    fig.update_xaxes(
        gridcolor="rgba(30, 41, 59, 0.72)",
        zerolinecolor=PALETTE["border"],
        tickfont=dict(size=11, color=PALETTE["text_muted"]),
        title_font=dict(size=11, color=PALETTE["text_muted"]),
    )
    fig.update_yaxes(
        gridcolor="rgba(30, 41, 59, 0.72)",
        zerolinecolor=PALETTE["border"],
        tickfont=dict(size=11, color=PALETTE["text_muted"]),
        title_font=dict(size=11, color=PALETTE["text_muted"]),
    )
    return fig


# ---------------------------------------------------------------------------
# DATABASE CONNECTION & CREDENTIAL MANAGEMENT
# ---------------------------------------------------------------------------


def _read_streamlit_secrets() -> dict[str, str]:
    """Safely extract PostgreSQL settings from `st.secrets` when a secrets file exists."""
    try:
        secrets_obj = st.secrets
        if hasattr(secrets_obj, "load_if_toml_exists") and not secrets_obj.load_if_toml_exists():
            return {}
    except Exception:
        return {}

    extracted: dict[str, str] = {}
    try:
        candidate_sections = []
        for section_name in ("postgres", "postgresql", "database"):
            if section_name in secrets_obj:
                candidate_sections.append(secrets_obj[section_name])
        if "connections" in secrets_obj and "postgresql" in secrets_obj["connections"]:
            candidate_sections.append(secrets_obj["connections"]["postgresql"])
        candidate_sections.append(secrets_obj)

        key_aliases = {
            "host": ("host", "PGHOST", "POSTGRES_HOST"),
            "port": ("port", "PGPORT", "POSTGRES_PORT"),
            "database": ("database", "dbname", "PGDATABASE", "POSTGRES_DB"),
            "user": ("user", "username", "PGUSER", "POSTGRES_USER"),
            "password": ("password", "PGPASSWORD", "POSTGRES_PASSWORD"),
        }

        for section in candidate_sections:
            if not hasattr(section, "__contains__"):
                continue
            for target_key, aliases in key_aliases.items():
                if target_key in extracted:
                    continue
                for alias in aliases:
                    if alias in section and section[alias] is not None:
                        val = str(section[alias]).strip()
                        if val:
                            extracted[target_key] = val
                            break
    except Exception:
        return {}

    return extracted


def resolve_db_config() -> dict[str, str | None]:
    """Resolve DB config from Session UI -> Streamlit Secrets -> Env Vars -> Defaults."""
    session_creds = st.session_state.get("db_credentials") or {}
    secrets_creds = _read_streamlit_secrets()

    env_creds = {
        "host": os.getenv("PGHOST") or os.getenv("POSTGRES_HOST"),
        "port": os.getenv("PGPORT") or os.getenv("POSTGRES_PORT"),
        "database": os.getenv("PGDATABASE") or os.getenv("POSTGRES_DB"),
        "user": os.getenv("PGUSER") or os.getenv("POSTGRES_USER"),
        "password": os.getenv("PGPASSWORD") or os.getenv("POSTGRES_PASSWORD"),
    }

    defaults = {
        "host": "localhost",
        "port": "5432",
        "database": "ecommerce_analytics",
        "user": "postgres",
    }

    def pick(field: str) -> str | None:
        for src in (session_creds, secrets_creds, env_creds):
            val = src.get(field)
            if val is not None and str(val).strip() != "":
                return str(val).strip()
        return defaults.get(field)

    password = pick("password")
    if session_creds.get("password"):
        source = "Session Auth"
    elif secrets_creds.get("password"):
        source = "Streamlit Secrets"
    elif env_creds.get("password"):
        source = "Environment"
    else:
        source = "Local Auth"

    return {
        "host": pick("host") or "localhost",
        "port": pick("port") or "5432",
        "database": pick("database") or "ecommerce_analytics",
        "user": pick("user") or "postgres",
        "password": password,
        "source": source,
    }


def sanitize_db_error(error: Exception, db_config: dict[str, str | None]) -> tuple[str, str]:
    """Classify a database exception into (status_kind, safe_user_message) without leaking passwords."""
    raw_msg = str(error)
    secret = db_config.get("password")
    if secret:
        raw_msg = raw_msg.replace(secret, "***")

    lower = raw_msg.lower()
    user = db_config.get("user") or "postgres"
    host = db_config.get("host") or "localhost"
    port = db_config.get("port") or "5432"
    database = db_config.get("database") or "ecommerce_analytics"

    if "no password supplied" in lower or "fe_sendauth" in lower:
        return (
            "auth_required",
            f"PostgreSQL authentication is required for user '{user}' on {host}:{port}/{database}. "
            "Enter your password below to establish a session.",
        )

    if "password authentication failed" in lower:
        return (
            "auth_failed",
            f"Password authentication failed for user '{user}' on {host}:{port}/{database}. "
            "Verify your credentials or update PGPASSWORD / .streamlit/secrets.toml.",
        )

    if "does not exist" in lower and "database" in lower:
        return (
            "conn_error",
            f"Database '{database}' was not found on {host}:{port}. Verify the database name and retry.",
        )

    if "could not connect" in lower or "connection refused" in lower or "timeout" in lower:
        return (
            "conn_error",
            f"Unable to reach PostgreSQL at {host}:{port}. Ensure the server is running and accessible.",
        )

    return ("conn_error", f"Database connection failed: {raw_msg.strip()}")


def render_app_header(
    active_page: str,
    db_status: str,
    db_config: dict[str, str | None],
    date_label: str | None = None,
) -> None:
    """Render top SaaS header with workspace title, subtitle, date window, and DB indicator."""
    host = html.escape(str(db_config.get("host") or "localhost"))
    port = html.escape(str(db_config.get("port") or "5432"))
    database = html.escape(str(db_config.get("database") or "ecommerce_analytics"))
    source = html.escape(str(db_config.get("source") or "Local Auth"))

    if db_status == "connected":
        dot_cls = "ok"
        status_label = f"PostgreSQL Connected · {database} ({host}:{port}) · {source}"
    elif db_status == "auth_required":
        dot_cls = "warn"
        status_label = f"Password Required · {database} ({host}:{port})"
    else:
        dot_cls = "err"
        status_label = f"Connection Failed · {database} ({host}:{port})"

    date_pill_html = (
        f'<span class="header-date-pill">Period: {html.escape(date_label)}</span>'
        if date_label
        else ""
    )

    st.markdown(
        f"""
        <div class="app-header">
            <div>
                <div class="header-kicker">E-Commerce Intelligence / {html.escape(active_page)}</div>
                <div class="header-title">Delivery &amp; Customer Experience Analytics</div>
                <p class="header-sub">
                    Real-time marketplace metrics across orders, revenue, logistics, sellers, and customer satisfaction
                </p>
            </div>
            <div class="header-right">
                {date_pill_html}
                <span class="db-pill">
                    <span class="db-dot {dot_cls}"></span>
                    {status_label}
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_filter_chips(filter_meta: dict, matching_orders: int) -> None:
    """Render active filter selections as compact SaaS chips."""
    start_str = str(filter_meta["start_date"])
    end_str = str(filter_meta["end_date"])

    sel_states = filter_meta["selected_states"]
    all_states_cnt = filter_meta["all_states_count"]
    if len(sel_states) == all_states_cnt:
        states_chip = f"All ({all_states_cnt})"
    elif len(sel_states) <= 4:
        states_chip = ", ".join(sel_states) if sel_states else "None"
    else:
        states_chip = f"{len(sel_states)} of {all_states_cnt} selected"

    sel_statuses = filter_meta["selected_statuses"]
    all_statuses_cnt = filter_meta["all_statuses_count"]
    if len(sel_statuses) == all_statuses_cnt:
        status_chip = f"All ({all_statuses_cnt})"
    elif len(sel_statuses) <= 3:
        status_chip = ", ".join(sel_statuses) if sel_statuses else "None"
    else:
        status_chip = f"{len(sel_statuses)} of {all_statuses_cnt} selected"

    st.markdown(
        f"""
        <div class="chips-bar">
            <span class="chips-label">Active Filters</span>
            <span class="filter-chip"><strong>Dates</strong> {html.escape(start_str)} to {html.escape(end_str)}</span>
            <span class="filter-chip"><strong>States</strong> {html.escape(states_chip)}</span>
            <span class="filter-chip"><strong>Status</strong> {html.escape(status_chip)}</span>
            <span class="filter-chip"><strong>Scope</strong> {matching_orders:,} orders</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_connection_form(
    db_config: dict[str, str | None],
    error_kind: str,
    error_message: str,
) -> None:
    """Render a secure PostgreSQL login form when credentials are missing or invalid."""
    if error_kind == "auth_required":
        st.info(error_message)
    else:
        st.error(error_message)

    with st.form("postgres_credentials_form", clear_on_submit=False):
        st.markdown("#### Connect to PostgreSQL")
        st.caption(
            "Credentials entered here remain in active Streamlit session memory only "
            "and are never written to disk or logged."
        )

        col1, col2 = st.columns(2)
        with col1:
            host_input = st.text_input("Host", value=str(db_config["host"]))
            db_input = st.text_input("Database", value=str(db_config["database"]))
        with col2:
            port_input = st.text_input("Port", value=str(db_config["port"]))
            user_input = st.text_input("User", value=str(db_config["user"]))

        password_input = st.text_input(
            "PostgreSQL Password",
            type="password",
            placeholder="Enter password for PostgreSQL user",
        )

        submitted = st.form_submit_button("Connect to Database", type="primary")
        if submitted:
            if not password_input:
                st.warning("Please enter your PostgreSQL password before connecting.")
            else:
                st.session_state["db_credentials"] = {
                    "host": host_input.strip() or "localhost",
                    "port": port_input.strip() or "5432",
                    "database": db_input.strip() or "ecommerce_analytics",
                    "user": user_input.strip() or "postgres",
                    "password": password_input,
                }
                load_data.clear()
                st.rerun()

    with st.expander("Configure via environment variables or Streamlit secrets"):
        st.markdown(
            """
            - **Environment variables:** export `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, and `PGPASSWORD` before starting Streamlit.
            - **Streamlit secrets:** add `.streamlit/secrets.toml` (gitignored) with a `[postgres]` section for `host`, `port`, `database`, `user`, and `password`.
            """
        )


@st.cache_data(ttl=600, show_spinner="Loading analytical tables from PostgreSQL...")
def load_data(
    host: str,
    port: str,
    database: str,
    user: str,
    _password: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load analytical datasets from PostgreSQL without modifying schemas or tables."""
    connect_kwargs: dict[str, str] = {
        "host": host,
        "port": port,
        "database": database,
        "user": user,
    }
    if _password:
        connect_kwargs["password"] = _password

    connection = psycopg2.connect(**connect_kwargs)

    try:
        orders = pd.read_sql_query(
            """
            SELECT
                o.order_id,
                o.customer_id,
                c.customer_unique_id,
                c.customer_state,
                o.order_status,
                o.order_purchase_timestamp,
                o.order_delivered_customer_date,
                o.order_estimated_delivery_date,
                o.has_invalid_date_sequence,
                COALESCE(p.revenue, 0) AS revenue,
                COALESCE(i.item_revenue, 0) AS item_revenue,
                COALESCE(i.freight_total, 0) AS freight_total,
                COALESCE(r.avg_rating, 0) AS avg_rating,
                COALESCE(r.review_count, 0) AS review_count
            FROM orders o
            LEFT JOIN customers c
                ON o.customer_id = c.customer_id
            LEFT JOIN (
                SELECT order_id,
                       SUM(payment_value) AS revenue
                FROM order_payments
                GROUP BY order_id
            ) p ON o.order_id = p.order_id
            LEFT JOIN (
                SELECT order_id,
                       SUM(price) AS item_revenue,
                       SUM(freight_value) AS freight_total
                FROM order_items
                GROUP BY order_id
            ) i ON o.order_id = i.order_id
            LEFT JOIN (
                SELECT order_id,
                       AVG(review_score)::FLOAT AS avg_rating,
                       COUNT(*) AS review_count
                FROM order_reviews
                WHERE is_valid_review_score = TRUE
                GROUP BY order_id
            ) r ON o.order_id = r.order_id
            """,
            connection,
        )

        categories = pd.read_sql_query(
            """
            SELECT
                COALESCE(
                    t.product_category_name_english,
                    pr.product_category_name,
                    'unknown'
                ) AS category,
                oi.price,
                oi.freight_value,
                oi.order_id,
                oi.order_item_id,
                oi.seller_id,
                COALESCE(s.seller_state, 'Unknown') AS seller_state
            FROM order_items oi
            LEFT JOIN products pr
                ON oi.product_id = pr.product_id
            LEFT JOIN product_category_name_translation t
                ON pr.product_category_name = t.product_category_name
            LEFT JOIN sellers s
                ON oi.seller_id = s.seller_id
            """,
            connection,
        )

        reviews = pd.read_sql_query(
            """
            SELECT
                review_id,
                order_id,
                review_score
            FROM order_reviews
            WHERE is_valid_review_score = TRUE
            """,
            connection,
        )

        sellers = pd.read_sql_query(
            """
            SELECT
                seller_id,
                COUNT(DISTINCT order_id) AS total_orders,
                SUM(price) AS revenue
            FROM order_items
            GROUP BY seller_id
            ORDER BY revenue DESC
            LIMIT 15
            """,
            connection,
        )

        return orders, categories, reviews, sellers
    finally:
        connection.close()


# ---------------------------------------------------------------------------
# PREPROCESSING, NAVIGATION & FILTERING HELPERS
# ---------------------------------------------------------------------------


def preprocess_orders(orders_df: pd.DataFrame) -> pd.DataFrame:
    """Parse date columns and derive delivery timeliness fields safely."""
    df = orders_df.copy()

    for col in [
        "order_purchase_timestamp",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]:
        df[col] = pd.to_datetime(df[col], errors="coerce")

    df["has_invalid_date_sequence"] = df["has_invalid_date_sequence"].fillna(False).astype(bool)

    df["delivery_days"] = (
        df["order_delivered_customer_date"] - df["order_purchase_timestamp"]
    ).dt.total_seconds() / 86400.0

    df["delay_days"] = (
        df["order_delivered_customer_date"] - df["order_estimated_delivery_date"]
    ).dt.total_seconds() / 86400.0

    df["delivery_status"] = "Not Delivered"
    valid_delivery = (
        (df["order_status"] == "delivered")
        & df["order_purchase_timestamp"].notna()
        & df["order_delivered_customer_date"].notna()
        & df["order_estimated_delivery_date"].notna()
        & (~df["has_invalid_date_sequence"])
    )

    df.loc[valid_delivery, "delivery_status"] = (
        df.loc[valid_delivery, "order_delivered_customer_date"]
        <= df.loc[valid_delivery, "order_estimated_delivery_date"]
    ).map({True: "On Time", False: "Late"})

    return df


def render_sidebar_controls(
    orders: pd.DataFrame,
    categories: pd.DataFrame,
    reviews: pd.DataFrame,
    db_config: dict[str, str | None],
) -> tuple[str, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """Render grouped sidebar navigation, filter form, and DB connection controls."""
    st.sidebar.markdown(
        """
        <div class="sidebar-brand">
            <div class="sidebar-mark">OB</div>
            <div>
                <div class="sidebar-title">Olist Intelligence</div>
                <div class="sidebar-sub">E-Commerce BI Suite</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "active_page" not in st.session_state or st.session_state["active_page"] not in NAV_ITEMS:
        st.session_state["active_page"] = "Overview"

    for group_label, items in NAV_GROUPS:
        if group_label:
            st.sidebar.markdown(
                f'<div class="nav-group-label">{html.escape(group_label)}</div>',
                unsafe_allow_html=True,
            )
        for page_name, icon_name in items:
            is_active = st.session_state["active_page"] == page_name
            if st.sidebar.button(
                page_name,
                key=f"nav_{page_name}",
                icon=icon_name,
                type="primary" if is_active else "secondary",
                use_container_width=True,
            ):
                st.session_state["active_page"] = page_name
                st.rerun()

    active_page = st.session_state["active_page"]

    valid_dates = orders["order_purchase_timestamp"].dropna()
    if valid_dates.empty:
        st.error("No valid order purchase dates found in the database.")
        st.stop()

    min_date = valid_dates.min().date()
    max_date = valid_dates.max().date()
    all_states = sorted(orders["customer_state"].dropna().unique().tolist())
    all_statuses = sorted(orders["order_status"].dropna().unique().tolist())

    if "applied_date_range" not in st.session_state:
        st.session_state["applied_date_range"] = (min_date, max_date)
    if "applied_states" not in st.session_state:
        st.session_state["applied_states"] = all_states
    if "applied_statuses" not in st.session_state:
        st.session_state["applied_statuses"] = all_statuses

    st.sidebar.markdown('<div class="nav-group-label">Filters</div>', unsafe_allow_html=True)
    with st.sidebar.form("filters_form", border=False):
        date_input_val = st.date_input(
            "Purchase Date Range",
            value=st.session_state["applied_date_range"],
            min_value=min_date,
            max_value=max_date,
        )
        states_input = st.multiselect(
            "Customer State",
            options=all_states,
            default=st.session_state["applied_states"],
            placeholder="Select states...",
        )
        statuses_input = st.multiselect(
            "Order Status",
            options=all_statuses,
            default=st.session_state["applied_statuses"],
            placeholder="Select statuses...",
        )
        apply_clicked = st.form_submit_button(
            "Apply Filters",
            icon=":material/check:",
            type="primary",
            use_container_width=True,
        )

    if st.sidebar.button(
        "Reset Filters",
        key="reset_filters_btn",
        icon=":material/restart_alt:",
        use_container_width=True,
    ):
        st.session_state["applied_date_range"] = (min_date, max_date)
        st.session_state["applied_states"] = all_states
        st.session_state["applied_statuses"] = all_statuses
        st.rerun()

    if apply_clicked:
        if not isinstance(date_input_val, (tuple, list)) or len(date_input_val) != 2:
            st.sidebar.warning("Select both a start date and an end date.")
        elif date_input_val[0] > date_input_val[1]:
            st.sidebar.error("Start date cannot be after end date.")
        else:
            st.session_state["applied_date_range"] = (date_input_val[0], date_input_val[1])
            st.session_state["applied_states"] = states_input
            st.session_state["applied_statuses"] = statuses_input

    start_date, end_date = st.session_state["applied_date_range"]
    selected_states = st.session_state["applied_states"]
    selected_statuses = st.session_state["applied_statuses"]

    filter_meta = {
        "start_date": start_date,
        "end_date": end_date,
        "min_date": min_date,
        "max_date": max_date,
        "selected_states": selected_states,
        "selected_statuses": selected_statuses,
        "all_states_count": len(all_states),
        "all_statuses_count": len(all_statuses),
    }

    if not selected_states or not selected_statuses:
        filtered_orders = orders.iloc[0:0].copy()
        filtered_categories = categories.iloc[0:0].copy()
        filtered_reviews = reviews.iloc[0:0].copy()
    else:
        purchase_dates = orders["order_purchase_timestamp"].dt.date
        mask = (
            (purchase_dates >= start_date)
            & (purchase_dates <= end_date)
            & (orders["customer_state"].isin(selected_states))
            & (orders["order_status"].isin(selected_statuses))
        )
        filtered_orders = orders.loc[mask].copy()
        filtered_order_ids = filtered_orders["order_id"]

        filtered_categories = categories[
            categories["order_id"].isin(filtered_order_ids)
        ].copy()
        filtered_reviews = reviews[
            reviews["order_id"].isin(filtered_order_ids)
        ].copy()

    # Sidebar database indicator & session controls
    db_name = html.escape(str(db_config.get("database") or "ecommerce_analytics"))
    db_host = html.escape(str(db_config.get("host") or "localhost"))
    db_port = html.escape(str(db_config.get("port") or "5432"))
    db_auth = html.escape(str(db_config.get("source") or "Local Auth"))

    st.sidebar.markdown('<div class="nav-group-label">Connection</div>', unsafe_allow_html=True)
    st.sidebar.markdown(
        f"""
        <div class="sidebar-db-card">
            <span class="db-dot ok" style="margin-right: 6px;"></span>
            <strong style="color: #F8FAFC;">Connected</strong><br>
            {db_name} ({db_host}:{db_port})<br>
            Auth: {db_auth}
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.sidebar.columns(2)
    with c1:
        if st.button("Refresh", key="db_refresh_btn", icon=":material/refresh:", use_container_width=True):
            load_data.clear()
            st.rerun()
    with c2:
        if db_config.get("source") == "Session Auth":
            if st.button("Disconnect", key="db_disconnect_btn", icon=":material/logout:", use_container_width=True):
                st.session_state.pop("db_credentials", None)
                load_data.clear()
                st.rerun()

    return active_page, filtered_orders, filtered_categories, filtered_reviews, filter_meta


def compute_kpis(
    filtered_orders: pd.DataFrame,
    filtered_reviews: pd.DataFrame,
    all_orders: pd.DataFrame,
    all_reviews: pd.DataFrame,
    filter_meta: dict,
) -> dict:
    """Compute core KPIs and valid preceding-period comparisons when available."""

    def _summarize(orders_df: pd.DataFrame, reviews_df: pd.DataFrame) -> dict:
        n_orders = int(orders_df["order_id"].nunique())
        rev = float(orders_df["revenue"].sum())
        n_cust = int(orders_df["customer_unique_id"].nunique())
        aov = rev / n_orders if n_orders > 0 else 0.0

        deliv = orders_df[orders_df["delivery_status"].isin(["On Time", "Late"])].copy()
        avg_days = float(deliv["delivery_days"].mean()) if not deliv.empty else None
        ot_rate = (
            float((deliv["delivery_status"] == "On Time").mean() * 100.0)
            if not deliv.empty
            else None
        )
        rating = float(reviews_df["review_score"].mean()) if not reviews_df.empty else None

        return {
            "total_orders": n_orders,
            "total_revenue": rev,
            "total_customers": n_cust,
            "avg_order_value": aov,
            "avg_rating": rating,
            "review_count": int(len(reviews_df)),
            "delivered": deliv,
            "delivered_count": int(len(deliv)),
            "avg_delivery_days": avg_days,
            "on_time_rate": ot_rate,
        }

    current = _summarize(filtered_orders, filtered_reviews)

    # Compute valid prior-period comparison ONLY when a sub-window has preceding data
    comparisons: dict[str, tuple[str, str]] = {}
    start_date: datetime.date = filter_meta["start_date"]
    end_date: datetime.date = filter_meta["end_date"]
    min_date: datetime.date = filter_meta["min_date"]

    window_days = (end_date - start_date).days + 1
    prev_end = start_date - datetime.timedelta(days=1)
    prev_start = prev_end - datetime.timedelta(days=window_days - 1)

    if prev_end >= min_date and start_date > min_date:
        purchase_dates = all_orders["order_purchase_timestamp"].dt.date
        prev_mask = (
            (purchase_dates >= prev_start)
            & (purchase_dates <= prev_end)
            & (all_orders["customer_state"].isin(filter_meta["selected_states"]))
            & (all_orders["order_status"].isin(filter_meta["selected_statuses"]))
        )
        prev_orders = all_orders.loc[prev_mask]
        if not prev_orders.empty:
            prev_reviews = all_reviews[all_reviews["order_id"].isin(prev_orders["order_id"])]
            prev = _summarize(prev_orders, prev_reviews)

            def _pct_delta(curr_v: float, prev_v: float) -> tuple[str, str] | None:
                if prev_v <= 0:
                    return None
                pct = ((curr_v - prev_v) / prev_v) * 100.0
                tone = "pos" if pct > 0 else ("neg" if pct < 0 else "neutral")
                return f"{pct:+.1f}% vs prior {window_days}d", tone

            for metric_key in ("total_orders", "total_revenue", "total_customers", "avg_order_value"):
                d = _pct_delta(float(current[metric_key]), float(prev[metric_key]))
                if d:
                    comparisons[metric_key] = d

            if current["avg_rating"] is not None and prev["avg_rating"] is not None:
                diff = current["avg_rating"] - prev["avg_rating"]
                tone = "pos" if diff > 0 else ("neg" if diff < 0 else "neutral")
                comparisons["avg_rating"] = (f"{diff:+.2f} vs prior {window_days}d", tone)

            if current["on_time_rate"] is not None and prev["on_time_rate"] is not None:
                diff_pp = current["on_time_rate"] - prev["on_time_rate"]
                tone = "pos" if diff_pp > 0 else ("neg" if diff_pp < 0 else "neutral")
                comparisons["on_time_rate"] = (f"{diff_pp:+.2f} pp vs prior {window_days}d", tone)

    current["comparisons"] = comparisons
    return current


# ---------------------------------------------------------------------------
# ANALYTICAL AGGREGATION HELPERS
# ---------------------------------------------------------------------------


def compute_monthly_metrics(filtered_orders: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly revenue, order volume, AOV, and MoM growth."""
    monthly = (
        filtered_orders.dropna(subset=["order_purchase_timestamp"])
        .assign(month_dt=lambda d: d["order_purchase_timestamp"].dt.to_period("M").dt.to_timestamp())
        .groupby("month_dt", as_index=False)
        .agg(
            revenue=("revenue", "sum"),
            orders=("order_id", "nunique"),
        )
        .sort_values("month_dt")
    )
    if monthly.empty:
        return monthly

    monthly["month_label"] = monthly["month_dt"].dt.strftime("%Y-%m")
    monthly["aov"] = monthly["revenue"] / monthly["orders"].replace(0, pd.NA)
    monthly["prev_revenue"] = monthly["revenue"].shift(1)
    monthly["mom_growth_pct"] = (
        (monthly["revenue"] - monthly["prev_revenue"])
        / monthly["prev_revenue"].replace(0, pd.NA)
    ) * 100.0
    return monthly


def compute_category_metrics(filtered_categories: pd.DataFrame) -> pd.DataFrame:
    """Aggregate item-level metrics by English product category."""
    if filtered_categories.empty:
        return pd.DataFrame()

    all_categories = (
        filtered_categories.groupby("category", as_index=False)
        .agg(
            revenue=("price", "sum"),
            freight=("freight_value", "sum"),
            quantity=("order_id", "count"),
            orders=("order_id", "nunique"),
            avg_price=("price", "mean"),
        )
    )
    total_cat_rev = float(all_categories["revenue"].sum())
    all_categories["revenue_share_pct"] = (
        (all_categories["revenue"] / total_cat_rev) * 100.0 if total_cat_rev > 0 else 0.0
    )
    return all_categories


def compute_customer_segments(filtered_orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute customer-level order totals and One-Time vs Repeat segmentation."""
    customer_orders = (
        filtered_orders.dropna(subset=["customer_unique_id"])
        .groupby("customer_unique_id", as_index=False)
        .agg(
            orders=("order_id", "nunique"),
            spending=("revenue", "sum"),
            customer_state=("customer_state", "first"),
        )
    )
    if customer_orders.empty:
        return customer_orders, pd.DataFrame()

    customer_orders["segment"] = customer_orders["orders"].apply(
        lambda x: "Repeat Customer" if x > 1 else "One-Time Customer"
    )
    segment_summary = (
        customer_orders.groupby("segment", as_index=False)
        .agg(
            customers=("customer_unique_id", "count"),
            total_orders=("orders", "sum"),
            total_revenue=("spending", "sum"),
            avg_spend=("spending", "mean"),
        )
    )
    total_cust = int(segment_summary["customers"].sum())
    segment_summary["customer_pct"] = (
        (segment_summary["customers"] / total_cust) * 100.0 if total_cust > 0 else 0.0
    )
    return customer_orders, segment_summary


def compute_state_delivery(delivered: pd.DataFrame) -> pd.DataFrame:
    """Compute state-level delivery speed and late-delivery percentages."""
    if delivered.empty:
        return pd.DataFrame()

    state_delivery = (
        delivered.groupby("customer_state", as_index=False)
        .agg(
            delivered_orders=("order_id", "count"),
            avg_delivery_days=("delivery_days", "mean"),
            late_orders=("delivery_status", lambda s: int((s == "Late").sum())),
        )
    )
    state_delivery["late_pct"] = (
        state_delivery["late_orders"] / state_delivery["delivered_orders"]
    ) * 100.0
    return state_delivery.sort_values("late_pct", ascending=False).reset_index(drop=True)


def compute_satisfaction_summary(
    filtered_reviews: pd.DataFrame,
    delivered: pd.DataFrame,
) -> dict:
    """Compute review score summary and On-Time vs Late satisfaction metrics."""
    if filtered_reviews.empty:
        return {}

    total_rev = len(filtered_reviews)
    avg_score = float(filtered_reviews["review_score"].mean())
    pos_pct = float(filtered_reviews["review_score"].isin([4, 5]).mean() * 100.0)
    neu_pct = float((filtered_reviews["review_score"] == 3).mean() * 100.0)
    neg_cnt = int(filtered_reviews["review_score"].isin([1, 2]).sum())
    neg_pct = float((neg_cnt / total_rev) * 100.0)

    rev_delivery = filtered_reviews.merge(
        delivered[["order_id", "delivery_status"]],
        on="order_id",
        how="inner",
    )
    timeliness_scores = pd.DataFrame()
    if not rev_delivery.empty:
        timeliness_scores = (
            rev_delivery.groupby("delivery_status", as_index=False)
            .agg(
                reviews=("review_id", "count"),
                avg_rating=("review_score", "mean"),
                low_rating_pct=("review_score", lambda s: float(s.isin([1, 2]).mean() * 100.0)),
            )
        )

    return {
        "total_rev": total_rev,
        "avg_score": avg_score,
        "pos_pct": pos_pct,
        "neu_pct": neu_pct,
        "neg_cnt": neg_cnt,
        "neg_pct": neg_pct,
        "timeliness_scores": timeliness_scores,
    }


# ---------------------------------------------------------------------------
# DASHBOARD VIEWS
# ---------------------------------------------------------------------------


def render_kpi_section(kpis: dict) -> None:
    """Render the six executive KPI cards."""
    comp = kpis.get("comparisons", {})

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        d_text, d_tone = comp.get("total_orders", (None, "neutral"))
        render_kpi_card(
            "Total Orders",
            f"{kpis['total_orders']:,}",
            "Distinct orders in filter scope",
            "orders",
            PALETTE["blue"],
            d_text,
            d_tone,
        )
    with c2:
        d_text, d_tone = comp.get("total_revenue", (None, "neutral"))
        render_kpi_card(
            "Total Revenue",
            f"R$ {kpis['total_revenue']:,.2f}",
            "Order-level payment total",
            "revenue",
            PALETTE["cyan"],
            d_text,
            d_tone,
        )
    with c3:
        d_text, d_tone = comp.get("total_customers", (None, "neutral"))
        render_kpi_card(
            "Total Customers",
            f"{kpis['total_customers']:,}",
            "Unique buyers (unique ID)",
            "customers",
            PALETTE["violet"],
            d_text,
            d_tone,
        )
    with c4:
        d_text, d_tone = comp.get("avg_order_value", (None, "neutral"))
        render_kpi_card(
            "Average Order Value",
            f"R$ {kpis['avg_order_value']:,.2f}",
            "Mean payment per order",
            "aov",
            PALETTE["blue"],
            d_text,
            d_tone,
        )
    with c5:
        d_text, d_tone = comp.get("avg_rating", (None, "neutral"))
        rating_val = f"{kpis['avg_rating']:.2f} / 5" if kpis["avg_rating"] is not None else "N/A"
        render_kpi_card(
            "Average Rating",
            rating_val,
            f"Across {kpis['review_count']:,} valid reviews",
            "rating",
            PALETTE["warning"],
            d_text,
            d_tone,
        )
    with c6:
        d_text, d_tone = comp.get("on_time_rate", (None, "neutral"))
        on_time_val = f"{kpis['on_time_rate']:.2f}%" if kpis["on_time_rate"] is not None else "N/A"
        render_kpi_card(
            "On-Time Delivery",
            on_time_val,
            f"{kpis['delivered_count']:,} valid delivered orders",
            "delivery",
            PALETTE["success"],
            d_text,
            d_tone,
        )


def render_revenue_section(monthly: pd.DataFrame) -> None:
    """Render Revenue view: trend, order volume, and MoM revenue comparison."""
    render_section_header(
        "Revenue Analytics",
        "Monthly payment revenue trajectory, order volume, and month-over-month (MoM) performance.",
    )

    if monthly.empty:
        st.info("No monthly revenue records available for the active filters.")
        return

    col1, col2 = st.columns(2)
    with col1:
        fig_rev = px.area(
            monthly,
            x="month_label",
            y="revenue",
            markers=True,
            title="Monthly Payment Revenue Trend (R$)",
            labels={"month_label": "Purchase Month", "revenue": "Revenue (R$)"},
            custom_data=["orders", "aov", "mom_growth_pct"],
        )
        fig_rev.update_traces(
            line=dict(color=PALETTE["blue"], width=2.6),
            fillcolor="rgba(56, 189, 248, 0.14)",
            marker=dict(size=5.5, color=PALETTE["cyan"]),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Revenue: R$ %{y:,.2f}<br>"
                "Orders: %{customdata[0]:,}<br>"
                "AOV: R$ %{customdata[1]:,.2f}<br>"
                "MoM Growth: %{customdata[2]:.1f}%<extra></extra>"
            ),
        )
        fig_rev.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
        fig_rev.update_xaxes(tickangle=-40)
        st.plotly_chart(style_plotly_fig(fig_rev, height=390), use_container_width=True)

    with col2:
        fig_vol = px.bar(
            monthly,
            x="month_label",
            y="orders",
            title="Monthly Order Volume",
            labels={"month_label": "Purchase Month", "orders": "Orders"},
            custom_data=["revenue", "aov"],
        )
        fig_vol.update_traces(
            marker_color=PALETTE["violet"],
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Orders: %{y:,}<br>"
                "Revenue: R$ %{customdata[0]:,.2f}<br>"
                "AOV: R$ %{customdata[1]:,.2f}<extra></extra>"
            ),
        )
        fig_vol.update_yaxes(tickformat=",d")
        fig_vol.update_xaxes(tickangle=-40)
        st.plotly_chart(style_plotly_fig(fig_vol, height=390), use_container_width=True)

    mom_df = monthly.dropna(subset=["mom_growth_pct"]).copy()
    if not mom_df.empty:
        mom_df["direction"] = mom_df["mom_growth_pct"].apply(
            lambda val: "Growth" if val >= 0 else "Contraction"
        )
        fig_mom = px.bar(
            mom_df,
            x="month_label",
            y="mom_growth_pct",
            color="direction",
            color_discrete_map={
                "Growth": PALETTE["success"],
                "Contraction": PALETTE["danger"],
            },
            title="Month-over-Month Revenue Comparison (%)",
            labels={"month_label": "Purchase Month", "mom_growth_pct": "MoM Change (%)"},
            custom_data=["revenue", "prev_revenue"],
        )
        fig_mom.update_traces(
            hovertemplate=(
                "<b>%{x}</b><br>"
                "MoM Change: %{y:+.2f}%<br>"
                "Current Month: R$ %{customdata[0]:,.2f}<br>"
                "Prior Month: R$ %{customdata[1]:,.2f}<extra></extra>"
            )
        )
        fig_mom.update_xaxes(tickangle=-40)
        fig_mom.update_layout(legend=dict(orientation="h", y=1.08, x=1, xanchor="right"))
        st.plotly_chart(style_plotly_fig(fig_mom, height=370, show_legend=True), use_container_width=True)


def render_product_section(all_categories: pd.DataFrame) -> None:
    """Render Products view: top categories by revenue, item share donut, and scatter comparison."""
    render_section_header(
        "Product Analytics",
        "Top 10 categories by item revenue, unit volume share, and category pricing vs. demand.",
    )

    if all_categories.empty:
        st.info("No product category records match the active filters.")
        return

    top10_revenue = all_categories.nlargest(10, "revenue").reset_index(drop=True)
    top_qty = all_categories.sort_values("quantity", ascending=False).reset_index(drop=True)
    if len(top_qty) > 7:
        top7 = top_qty.iloc[:7][["category", "quantity"]].copy()
        other_qty = int(top_qty.iloc[7:]["quantity"].sum())
        donut_df = pd.concat(
            [top7, pd.DataFrame([{"category": "Other Categories", "quantity": other_qty}])],
            ignore_index=True,
        )
    else:
        donut_df = top_qty[["category", "quantity"]].copy()

    col1, col2 = st.columns(2)
    with col1:
        plot_rev = top10_revenue.sort_values("revenue", ascending=True)
        fig_cat_rev = px.bar(
            plot_rev,
            x="revenue",
            y="category",
            orientation="h",
            title="Top 10 Product Categories by Item Revenue",
            labels={"revenue": "Item Revenue (R$)", "category": "Category"},
            custom_data=["quantity", "orders", "avg_price", "revenue_share_pct"],
        )
        fig_cat_rev.update_traces(
            marker_color=PALETTE["blue"],
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Item Revenue: R$ %{x:,.2f} (%{customdata[3]:.2f}%)<br>"
                "Items Sold: %{customdata[0]:,}<br>"
                "Orders: %{customdata[1]:,}<br>"
                "Avg Price: R$ %{customdata[2]:,.2f}<extra></extra>"
            ),
        )
        fig_cat_rev.update_xaxes(tickprefix="R$ ", tickformat=",.0f")
        st.plotly_chart(style_plotly_fig(fig_cat_rev, height=430), use_container_width=True)

    with col2:
        fig_cat_donut = px.pie(
            donut_df,
            names="category",
            values="quantity",
            title="Top Categories by Items Sold (Top 7 + Other)",
            hole=0.58,
            color_discrete_sequence=CHART_SEQUENCE,
        )
        fig_cat_donut.update_traces(
            textposition="inside",
            textinfo="percent",
            insidetextorientation="horizontal",
            marker=dict(line=dict(color=PALETTE["card"], width=2)),
            hovertemplate="<b>%{label}</b><br>Items Sold: %{value:,}<br>Share: %{percent}<extra></extra>",
        )
        fig_cat_donut.update_layout(
            legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.02)
        )
        st.plotly_chart(style_plotly_fig(fig_cat_donut, height=430, show_legend=True), use_container_width=True)

    top15_comp = all_categories.nlargest(15, "revenue").dropna(subset=["avg_price"]).copy()
    if not top15_comp.empty:
        fig_comp = px.scatter(
            top15_comp,
            x="quantity",
            y="revenue",
            size="avg_price",
            color="avg_price",
            text="category",
            color_continuous_scale=["#1D4ED8", "#38BDF8", "#818CF8"],
            title="Category Revenue vs. Items Sold (Top 15 Categories)",
            labels={
                "quantity": "Items Sold",
                "revenue": "Item Revenue (R$)",
                "avg_price": "Avg Price (R$)",
            },
            custom_data=["orders", "revenue_share_pct"],
        )
        fig_comp.update_traces(
            textposition="top center",
            textfont=dict(size=10, color=PALETTE["text_muted"]),
            hovertemplate=(
                "<b>%{text}</b><br>"
                "Items Sold: %{x:,}<br>"
                "Revenue: R$ %{y:,.2f} (%{customdata[1]:.2f}%)<br>"
                "Avg Price: R$ %{marker.color:,.2f}<br>"
                "Orders: %{customdata[0]:,}<extra></extra>"
            ),
        )
        fig_comp.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
        fig_comp.update_xaxes(tickformat=",d")
        st.plotly_chart(style_plotly_fig(fig_comp, height=430), use_container_width=True)


def render_customer_section(
    customer_orders: pd.DataFrame,
    segment_summary: pd.DataFrame,
) -> None:
    """Render Customers view: segmentation, top spenders, and order frequency."""
    render_section_header(
        "Customer Analytics",
        "One-time vs. repeat buyer retention, top 10 customers by spend, and purchasing frequency.",
    )

    if customer_orders.empty:
        st.info("No customer records available for the active filters.")
        return

    col1, col2 = st.columns(2)
    with col1:
        fig_seg = px.pie(
            segment_summary,
            names="segment",
            values="customers",
            title="One-Time vs. Repeat Customers",
            hole=0.58,
            color="segment",
            color_discrete_map={
                "One-Time Customer": PALETTE["blue"],
                "Repeat Customer": PALETTE["success"],
            },
        )
        fig_seg.update_traces(
            textposition="inside",
            textinfo="percent",
            marker=dict(line=dict(color=PALETTE["card"], width=2)),
            hovertemplate="<b>%{label}</b><br>Customers: %{value:,}<br>Share: %{percent}<extra></extra>",
        )
        fig_seg.update_layout(legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center"))
        st.plotly_chart(style_plotly_fig(fig_seg, height=400, show_legend=True), use_container_width=True)

    with col2:
        top_customers = customer_orders.nlargest(10, "spending").copy()
        top_customers["customer_label"] = (
            top_customers["customer_unique_id"].str.slice(0, 10)
            + "... ("
            + top_customers["customer_state"].fillna("--")
            + ")"
        )
        top_cust_plot = top_customers.sort_values("spending", ascending=True)

        fig_top_cust = px.bar(
            top_cust_plot,
            x="spending",
            y="customer_label",
            orientation="h",
            title="Top 10 Customers by Total Spending",
            labels={"spending": "Total Spending (R$)", "customer_label": "Customer"},
            custom_data=["customer_unique_id", "orders", "customer_state"],
        )
        fig_top_cust.update_traces(
            marker_color=PALETTE["violet"],
            hovertemplate=(
                "<b>Customer:</b> %{customdata[0]}<br>"
                "<b>State:</b> %{customdata[2]}<br>"
                "<b>Total Spending:</b> R$ %{x:,.2f}<br>"
                "<b>Orders Placed:</b> %{customdata[1]:,}<extra></extra>"
            ),
        )
        fig_top_cust.update_xaxes(tickprefix="R$ ", tickformat=",.0f")
        st.plotly_chart(style_plotly_fig(fig_top_cust, height=400), use_container_width=True)

    col3, col4 = st.columns([1.2, 1])
    with col3:
        freq_df = (
            customer_orders["orders"]
            .apply(lambda n: "4+ orders" if n >= 4 else f"{n} order{'s' if n > 1 else ''}")
            .value_counts()
            .rename_axis("order_bucket")
            .reset_index(name="customers")
        )
        bucket_order = ["1 order", "2 orders", "3 orders", "4+ orders"]
        freq_df["sort_key"] = freq_df["order_bucket"].apply(
            lambda b: bucket_order.index(b) if b in bucket_order else 99
        )
        freq_df = freq_df.sort_values("sort_key")

        fig_freq = px.bar(
            freq_df,
            x="order_bucket",
            y="customers",
            title="Customer Order Frequency Distribution",
            labels={"order_bucket": "Orders per Customer", "customers": "Unique Customers"},
        )
        fig_freq.update_traces(
            marker_color=PALETTE["cyan"],
            hovertemplate="<b>%{x}</b><br>Customers: %{y:,}<extra></extra>",
        )
        fig_freq.update_yaxes(tickformat=",d")
        st.plotly_chart(style_plotly_fig(fig_freq, height=350), use_container_width=True)

    with col4:
        st.markdown("#### Segmentation Breakdown")
        display_seg = segment_summary.copy()
        display_seg["Share"] = display_seg["customer_pct"].map(lambda v: f"{v:.2f}%")
        display_seg["Total Revenue"] = display_seg["total_revenue"].map(lambda v: f"R$ {v:,.2f}")
        display_seg["Avg Spend"] = display_seg["avg_spend"].map(lambda v: f"R$ {v:,.2f}")
        display_seg = display_seg.rename(
            columns={
                "segment": "Segment",
                "customers": "Customers",
                "total_orders": "Orders",
            }
        )[["Segment", "Customers", "Share", "Orders", "Total Revenue", "Avg Spend"]]
        st.dataframe(display_seg, use_container_width=True, hide_index=True)

        repeat_row = segment_summary[segment_summary["segment"] == "Repeat Customer"]
        if not repeat_row.empty:
            rep_pct = float(repeat_row["customer_pct"].iloc[0])
            rep_spend = float(repeat_row["avg_spend"].iloc[0])
            st.info(
                f"Repeat buyers account for **{rep_pct:.2f}%** of customers with an average spend of "
                f"**R$ {rep_spend:,.2f}**."
            )


def render_delivery_section(kpis: dict, state_delivery: pd.DataFrame) -> None:
    """Render Delivery view: timeliness split, transit distribution, and regional delays."""
    render_section_header(
        "Delivery Analytics",
        "On-time vs. late fulfillment performance across valid delivered orders.",
    )

    delivered = kpis["delivered"]
    if delivered.empty:
        st.info("No valid delivered orders available for the active filters.")
        return

    avg_days = kpis["avg_delivery_days"]
    median_days = float(delivered["delivery_days"].median())
    on_time_rate = kpis["on_time_rate"]
    late_rate = 100.0 - on_time_rate if on_time_rate is not None else 0.0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Average Delivery Days", f"{avg_days:.2f} days")
    m2.metric("Median Delivery Days", f"{median_days:.2f} days")
    m3.metric("On-Time Delivery Rate", f"{on_time_rate:.2f}%")
    m4.metric("Late Delivery Rate", f"{late_rate:.2f}%")

    delivery_counts = (
        delivered["delivery_status"]
        .value_counts()
        .rename_axis("status")
        .reset_index(name="count")
    )

    col1, col2 = st.columns(2)
    with col1:
        fig_del_pie = px.pie(
            delivery_counts,
            names="status",
            values="count",
            title="On-Time vs. Late Delivery Share",
            hole=0.58,
            color="status",
            color_discrete_map={
                "On Time": PALETTE["success"],
                "Late": PALETTE["danger"],
            },
        )
        fig_del_pie.update_traces(
            textposition="inside",
            textinfo="percent",
            marker=dict(line=dict(color=PALETTE["card"], width=2)),
            hovertemplate="<b>%{label}</b><br>Orders: %{value:,}<br>Share: %{percent}<extra></extra>",
        )
        fig_del_pie.update_layout(legend=dict(orientation="h", y=-0.12, x=0.5, xanchor="center"))
        st.plotly_chart(style_plotly_fig(fig_del_pie, height=400, show_legend=True), use_container_width=True)

    with col2:
        delivery_dist = delivered[delivered["delivery_days"].between(0, 60)].copy()
        fig_hist = px.histogram(
            delivery_dist,
            x="delivery_days",
            color="delivery_status",
            nbins=30,
            barmode="overlay",
            title="Delivery Transit Time Distribution (0 to 60 Days)",
            labels={"delivery_days": "Delivery Days", "delivery_status": "Status"},
            color_discrete_map={
                "On Time": PALETTE["blue"],
                "Late": PALETTE["danger"],
            },
        )
        fig_hist.add_vline(
            x=avg_days,
            line_dash="dash",
            line_color=PALETTE["warning"],
            annotation_text=f"Mean: {avg_days:.1f}d",
            annotation_position="top right",
        )
        fig_hist.update_layout(legend=dict(orientation="h", y=-0.2, x=0.5, xanchor="center"))
        st.plotly_chart(style_plotly_fig(fig_hist, height=400, show_legend=True), use_container_width=True)

    if not state_delivery.empty:
        top_delay_states = state_delivery.head(12).sort_values("late_pct", ascending=True)
        fig_state_delay = px.bar(
            top_delay_states,
            x="late_pct",
            y="customer_state",
            orientation="h",
            title="Late Delivery Rate by State (Top 12 Highest Delay States)",
            labels={"late_pct": "Late Delivery (%)", "customer_state": "State"},
            custom_data=["delivered_orders", "avg_delivery_days", "late_orders"],
        )
        fig_state_delay.update_traces(
            marker_color=PALETTE["warning"],
            hovertemplate=(
                "<b>State: %{y}</b><br>"
                "Late Rate: %{x:.2f}% (%{customdata[2]:,} late)<br>"
                "Delivered Orders: %{customdata[0]:,}<br>"
                "Avg Transit: %{customdata[1]:.2f} days<extra></extra>"
            ),
        )
        st.plotly_chart(style_plotly_fig(fig_state_delay, height=410), use_container_width=True)


def render_satisfaction_section(
    filtered_reviews: pd.DataFrame,
    satisfaction_info: dict,
) -> None:
    """Render Satisfaction view: 1-5 rating distribution and low-rating impact."""
    render_section_header(
        "Customer Satisfaction",
        "Rating distribution from 1 to 5 stars and impact of delivery delays on low ratings.",
    )

    if filtered_reviews.empty or not satisfaction_info:
        st.info("No customer reviews available for the active filters.")
        return

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Average Rating", f"{satisfaction_info['avg_score']:.2f} / 5")
    s2.metric("Positive (4-5 Stars)", f"{satisfaction_info['pos_pct']:.2f}%")
    s3.metric("Neutral (3 Stars)", f"{satisfaction_info['neu_pct']:.2f}%")
    s4.metric("Low Ratings (1-2 Stars)", f"{satisfaction_info['neg_pct']:.2f}% ({satisfaction_info['neg_cnt']:,})")

    total_rev = satisfaction_info["total_rev"]
    rating_counts = (
        filtered_reviews["review_score"]
        .value_counts()
        .sort_index()
        .rename_axis("rating")
        .reset_index(name="count")
    )
    rating_counts["pct"] = (rating_counts["count"] / total_rev) * 100.0
    rating_counts["rating_label"] = rating_counts["rating"].astype(int).map(
        lambda r: f"{r} Star" if r == 1 else f"{r} Stars"
    )

    rating_colors = {
        "1 Star": PALETTE["danger"],
        "2 Stars": "#FB7185",
        "3 Stars": PALETTE["warning"],
        "4 Stars": PALETTE["blue"],
        "5 Stars": PALETTE["success"],
    }

    col1, col2 = st.columns(2)
    with col1:
        fig_ratings = px.bar(
            rating_counts,
            x="rating_label",
            y="count",
            color="rating_label",
            color_discrete_map=rating_colors,
            title="Customer Rating Distribution (1 to 5 Stars)",
            labels={"rating_label": "Score", "count": "Reviews"},
            custom_data=["pct"],
        )
        fig_ratings.update_traces(
            hovertemplate="<b>%{x}</b><br>Reviews: %{y:,}<br>Share: %{customdata[0]:.2f}%<extra></extra>"
        )
        fig_ratings.update_yaxes(tickformat=",d")
        st.plotly_chart(style_plotly_fig(fig_ratings, height=400), use_container_width=True)

    with col2:
        t_df = satisfaction_info.get("timeliness_scores", pd.DataFrame())
        if not t_df.empty:
            fig_low = px.bar(
                t_df,
                x="delivery_status",
                y="low_rating_pct",
                color="delivery_status",
                color_discrete_map={"On Time": PALETTE["success"], "Late": PALETTE["danger"]},
                title="Low-Rated Share (1-2 Stars): On-Time vs. Late",
                labels={"delivery_status": "Delivery Status", "low_rating_pct": "1-2 Star Share (%)"},
                custom_data=["avg_rating", "reviews"],
            )
            fig_low.update_traces(
                hovertemplate=(
                    "<b>%{x} Delivery</b><br>"
                    "1-2 Star Share: %{y:.2f}%<br>"
                    "Avg Rating: %{customdata[0]:.2f} / 5<br>"
                    "Reviews: %{customdata[1]:,}<extra></extra>"
                )
            )
            st.plotly_chart(style_plotly_fig(fig_low, height=400), use_container_width=True)
        else:
            st.info("No delivered-order reviews available to compare On-Time vs. Late satisfaction.")


def render_seller_section(
    filtered_categories: pd.DataFrame,
    delivered: pd.DataFrame,
) -> None:
    """Render Sellers view: top sellers by revenue, order volume, and comparison."""
    render_section_header(
        "Seller Performance",
        "Top 10 sellers by item revenue, distinct order volume, and on-time delivery reliability.",
    )

    if filtered_categories.empty:
        st.info("No seller item records match the active filters.")
        return

    seller_sales = (
        filtered_categories.groupby("seller_id", as_index=False)
        .agg(
            revenue=("price", "sum"),
            items_sold=("order_item_id", "count"),
            orders=("order_id", "nunique"),
            seller_state=("seller_state", "first"),
        )
    )

    seller_orders = filtered_categories[["seller_id", "order_id"]].drop_duplicates()
    seller_del = seller_orders.merge(
        delivered[["order_id", "delivery_status", "delivery_days"]],
        on="order_id",
        how="inner",
    )
    if not seller_del.empty:
        seller_del_agg = (
            seller_del.groupby("seller_id", as_index=False)
            .agg(
                delivered_orders=("order_id", "count"),
                on_time_orders=("delivery_status", lambda s: int((s == "On Time").sum())),
                avg_delivery_days=("delivery_days", "mean"),
            )
        )
        seller_del_agg["on_time_pct"] = (
            seller_del_agg["on_time_orders"] / seller_del_agg["delivered_orders"]
        ) * 100.0
        seller_perf = seller_sales.merge(seller_del_agg, on="seller_id", how="left")
    else:
        seller_perf = seller_sales.copy()
        seller_perf["delivered_orders"] = 0
        seller_perf["on_time_pct"] = pd.NA
        seller_perf["avg_delivery_days"] = pd.NA

    top10_rev = seller_perf.nlargest(10, "revenue").copy()
    top10_rev["seller_label"] = (
        top10_rev["seller_id"].str.slice(0, 8) + "... (" + top10_rev["seller_state"] + ")"
    )
    top10_vol = seller_perf.nlargest(10, "orders").copy()
    top10_vol["seller_label"] = (
        top10_vol["seller_id"].str.slice(0, 8) + "... (" + top10_vol["seller_state"] + ")"
    )

    col1, col2 = st.columns(2)
    with col1:
        fig_s_rev = px.bar(
            top10_rev.sort_values("revenue", ascending=True),
            x="revenue",
            y="seller_label",
            orientation="h",
            title="Top 10 Sellers by Item Revenue",
            labels={"revenue": "Item Revenue (R$)", "seller_label": "Seller"},
            custom_data=["seller_id", "orders", "items_sold", "on_time_pct"],
        )
        fig_s_rev.update_traces(
            marker_color=PALETTE["blue"],
            hovertemplate=(
                "<b>Seller:</b> %{customdata[0]}<br>"
                "<b>Revenue:</b> R$ %{x:,.2f}<br>"
                "<b>Orders:</b> %{customdata[1]:,} (%{customdata[2]:,} items)<br>"
                "<b>On-Time Rate:</b> %{customdata[3]:.1f}%<extra></extra>"
            ),
        )
        fig_s_rev.update_xaxes(tickprefix="R$ ", tickformat=",.0f")
        st.plotly_chart(style_plotly_fig(fig_s_rev, height=410), use_container_width=True)

    with col2:
        fig_s_vol = px.bar(
            top10_vol.sort_values("orders", ascending=True),
            x="orders",
            y="seller_label",
            orientation="h",
            title="Top 10 Sellers by Order Volume",
            labels={"orders": "Distinct Orders", "seller_label": "Seller"},
            custom_data=["seller_id", "revenue", "on_time_pct"],
        )
        fig_s_vol.update_traces(
            marker_color=PALETTE["violet"],
            hovertemplate=(
                "<b>Seller:</b> %{customdata[0]}<br>"
                "<b>Distinct Orders:</b> %{x:,}<br>"
                "<b>Revenue:</b> R$ %{customdata[1]:,.2f}<br>"
                "<b>On-Time Rate:</b> %{customdata[2]:.1f}%<extra></extra>"
            ),
        )
        fig_s_vol.update_xaxes(tickformat=",d")
        st.plotly_chart(style_plotly_fig(fig_s_vol, height=410), use_container_width=True)

    comp_sellers = seller_perf.nlargest(50, "revenue").dropna(subset=["on_time_pct"]).copy()
    if not comp_sellers.empty:
        fig_s_comp = px.scatter(
            comp_sellers,
            x="orders",
            y="revenue",
            size="items_sold",
            color="on_time_pct",
            color_continuous_scale=[PALETTE["danger"], PALETTE["warning"], PALETTE["success"]],
            range_color=[70, 100],
            title="Top 50 Sellers: Order Volume vs. Revenue (Colored by On-Time %)",
            labels={
                "orders": "Distinct Orders",
                "revenue": "Item Revenue (R$)",
                "on_time_pct": "On-Time (%)",
            },
            custom_data=["seller_id", "seller_state", "avg_delivery_days"],
        )
        fig_s_comp.update_traces(
            hovertemplate=(
                "<b>Seller:</b> %{customdata[0]} (%{customdata[1]})<br>"
                "<b>Orders:</b> %{x:,}<br>"
                "<b>Revenue:</b> R$ %{y:,.2f}<br>"
                "<b>On-Time Rate:</b> %{marker.color:.1f}%<br>"
                "<b>Avg Transit:</b> %{customdata[2]:.1f} days<extra></extra>"
            )
        )
        fig_s_comp.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
        st.plotly_chart(style_plotly_fig(fig_s_comp, height=410), use_container_width=True)


def render_insights_section(
    kpis: dict,
    monthly_df: pd.DataFrame,
    all_categories: pd.DataFrame,
    segment_summary: pd.DataFrame,
    state_delivery: pd.DataFrame,
    satisfaction_info: dict,
) -> None:
    """Render structured Business Insights cards generated dynamically from PostgreSQL data."""
    render_section_header(
        "Business Insights",
        "Executive takeaways and operational improvement priorities derived from active filters.",
    )

    if kpis["total_orders"] == 0:
        st.warning("No orders match the current filters.")
        return

    cards: list[tuple[str, str, str, str]] = []

    if not monthly_df.empty:
        peak_month = monthly_df.loc[monthly_df["revenue"].idxmax()]
        cards.append(
            (
                "success",
                "Revenue",
                "Revenue Performance",
                f"Total payment revenue is <b>R$ {kpis['total_revenue']:,.2f}</b> across "
                f"<b>{kpis['total_orders']:,}</b> orders (AOV: <b>R$ {kpis['avg_order_value']:,.2f}</b>). "
                f"Peak monthly revenue occurred in <b>{peak_month['month_label']}</b> at "
                f"<b>R$ {peak_month['revenue']:,.2f}</b> ({int(peak_month['orders']):,} orders).",
            )
        )

    if not all_categories.empty:
        top_rev_cat = all_categories.nlargest(1, "revenue").iloc[0]
        top_qty_cat = all_categories.nlargest(1, "quantity").iloc[0]
        cards.append(
            (
                "cyan",
                "Merchandising",
                "Top Product Category",
                f"<b>{html.escape(str(top_rev_cat['category']))}</b> generates the highest item revenue at "
                f"<b>R$ {top_rev_cat['revenue']:,.2f}</b> ({top_rev_cat['revenue_share_pct']:.2f}% share), "
                f"while <b>{html.escape(str(top_qty_cat['category']))}</b> leads unit volume with "
                f"<b>{int(top_qty_cat['quantity']):,}</b> items sold.",
            )
        )

    rep_pct = 0.0
    if not segment_summary.empty:
        rep = segment_summary[segment_summary["segment"] == "Repeat Customer"]
        rep_pct = float(rep["customer_pct"].iloc[0]) if not rep.empty else 0.0
        rep_rev = float(rep["total_revenue"].iloc[0]) if not rep.empty else 0.0
        cards.append(
            (
                "warning" if rep_pct < 5.0 else "success",
                "Retention",
                "Customer Retention",
                f"Repeat buyers make up <b>{rep_pct:.2f}%</b> of unique customers and contributed "
                f"<b>R$ {rep_rev:,.2f}</b>. Expanding post-purchase lifecycle programs offers high-leverage upside.",
            )
        )

    if kpis["on_time_rate"] is not None and not state_delivery.empty:
        worst_state = state_delivery.iloc[0]
        cards.append(
            (
                "success" if kpis["on_time_rate"] >= 90.0 else "warning",
                "Logistics",
                "Delivery Performance",
                f"On-time delivery stands at <b>{kpis['on_time_rate']:.2f}%</b> with an average transit time of "
                f"<b>{kpis['avg_delivery_days']:.2f} days</b>. State <b>{html.escape(str(worst_state['customer_state']))}</b> "
                f"experiences the highest late rate at <b>{worst_state['late_pct']:.2f}%</b> "
                f"({int(worst_state['late_orders']):,} of {int(worst_state['delivered_orders']):,} orders).",
            )
        )

    if satisfaction_info:
        t_df = satisfaction_info.get("timeliness_scores", pd.DataFrame())
        gap_text = ""
        if not t_df.empty and {"On Time", "Late"}.issubset(set(t_df["delivery_status"])):
            on_score = float(t_df.loc[t_df["delivery_status"] == "On Time", "avg_rating"].iloc[0])
            late_score = float(t_df.loc[t_df["delivery_status"] == "Late", "avg_rating"].iloc[0])
            late_neg = float(t_df.loc[t_df["delivery_status"] == "Late", "low_rating_pct"].iloc[0])
            gap_text = (
                f" On-time orders average <b>{on_score:.2f}/5</b> vs. <b>{late_score:.2f}/5</b> when late "
                f"(where <b>{late_neg:.1f}%</b> give 1-2 star ratings)."
            )
        cards.append(
            (
                "violet",
                "Experience",
                "Customer Satisfaction",
                f"Average customer rating is <b>{satisfaction_info['avg_score']:.2f}/5</b> across "
                f"<b>{satisfaction_info['total_rev']:,}</b> reviews, with <b>{satisfaction_info['neg_pct']:.2f}%</b> "
                f"low ratings (1-2 stars).{gap_text}",
            )
        )

        late_pct_overall = (100.0 - kpis["on_time_rate"]) if kpis["on_time_rate"] is not None else 0.0
        cards.append(
            (
                "warning",
                "Action Plan",
                "Business Improvement Opportunities",
                f"Reducing the <b>{late_pct_overall:.2f}%</b> late-delivery rate in high-delay corridors "
                f"and peak seasonal months directly curbs 1-2 star reviews, while lifting repeat conversion "
                f"above <b>{rep_pct:.2f}%</b> compounds customer lifetime value.",
            )
        )

    col_left, col_right = st.columns(2)
    for idx, (variant, tag, title, body) in enumerate(cards):
        with (col_left if idx % 2 == 0 else col_right):
            st.markdown(
                f"""
                <div class="insight-card {variant}">
                    <div class="insight-tag">{html.escape(tag)}</div>
                    <div class="insight-title">{html.escape(title)}</div>
                    <div class="insight-body">{body}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_overview_page(
    kpis: dict,
    monthly_df: pd.DataFrame,
    all_categories: pd.DataFrame,
    segment_summary: pd.DataFrame,
    state_delivery: pd.DataFrame,
    filtered_reviews: pd.DataFrame,
    satisfaction_info: dict,
) -> None:
    """Render the Overview dashboard combining KPIs, key charts, and executive insights."""
    render_kpi_section(kpis)
    st.divider()

    render_section_header(
        "Executive Trends",
        "Monthly payment revenue and order volume across the selected filter period.",
    )
    col1, col2 = st.columns(2)
    with col1:
        if not monthly_df.empty:
            fig_rev = px.area(
                monthly_df,
                x="month_label",
                y="revenue",
                markers=True,
                title="Monthly Revenue Trend (R$)",
                labels={"month_label": "Purchase Month", "revenue": "Revenue (R$)"},
                custom_data=["orders", "aov", "mom_growth_pct"],
            )
            fig_rev.update_traces(
                line=dict(color=PALETTE["blue"], width=2.6),
                fillcolor="rgba(56, 189, 248, 0.14)",
                marker=dict(size=5, color=PALETTE["cyan"]),
                hovertemplate=(
                    "<b>%{x}</b><br>Revenue: R$ %{y:,.2f}<br>"
                    "Orders: %{customdata[0]:,}<br>AOV: R$ %{customdata[1]:,.2f}<br>"
                    "MoM Growth: %{customdata[2]:.1f}%<extra></extra>"
                ),
            )
            fig_rev.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
            fig_rev.update_xaxes(tickangle=-40)
            st.plotly_chart(style_plotly_fig(fig_rev, height=370), use_container_width=True)
        else:
            render_empty_chart_card(
                "Monthly Revenue Trend",
                "No monthly revenue records match the active filter selection.",
                height=370,
            )

    with col2:
        if not monthly_df.empty:
            fig_vol = px.bar(
                monthly_df,
                x="month_label",
                y="orders",
                title="Monthly Order Volume",
                labels={"month_label": "Purchase Month", "orders": "Orders"},
                custom_data=["revenue", "aov"],
            )
            fig_vol.update_traces(
                marker_color=PALETTE["violet"],
                hovertemplate=(
                    "<b>%{x}</b><br>Orders: %{y:,}<br>"
                    "Revenue: R$ %{customdata[0]:,.2f}<br>"
                    "AOV: R$ %{customdata[1]:,.2f}<extra></extra>"
                ),
            )
            fig_vol.update_yaxes(tickformat=",d")
            fig_vol.update_xaxes(tickangle=-40)
            st.plotly_chart(style_plotly_fig(fig_vol, height=370), use_container_width=True)
        else:
            render_empty_chart_card(
                "Monthly Order Volume",
                "No monthly order volume records match the active filter selection.",
                height=370,
            )

    render_section_header(
        "Operations & Experience Snapshot",
        "Customer retention mix, delivery timeliness, and review rating distribution.",
    )
    col3, col4, col5 = st.columns(3)
    with col3:
        if not segment_summary.empty:
            fig_seg = px.pie(
                segment_summary,
                names="segment",
                values="customers",
                title="Customer Segmentation",
                hole=0.58,
                color="segment",
                color_discrete_map={
                    "One-Time Customer": PALETTE["blue"],
                    "Repeat Customer": PALETTE["success"],
                },
            )
            fig_seg.update_traces(
                textposition="inside",
                textinfo="percent",
                marker=dict(line=dict(color=PALETTE["card"], width=2)),
                hovertemplate="<b>%{label}</b><br>Customers: %{value:,}<br>Share: %{percent}<extra></extra>",
            )
            fig_seg.update_layout(legend=dict(orientation="h", y=-0.14, x=0.5, xanchor="center"))
            st.plotly_chart(style_plotly_fig(fig_seg, height=350, show_legend=True), use_container_width=True)
        else:
            render_empty_chart_card(
                "Customer Segmentation",
                "No customer records match the active filters.",
                height=350,
            )

    with col4:
        delivered = kpis["delivered"]
        if not delivered.empty:
            del_counts = (
                delivered["delivery_status"]
                .value_counts()
                .rename_axis("status")
                .reset_index(name="count")
            )
            fig_del = px.pie(
                del_counts,
                names="status",
                values="count",
                title="Delivery Performance",
                hole=0.58,
                color="status",
                color_discrete_map={"On Time": PALETTE["success"], "Late": PALETTE["danger"]},
            )
            fig_del.update_traces(
                textposition="inside",
                textinfo="percent",
                marker=dict(line=dict(color=PALETTE["card"], width=2)),
                hovertemplate="<b>%{label}</b><br>Orders: %{value:,}<br>Share: %{percent}<extra></extra>",
            )
            fig_del.update_layout(legend=dict(orientation="h", y=-0.14, x=0.5, xanchor="center"))
            st.plotly_chart(style_plotly_fig(fig_del, height=350, show_legend=True), use_container_width=True)
        else:
            render_empty_chart_card(
                "Delivery Performance",
                "No valid delivered orders exist in the current filter selection.",
                height=350,
            )

    with col5:
        if not filtered_reviews.empty:
            r_counts = (
                filtered_reviews["review_score"]
                .value_counts()
                .sort_index()
                .rename_axis("rating")
                .reset_index(name="count")
            )
            r_counts["rating_label"] = r_counts["rating"].astype(int).map(
                lambda r: f"{r} Star" if r == 1 else f"{r} Stars"
            )
            fig_r = px.bar(
                r_counts,
                x="rating_label",
                y="count",
                title="Customer Satisfaction",
                labels={"rating_label": "Score", "count": "Reviews"},
            )
            fig_r.update_traces(
                marker_color=PALETTE["cyan"],
                hovertemplate="<b>%{x}</b><br>Reviews: %{y:,}<extra></extra>",
            )
            fig_r.update_yaxes(tickformat=",d")
            st.plotly_chart(style_plotly_fig(fig_r, height=350), use_container_width=True)
        else:
            render_empty_chart_card(
                "Customer Satisfaction",
                "No customer reviews are available for the selected filters.",
                height=350,
            )

    st.divider()
    render_insights_section(
        kpis,
        monthly_df,
        all_categories,
        segment_summary,
        state_delivery,
        satisfaction_info,
    )


def render_download_section(
    filtered_orders: pd.DataFrame,
    all_categories: pd.DataFrame,
    state_delivery: pd.DataFrame,
) -> None:
    """Provide CSV exports for filtered order, category, and state delivery analytics."""
    render_section_header(
        "Export Filtered Data",
        "Download the active filtered dataset slices as CSV for reporting and offline analysis.",
    )

    export_cols = [
        "order_id",
        "customer_unique_id",
        "customer_state",
        "order_status",
        "order_purchase_timestamp",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
        "revenue",
        "item_revenue",
        "freight_total",
        "avg_rating",
        "review_count",
        "delivery_days",
        "delay_days",
        "delivery_status",
    ]
    available_cols = [c for c in export_cols if c in filtered_orders.columns]

    c1, c2, c3 = st.columns(3)
    with c1:
        st.download_button(
            label=f"Orders CSV ({len(filtered_orders):,} rows)",
            data=filtered_orders[available_cols].to_csv(index=False).encode("utf-8"),
            file_name="filtered_orders_analytics.csv",
            mime="text/csv",
            key="download_orders_csv",
            icon=":material/download:",
            disabled=filtered_orders.empty,
            use_container_width=True,
        )
    with c2:
        cat_csv = all_categories.to_csv(index=False).encode("utf-8") if not all_categories.empty else b""
        st.download_button(
            label=f"Categories CSV ({len(all_categories):,} rows)",
            data=cat_csv,
            file_name="filtered_category_analytics.csv",
            mime="text/csv",
            key="download_categories_csv",
            icon=":material/download:",
            disabled=all_categories.empty,
            use_container_width=True,
        )
    with c3:
        state_csv = state_delivery.to_csv(index=False).encode("utf-8") if not state_delivery.empty else b""
        st.download_button(
            label=f"State Delivery CSV ({len(state_delivery):,} rows)",
            data=state_csv,
            file_name="filtered_state_delivery_analytics.csv",
            mime="text/csv",
            key="download_states_csv",
            icon=":material/download:",
            disabled=state_delivery.empty,
            use_container_width=True,
        )


# ---------------------------------------------------------------------------
# MAIN APPLICATION ENTRYPOINT
# ---------------------------------------------------------------------------


def main() -> None:
    """Orchestrate authentication, data loading, navigation, analytics, and exports."""
    inject_design_system()
    db_config = resolve_db_config()

    try:
        orders_raw, categories, reviews, _sellers_ref = load_data(
            host=str(db_config["host"]),
            port=str(db_config["port"]),
            database=str(db_config["database"]),
            user=str(db_config["user"]),
            _password=db_config["password"],
        )
    except Exception as error:
        error_kind, safe_msg = sanitize_db_error(error, db_config)
        header_status = "auth_required" if error_kind == "auth_required" else "error"
        render_app_header("Connection", header_status, db_config)
        render_connection_form(db_config, error_kind, safe_msg)
        st.stop()

    orders = preprocess_orders(orders_raw)
    active_page, filtered_orders, filtered_categories, filtered_reviews, filter_meta = (
        render_sidebar_controls(orders, categories, reviews, db_config)
    )

    date_window_label = f"{filter_meta['start_date']} to {filter_meta['end_date']}"
    render_app_header(active_page, "connected", db_config, date_label=date_window_label)
    render_filter_chips(filter_meta, len(filtered_orders))

    if filtered_orders.empty:
        st.warning("No orders match the active filters. Adjust or reset filters in the sidebar.")
        st.stop()

    kpis = compute_kpis(filtered_orders, filtered_reviews, orders, reviews, filter_meta)
    monthly_df = compute_monthly_metrics(filtered_orders)
    all_categories = compute_category_metrics(filtered_categories)
    customer_orders, segment_summary = compute_customer_segments(filtered_orders)
    state_delivery = compute_state_delivery(kpis["delivered"])
    satisfaction_info = compute_satisfaction_summary(filtered_reviews, kpis["delivered"])

    if active_page == "Overview":
        render_overview_page(
            kpis,
            monthly_df,
            all_categories,
            segment_summary,
            state_delivery,
            filtered_reviews,
            satisfaction_info,
        )
    elif active_page == "Revenue":
        render_kpi_section(kpis)
        st.divider()
        render_revenue_section(monthly_df)
    elif active_page == "Products":
        render_kpi_section(kpis)
        st.divider()
        render_product_section(all_categories)
    elif active_page == "Customers":
        render_kpi_section(kpis)
        st.divider()
        render_customer_section(customer_orders, segment_summary)
    elif active_page == "Delivery":
        render_kpi_section(kpis)
        st.divider()
        render_delivery_section(kpis, state_delivery)
    elif active_page == "Satisfaction":
        render_kpi_section(kpis)
        st.divider()
        render_satisfaction_section(filtered_reviews, satisfaction_info)
    elif active_page == "Sellers":
        render_kpi_section(kpis)
        st.divider()
        render_seller_section(filtered_categories, kpis["delivered"])
    elif active_page == "Business Insights":
        render_kpi_section(kpis)
        st.divider()
        render_insights_section(
            kpis,
            monthly_df,
            all_categories,
            segment_summary,
            state_delivery,
            satisfaction_info,
        )

    st.divider()
    render_download_section(filtered_orders, all_categories, state_delivery)


if __name__ == "__main__":
    main()
