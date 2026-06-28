"""Cluster Planner — main orchestrator.

Handles global state init, file bootstrapping, page header, and tab
rendering only.  All UI logic lives in the sections/ package.
"""

import json
import streamlit as st
from pathlib import Path

from utils.state import init_state
from pages.sections.sidebar import render_sidebar
from pages.sections.s1_wp_connection import render_wp_connection
from pages.sections.s2_cluster_brief import render_cluster_brief
from pages.sections.s3_serp_insight import render_serp_insight
from pages.sections.s4_slot_layout import render_slot_layout
from pages.sections.s5_title_generation import render_title_generation
from pages.sections.s6_link_blueprint import render_link_blueprint
from pages.sections.s7_final_review import render_final_review

# ── Global state init ─────────────────────────────────────────────────────────
init_state()

# ── Page-scoped session state keys ────────────────────────────────────────────
for _key, _default in {
    "wp_auth_status": {},
    "active_cluster_brief": None,
    "active_cluster_layout": None,
    "active_cluster_titles": None,
    "active_cluster_links": None,
    "active_cluster_authorities": None,
    "serp_insight": None,
}.items():
    if _key not in st.session_state:
        st.session_state[_key] = _default

# ── File paths ────────────────────────────────────────────────────────────────
CLIENTS_FILE = Path(__file__).parent.parent / "data" / "clients.json"

# ── Bootstrap: load clients from disk if session is empty ─────────────────────
if not st.session_state.clients:
    try:
        with CLIENTS_FILE.open("r", encoding="utf-8") as fh:
            _loaded = json.load(fh)
        if _loaded:
            st.session_state.clients = _loaded
    except Exception:
        pass

# ── Sidebar ───────────────────────────────────────────────────────────────────
render_sidebar()

# ── Guard: no clients ─────────────────────────────────────────────────────────
clients = st.session_state.clients
if not clients:
    st.error("No clients found. Please add a client in Client Manager first.")
    st.page_link("pages/1_Client_Manager.py", label="Go to Client Manager", icon="🏢")
    st.stop()

client_id = st.session_state.selected_client
client = clients.get(client_id, {})

# ── Page header ───────────────────────────────────────────────────────────────
st.title("🗂️ Cluster Planner")
st.caption(
    "Build and lock an 8-post topic cluster for the selected client. "
    "Each cluster runs for 8 weeks — one post per week."
)

# ── Dynamic tab labels ────────────────────────────────────────────────────────
_wp_done = bool(
    st.session_state.wp_auth_status.get(client_id)
)
_brief_done = st.session_state.active_cluster_brief is not None
_serp_done = st.session_state.serp_insight is not None
_layout_done = st.session_state.active_cluster_layout is not None
_titles_done = st.session_state.active_cluster_titles is not None
_links_done = (
    st.session_state.active_cluster_links is not None
    and st.session_state.active_cluster_authorities is not None
)

_t0 = "✅ 0. WP" if _wp_done else "| 🔌 0. WP |"
_t1 = "✅ 1. Brief" if _brief_done else "| 📝 1. Brief |"
_t2 = "✅ 2. SERP" if _serp_done else "| 🔍 2. SERP |"
_t3 = "✅ 3. Layout" if _layout_done else "| 🗃️ 3. Layout |"
_t4 = "✅ 4. Titles" if _titles_done else "| 🖋️ 4. Titles |"
_t5 = "✅ 5. Links" if _links_done else "| 🔗 5. Links |"
_t6 = "✅ 6. Review" if _links_done else "| 📋 6. Review |"

# ── Tab rendering ─────────────────────────────────────────────────────────────
tabs = st.tabs([_t0, _t1, _t2, _t3, _t4, _t5, _t6])

with tabs[0]:
    render_wp_connection(client_id, client)

with tabs[1]:
    render_cluster_brief(client_id, client)

with tabs[2]:
    render_serp_insight(client_id, client)

with tabs[3]:
    render_slot_layout(client_id)

with tabs[4]:
    render_title_generation(client_id)

with tabs[5]:
    render_link_blueprint(client_id)

with tabs[6]:
    render_final_review(client_id)