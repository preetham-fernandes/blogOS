import json
import streamlit as st
from pathlib import Path
from utils.state import init_state
from utils.wp import authenticate
import google.genai as genai
from utils.config import get_gemini_key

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

# ── Bootstrap: load clients from disk if session is empty ─────────────────────
if not st.session_state.clients:
    try:
        with CLIENTS_FILE.open("r", encoding="utf-8") as fh:
            loaded_clients = json.load(fh)
        if loaded_clients:
            st.session_state.clients = loaded_clients
    except Exception:
        pass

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
"""
)

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 1 — WordPress Connection Check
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
# SECTION 2 — Step 1: Cluster Brief (Stage 3B)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("📝 Step 1 — Cluster Brief")
st.caption(
    "Define the specific customer problem this cluster targets and confirm client context."
)

st.info(
    "This step defines the strategic basis of the cluster. "
    "You only need to fill in **2 required fields** — everything else is auto-filled "
    "from the selected client profile in Client Manager."
)

# ── Detect if we are editing an existing in-progress brief for this client ────
_existing_brief = st.session_state.active_cluster_brief
_editing_same   = (
    _existing_brief is not None
    and _existing_brief.get("client_id") == client_id
)

if _editing_same:
    st.caption("✏️ Editing current in-progress cluster brief. Resubmit to update.")

# ── Prefill values ─────────────────────────────────────────────────────────────
_pre_name     = _existing_brief.get("cluster_name", "")        if _editing_same else ""
_pre_problem  = _existing_brief.get("problem_statement", "")   if _editing_same else ""
_pre_notes    = _existing_brief.get("strategist_notes", "")    if _editing_same else ""

# ── Layout: form left, client context right ───────────────────────────────────
form_col, ctx_col = st.columns([3, 2], gap="large")

with ctx_col:
    with st.expander("📋 Client Context Used For This Cluster", expanded=True):
        st.markdown(f"**Client ID:** `{client_id}`")
        st.markdown(f"**Client Name:** {client.get('name', '—')}")
        st.markdown(f"**ICP Summary:** {client.get('icp', '—')}")
        st.markdown(f"**Geo Scope:** {client.get('geo', '—')}")
        _services = client.get("services", [])
        if isinstance(_services, list):
            st.markdown(f"**Main Services:** {', '.join(_services) if _services else '—'}")
        else:
            st.markdown(f"**Main Services:** {_services or '—'}")
        st.markdown(f"**Primary Service URL:** {client.get('primary_service_url', '—')}")
        st.markdown(f"**Primary Conversion Goal:** {client.get('conversion_goal', '—')}")

with form_col:
    with st.form("cluster_brief_form", clear_on_submit=False):
        f_cluster_name = st.text_input(
            "Cluster Name *",
            value=_pre_name,
            placeholder='e.g. "Dental implants for anxious patients"',
        )
        f_problem_statement = st.text_area(
            "Problem Statement *",
            value=_pre_problem,
            placeholder=(
                'e.g. "Adults considering dental implants are worried about pain, '
                'safety, and cost."'
            ),
            height=120,
        )
        f_strategist_notes = st.text_area(
            "Strategist Notes (optional)",
            value=_pre_notes,
            placeholder=(
                'e.g. "Need to support implant service page and address trust concerns early."'
            ),
            height=100,
        )
        submitted = st.form_submit_button("💾 Save Cluster Brief", use_container_width=True)

    # ── Validation & save ──────────────────────────────────────────────────────
    if submitted:
        errors = []
        if not f_cluster_name.strip():
            errors.append("Cluster Name is required.")
        if not f_problem_statement.strip():
            errors.append("Problem Statement is required.")

        if errors:
            for err in errors:
                st.error(err)
        else:
            # Build cluster ID
            cluster_name_clean = f_cluster_name.strip()
            cluster_slug = (
                cluster_name_clean.lower()
                .replace("&", "and")
                .replace("/", "-")
            )
            import re as _re
            cluster_slug = _re.sub(r"[^a-z0-9\-]", "-", cluster_slug)
            cluster_slug = _re.sub(r"-{2,}", "-", cluster_slug).strip("-")
            cluster_id = f"{client_id}-{cluster_slug}"

            # Duplicate protection — block if already approved/saved in clusters
            _saved_clusters = st.session_state.clusters.get(client_id, [])
            _duplicate_saved = any(
                c.get("cluster_id") == cluster_id for c in _saved_clusters
            )

            if _duplicate_saved:
                st.error(
                    "A cluster with this name already exists for this client. "
                    "Change the cluster name."
                )
            else:
                cluster_brief = {
                    "cluster_id":          cluster_id,
                    "client_id":           client_id,
                    "client_name":         client.get("name", ""),
                    "cluster_name":        cluster_name_clean,
                    "problem_statement":   f_problem_statement.strip(),
                    "strategist_notes":    f_strategist_notes.strip(),
                    "icp":                 client.get("icp", ""),
                    "geo":                 client.get("geo", ""),
                    "services":            client.get("services", []),
                    "primary_service_url": client.get("primary_service_url", ""),
                    "conversion_goal":     client.get("conversion_goal", ""),
                    "status":              "brief_defined",
                }
                st.session_state.active_cluster_brief = cluster_brief
                st.success("Cluster brief saved.")
                st.rerun()

# ── Success preview card ───────────────────────────────────────────────────────
_saved_brief = st.session_state.active_cluster_brief
if _saved_brief and _saved_brief.get("client_id") == client_id:
    st.markdown("#### 🗂️ Current Active Cluster Brief")
    with st.container(border=True):
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**Cluster ID:** `{_saved_brief['cluster_id']}`")
            st.markdown(f"**Cluster Name:** {_saved_brief['cluster_name']}")
        with c2:
            st.markdown(f"**Client:** {_saved_brief['client_name']} (`{_saved_brief['client_id']}`)")
            st.markdown(f"**Geo:** {_saved_brief.get('geo', '—')}")
            st.markdown(f"**Conversion Goal:** {_saved_brief.get('conversion_goal', '—')}")
        st.markdown(f"**Problem Statement:** {_saved_brief['problem_statement']}")
        if _saved_brief.get("strategist_notes"):
            st.markdown(f"**Strategist Notes:** {_saved_brief['strategist_notes']}")
        _svc = _saved_brief.get("services", [])
        _svc_str = ", ".join(_svc) if isinstance(_svc, list) else str(_svc or "—")
        st.caption(
            f"ICP: {_saved_brief.get('icp', '—')} | "
            f"Services: {_svc_str} | "
            f"Primary URL: {_saved_brief.get('primary_service_url', '—')}"
        )

st.divider()

# ════════════════════════════════════════════════════════════════════════════════
# SECTION 3 — Step 2: SERP & Intent Insight (→ Stage 3C)
# ════════════════════════════════════════════════════════════════════════════════
st.subheader("🔍 Step 2 — SERP & Intent Insight")
st.caption(
    "Use AI with web search to identify top content angles and intent gaps for this problem."
)

_s3c_brief = st.session_state.active_cluster_brief
_s3c_brief_ok = (
    _s3c_brief is not None
    and _s3c_brief.get("client_id") == client_id
)

if not _s3c_brief_ok:
    st.warning(
        "Define and save the Cluster Brief in Step 1 before running SERP insight."
    )
    st.divider()
else:
    st.info(
        "This step uses **Gemini with Google Search grounding** to identify likely "
        "intent patterns, recurring SERP angles, and content whitespace. "
        "Re-run it whenever the active brief changes."
    )

    _svc_raw = _s3c_brief.get("services", [])
    _svc_str = ", ".join(_svc_raw) if isinstance(_svc_raw, list) else str(_svc_raw or "—")

    _s3c_prompt = f"""You are a senior SEO strategist building a problem-aligned topic cluster.

Use Google Search-grounded reasoning to produce a concise SERP and search-intent snapshot.
This is NOT title generation. Do NOT generate article titles, slugs, or a post list.

## Cluster Brief
- Cluster Name: {_s3c_brief.get("cluster_name", "")}
- Problem Statement: {_s3c_brief.get("problem_statement", "")}
- Strategist Notes: {_s3c_brief.get("strategist_notes", "") or "None provided"}
- ICP: {_s3c_brief.get("icp", "")}
- Geo: {_s3c_brief.get("geo", "")}
- Services: {_svc_str}
- Primary Service URL: {_s3c_brief.get("primary_service_url", "")}
- Conversion Goal: {_s3c_brief.get("conversion_goal", "")}

## Instructions
Think like a practical SEO strategist planning a conservative, problem-aligned cluster.

1. Identify 3 to 5 likely search intents around this problem.
2. For each intent, assign one stage: awareness, consideration, or decision.
3. Identify recurring SERP angle patterns.
4. Identify whitespace/opportunity areas where better content could compete.
5. Recommend a cluster direction, but do NOT generate titles yet.
6. Assess competitive risk as low, medium, or high.
7. Be conservative and practical.
8. Return only valid JSON.

## Output JSON
{{
  "intent_list": [
    {{
      "intent": "...",
      "stage": "awareness|consideration|decision",
      "why_it_matters": "..."
    }}
  ],
  "serp_patterns": [
    "..."
  ],
  "content_gaps": [
    "..."
  ],
  "recommended_cluster_direction": {{
    "primary_angle": "...",
    "secondary_angles": ["..."],
    "suggested_hub_type": "guide|service|hybrid",
    "notes": "..."
  }},
  "risk_level": "low|medium|high",
  "risk_notes": "..."
}}
"""

    _btn_run_col, _btn_clear_col = st.columns([2, 1])
    with _btn_run_col:
        _s3c_run = st.button(
            "▶ Run SERP Insight",
            key="s3c_run_serp",
            use_container_width=True,
            type="primary",
        )
    with _btn_clear_col:
        _s3c_clear = st.button(
            "🗑 Clear Insight",
            key="s3c_clear_serp",
            use_container_width=True,
        )

    if _s3c_clear:
        st.session_state.serp_insight = None
        st.rerun()

    try:
        _gemini_key = get_gemini_key()
        genai.configure(api_key=_gemini_key)

        _s3c_model = genai.GenerativeModel(
            model_name="gemini-2.5-flash",
            generation_config=genai.GenerationConfig(
                temperature=0.4,
                response_mime_type="application/json",
            ),
        )

        try:
            _token_info = _s3c_model.count_tokens(_s3c_prompt)
            _token_total = getattr(_token_info, "total_tokens", None)
            if _token_total is not None:
                st.caption(f"Estimated prompt tokens: {_token_total}")
        except Exception:
            st.caption("Estimated prompt tokens: unavailable")

    except Exception as _cfg_exc:
        st.error(f"Gemini configuration failed: {_cfg_exc}")
        _s3c_model = None

    if _s3c_run and _s3c_model is not None:
        from datetime import datetime as _dt

        with st.spinner("Analysing SERP landscape with Gemini..."):
            try:
                _s3c_response = _s3c_model.generate_content(_s3c_prompt)
                _s3c_raw = (_s3c_response.text or "").strip()

                if _s3c_raw.startswith("```"):
                    _s3c_raw = _s3c_raw.strip("`").strip()
                    if _s3c_raw.lower().startswith("json"):
                        _s3c_raw = _s3c_raw[4:].strip()

                _json_start = _s3c_raw.find("{")
                _json_end = _s3c_raw.rfind("}")
                if _json_start != -1 and _json_end != -1 and _json_end > _json_start:
                    _s3c_raw = _s3c_raw[_json_start:_json_end + 1]

                try:
                    _s3c_parsed = json.loads(_s3c_raw)
                    _s3c_parsed["cluster_id"] = _s3c_brief["cluster_id"]
                    _s3c_parsed["client_id"] = client_id
                    _s3c_parsed["generated_at"] = _dt.utcnow().isoformat() + "Z"
                    st.session_state.serp_insight = _s3c_parsed
                    st.rerun()
                except (json.JSONDecodeError, ValueError):
                    st.error(
                        "SERP insight generation failed. Gemini did not return valid JSON."
                    )
                    with st.expander("Raw API Response"):
                        st.code(_s3c_response.text or "", language="json")

            except Exception as _s3c_exc:
                st.error(f"Gemini call failed: {_s3c_exc}")

    _s3c_saved = st.session_state.serp_insight

    if _s3c_saved is not None:
        _s3c_saved_cluster = _s3c_saved.get("cluster_id")
        _s3c_saved_client = _s3c_saved.get("client_id")
        _s3c_current_cluster = _s3c_brief.get("cluster_id")

        if _s3c_saved_cluster != _s3c_current_cluster or _s3c_saved_client != client_id:
            st.info(
                "The previous SERP insight is outdated for the current brief. "
                "Run SERP Insight to generate a fresh snapshot."
            )
        else:
            st.caption(
                "Current insight is based on the active brief. Re-run if the brief changes."
            )

            st.markdown("#### 🎯 Likely Intents")
            _stage_labels = {
                "awareness": "🔵 Awareness",
                "consideration": "🟡 Consideration",
                "decision": "🟢 Decision",
            }

            for _intent_item in _s3c_saved.get("intent_list", []):
                _stage_raw = _intent_item.get("stage", "").lower()
                _stage_label = _stage_labels.get(_stage_raw, _stage_raw.capitalize() or "—")
                with st.container(border=True):
                    st.markdown(
                        f"**{_intent_item.get('intent', '—')}** — {_stage_label}"
                    )
                    st.caption(_intent_item.get("why_it_matters", ""))

            st.markdown("#### 📊 Recurring SERP Patterns")
            for _pattern in _s3c_saved.get("serp_patterns", []):
                st.markdown(f"- {_pattern}")

            st.markdown("#### 🕳️ Content Gaps & Opportunities")
            for _gap in _s3c_saved.get("content_gaps", []):
                st.markdown(f"- {_gap}")

            st.markdown("#### 🧭 Recommended Cluster Direction")
            _rcd = _s3c_saved.get("recommended_cluster_direction", {})
            with st.container(border=True):
                st.markdown(f"**Primary Angle:** {_rcd.get('primary_angle', '—')}")
                _sec_angles = _rcd.get("secondary_angles", [])
                if _sec_angles:
                    st.markdown("**Secondary Angles:** " + " · ".join(_sec_angles))
                st.markdown(
                    f"**Suggested Hub Type:** `{_rcd.get('suggested_hub_type', '—')}`"
                )
                if _rcd.get("notes"):
                    st.markdown(f"**Notes:** {_rcd.get('notes')}")

            st.markdown("#### ⚠️ Risk Assessment")
            _risk_raw = _s3c_saved.get("risk_level", "").lower()
            _risk_display = {
                "low": "🟢 Low",
                "medium": "🟡 Medium",
                "high": "🔴 High",
            }.get(_risk_raw, _risk_raw.capitalize() or "—")
            st.markdown(f"**Risk Level:** {_risk_display}")
            if _s3c_saved.get("risk_notes"):
                st.caption(_s3c_saved["risk_notes"])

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