"""sections/s6_link_blueprint.py

Renders the Internal Link Blueprint & Authority Links tab (Tab 5) — stub.
Gates on: active_cluster_titles (must exist for the current cluster).

# FUTURE IMPLEMENTATION — Stage 3F
# This section will:
# - Build an internal link matrix across all 8 posts in the cluster,
#   showing which posts should link to which and why.
# - Use Gemini to suggest 2–3 external authority references per post
#   (e.g., NHS, government sources, reputable studies) based on topic.
# - Present the link map as a visual matrix or editable table.
# - Allow the operator to add/remove suggested links before locking.
# - Persist link blueprint to st.session_state.active_cluster_links
#   and authority list to st.session_state.active_cluster_authorities.
#   active_cluster_links: list of {"from_slot": int, "to_slot": int, "anchor_hint": str}
#   active_cluster_authorities: list of {"slot": int, "url": str, "reason": str}
# - Block progression if any slot has zero internal links pointing to it
#   (orphan detection).
"""

import streamlit as st


def render_link_blueprint(client_id: str) -> None:
    """Render the internal link blueprint and authority links section."""
    # ── Gate: requires active_cluster_titles ─────────────────────────────────
    titles = st.session_state.active_cluster_titles
    if titles is None:
        st.info("⬅️ Complete **Step 4 · Titles** first.")
        return

    st.subheader("🔗 Step 5 — Internal Link Blueprint & Authority Links")
    st.caption(
        "Map internal links across all 8 posts and identify external "
        "authority references."
    )
    st.info("This section will be implemented in Stage 3F.")