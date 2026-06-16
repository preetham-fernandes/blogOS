import json
import streamlit as st
from pathlib import Path
from utils.state import init_state
from utils.wp import authenticate

# ── Init global state ─────────────────────────────────────────────────────────
init_state()

# ── Page-scoped session state keys ────────────────────────────────────────────
for key, default in {
    "wp_auth_status": {},
    "active_cluster_brief": None,
    "active_cluster_layout": None,
    "active_cluster_titles": None,
    "active_cluster_links": None,
    "active_cluster_authorities": None,
    "serp_insight": None,
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

# ── File paths ────────────────────────────────────────────────────────────────
CLUSTERS_FILE = Path(__file__).parent.parent / "data" / "clusters.json"
CLIENTS_FILE  = Path(__file__).parent.parent / "data" / "clients.json"

# ── File I/O helpers ──────────────────────────────────────────────────────────
def load_clusters_from_disk() -> dict:
    try:
        with CLUSTERS_FILE.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}

def save_clusters_to_disk(clusters: dict) -> None:
    try:
        CLUSTERS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with CLUSTERS_FILE.open("w", encoding="utf-8") as fh:
            json.dump(clusters, fh, indent=2)
    except Exception as e:
        st.error(f"Failed to save clusters: {str(e)}")

# ── Bootstrap: load clients from disk if session is empty ─────────────────────
if not st.session_state.clients:
    try:
        with CLIENTS_FILE.open("r", encoding="utf-8") as fh:
            loaded_clients = json.load(fh)
        if loaded_clients:
            st.session_state.clients = loaded_clients
    except Exception:
        pass

# ── Bootstrap: load clusters from disk if session is empty ────────────────────
if not st.session_state.clusters:
    loaded_clusters = load_clusters_from_disk()
    if loaded_clusters:
        st.session_state.clusters = loaded_clusters

# ════════════════════════════════════════════════════════════════════════════════
# PAGE HEADER
# ════════════════════════════════════════════════════════════════════════════════
st.title("🗂️ Cluster Planner")
st.caption(
    "Build and lock an 8-post topic cluster for the selected client. "
    "Each cluster runs for 8 weeks — one post per week."
)
st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# CLIENT SELECTOR
# ════════════════════════════════════════════════════════════════════════════════
clients = st.session_state.clients

if not clients:
    st.error("No clients found. Please add a client in Client Manager first.")
    st.page_link("pages/1_Client_Manager.py", label="Go to Client Manager", icon="🏢")
    st.stop()

client_ids    = list(clients.keys())
display_names = [clients[cid]["name"] for cid in client_ids]

current_selected = st.session_state.selected_client
default_index = (
    client_ids.index(current_selected)
    if current_selected in client_ids
    else 0
)

chosen_name = st.selectbox(
    "Select client to work on",
    options=display_names,
    index=default_index,
    key="cluster_planner_client_selector",
)
chosen_id = client_ids[display_names.index(chosen_name)]

# If operator switched clients — update session and clear stale cluster state
if chosen_id != st.session_state.selected_client:
    st.session_state.selected_client = chosen_id
    for key in [
        "active_cluster_brief",
        "active_cluster_layout",
        "active_cluster_titles",
        "active_cluster_links",
        "active_cluster_authorities",
        "serp_insight",
    ]:
        st.session_state[key] = None
    # Also clear cached auth for old client so new client gets fresh check
    st.session_state.wp_auth_status.pop(chosen_id, None)
    st.rerun()

client_id = chosen_id
client    = clients[chosen_id]

# ── Sidebar ───────────────────────────────────────────────────────────────────
st.sidebar.title("📝 BlogOS")
st.sidebar.divider()
st.sidebar.markdown("**Selected Client:**")
_sidebar_name = st.session_state.clients.get(
    st.session_state.selected_client, {}
).get("name", st.session_state.selected_client)
st.sidebar.success(f"✅ {_sidebar_name}")

# ── Sidebar — Cluster Progress tracker ───────────────────────────────────────
_cid_for_tracker      = st.session_state.selected_client
_existing_for_tracker = st.session_state.clusters.get(_cid_for_tracker, [])
_cluster_approved     = any(
    c.get("status") == "approved" for c in _existing_for_tracker
)

def _chk(key):
    val = st.session_state.get(key)
    return "✅" if val is not None and val != {} and val != [] else "⬜"

st.sidebar.divider()
st.sidebar.markdown("**Cluster Progress:**")
st.sidebar.markdown(
    f"""
{_chk('active_cluster_brief')} Brief defined
{_chk('serp_insight')} SERP insight done
{_chk('active_cluster_layout')} 8-slot layout set
{_chk('active_cluster_titles')} Titles generated
{_chk('active_cluster_links')} Links mapped
{_chk('active_cluster_authorities')} Authorities found
{"✅" if _cluster_approved else "⬜"} Cluster approved
"""
)

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 0 — WordPress Connection Check
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("🔌 WordPress Connection")

password    = client.get("wp_app_password", "").strip()
cached_auth = st.session_state.wp_auth_status.get(client_id)

# ── Step 1 — No password stored for this client ──────────────────────────────
if not password:
    st.warning(
        "No WordPress password found for this client. "
        "Please add one in Client Manager, or click 'Continue Anyway' to skip."
    )
    if st.button("Continue Anyway", key="wp_no_password_bypass"):
        st.session_state.wp_auth_status[client_id] = {
            "ok": False,
            "message": "Skipped — no password stored",
            "bypassed": True,
            "token": "",
        }
        st.rerun()

# ── Step 2 — Cached result exists ────────────────────────────────────────────
elif cached_auth is not None:

    if cached_auth.get("bypassed"):
        st.info("ℹ️ WordPress connection check was skipped for this client.")
        if st.button("Re-test Connection", key="retest_wp_bypassed"):
            del st.session_state.wp_auth_status[client_id]
            st.rerun()

    elif cached_auth.get("ok"):
        st.success(
            f"✅ {cached_auth.get('message', 'Connected')} — {client.get('wp_url', '')}"
        )
        _, btn_col = st.columns([4, 1])
        with btn_col:
            if st.button("Re-test", key="retest_wp"):
                del st.session_state.wp_auth_status[client_id]
                st.rerun()

    else:
        st.error(f"❌ {cached_auth.get('message', 'Unknown error')}")
        st.warning("Fix WordPress credentials in Client Manager before planning this cluster.")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Retry", key="retry_wp"):
                del st.session_state.wp_auth_status[client_id]
                st.rerun()
        with col2:
            if st.button("Continue Anyway", key="wp_skip"):
                st.session_state.wp_auth_status[client_id] = {
                    "ok": False,
                    "message": "Skipped after error",
                    "bypassed": True,
                    "token": "",
                }
                st.rerun()

# ── Step 3 — Password exists but no cached result — show button ──────────────
else:
    if st.button("🔌 Test WordPress Connection", key="run_wp_test"):
        with st.spinner("Testing WordPress connection..."):
            ok, token_or_error = authenticate(
                client.get("wp_url", ""),
                client.get("wp_username", ""),
                password,
            )
        if ok:
            st.session_state.wp_auth_status[client_id] = {
                "ok": True,
                "message": f"Connected as {client.get('wp_username', '')}",
                "bypassed": False,
                "token": token_or_error,
            }
        else:
            st.session_state.wp_auth_status[client_id] = {
                "ok": False,
                "message": token_or_error,
                "bypassed": False,
                "token": "",
            }
        st.rerun()
    else:
        st.info("Click above to verify your WordPress connection before planning.")

st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 1 — Existing Clusters
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("📋 Existing Clusters")

existing = st.session_state.clusters.get(client_id, [])

if not existing:
    st.info(
        "No clusters yet for this client. Use the sections below "
        "to build your first 8-post cluster."
    )
else:
    for cluster in existing:
        status = cluster.get("status", "draft")
        with st.expander(
            f"📁 {cluster.get('cluster_name', 'Unnamed Cluster')} — {status.upper()}"
        ):
            st.caption(f"Cluster ID: {cluster.get('cluster_id', 'N/A')}")
            if status == "approved":
                st.markdown("**Status:** 🟢 APPROVED")
            else:
                st.markdown("**Status:** 🟡 DRAFT")
            st.metric("Posts in cluster", 8)
            st.info(f"Hub: {cluster.get('hub_title', 'Not defined yet')}")
            st.caption(
                "Post plan will appear here — full cluster details available in later sub-stages."
            )

st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 2 — Step 1: Cluster Brief (→ Stage 3B)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("📝 Step 1 — Cluster Brief")
st.caption(
    "Define the specific customer problem this cluster targets and confirm client context."
)
st.info("This section will be implemented in Stage 3B.")
st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 3 — Step 2: SERP & Intent Insight (→ Stage 3C)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("🔍 Step 2 — SERP & Intent Insight")
st.caption(
    "Use AI with web search to identify top content angles and intent gaps for this problem."
)
st.info("This section will be implemented in Stage 3C.")
st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 4 — Step 3: 8-Slot Template Layout (→ Stage 3D)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("🗃️ Step 3 — 8-Slot Template Layout")
st.caption(
    "Assign one of 5 blog templates to each of the 8 cluster slots before any titles are generated."
)
st.info("This section will be implemented in Stage 3D.")
st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 5 — Step 4: AI Title & Intent Generation (→ Stage 3E)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("🤖 Step 4 — AI Title & Intent Generation")
st.caption(
    "Generate SEO-optimised working titles, slugs, and intent tags for all 8 posts."
)
st.info("This section will be implemented in Stage 3E.")
st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 6 — Step 5: Internal Link Blueprint & Authority Links (→ Stage 3F)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("🔗 Step 5 — Internal Link Blueprint & Authority Links")
st.caption(
    "Map internal links across all 8 posts and identify external authority references."
)
st.info("This section will be implemented in Stage 3F.")
st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 7 — Step 6: Final Review & Cluster Approval (→ Stage 3G)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("✅ Step 6 — Final Review & Cluster Approval")
st.caption(
    "Review the complete cluster plan, make final edits, and lock it for downstream stages."
)
st.info("This section will be implemented in Stage 3G.")
st.divider()