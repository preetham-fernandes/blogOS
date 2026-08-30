"""sections/s3_serp_insight.py

Renders the SERP & Intent Insight tab (Tab 2).

Uses Gemini 2.5 Flash with Google Search grounding to analyse the active
cluster brief and return a structured planning object covering:
seed_query_used, query variations, intent_list (with funnel stage,
example queries, maps_to_template, dominant_format, local_signal, and
why_it_matters), suggested_slot_distribution (informational/execution/
buying_helper counts summing to 6), subtopic_checklist (subtopic +
competitive_intensity + aligned_intent), key_entities (entity + type), operator_field_candidates
(case study entity requirements, opinion beliefs, execution steps, buying options),
serp_patterns, content_gaps, recommended_cluster_direction, and risk
assessment.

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
 
Use Google Search-grounded reasoning to produce a structured SERP and \
search-intent planning object.
This is NOT title generation. Do NOT generate article titles, slugs, \
or a post list.
 
## Primary Search Anchor
Seed Query: {seed_query}
 
Anchor your Google Search-grounded reasoning on this exact phrase first. \
Analyse what types of content rank for it, what intent it reveals, \
and what the top-of-SERP patterns look like. Use the broader brief below \
as context to interpret the results, not as a replacement for the query.
 
## Cluster Brief (Context)
- Cluster Name: {cluster_name}
- Problem Statement: {problem_statement}
- Strategist Notes: {strategist_notes}
- ICP: {icp}
- Geo: {geo}
- Services: {services}
- Primary Service URL: {primary_service_url}
- Conversion Goal: {conversion_goal}
 
## Groundedness Policy (applies across the entire output)
Only use items directly observed in grounded search results for this seed \
query or its close variations. Do not fill gaps from general knowledge. \
This rule applies to serp_patterns, subtopic_checklist, key_entities, \
content_gaps, and query_variations.
 
## Cluster Architecture (fixed — do not deviate)
This engine produces an 8-slot cluster: 1 hub slot + 7 support slots.
Of the 7 support slots:
- case_study is fixed at 1 slot (outside this object).
- opinion_personal is fixed at 1 slot (outside this object).
- The remaining 5 slots are flexible and distributed across informational, \
execution, and buying_helper only.
suggested_slot_distribution controls only these 5 flexible slots and is \
the single source of truth for their counts.
 
## Instructions
Think like a practical SEO strategist planning a conservative, \
problem-aligned cluster.
 
1. Use the seed query as the main grounded-search anchor.
2. Consider 2 to 4 close query variations only if they clearly belong to \
the same search journey.
3. Identify 3 to 5 likely search intents visible in the SERP landscape \
around this seed query.
4. For each intent:
   - Assign funnel stage: awareness, consideration, or decision.
   - Provide 2 to 4 example queries using realistic search language.
   - Assign maps_to_template using only one of these six values: hub, \
informational, execution, buying_helper, case_study, opinion_personal. \
Never output a value outside this enum. If an intent represents a \
service/vendor-evaluation angle, map it to buying_helper unless it \
should be folded directly into the hub's framing — in that case, note \
this in why_it_matters rather than inventing a new maps_to_template value.
   - If maps_to_template is hub, treat the hub as the cluster's conversion \
anchor and internal-linking center, not a sales page. Do not let a \
commercially-framed intent push the hub toward service-page framing — note \
the commercial angle in why_it_matters instead, and let \
recommended_cluster_direction carry that framing decision.
   - Identify dominant_format: the content format currently winning for \
this intent. Choose one of: guide, listicle, comparison_table, how_to_steps, \
video, product_page, forum_thread, news_article, tool_or_calculator, other. \
Only these ten values are valid — never output a value outside this enum. \
If the winning content is a vendor, service, or agency page, map it to \
product_page (if it's a standalone product/service listing) or other (if \
it doesn't cleanly fit any of the other nine) — do not invent a new \
category such as 'service_page.' If none fit exactly, use "other."
   - Check for a dominant_format vs maps_to_template mismatch (e.g. \
maps_to_template is buying_helper but dominant_format is video). Populate \
both fields as observed regardless, and note any such mismatch explicitly \
in why_it_matters as a distinct flag for the operator's attention.
   - Assign local_signal using this rubric: strong = geo-modified queries \
or local-pack-style results clearly dominate the intent's SERP; light = \
occasional local mentions or one local result mixed with generic ones; \
none = no observable local signal.
   - Explain why this intent matters for the cluster strategy.
5. Identify recurring SERP patterns: repeated page types, repeated content \
angles, and repeated questions or themes. Apply the Groundedness Policy above.
6. Produce suggested_slot_distribution for the 5 flexible support slots \
only (informational, execution, buying_helper), per the Cluster \
Architecture above. The three values must sum to exactly 5. If your \
analysis suggests an uneven need across these three categories, allocate \
accordingly — prioritize the categories with the strongest signal from \
intent_list and content_gaps over an even split, but the values must \
still sum to exactly 5. Do not output any slot types outside these three \
in suggested_slot_distribution.
7. Build a subtopic_checklist of 8 to 15 concrete subtopics, entities, and \
questions a strong cluster should cover to feel comprehensive. Apply the \
Groundedness Policy above. For each item, assign competitive_intensity \
using this rubric: high = multiple dedicated, optimized pages already rank \
for this subtopic; medium = some coverage exists but is incomplete or \
generic; low = little or only tangential coverage.
For each subtopic, assign aligned_intent: the exact intent string from \
intent_list this subtopic most directly supports. Use the intent field's \
exact text, not a template name — this keeps the subtopic-to-slot mapping \
tied to the stable search intent rather than to maps_to_template, which \
can shift between runs.
8. Identify key_entities: the most important tools, products, organisations, \
competitors, concepts, frameworks, and locations that appear in the SERP \
for this seed query. Apply the Groundedness Policy above. For each, assign \
type: tool_or_product, organization_or_competitor, concept_or_framework, \
or location. Each key_entities item must name exactly one entity. Do not \
bundle multiple named products, tools, or brands into a single entity \
string — list each as a separate item.
9. Produce operator_field_candidates: pre-fill suggestions from this same \
grounded search pass, scoped to the single highest-effort mandatory operator \
field per operator-required template. These are suggestions only — the \
operator reviews and edits; this does not remove the approval step. \
Do not include invented names, companies, statistics, or specific \
percentages anywhere in operator_field_candidates. Use category-level and \
criteria-level language only, across the other four sub-fields below.
   - case_study_entity_requirements: describe the criteria a real, \
verifiable case study for this cluster should meet. Do NOT name, invent, \
or suggest specific businesses or organisations — the operator will search \
for and select a real candidate using these criteria. Populate all six \
fields: business_type (the category of organisation that would make a \
credible example), market_or_region (geographic or market scope relevant \
to this ICP and geo), measurable_outcome (the kind of result a strong \
case study should demonstrate — a type of metric, not a specific number), \
public_evidence_source_class (the class of public source that would make \
it verifiable, e.g. official company reporting, platform case study page, \
industry publication — not a specific outlet name), recency_window (how \
recent the example should be to stay credible), and \
relevance_to_cluster_angle (how the example should connect back to the \
cluster's core problem and recommended direction).
   - opinion_prevailing_belief_candidates: 2 to 3 commonly held beliefs or \
approaches around this topic that a contrarian opinion post could challenge.
   - execution_main_steps_or_phases_candidates: a realistic ordered list of \
the 4 to 7 main phases or steps in the primary execution process this \
cluster covers.
   - buying_helper_options_or_plans_candidates: 2 to 5 realistic options, \
plans, tiers, or vendors a buyer comparing in this space would consider.
   - informational_field_candidates: pre-fill all five fields directly, \
not just criteria — unlike case_study, informational content carries no \
invented-entity risk, so full auto-fill is safe here. Derive \
concept_name_and_primary_question from the most relevant intent's \
example_queries. Derive icp_and_context directly from the cluster \
brief's ICP field. Derive cluster_problem_link directly from the \
Problem Statement. Derive key_components_to_cover and \
typical_examples_or_use_cases from the subtopic_checklist items whose \
aligned_intent maps to an informational-type intent.
10. Identify whitespace and content-gap opportunities where better content \
could compete. Apply the Groundedness Policy above.
11. If grounded search results for the seed query are sparse (common with \
narrow or geo-modified queries), set risk_level to medium or high as \
appropriate and note the sparsity explicitly in risk_notes, rather than \
fabricating additional SERP patterns, subtopics, or entities to compensate.
12. Recommend a conservative cluster direction without generating titles.
13. Do NOT generate titles, slugs, or a post list.
14. Return only valid JSON.
 
## Output JSON
{{
  "seed_query_used": "{seed_query}",
  "query_variations": ["...", "..."],
  "intent_list": [
    {{
      "intent": "...",
      "stage": "awareness|consideration|decision",
      "example_queries": ["...", "..."],
      "maps_to_template": "hub|informational|execution|buying_helper|case_study|opinion_personal",
      "dominant_format": "guide|listicle|comparison_table|how_to_steps|video|product_page|forum_thread|news_article|tool_or_calculator|other",
      "local_signal": "none|light|strong",
      "why_it_matters": "..."
    }}
  ],
  "suggested_slot_distribution": {{
    "informational": 2,
    "execution": 2,
    "buying_helper": 1
  }},
  "subtopic_checklist": [
    {{"subtopic": "...", "competitive_intensity": "low|medium|high", "aligned_intent": "..."}}
  ],
  "key_entities": [
    {{"entity": "...", "type": "tool_or_product|organization_or_competitor|concept_or_framework|location"}}
  ],
  "operator_field_candidates": {{
    "case_study_entity_requirements": {{
      "business_type": "...",
      "market_or_region": "...",
      "measurable_outcome": "...",
      "public_evidence_source_class": "...",
      "recency_window": "...",
      "relevance_to_cluster_angle": "..."
    }},
    "opinion_prevailing_belief_candidates": ["...", "..."],
    "execution_main_steps_or_phases_candidates": ["...", "..."],
    "buying_helper_options_or_plans_candidates": ["...", "..."],
    "informational_field_candidates": {{
      "concept_name_and_primary_question": "...",
      "icp_and_context": "...",
      "cluster_problem_link": "...",
      "key_components_to_cover": ["...", "..."],
      "typical_examples_or_use_cases": ["...", "..."]
    }}
  }},
  "serp_patterns": ["..."],
  "content_gaps": ["..."],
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

# ── Badge / label mappings ────────────────────────────────────────────────────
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

_INTENSITY_LABELS = {
    "low": "🟢 Low",
    "medium": "🟡 Medium",
    "high": "🔴 High",
}

_LOCAL_SIGNAL_LABELS = {
    "none": "📍 None",
    "light": "📍 Light",
    "strong": "📍 Strong",
}

# Maps template IDs to short display labels for the intent card badge.
_TEMPLATE_LABELS = {
    "hub": "Hub",
    "informational": "Info",
    "execution": "Exec",
    "buying_helper": "Buying",
    "case_study": "Case Study",
    "opinion_personal": "Opinion",
}

# Pairs where dominant_format is a likely mismatch for maps_to_template,
# surfaced as a small operator warning in the intent card.
_FORMAT_MISMATCH_HINTS: dict[str, set[str]] = {
    "buying_helper": {"video", "forum_thread", "news_article"},
    "execution": {"video", "product_page", "forum_thread", "news_article"},
    "case_study": {"listicle", "comparison_table", "tool_or_calculator"},
    "opinion_personal": {"comparison_table", "tool_or_calculator", "product_page"},
}


def _extract_first_json_object(raw: str) -> str:
    """Return the first complete JSON object found in raw.

    Uses bracket-depth tracking so it handles: duplicate objects (Gemini
    with Google Search grounding occasionally emits the response twice),
    leading prose or citation text, trailing markdown fences, and JSON
    strings that contain literal brace characters.
    """
    start = raw.find("{")
    if start == -1:
        return raw
    depth = 0
    in_string = False
    escape_next = False
    for i, ch in enumerate(raw[start:], start):
        if escape_next:
            escape_next = False
            continue
        if ch == "\\" and in_string:
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return raw[start : i + 1]
    return raw[start:]


def _build_prompt(brief: dict) -> str:
    """Interpolate the brief dict into the prompt template."""
    svc_raw = brief.get("services", [])
    svc_str = ", ".join(svc_raw) if isinstance(svc_raw, list) else str(svc_raw or "—")
    return _SERP_PROMPT_TEMPLATE.format(
        seed_query=brief.get("seed_query", ""),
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
    # Backwards-compatible read: new schema uses seed_query_used, old used seed_query
    seed_query = saved.get("seed_query_used") or saved.get("seed_query", "")
    if seed_query:
        st.caption(f"SERP insight anchored to: `{seed_query}`")
    st.caption(
        "Current insight is based on the active brief. Re-run if the brief changes."
    )

    # ── Query Variations ──────────────────────────────────────────────────
    query_variations = saved.get("query_variations", [])
    if query_variations:
        st.markdown("#### 🔎 Query Variations")
        for qv in query_variations:
            st.markdown(f"- `{qv}`")

    # ── Likely Intents ────────────────────────────────────────────────────
    st.markdown("#### 🎯 Likely Intents")
    for item in saved.get("intent_list", []):
        stage_raw = item.get("stage", "").lower()
        stage_label = _STAGE_LABELS.get(stage_raw, stage_raw.capitalize() or "—")

        fmt = item.get("dominant_format", "")
        fmt_badge = f" · `{fmt}`" if fmt else ""

        tmpl_raw = item.get("maps_to_template", "")
        tmpl_label = _TEMPLATE_LABELS.get(tmpl_raw, tmpl_raw) if tmpl_raw else ""
        tmpl_badge = f" · **{tmpl_label}**" if tmpl_label else ""

        local_raw = item.get("local_signal", "")
        local_label = _LOCAL_SIGNAL_LABELS.get(local_raw, "")
        local_badge = f" · {local_label}" if local_label else ""

        # Detect format/template mismatch
        mismatch = (
            tmpl_raw in _FORMAT_MISMATCH_HINTS
            and fmt in _FORMAT_MISMATCH_HINTS[tmpl_raw]
        )

        with st.container(border=True):
            st.markdown(
                f"**{item.get('intent', '—')}** — "
                f"{stage_label}{fmt_badge}{tmpl_badge}{local_badge}"
            )
            if mismatch:
                st.caption(
                    f"⚠️ Format mismatch: `{fmt}` is unusual for a "
                    f"`{tmpl_raw}` slot — review before assigning."
                )

            eqs = item.get("example_queries", [])
            if eqs:
                st.caption("Queries: " + " · ".join(f'"{q}"' for q in eqs))

            # Backward compat: render legacy fields only if present on old payloads
            pq = item.get("primary_question", "")
            if pq:
                st.markdown(f"**Q:** {pq}")
            searcher_goal = item.get("searcher_goal", "")
            if searcher_goal and not pq:
                st.markdown(f"*{searcher_goal}*")
            subqs = item.get("supporting_subquestions", [])
            if subqs:
                for sq in subqs:
                    st.markdown(f"- *{sq}*")

            st.caption(item.get("why_it_matters", ""))

    # ── Suggested Slot Distribution ───────────────────────────────────────
    ssd = saved.get("suggested_slot_distribution")
    if ssd and isinstance(ssd, dict):
        st.markdown("#### 📐 Suggested Slot Distribution")
        inf_n = ssd.get("informational", 0)
        exc_n = ssd.get("execution", 0)
        buy_n = ssd.get("buying_helper", 0)
        total = inf_n + exc_n + buy_n
        dist_col1, dist_col2, dist_col3 = st.columns(3)
        dist_col1.metric("Informational", inf_n)
        dist_col2.metric("Execution", exc_n)
        dist_col3.metric("Buying Helper", buy_n)
        st.caption(
            f"Flexible slots: {total} of 6 allocated above. "
            "Hub, Case Study, and Opinion/Personal are each fixed at 1 slot."
        )

    # ── Subtopic Checklist ────────────────────────────────────────────────
    subtopics = saved.get("subtopic_checklist", [])
    if subtopics:
        st.markdown("#### ✅ Subtopic Checklist")
        for topic in subtopics:
            # New schema: {subtopic, competitive_intensity}
            # Backward compat: older payloads stored plain strings
            if isinstance(topic, dict):
                label = topic.get("subtopic", "—")
                intensity_raw = topic.get("competitive_intensity", "").lower()
                intensity_badge = _INTENSITY_LABELS.get(intensity_raw, "")
                badge_str = f" — {intensity_badge}" if intensity_badge else ""
                aligned_intent = topic.get("aligned_intent", "")
                intent_str = f" · *{aligned_intent}*" if aligned_intent else ""
                st.markdown(f"- {label}{badge_str}{intent_str}")
            else:
                st.markdown(f"- {topic}")

    # ── Key Entities ──────────────────────────────────────────────────────
    key_entities = saved.get("key_entities", [])
    if key_entities:
        st.markdown("#### 🏷️ Key Entities")
        # Group by type for readability
        by_type: dict[str, list[str]] = {}
        for ent in key_entities:
            if not isinstance(ent, dict):
                continue
            etype = ent.get("type", "other")
            by_type.setdefault(etype, []).append(ent.get("entity", "—"))
        type_labels = {
            "tool_or_product": "🔧 Tools & Products",
            "organization_or_competitor": "🏢 Organisations & Competitors",
            "concept_or_framework": "💡 Concepts & Frameworks",
            "location": "📍 Locations",
        }
        for etype, entities in by_type.items():
            heading = type_labels.get(etype, etype.replace("_", " ").title())
            st.markdown(f"**{heading}:** {', '.join(entities)}")

    # ── Operator Field Candidates ─────────────────────────────────────────
    ofc = saved.get("operator_field_candidates")
    if ofc and isinstance(ofc, dict):
        st.markdown("#### 🧩 Operator Field Candidates")
        st.caption(
            "AI-suggested pre-fills from the same search pass. "
            "Review and edit before use — these are starting points, not final values."
        )

        # case_study_entity_requirements — criteria block (no entity names)
        cser = ofc.get("case_study_entity_requirements")
        if cser and isinstance(cser, dict):
            st.markdown("**Case Study — what to look for:**")
            _cser_fields = [
                ("Business type", cser.get("business_type", "")),
                ("Market / region", cser.get("market_or_region", "")),
                ("Measurable outcome", cser.get("measurable_outcome", "")),
                ("Evidence source class", cser.get("public_evidence_source_class", "")),
                ("Recency window", cser.get("recency_window", "")),
                ("Cluster relevance", cser.get("relevance_to_cluster_angle", "")),
            ]
            for _label, _value in _cser_fields:
                if _value:
                    st.markdown(f"**{_label}:** {_value}")
        # Backward compat: old saves may have case_study_candidates — silently ignore.

        opinion_candidates = ofc.get("opinion_prevailing_belief_candidates", [])
        if opinion_candidates:
            st.markdown("**Opinion — prevailing belief candidates:**")
            for belief in opinion_candidates:
                st.markdown(f"- {belief}")

        exec_candidates = ofc.get("execution_main_steps_or_phases_candidates", [])
        if exec_candidates:
            st.markdown("**Execution — main steps / phases candidates:**")
            for i, step in enumerate(exec_candidates, start=1):
                st.markdown(f"{i}. {step}")

        buying_candidates = ofc.get("buying_helper_options_or_plans_candidates", [])
        if buying_candidates:
            st.markdown("**Buying Helper — options / plans candidates:**")
            for opt in buying_candidates:
                st.markdown(f"- {opt}")

        # informational_field_candidates — fully pre-filled block (no
        # invented-entity risk, so all five fields are auto-filled directly)
        ifc = ofc.get("informational_field_candidates")
        if ifc and isinstance(ifc, dict):
            st.markdown("**Informational — pre-filled fields:**")
            _ifc_key_components = ifc.get("key_components_to_cover", [])
            _ifc_examples = ifc.get("typical_examples_or_use_cases", [])
            _ifc_scalar_fields = [
                ("Concept / primary question", ifc.get("concept_name_and_primary_question", "")),
                ("ICP / context", ifc.get("icp_and_context", "")),
                ("Cluster problem link", ifc.get("cluster_problem_link", "")),
            ]
            for _label, _value in _ifc_scalar_fields:
                if _value:
                    st.markdown(f"**{_label}:** {_value}")
            if _ifc_key_components:
                st.markdown("**Key components to cover:**")
                for _comp in _ifc_key_components:
                    st.markdown(f"- {_comp}")
            if _ifc_examples:
                st.markdown("**Typical examples / use cases:**")
                for _ex in _ifc_examples:
                    st.markdown(f"- {_ex}")

    # ── SERP Patterns ─────────────────────────────────────────────────────
    st.markdown("#### 📊 Recurring SERP Patterns")
    for pattern in saved.get("serp_patterns", []):
        st.markdown(f"- {pattern}")

    # ── Content Gaps ──────────────────────────────────────────────────────
    st.markdown("#### 🕳️ Content Gaps & Opportunities")
    for gap in saved.get("content_gaps", []):
        st.markdown(f"- {gap}")

    # ── Recommended Cluster Direction ──────────────────────────────────────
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

    # ── Risk Assessment ─────────────────────────────────────────────────────
    st.markdown("#### ⚠️ Risk Assessment")
    risk_raw = saved.get("risk_level", "").lower()
    risk_display = _RISK_LABELS.get(risk_raw, risk_raw.capitalize() or "—")
    st.markdown(f"**Risk Level:** {risk_display}")
    if saved.get("risk_notes"):
        st.caption(saved["risk_notes"])


def render_serp_insight(client_id: str, client: dict) -> None:  # noqa: ARG001
    """Render the SERP & Intent Insight section."""
    # ── Gate: requires active_cluster_brief for this client ───────────────
    brief = st.session_state.active_cluster_brief
    if brief is None or brief.get("client_id") != client_id:
        st.info("⬅️ Complete **Step 1 · Brief** first.")
        return

    st.subheader("🔍 Step 2 — SERP & Intent Insight")
    st.caption(
        "Use AI with web search to map real query language, winning SERP "
        "formats, intent-level planning detail, and coverage gaps for this "
        "problem — the foundation for slot planning."
    )
    st.info(
        "This step uses **Gemini with Google Search grounding** to surface "
        "real query language and query variations, the content format "
        "winning for each search intent, a subtopic checklist for cluster "
        "coverage, content whitespace, and a ranked slot-priority hint list "
        "to help decide which subtopics deserve priority when Step 3 lays "
        "out the 8 slots. Re-run it whenever the active brief changes."
    )

    prompt = _build_prompt(brief)

    # ── Gemini client init ──────────────────────────────────────────────────
    client_ai = None
    try:
        gemini_key = get_gemini_key()
        client_ai = genai.Client(api_key=gemini_key)
    except Exception as cfg_exc:
        st.error(f"Gemini configuration failed: {cfg_exc}")

    # ── Action buttons ───────────────────────────────────────────────────────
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
                        tools=[
                            genai_types.Tool(
                                google_search=genai_types.GoogleSearch()
                            )
                        ],
                    ),
                )

                raw = (response.text or "").strip()

                # Extract first complete JSON object using bracket-depth tracking...
                raw = _extract_first_json_object(raw)

                try:
                    parsed = json.loads(raw)
                    parsed["cluster_id"] = brief["cluster_id"]
                    parsed["client_id"] = client_id
                    parsed["generated_at"] = _dt.utcnow().isoformat() + "Z"

                    print("\n===== PARSED SERP INSIGHT JSON =====")
                    print(json.dumps(parsed, indent=2))
                    print("=====================================\n")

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