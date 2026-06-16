import streamlit as st
from utils.state import init_state

# ── Page config (must be first Streamlit call) ──────────────────────────────
st.set_page_config(
    page_title="BlogOS",
    layout="wide",
    page_icon="📝",
)

# ── Session state ────────────────────────────────────────────────────────────
init_state()

# ── Sidebar ──────────────────────────────────────────────────────────────────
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

# ── Home dashboard ───────────────────────────────────────────────────────────
st.title("📝 BlogOS")
st.subheader("AI-Powered Blog Automation Platform")
st.divider()

# Metric row
col1, col2, col3, col4 = st.columns(4)
col1.metric("Active Clients", len(st.session_state.clients))
col2.metric("Clusters This Quarter", sum(len(v) for v in st.session_state.clusters.values()))
col3.metric("Drafts in Progress", len(st.session_state.drafts))
col4.metric("Posts Published", len(st.session_state.published))

st.divider()

st.info("Select a page from the sidebar to get started.")

with st.expander("How BlogOS Works"):
    st.markdown(
        """
        **BlogOS** moves a piece of content from idea to published post through five stages:

        1. **🏢 Client Manager** — Add and manage your WordPress clients, including their
           ICP, services, target geo, and site credentials.

        2. **🗂️ Cluster Planner** — Define a Problem-Aligned Topic Cluster for the selected
           client and generate an intent list, asset plan, and internal linking blueprint.

        3. **📋 Asset Briefs** — Generate per-asset briefs (title, H1, intent, bullets,
           link suggestions) for every asset in an approved cluster.

        4. **✍️ Draft & Edit** — Generate full blog drafts from approved briefs using
           Gemini AI, then edit them inline before saving.

        5. **🚀 Publish & Monitor** — Publish approved drafts to WordPress via REST API
           + JWT and review cluster-level performance metrics.
        """
    )
