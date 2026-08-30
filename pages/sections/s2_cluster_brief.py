"""sections/s2_cluster_brief.py

Renders the Cluster Brief form (Tab 1).
Collects Cluster Name, Problem Statement, and Strategist Notes.
Client context is auto-filled and shown in a sidebar-style expander.

No upstream gating — this is Step 1 and is always accessible.
"""

import re
import streamlit as st


def render_cluster_brief(client_id: str, client: dict) -> None:
    """Render the cluster brief form and active-brief preview card."""
    st.subheader("📝 Step 1 — Cluster Brief")
    st.caption(
        "Define the specific customer problem this cluster targets "
        "and confirm client context."
    )

    st.info(
        "This step defines the strategic basis of the cluster. "
        "You only need to fill in **2 required fields** — everything else is "
        "auto-filled from the selected client profile in Client Manager."
    )

    # ── Detect if editing an existing brief for this client ───────────────────
    _existing_brief = st.session_state.active_cluster_brief
    _editing_same = (
        _existing_brief is not None
        and _existing_brief.get("client_id") == client_id
    )

    if _editing_same:
        st.caption("✏️ Editing current in-progress cluster brief. Resubmit to update.")

    # ── Prefill values ────────────────────────────────────────────────────────
    _pre_name = _existing_brief.get("cluster_name", "") if _editing_same else ""
    _pre_seed = _existing_brief.get("seed_query", "") if _editing_same else ""
    _pre_problem = (
        _existing_brief.get("problem_statement", "") if _editing_same else ""
    )
    _pre_notes = (
        _existing_brief.get("strategist_notes", "") if _editing_same else ""
    )

    # ── Layout: form left, client context right ───────────────────────────────
    form_col, ctx_col = st.columns([3, 2], gap="large")

    with ctx_col:
        with st.expander("📋 Client Context Used For This Cluster", expanded=True):
            st.markdown(f"**Client ID:** `{client_id}`")
            st.markdown(f"**Client Name:** {client.get('name', '—')}")
            st.markdown(f"**ICP Summary:** {client.get('icp', '—')}")
            st.markdown(f"**Geo Scope:** {client.get('geo', '—')}")
            _services = client.get("services", [])
            if isinstance(_services, list):
                st.markdown(
                    f"**Main Services:** "
                    f"{', '.join(_services) if _services else '—'}"
                )
            else:
                st.markdown(f"**Main Services:** {_services or '—'}")
            st.markdown(
                f"**Primary Service URL:** {client.get('primary_service_url', '—')}"
            )
            st.markdown(
                f"**Primary Conversion Goal:** {client.get('conversion_goal', '—')}"
            )

    with form_col:
        with st.form("cluster_brief_form", clear_on_submit=False):
            f_cluster_name = st.text_input(
                "Cluster Name *",
                value=_pre_name,
                placeholder='e.g. "Dental implants for anxious patients"',
            )
            f_seed_query = st.text_input(
                "Seed Query / Anchor Keyword *",
                value=_pre_seed,
                placeholder='e.g. "dental implants for anxious patients auckland"',
                help=(
                    "A short, natural search phrase someone would actually type. "
                    "This anchors the SERP insight to a real query."
                ),
            )
            f_problem_statement = st.text_area(
                "Problem Statement *",
                value=_pre_problem,
                placeholder=(
                    'e.g. "Adults considering dental implants are worried '
                    'about pain, safety, and cost."'
                ),
                height=120,
            )
            f_strategist_notes = st.text_area(
                "Strategist Notes (optional)",
                value=_pre_notes,
                placeholder=(
                    'e.g. "Need to support implant service page and address '
                    'trust concerns early."'
                ),
                height=100,
            )
            submitted = st.form_submit_button(
                "💾 Save Cluster Brief", use_container_width=True
            )

        # ── Validation & save ─────────────────────────────────────────────────
        if submitted:
            errors = []
            if not f_cluster_name.strip():
                errors.append("Cluster Name is required.")
            if not f_seed_query.strip():
                errors.append("Seed Query / Anchor Keyword is required.")
            if not f_problem_statement.strip():
                errors.append("Problem Statement is required.")

            if errors:
                for err in errors:
                    st.error(err)
            else:
                # Build cluster ID from name
                cluster_name_clean = f_cluster_name.strip()
                cluster_slug = (
                    cluster_name_clean.lower()
                    .replace("&", "and")
                    .replace("/", "-")
                )
                cluster_slug = re.sub(r"[^a-z0-9\-]", "-", cluster_slug)
                cluster_slug = re.sub(r"-{2,}", "-", cluster_slug).strip("-")
                cluster_id_new = f"{client_id}-{cluster_slug}"

                st.session_state.active_cluster_brief = {
                    "cluster_id": cluster_id_new,
                    "client_id": client_id,
                    "client_name": client.get("name", ""),
                    "cluster_name": cluster_name_clean,
                    "seed_query": f_seed_query.strip(),
                    "problem_statement": f_problem_statement.strip(),
                    "strategist_notes": f_strategist_notes.strip(),
                    "icp": client.get("icp", ""),
                    "geo": client.get("geo", ""),
                    "services": client.get("services", []),
                    "primary_service_url": client.get("primary_service_url", ""),
                    "conversion_goal": client.get("conversion_goal", ""),
                    "status": "brief_defined",
                }
                st.success("Cluster brief saved.")
                st.rerun()

    # ── Active brief preview card ─────────────────────────────────────────────
    _saved_brief = st.session_state.active_cluster_brief
    if _saved_brief and _saved_brief.get("client_id") == client_id:
        st.markdown("#### 🗂️ Current Active Cluster Brief")
        with st.container(border=True):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown(f"**Cluster ID:** `{_saved_brief['cluster_id']}`")
                st.markdown(f"**Cluster Name:** {_saved_brief['cluster_name']}")
                st.markdown(
                    f"**Seed Query:** `{_saved_brief.get('seed_query', '—')}`"
                )
            with c2:
                st.markdown(
                    f"**Client:** {_saved_brief['client_name']} "
                    f"(`{_saved_brief['client_id']}`)"
                )
                st.markdown(f"**Geo:** {_saved_brief.get('geo', '—')}")
                st.markdown(
                    f"**Conversion Goal:** {_saved_brief.get('conversion_goal', '—')}"
                )
            st.markdown(
                f"**Problem Statement:** {_saved_brief['problem_statement']}"
            )
            if _saved_brief.get("strategist_notes"):
                st.markdown(
                    f"**Strategist Notes:** {_saved_brief['strategist_notes']}"
                )
            _svc = _saved_brief.get("services", [])
            _svc_str = (
                ", ".join(_svc) if isinstance(_svc, list) else str(_svc or "—")
            )
            st.caption(
                f"ICP: {_saved_brief.get('icp', '—')} | "
                f"Services: {_svc_str} | "
                f"Primary URL: {_saved_brief.get('primary_service_url', '—')}"
            )