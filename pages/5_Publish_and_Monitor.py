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
st.title("🚀 Publish & Monitor")
st.caption("Publish approved drafts to WordPress and track cluster-level content performance.")
st.divider()

# ── Placeholder ──────────────────────────────────────────────────────────────
st.info(
    "This page will publish approved drafts to WordPress via REST API + JWT, "
    "and display cluster-level performance metrics."
)
