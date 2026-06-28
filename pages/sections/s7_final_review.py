"""sections/s7_final_review.py

Renders the Final Review & Cluster Approval tab (Tab 6) — stub.
Gates on: active_cluster_links AND active_cluster_authorities
(both must exist for the current cluster).

# FUTURE IMPLEMENTATION — Stage 3G
# This section will:
# - Display a read-only full-cluster summary:
#     brief → SERP insight → slot layout → titles → link blueprint → authorities
# - Allow the operator to add a final review note before approving.
# - On approval, write the complete cluster object to clusters.json on disk
#   under the appropriate client_id key.
# - Clear all active_cluster_* session state keys after successful save,
#   resetting the planner for the next cluster.
# - Show a success confirmation with a link to the cluster archive page.
# - Prevent re-approval if the cluster_id already exists in clusters.json.
"""

import streamlit as st


def render_final_review(client_id: str) -> None:
    """Render the final review and cluster approval section."""
    # ── Gate: requires both active_cluster_links and active_cluster_authorities
    links = st.session_state.active_cluster_links
    authorities = st.session_state.active_cluster_authorities
    if links is None or authorities is None:
        st.info("⬅️ Complete **Step 5 · Links** first.")
        return

    st.subheader("✅ Step 6 — Final Review & Cluster Approval")
    st.caption(
        "Review the complete cluster plan, make final edits, and lock it "
        "for downstream stages."
    )
    st.info("This section will be implemented in Stage 3G.")