import json
import streamlit as st
from pathlib import Path
from utils.state import init_state

# ── Init ─────────────────────────────────────────────────────────────────────
init_state()

# ── Constants ────────────────────────────────────────────────────────────────
DATA_FILE = Path(__file__).parent.parent / "data" / "clients.json"


# ── File helpers ─────────────────────────────────────────────────────────────
def load_clients_from_disk() -> dict:
    """Read clients.json; returns {} on any error."""
    try:
        with DATA_FILE.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_clients_to_disk(clients: dict) -> None:
    """Write clients to disk, including wp_app_password."""
    safe = {}
    for cid, data in clients.items():
        safe[cid] = {k: v for k, v in data.items()}
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DATA_FILE.open("w", encoding="utf-8") as fh:
        json.dump(safe, fh, indent=2)


# ── Bootstrap: load from disk if session is empty ────────────────────────────
if not st.session_state.clients:
    loaded = load_clients_from_disk()
    if loaded:
        st.session_state.clients = loaded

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
st.title("🏢 Client Manager")
st.caption("Add, view, and select the WordPress clients you manage inside BlogOS.")
st.divider()

# ════════════════════════════════════════════════════════════════════════════
# SECTION 1 — Client Selector
# ════════════════════════════════════════════════════════════════════════════
st.subheader("Your Clients")

clients: dict = st.session_state.clients

if not clients:
    st.warning("No clients yet. Add your first client using the form below.")
else:
    # Build display list: "Name (id)"
    client_options = {cid: data["name"] for cid, data in clients.items()}
    display_names = list(client_options.values())
    client_ids = list(client_options.keys())

    # Determine default index based on currently selected client
    current_id = st.session_state.selected_client
    default_index = client_ids.index(current_id) if current_id in client_ids else 0

    chosen_name = st.selectbox(
        "Select active client",
        options=display_names,
        index=default_index,
        key="client_selector",
    )

    # Resolve chosen name back to id and update selected_client
    chosen_id = client_ids[display_names.index(chosen_name)]
    st.session_state.selected_client = chosen_id

    with st.expander("Client Details", expanded=False):
        # Show everything except the app password
        display_data = {
            k: v
            for k, v in clients[chosen_id].items()
            if k != "wp_app_password"
        }
        st.json(display_data)

st.divider()

# ════════════════════════════════════════════════════════════════════════════
# SECTION 2 — Add New Client
# ════════════════════════════════════════════════════════════════════════════
st.subheader("Add New Client")

with st.form("add_client_form", clear_on_submit=True):
    col_a, col_b = st.columns(2)

    with col_a:
        f_name = st.text_input("Client Name *", placeholder="e.g. Dental Clinic Pune")
        f_id = st.text_input(
            "Client ID *",
            placeholder="e.g. dental-pune",
            help="Lowercase, no spaces. e.g. dental-pune",
        )
        f_icp = st.text_area("ICP Summary", height=80, placeholder="Describe the ideal customer profile in 1–2 sentences.")
        f_services = st.text_input(
            "Main Services",
            placeholder="e.g. SEO, PPC, Web Design",
            help="Comma-separated list of services.",
        )
        f_geo = st.text_input("Geo Scope", placeholder="e.g. Pune, Maharashtra")

    with col_b:
        f_service_url = st.text_input("Primary Service URL", placeholder="https://")
        f_goal = st.text_input(
            "Conversion Goal", placeholder="e.g. consultation bookings"
        )
        f_wp_url = st.text_input(
            "WordPress Site URL", placeholder="https://clientsite.com"
        )
        f_wp_user = st.text_input("WordPress Username")
        f_wp_pass = st.text_input(
            "WordPress App Password",
            type="password",
            help="Stored locally in data/clients.json for this internal tool.",
        )
        st.caption(
            "App password is stored locally in data/clients.json. "
            "This tool is for internal agency use only."
        )

    submitted = st.form_submit_button("Add Client", type="primary")

if submitted:
    # ── Validation ───────────────────────────────────────────────────────────
    errors = []
    if not f_name.strip():
        errors.append("Client Name is required.")
    if not f_id.strip():
        errors.append("Client ID is required.")
    elif f_id.strip() in st.session_state.clients:
        errors.append(f"Client ID **{f_id.strip()}** already exists. Choose a unique ID.")

    if errors:
        for err in errors:
            st.error(err)
    else:
        cid = f_id.strip()
        new_client = {
            "id": cid,
            "name": f_name.strip(),
            "icp": f_icp.strip(),
            "services": [s.strip() for s in f_services.split(",") if s.strip()],
            "geo": f_geo.strip(),
            "primary_service_url": f_service_url.strip(),
            "conversion_goal": f_goal.strip(),
            "wp_url": f_wp_url.strip(),
            "wp_username": f_wp_user.strip(),
            "wp_app_password": f_wp_pass,  # persisted to data/clients.json
        }

        st.session_state.clients[cid] = new_client
        st.session_state.selected_client = cid
        save_clients_to_disk(st.session_state.clients)
        st.success(f"✅ Client **{new_client['name']}** added and selected.")
        st.rerun()

st.divider()

# ════════════════════════════════════════════════════════════════════════════
# SECTION 3 — Delete Client
# ════════════════════════════════════════════════════════════════════════════
if clients:
    st.subheader("Remove a Client")

    del_options = {cid: data["name"] for cid, data in clients.items()}
    del_display = list(del_options.values())
    del_ids = list(del_options.keys())

    del_chosen_name = st.selectbox(
        "Select client to remove",
        options=del_display,
        key="delete_selector",
    )
    del_chosen_id = del_ids[del_display.index(del_chosen_name)]

    if st.button("Delete Client", type="secondary"):
        removed_name = st.session_state.clients[del_chosen_id]["name"]
        del st.session_state.clients[del_chosen_id]

        if st.session_state.selected_client == del_chosen_id:
            st.session_state.selected_client = None

        save_clients_to_disk(st.session_state.clients)
        st.warning(f"🗑️ Client **{removed_name}** has been removed.")
        st.rerun()