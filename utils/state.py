import streamlit as st


def init_state():
    """Initialize all BlogOS session state keys if they don't already exist."""
    defaults = {
        "selected_client": None,
        "clients": {},       # client profiles keyed by client_id
        "clusters": {},      # clusters keyed by client_id
        "briefs": {},        # briefs keyed by cluster_id
        "drafts": {},        # drafts keyed by asset_id
        "published": {},     # publish records keyed by asset_id
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value