"""sections/s5_title_generation.py

Renders the AI Title & Intent Generation tab (Tab 4) — stub.
Gates on: active_cluster_layout (must exist for the current cluster).

# FUTURE IMPLEMENTATION — Stage 3E
# This section will:
# - Feed the active cluster brief, SERP insight, and slot layout into
#   Gemini to generate one SEO-optimised working title per slot.
# - For each title, also generate: slug, primary keyword, and intent tag.
# - Present results as an editable table so the operator can tweak titles
#   before locking.
# - Persist finalised titles to st.session_state.active_cluster_titles
#   as a list of dicts:
#       {"slot": int, "title": str, "slug": str, "keyword": str, "intent": str}
# - Provide a "Regenerate" button per slot for selective re-runs.
# - Block title lock if any slot's title is empty.
"""

import streamlit as st


def render_title_generation(client_id: str) -> None:
    """Render the AI title & intent generation section."""
    # ── Gate: requires active_cluster_layout ─────────────────────────────────
    layout = st.session_state.active_cluster_layout
    if layout is None:
        st.info("⬅️ Complete **Step 3 · Layout** first.")
        return

    st.subheader("🤖 Step 4 — AI Title & Intent Generation")
    st.caption(
        "Generate SEO-optimised working titles, slugs, and intent tags "
        "for all 8 posts."
    )
    st.info("This section will be implemented in Stage 3E.")