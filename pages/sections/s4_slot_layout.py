"""sections/s4_slot_layout.py

Renders the 8-Slot Template Layout tab (Tab 3) — stub.
Gates on: serp_insight (must exist and match current client).

# FUTURE IMPLEMENTATION — Stage 3D
# This section will:
# - Present 8 numbered slot cards, one per cluster post.
# - Allow the operator to assign one of 5 blog templates to each slot:
#     1. Long-form Guide  2. FAQ / Q&A  3. Comparison  4. Case Study  5. Listicle
# - Validate that all 8 slots are assigned before allowing progression.
# - Persist the layout as a list of dicts to
#     st.session_state.active_cluster_layout
#   Each dict: {"slot": int, "template": str, "notes": str}
# - Show a compact summary table once layout is saved.
# - Clear active_cluster_titles, active_cluster_links, and
#   active_cluster_authorities when the layout is changed,
#   to prevent stale downstream data.
"""

import streamlit as st


def render_slot_layout(client_id: str) -> None:
    """Render the 8-slot template layout section."""
    # ── Gate: requires serp_insight ───────────────────────────────────────────
    insight = st.session_state.serp_insight
    if insight is None or insight.get("client_id") != client_id:
        st.info("⬅️ Complete **Step 2 · SERP** first.")
        return

    st.subheader("🗃️ Step 3 — 8-Slot Template Layout")
    st.caption(
        "Assign one of 5 blog templates to each of the 8 cluster slots "
        "before any titles are generated."
    )
    st.info("This section will be implemented in Stage 3D.")