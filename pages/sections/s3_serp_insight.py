"""sections/s3_serp_insight.py

Renders the SERP & Intent Insight tab (Tab 2).
Uses Gemini 2.5 Flash to analyse the active cluster brief and return a
structured JSON snapshot of search intents, SERP patterns, content gaps,
a recommended cluster direction, and a risk assessment.

Gates on: active_cluster_brief (must exist and match current client_id).
"""

import json
from datetime import datetime as _dt

from google import genai
from google.genai import types as genai_types
import streamlit as st

from utils.config import get_gemini_key

# ── Prompt template ───────────────────────────────────────────────────────────
_SERP_PROMPT_TEMPLATE = """\
You are a senior SEO strategist building a problem-aligned topic cluster.

Use Google Search-grounded reasoning to produce a concise SERP and \
search-intent snapshot.
This is NOT title generation. Do NOT generate article titles, slugs, \
or a post list.

## Cluster Brief
- Cluster Name: {cluster_name}
- Problem Statement: {problem_statement}
- Strategist Notes: {strategist_notes}
- ICP: {icp}
- Geo: {geo}
- Services: {services}
- Primary Service URL: {primary_service_url}
- Conversion Goal: {conversion_goal}

## Instructions
Think like a practical SEO strategist planning a conservative, \
problem-aligned cluster.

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

# ── Stage badge mapping ───────────────────────────────────────────────────────
_STAGE_LABELS = {
    "awareness": "🔵 Awareness",
    "consideration": "🟡 Consideration",
    "decision": "🟢 Decision",
}

_RISK_LABELS = {
    "low": "🟢 Low",
    "medium": "🟡 Medium",
    "high": "🔴 High",
}


def _build_prompt(brief: dict) -> str:
    """Interpolate the brief dict into the prompt template."""
    svc_raw = brief.get("services", [])
    svc_str = ", ".join(svc_raw) if isinstance(svc_raw, list) else str(svc_raw or "—")
    return _SERP_PROMPT_TEMPLATE.format(
        cluster_name=brief.get("cluster_name", ""),
        problem_statement=brief.get("problem_statement", ""),
        strategist_notes=brief.get("strategist_notes", "") or "None provided",
        icp=brief.get("icp", ""),
        geo=brief.get("geo", ""),
        services=svc_str,
        primary_service_url=brief.get("primary_service_url", ""),
        conversion_goal=brief.get("conversion_goal", ""),
    )


def _display_saved_insight(saved: dict) -> None:
    """Render the parsed SERP insight result cards."""
    st.caption(
        "Current insight is based on the active brief. Re-run if the brief changes."
    )

    st.markdown("#### 🎯 Likely Intents")
    for item in saved.get("intent_list", []):
        stage_raw = item.get("stage", "").lower()
        stage_label = _STAGE_LABELS.get(stage_raw, stage_raw.capitalize() or "—")
        with st.container(border=True):
            st.markdown(f"**{item.get('intent', '—')}** — {stage_label}")
            st.caption(item.get("why_it_matters", ""))

    st.markdown("#### 📊 Recurring SERP Patterns")
    for pattern in saved.get("serp_patterns", []):
        st.markdown(f"- {pattern}")

    st.markdown("#### 🕳️ Content Gaps & Opportunities")
    for gap in saved.get("content_gaps", []):
        st.markdown(f"- {gap}")

    st.markdown("#### 🧭 Recommended Cluster Direction")
    rcd = saved.get("recommended_cluster_direction", {})
    with st.container(border=True):
        st.markdown(f"**Primary Angle:** {rcd.get('primary_angle', '—')}")
        sec_angles = rcd.get("secondary_angles", [])
        if sec_angles:
            st.markdown("**Secondary Angles:** " + " · ".join(sec_angles))
        st.markdown(
            f"**Suggested Hub Type:** `{rcd.get('suggested_hub_type', '—')}`"
        )
        if rcd.get("notes"):
            st.markdown(f"**Notes:** {rcd.get('notes')}")

    st.markdown("#### ⚠️ Risk Assessment")
    risk_raw = saved.get("risk_level", "").lower()
    risk_display = _RISK_LABELS.get(risk_raw, risk_raw.capitalize() or "—")
    st.markdown(f"**Risk Level:** {risk_display}")
    if saved.get("risk_notes"):
        st.caption(saved["risk_notes"])


def render_serp_insight(client_id: str, client: dict) -> None:  # noqa: ARG001
    """Render the SERP & Intent Insight section."""
    # ── Gate: requires active_cluster_brief for this client ───────────────────
    brief = st.session_state.active_cluster_brief
    if brief is None or brief.get("client_id") != client_id:
        st.info("⬅️ Complete **Step 1 · Brief** first.")
        return

    st.subheader("🔍 Step 2 — SERP & Intent Insight")
    st.caption(
        "Use AI with web search to identify top content angles and intent "
        "gaps for this problem."
    )
    st.info(
        "This step uses **Gemini with Google Search grounding** to identify "
        "likely intent patterns, recurring SERP angles, and content whitespace. "
        "Re-run it whenever the active brief changes."
    )

    prompt = _build_prompt(brief)

    # ── Gemini client init ────────────────────────────────────────────────────
    client_ai = None
    try:
        gemini_key = get_gemini_key()
        client_ai = genai.Client(api_key=gemini_key)
    except Exception as cfg_exc:
        st.error(f"Gemini configuration failed: {cfg_exc}")

    # ── Action buttons ────────────────────────────────────────────────────────
    run_col, clear_col = st.columns([2, 1])
    with run_col:
        run_btn = st.button(
            "▶ Run SERP Insight",
            key="s3c_run_serp",
            use_container_width=True,
            type="primary",
        )
    with clear_col:
        clear_btn = st.button(
            "🗑 Clear Insight",
            key="s3c_clear_serp",
            use_container_width=True,
        )

    if clear_btn:
        st.session_state.serp_insight = None
        st.rerun()

    # ── Run Gemini ────────────────────────────────────────────────────────────
    if run_btn and client_ai is not None:
        with st.status("Analysing SERP landscape with Gemini...", expanded=True):
            try:
                response = client_ai.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=0.4,
                        response_mime_type="application/json",
                    ),
                )
                raw = (response.text or "").strip()

                # Strip markdown fences if present
                if raw.startswith("```"):
                    raw = raw.strip("`").strip()
                    if raw.lower().startswith("json"):
                        raw = raw[4:].strip()

                # Extract first { to last }
                json_start = raw.find("{")
                json_end = raw.rfind("}")
                if (
                    json_start != -1
                    and json_end != -1
                    and json_end > json_start
                ):
                    raw = raw[json_start:json_end + 1]

                try:
                    parsed = json.loads(raw)
                    parsed["cluster_id"] = brief["cluster_id"]
                    parsed["client_id"] = client_id
                    parsed["generated_at"] = _dt.utcnow().isoformat() + "Z"
                    st.session_state.serp_insight = parsed
                    st.rerun()
                except (json.JSONDecodeError, ValueError):
                    st.error(
                        "SERP insight generation failed. "
                        "Gemini did not return valid JSON."
                    )
                    with st.expander("Raw API Response"):
                        st.code(response.text or "", language="json")

            except Exception as exc:
                st.error(f"Gemini call failed: {exc}")

    # ── Display saved insight ─────────────────────────────────────────────────
    saved = st.session_state.serp_insight
    if saved is None:
        return

    saved_cluster = saved.get("cluster_id")
    saved_client = saved.get("client_id")
    current_cluster = brief.get("cluster_id")

    if saved_cluster != current_cluster or saved_client != client_id:
        st.info(
            "The previous SERP insight is outdated for the current brief. "
            "Run SERP Insight to generate a fresh snapshot."
        )
    else:
        _display_saved_insight(saved)