"""sections/sidebar.py

Renders the BlogOS sidebar: branding, client selector, and cluster
progress tracker.  Imported and called once from the orchestrator
before any tab content is rendered.
"""

import streamlit as st

def render_sidebar() -> None:
    """Render branding, client selector, and progress tracker in the sidebar."""
    st.sidebar.title("📝 BlogOS")
    st.sidebar.divider()

    # ── Client selector ───────────────────────────────────────────────────────
    clients = st.session_state.clients

    if not clients:
        st.sidebar.warning("No clients found.")
        return

    client_ids = list(clients.keys())
    display_names = [clients[cid]["name"] for cid in client_ids]

    current_selected = st.session_state.selected_client
    default_index = (
        client_ids.index(current_selected)
        if current_selected in client_ids
        else 0
    )

    chosen_name = st.sidebar.selectbox(
        "Select client to work on",
        options=display_names,
        index=default_index,
        key="cluster_planner_client_selector",
    )
    chosen_id = client_ids[display_names.index(chosen_name)]

    # On client switch — clear stale cluster state and rerun
    if chosen_id != st.session_state.selected_client:
        st.session_state.selected_client = chosen_id
        for _key in [
            "active_cluster_brief",
            "active_cluster_layout",
            "active_cluster_titles",
            "active_cluster_links",
            "active_cluster_authorities",
            "serp_insight",
        ]:
            st.session_state[_key] = None
        st.rerun()