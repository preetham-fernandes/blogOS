import streamlit as st
from utils.state import init_state

init_state()

# ── Sidebar client context ───────────────────────────────────────────────────
st.sidebar.title("📝 BlogOS")
st.sidebar.divider()
st.sidebar.markdown("**Selected Client:**")
if st.session_state.selected_client is None:
    st.sidebar.warning("No client selected. Go to Client Manager.")
else:
    client_name = st.session_state.clients.get(
        st.session_state.selected_client, {}
    ).get("name", st.session_state.selected_client)
    st.sidebar.success(f"✅ {client_name}")

# ── Page header ──────────────────────────────────────────────────────────────
st.title("📋 Asset Briefs")
st.caption("Generate structured briefs for each asset in an approved cluster before drafting begins.")
st.divider()

# ── Placeholder ──────────────────────────────────────────────────────────────
st.info(
    "This page will generate per-asset briefs (title, H1, intent, bullets, link suggestions) "
    "for each asset in an approved cluster."
)
