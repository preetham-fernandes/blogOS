"""sections/s4_slot_layout.py

Renders the Slot Layout tab (Tab 3) of the Cluster Planner wizard.
Allows the operator to assign one of 6 content templates to each of
8 cluster slots, optionally pre-filled via Gemini AI suggestion.
Validates and saves the layout to st.session_state.active_cluster_layout.

Also includes the Stage 3D slot-strategy engine, which resolves the full
Stage 3C SERP insight object into a complete 8-slot manifest (template
assignment, subtopic distribution, internal-linking blueprint, working
titles, operator-status flags) via a separate, dedicated Gemini call.
"""

import json

from google import genai
from google.genai import types as genai_types
import streamlit as st

from utils.config import get_gemini_key
from utils.templates import (
    get_locked_slots,
    get_max_one_templates,
    get_selector_options,
    get_support_templates,
    load_all_templates,
)

# ── Constants ─────────────────────────────────────────────────────────────────
_NUM_SLOTS = 8
_ROLE_BADGE = {
    "hub": "🔵 Hub",
    "support": "🟢 Support",
}

_STAGE_3D_TEMPLATES = {
    "hub": {"id": "hub"},
    "informational": {"id": "informational"},
    "execution": {"id": "execution"},
    "buying_helper": {"id": "buying_helper"},
    "case_study": {"id": "case_study"},
    "opinion_personal": {"id": "opinion_personal"},
}

# ── Gemini prompt builder (existing — simple AI Suggest) ──────────────────────

def _build_suggest_prompt(brief: dict, serp: dict, support_templates: list[dict]) -> str:
    """Build the Gemini prompt for AI layout suggestion."""
    svc_raw = brief.get("services", [])
    svc_str = ", ".join(svc_raw) if isinstance(svc_raw, list) else str(svc_raw or "—")

    intent_lines = "\n".join(
        f" - [{item.get('stage', '?')}] {item.get('intent', '')}"
        for item in serp.get("intent_list", [])
    )
    gaps_lines = "\n".join(
        f" - {g}" for g in serp.get("content_gaps", [])
    )
    rcd = serp.get("recommended_cluster_direction", {})

    template_hints = "\n".join(
        f" - id: {t['id']}\n"
        f"   label: {t['label']}\n"
        f"   hint: {t['gemini_slot_hint']}"
        for t in support_templates
    )

    return f"""
You are a senior content strategist assigning blog templates to 8 cluster slots.

## Cluster Brief
- Cluster Name: {brief.get('cluster_name', '')}
- Problem Statement: {brief.get('problem_statement', '')}
- ICP: {brief.get('icp', '')}
- Geo: {brief.get('geo', '')}
- Services: {svc_str}
- Conversion Goal: {brief.get('conversion_goal', '')}

## SERP Insight
- Intents:
{intent_lines}
- Content Gaps:
{gaps_lines}
- Recommended Direction: {rcd.get('primary_angle', '—')}
  Secondary: {', '.join(rcd.get('secondary_angles', []))}
  Hub Type: {rcd.get('suggested_hub_type', '—')}

## Available Support Templates (slots 2–8)
{template_hints}

## Rules
1. Slot 1 is always template_id "hub". Do not change this.
2. Slots 2–8 must use only the support template ids listed above.
3. Exactly 1 slot across all 8 must use template_id "opinion_personal".
4. Each slot_label must be an internal planning angle, not a publishable blog title.
5. Keep each slot_label short, specific, and plain-language — typically 4 to 8 words.
6. Describe the topic angle only; do not add headline framing, hooks, or polished title wording.
7. Avoid title-style patterns such as:
   - questions
   - "how to"
   - "why"
   - "best"
   - "guide"
   - "checklist"
   - "vs."
   - colons
8. Good slot_label examples:
   - "website redesign cost expectations"
   - "rebuild vs redesign decision factors"
   - "signs website is hurting lead generation"
   - "local smb redesign case example"
9. Bad slot_label examples:
   - "How Much Does Website Redesign Cost in NZ?"
   - "Website Redesign vs Rebuild: Which One Is Better?"
   - "7 Signs Your Website Is Failing to Generate Leads"
10. Vary the support template types across slots 2–8 to cover the full intent funnel.
11. Make sure each slot covers a meaningfully different angle so the later title-generation step has room to refine.

## Output
Return ONLY a valid JSON array of exactly 8 objects. No markdown, no explanation.

[
  {{
    "slot": 1,
    "template_id": "hub",
    "slot_label": "..."
  }},
  {{
    "slot": 2,
    "template_id": "...",
    "slot_label": "..."
  }},
  ...
]
"""

# ── Gemini call (existing — simple AI Suggest) ─────────────────────────────────

def _run_gemini_suggest(prompt: str) -> list[dict] | None:
    """Call Gemini and return parsed slot list, or None on failure."""
    gemini_key = get_gemini_key()
    client_ai = genai.Client(api_key=gemini_key)

    response = client_ai.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=genai_types.GenerateContentConfig(
            temperature=0.4,
            response_mime_type="application/json",
        ),
    )

    raw = (response.text or "").strip()

    # Strip markdown fences
    if raw.startswith("```"):
        raw = raw.strip("`").strip()
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()

    # Extract first [ to last ]
    json_start = raw.find("[")
    json_end = raw.rfind("]")
    if json_start == -1 or json_end == -1 or json_end <= json_start:
        raise ValueError(
            f"Gemini response did not contain a JSON array. "
            f"Raw response (first 300 chars): {raw[:300]}"
        )
    raw = raw[json_start:json_end + 1]

    parsed = json.loads(raw)
    if not isinstance(parsed, list) or len(parsed) != _NUM_SLOTS:
        raise ValueError(
            f"Expected a JSON array of {_NUM_SLOTS} items, got: {type(parsed).__name__}"
        )
    return parsed

# ── Validation (existing — simple 8-slot table) ────────────────────────────────

def _validate_slots(
    slots: list[dict],
    locked_slots: dict[int, str],
    max_one_ids: list[str],
) -> list[str]:
    """Return list of validation error messages (empty = valid)."""
    errors = []

    # All labels must be non-empty
    for s in slots:
        if not str(s.get("slot_label", "")).strip():
            errors.append(f"Slot {s['slot']} is missing a Content Angle.")

    # Slot 1 sanity check
    for slot_num, tmpl_id in locked_slots.items():
        actual = next((s for s in slots if s["slot"] == slot_num), None)
        if actual and actual.get("template_id") != tmpl_id:
            errors.append(
                f"Slot {slot_num} must be '{tmpl_id}' (locked). Found '{actual.get('template_id')}'."
            )

    # max_per_cluster == 1 enforcement — only check support templates (locked slots are already validated above)
    locked_template_ids = set(locked_slots.values())
    for tmpl_id in max_one_ids:
        if tmpl_id in locked_template_ids:
            continue  # hub is locked to slot 1 — enforced above, not here
        count = sum(1 for s in slots if s.get("template_id") == tmpl_id)
        if tmpl_id == "opinion_personal":
            if count == 0:
                errors.append(
                    "Exactly 1 slot must use the 'Opinion / Personal View' template. "
                    "Currently 0 slots use it."
                )
            elif count > 1:
                errors.append(
                    f"'Opinion / Personal View' can appear in exactly 1 slot. "
                    f"Currently {count} slots use it."
                )
        else:
            if count > 1:
                errors.append(
                    f"Template '{tmpl_id}' can appear in at most 1 slot. "
                    f"Currently {count} slots use it."
                )

    return errors

# ── Saved layout preview (existing) ────────────────────────────────────────────

def _display_saved_layout(layout: dict, all_templates: dict[str, dict]) -> None:
    """Render saved layout slots as a read-only preview table."""
    st.markdown("#### 🗂️ Current Saved Layout")
    header_cols = st.columns([1, 2, 3, 5])
    header_cols[0].markdown("**Slot**")
    header_cols[1].markdown("**Role**")
    header_cols[2].markdown("**Template**")
    header_cols[3].markdown("**Content Angle**")

    for s in layout.get("slots", []):
        slot_num = s["slot"]
        tmpl_id = s.get("template_id", "")
        tmpl = all_templates.get(tmpl_id, {})
        role = tmpl.get("role", "support")
        emoji = tmpl.get("emoji", "")
        label = tmpl.get("label", tmpl_id)
        badge = _ROLE_BADGE.get(role, role)
        slot_label = s.get("slot_label", "—")

        row = st.columns([1, 2, 3, 5])
        row[0].markdown(f"**{slot_num}**")
        row[1].markdown(badge)
        row[2].markdown(f"{emoji} {label}")
        row[3].markdown(slot_label)


# ══════════════════════════════════════════════════════════════════════════════
# STAGE 3D — Slot Strategy Engine
# ══════════════════════════════════════════════════════════════════════════════

# ── Prompt template (Stage 3D — slot manifest construction) ──────────────────
_SLOT_STRATEGY_PROMPT_TEMPLATE = """\\
You are a senior SEO strategist converting a completed SERP and \\
search-intent insight object into a fully specified 8-slot cluster \\
manifest.

This is a deterministic resolution and mapping task, not a creative \\
generation task. Every subtopic, entity, and intent below has already \\
been grounded in real search-landscape research in a prior stage. Do \\
NOT perform new research, do NOT invent subtopics, entities, or \\
intents, and do NOT draft article content anywhere in this output.

## Cluster Brief (Context)
- Cluster ID: {cluster_id}
- Client ID: {client_id}
- Cluster Name: {cluster_name}
- Problem Statement: {problem_statement}
- Strategist Notes: {strategist_notes}
- ICP: {icp}
- Geo: {geo}
- Services: {services}
- Primary Service URL: {primary_service_url}
- Conversion Goal: {conversion_goal}

## Prior-Stage SERP & Intent Insight (Stage 3C output — already grounded, do not re-derive)
Seed Query: {seed_query_used}
Cluster-Level Risk (inherit as-is, do not re-assess): {risk_level} — {risk_notes}

Recommended Cluster Direction (JSON):
{recommended_cluster_direction_json}

intent_list (JSON):
{intent_list_json}

suggested_slot_distribution (JSON — sums to exactly 5, flexible slots only):
{suggested_slot_distribution_json}

subtopic_checklist (JSON):
{subtopic_checklist_json}

key_entities (JSON):
{key_entities_json}

operator_field_candidates (JSON — pre-fill suggestions from Stage 3C):
{operator_field_candidates_json}

## Template Contracts (condensed metadata for all six templates, JSON)
{templates_json}

## Cluster Architecture (fixed — do not deviate)
This engine produces exactly 8 slots: 1 hub + 7 support slots.
- Slot 1 is always hub (locked).
- Exactly 1 case_study slot (locked).
- Exactly 1 opinion_personal slot (locked).
- The remaining 5 slots are flexible and distributed across \\
informational, execution, and buying_helper per \\
suggested_slot_distribution, which sums to exactly 5.

## Instructions
Work through the following steps in order.

1. Instantiate 8 slot shells: slot 1 = hub (locked), 1 case_study slot, \\
1 opinion_personal slot, and N informational + N execution + N \\
buying_helper slots per suggested_slot_distribution.
2. Resolve subtopic-to-slot assignment using ONLY this path: \\
subtopic_checklist[].aligned_intent → intent_list[].intent → \\
intent_list[].maps_to_template. Never semantically re-guess when \\
aligned_intent is available. If an aligned_intent doesn't exactly \\
match any intent_list[].intent string, do not force a match — flag it \\
as a validation issue in cardinality_notes rather than guessing.
3. Handle cardinality mismatches explicitly, both directions:
   - MORE slots than matching intents for a template type: sub-cluster \\
that intent's subtopics into coherent, non-overlapping thematic groups \\
— one group per slot. Group by natural subject affinity (e.g. \\
"payment/trust" vs "delivery/logistics"), never by mechanical even \\
split. Never invent new subtopics. If there aren't enough genuine \\
themes to fill all slots honestly, set coverage_thin: true and assign \\
the smallest honest subset rather than forcing an artificial split.
   - FEWER slots than matching intents for a template type: merge \\
excess intents into the retained slot(s). Merge priority: (a) merge \\
intents with the highest subtopic overlap first; (b) if no meaningful \\
overlap, retain whichever intent has more high-competitive_intensity \\
subtopics. Fold all non-overlapping subtopics from merged-away intents \\
into the surviving slot's assigned_subtopics — never drop a subtopic \\
silently. Record every merge decision in cardinality_notes.
4. Generate exactly one working_title per slot from the matched \\
intent's example_queries and the assigned template's title_pattern. \\
This is explicitly disposable — used only for internal-link anchor \\
planning and to prevent two slots converging on the same angle. Do \\
NOT generate article copy, outlines, slugs, meta descriptions, or \\
final titles anywhere in this output.
5. Build internal_link_targets per slot using each template's \\
internal_linking metadata (must_link_to_hub, must_link_to_case_study, \\
must_link_to_execution, must_link_to_buying_helper, \\
may_link_to_siblings, must_receive_link_from_hub_as, \\
preferred_targets). Each target needs target_slot, link_reason, and \\
anchor_style. Do not force links purely to inflate link count. The \\
hub must never become a disguised sales page — commercially-framed \\
intents assigned to hub must stay framed as the cluster's \\
conversion-anchor/linking-center, not a vendor pitch. Attach \\
"hub_sales_page_risk_check" to the hub slot's qc_flags.
6. Assign operator_status per slot using exactly this three-value \\
enum, matched to each template's actual operator_input_required and \\
fallback_behavior_if_missing_operator_input from the template \\
contracts above — do not invent a stricter or looser mapping:
   - "no_input_needed": hub only.
   - "optional_enrichment": informational, execution, buying_helper, \\
case_study (fallback_behavior_if_missing_operator_input = \\
generate_with_public_data_only_and_flag_for_review — draft proceeds \\
automatically using auto-filled data, flagged for optional human \\
review, never blocking).
   - "required_blocking": opinion_personal only \\
(fallback_behavior_if_missing_operator_input = do_not_generate — no \\
substitute exists for a real person's private stance; this slot must \\
stay blocked pending real human input).
   For every optional_enrichment/required_blocking slot, build \\
operator_field_candidates as a COMPLETE map covering every field name \\
listed in that template's operator_fields array from the template \\
contracts above — never attach a partial sub-block and call it done. \\
For each required field, do exactly one of the following two things, \\
per the rules below. Never leave a required field silently absent.
   FIELD RESOLUTION RULES BY TEMPLATE:
   - informational: auto_fill ALL 5 fields \\
(concept_name_and_primary_question, icp_and_context, \\
cluster_problem_link, key_components_to_cover, \\
typical_examples_or_use_cases) directly from Stage 3C's \\
informational_field_candidates plus cluster brief context. These are \\
fully SERP/cluster-derivable — no operator question needed.
   - execution: auto_fill task_statement_and_outcome, icp_and_context, \\
and main_steps_or_phases from Stage 3C's \\
execution_main_steps_or_phases_candidates plus cluster brief context. \\
For non_negotiable_constraints, do NOT guess — set it to null and add \\
one entry to an operator_questions array (never a bare \\
operator_question string), tagged with its field name, e.g.: \\
"operator_questions": [{{"field": "non_negotiable_constraints", \\
"question": "Any must-follow or must-avoid constraints for this \\
guide, such as never recommending a full rebuild, or always \\
mentioning a specific service?"}}]. This field is agency-specific \\
judgment, not something grounding can supply.
   - buying_helper: auto_fill icp_and_core_problem and \\
options_or_plans_to_include from Stage 3C's \\
buying_helper_options_or_plans_candidates plus cluster brief context. \\
For evaluation_criteria_priority, known_price_ranges, and \\
non_negotiable_constraints, do NOT guess or fabricate pricing — set \\
each to null and add THREE separate entries to operator_questions, \\
one per field, never collapsed into a single question: \\
"operator_questions": [{{"field": "evaluation_criteria_priority", \\
"question": "What should this comparison prioritize: price, speed, \\
or quality of outcome?"}}, {{"field": "known_price_ranges", \\
"question": "Do you have real price ranges to quote, or should this \\
stay directional?"}}, {{"field": "non_negotiable_constraints", \\
"question": "Any options that must be included, excluded, or \\
positioned carefully?"}}]. Fabricated pricing in buying-decision \\
content is a credibility risk — never invent it.
   - case_study: remap to the template's actual 6 operator_fields \\
(case_entity, case_sector_and_region, core_problem_statement, \\
top_metrics_or_outcomes, approach_steps_summary, \\
notable_constraints_or_decisions) — do NOT attach \\
case_study_entity_requirements verbatim, since its field names do not \\
match what this template requires. If Stage 3C's grounded search \\
surfaced an actual named, verifiable example, populate all 6 fields \\
from it and set verification_status: "grounded_candidate — confirm \\
before use". If no real verifiable example was found, leave all 6 \\
fields null, carry the entity-selection criteria forward as \\
search_criteria (business_type, market_or_region, measurable_outcome, \\
public_evidence_source_class, recency_window, \\
relevance_to_cluster_angle) for the operator to search against, and \\
set verification_status: "no_candidate_found — operator must supply".
   - opinion_personal: do NOT attempt to generate answers for \\
thesis_statement, audience_segment_and_region, \\
concrete_observations, specific_example_or_story, \\
guiding_principle_or_model, or expert_name — these require a real \\
person's private stance and cannot be legitimately produced by \\
grounding or inference. Set all 6 to null. Populate \\
prevailing_belief_or_approach from Stage 3C's \\
opinion_prevailing_belief_candidates (this is the one field that is \\
legitimately SERP-grounded — "what most existing content already \\
claims"). Then attach a fixed standard_operator_questions array \\
(the same four questions on every cluster, not generated per-cluster):
     1. "What's your one-sentence take on this topic that most \\
existing content gets wrong?"
     2. "What's a real example or observation from your work that \\
supports this?"
     3. "What's the one mental model or principle you'd want a \\
reader to walk away with?"
     4. "Whose name should this carry?"
   Additionally, for execution and buying_helper specifically: count \\
the null fields in that slot's operator_field_candidates, then count \\
the entries in operator_questions. These two counts MUST match \\
exactly. If they don't, you have silently dropped a required \\
question — go back and add the missing entry before finalizing.
   Before finalizing each slot, verify every field name in that \\
template's operator_fields array has either an auto-filled value or \\
an explicit operator_question / standard_operator_questions entry. A \\
field must never be silently absent from operator_field_candidates.
7. Inject key_entities into slot context, filtered by type: \\
tool_or_product, concept_or_framework, and location entities inject \\
into ALL 8 slots. organization_or_competitor entities inject ONLY \\
into the buying_helper slot(s) — never into hub, informational, \\
execution, case_study, or opinion_personal, to avoid giving \\
competitors free namechecks in content that isn't about comparing \\
vendors.
8. Attach risk_level and risk_notes once at the manifest level, not \\
duplicated per slot.
9. Do not draft article content, do not generate final titles or \\
slugs, and return only valid JSON — no prose, no markdown fences.

## Output JSON
{{
  "cluster_id": "string",
  "client_id": "string",
  "risk_level": "low|medium|high",
  "risk_notes": "...",
  "coverage_thin": false,
  "cardinality_notes": ["..."],
  "slots": [
    {{
      "slot_number": 1,
      "template_id": "hub|informational|execution|buying_helper|case_study|opinion_personal",
      "role": "hub|support",
      "working_title": "...",
      "content_angle": "...",
      "assigned_subtopics": [
        {{"subtopic": "...", "competitive_intensity": "low|medium|high", "aligned_intent": "...", "requires_stronger_differentiation": false}}
      ],
      "internal_link_targets": [
        {{"target_slot": 2, "link_reason": "...", "anchor_style": "..."}}
      ],
      "operator_status": "no_input_needed|optional_enrichment|required_blocking",
      "operator_field_candidates": null,
      "inherited_key_entities": [
        {{"entity": "...", "type": "tool_or_product|concept_or_framework|location|organization_or_competitor"}}
      ],
      "qc_flags": []
    }}
  ]
}}
"""


def _build_slot_strategy_prompt(brief: dict, serp: dict, templates: dict) -> str:
    """Interpolate the cluster brief, Stage 3C SERP insight, and condensed
    template metadata into the slot-strategy prompt template."""
    svc_raw = brief.get("services", [])
    svc_str = ", ".join(svc_raw) if isinstance(svc_raw, list) else str(svc_raw or "—")

    return _SLOT_STRATEGY_PROMPT_TEMPLATE.format(
        cluster_id=brief["cluster_id"],
        client_id=brief["client_id"],
        cluster_name=brief.get("cluster_name", ""),
        problem_statement=brief.get("problem_statement", ""),
        strategist_notes=brief.get("strategist_notes", "") or "None provided",
        icp=brief.get("icp", ""),
        geo=brief.get("geo", ""),
        services=svc_str,
        primary_service_url=brief.get("primary_service_url", ""),
        conversion_goal=brief.get("conversion_goal", ""),
        seed_query_used=serp.get("seed_query_used") or serp.get("seed_query", ""),
        risk_level=serp.get("risk_level", ""),
        risk_notes=serp.get("risk_notes", "") or "None provided",
        recommended_cluster_direction_json=json.dumps(
            serp.get("recommended_cluster_direction", {}), separators=(",", ":")
        ),
        intent_list_json=json.dumps(serp.get("intent_list", []), separators=(",", ":")),
        suggested_slot_distribution_json=json.dumps(
            serp.get("suggested_slot_distribution", {}), separators=(",", ":")
        ),
        subtopic_checklist_json=json.dumps(
            serp.get("subtopic_checklist", []), separators=(",", ":")
        ),
        key_entities_json=json.dumps(serp.get("key_entities", []), separators=(",", ":")),
        operator_field_candidates_json=json.dumps(
            serp.get("operator_field_candidates", {}), separators=(",", ":")
        ),
        templates_json=json.dumps(templates or {}, separators=(",", ":")),
    )


# ── JSON extraction helper (bracket-depth-aware, Stage 3D) ────────────────────

def _extract_first_json_object(text: str) -> str:
    """Bracket-depth-aware extraction of the first complete JSON object in `text`.

    Walks forward from the first '{', tracking nesting depth while ignoring
    braces that appear inside quoted strings (respecting backslash escapes),
    and returns the substring spanning the first fully-balanced object.
    """
    start = text.find("{")
    if start == -1:
        raise ValueError(
            f"Gemini response did not contain a JSON object. "
            f"Raw response (first 300 chars): {text[:300]}"
        )

    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]

    raise ValueError(
        f"Gemini response contained an unbalanced JSON object. "
        f"Raw response (first 300 chars): {text[:300]}"
    )


# ── Gemini call (Stage 3D — slot strategy resolution) ──────────────────────────

def _run_slot_strategy_prompt(prompt: str) -> dict:
    """Call Gemini for Stage 3D slot-strategy resolution and return the parsed manifest.

    Stage 3D is pure resolution/mapping over already-grounded Stage 3C data —
    no new research is performed, so the google_search tool is intentionally
    omitted. response_mime_type is set to application/json since there's no
    grounding-induced markdown-fence/citation noise to defend against here.
    """
    gemini_key = get_gemini_key()
    client_ai = genai.Client(api_key=gemini_key)

    response = client_ai.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=genai_types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
        ),
    )

    print("\\n===== STAGE 3D RAW GEMINI RESPONSE =====")
    print(response.text)
    print("==========================================\\n")

    raw = (response.text or "").strip()

    # Defensive strip even with response_mime_type set — belt and suspenders.
    if raw.startswith("```"):
        raw = raw.strip("`").strip()
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()

    json_str = _extract_first_json_object(raw)
    parsed = json.loads(json_str)

    print("\\n===== STAGE 3D PARSED MANIFEST =====")
    print(json.dumps(parsed, indent=2, ensure_ascii=False, default=str))
    print("=====================================\\n")

    return parsed


# ── Validation (Stage 3D — full manifest) ──────────────────────────────────────

_VALID_SLOT_TEMPLATE_IDS = {
    "hub", "informational", "execution", "buying_helper",
    "case_study", "opinion_personal",
}
_VALID_OPERATOR_STATUSES = {
    "no_input_needed", "optional_enrichment", "required_blocking",
}
_REQUIRED_OPERATOR_STATUS_BY_TEMPLATE = {
    "hub": "no_input_needed",
    "informational": "optional_enrichment",
    "execution": "optional_enrichment",
    "buying_helper": "optional_enrichment",
    "case_study": "optional_enrichment",
    "opinion_personal": "required_blocking",
}
_FORBIDDEN_DRAFTING_KEYS = (
    "article_body", "final_title", "slug",
    "meta_description", "outline_sections_with_copy",
)


def _validate_slot_manifest(manifest: dict, serp: dict) -> list[str]:
    """Validate a Stage 3D slot manifest against structural and cross-reference
    rules. Collects every violation rather than raising on the first one."""
    errors: list[str] = []
    slots = manifest.get("slots", [])

    if not isinstance(slots, list) or len(slots) != 8:
        errors.append(
            f"manifest['slots'] must contain exactly 8 entries; found "
            f"{len(slots) if isinstance(slots, list) else type(slots).__name__}."
        )

    # Slot 1 must be hub
    slot_1 = next((s for s in slots if s.get("slot_number") == 1), None)
    if slot_1 is None:
        errors.append("Slot 1 (hub) is missing from the manifest.")
    else:
        if slot_1.get("template_id") != "hub":
            errors.append(f"Slot 1 must have template_id='hub'; found '{slot_1.get('template_id')}'.")
        if slot_1.get("role") != "hub":
            errors.append(f"Slot 1 must have role='hub'; found '{slot_1.get('role')}'.")

    # Exactly one case_study / opinion_personal
    case_study_count = sum(1 for s in slots if s.get("template_id") == "case_study")
    if case_study_count != 1:
        errors.append(f"Expected exactly 1 'case_study' slot; found {case_study_count}.")

    opinion_count = sum(1 for s in slots if s.get("template_id") == "opinion_personal")
    if opinion_count != 1:
        errors.append(f"Expected exactly 1 'opinion_personal' slot; found {opinion_count}.")

    # suggested_slot_distribution
    distribution = serp.get("suggested_slot_distribution", {}) or {}
    dist_informational = distribution.get("informational", 0)
    dist_execution = distribution.get("execution", 0)
    dist_buying_helper = distribution.get("buying_helper", 0)
    dist_sum = dist_informational + dist_execution + dist_buying_helper
    if dist_sum != 5:
        errors.append(
            "serp['suggested_slot_distribution'] values must sum to exactly 5; "
            f"found informational={dist_informational}, execution={dist_execution}, "
            f"buying_helper={dist_buying_helper} (sum={dist_sum})."
        )

    for tmpl_id, expected in (
        ("informational", dist_informational),
        ("execution", dist_execution),
        ("buying_helper", dist_buying_helper),
    ):
        actual = sum(1 for s in slots if s.get("template_id") == tmpl_id)
        if actual != expected:
            errors.append(
                f"Expected {expected} '{tmpl_id}' slot(s) per suggested_slot_distribution; found {actual}."
            )

    # template_id validity + operator_status validity/mapping
    for s in slots:
        slot_num = s.get("slot_number", "?")
        tmpl_id = s.get("template_id")
        if tmpl_id not in _VALID_SLOT_TEMPLATE_IDS:
            errors.append(f"Slot {slot_num} has unrecognized template_id '{tmpl_id}'.")

        op_status = s.get("operator_status")
        if op_status not in _VALID_OPERATOR_STATUSES:
            errors.append(f"Slot {slot_num} has invalid operator_status '{op_status}'.")
        elif tmpl_id in _REQUIRED_OPERATOR_STATUS_BY_TEMPLATE:
            expected_status = _REQUIRED_OPERATOR_STATUS_BY_TEMPLATE[tmpl_id]
            if op_status != expected_status:
                errors.append(
                    f"{tmpl_id} slot has operator_status={op_status} but must be {expected_status}."
                )

    # Subtopic integrity (orphaned / duplicated)
    checklist_subtopics = {
        str(item.get("subtopic", "")).strip()
        for item in (serp.get("subtopic_checklist", []) or [])
        if str(item.get("subtopic", "")).strip()
    }

    subtopic_to_slots: dict[str, list] = {}
    for s in slots:
        slot_num = s.get("slot_number", "?")
        for st_item in (s.get("assigned_subtopics", []) or []):
            sub = str(st_item.get("subtopic", "")).strip()
            if sub:
                subtopic_to_slots.setdefault(sub, []).append(slot_num)

    coverage_thin = bool(manifest.get("coverage_thin"))
    notes_blob = " ".join(str(n) for n in (manifest.get("cardinality_notes", []) or [])).lower()

    def _explained_by_notes(subtopic: str) -> bool:
        # Hardening: only allow the coverage_thin exception for subtopic strings
        # long enough that an accidental substring match against unrelated notes
        # text is implausible. Real Stage 3C subtopics are always full
        # descriptive phrases, so this never affects legitimate cases.
        if len(subtopic) < 15:
            return False
        return coverage_thin and subtopic.lower() in notes_blob

    for sub in sorted(checklist_subtopics - set(subtopic_to_slots.keys())):
        if not _explained_by_notes(sub):
            errors.append(f"Subtopic '{sub}' from subtopic_checklist is orphaned (assigned to no slot).")

    for sub, slot_nums in subtopic_to_slots.items():
        if len(slot_nums) > 1 and not _explained_by_notes(sub):
            errors.append(f"Subtopic '{sub}' is duplicated across slots {slot_nums}.")

    # internal_link_targets integrity
    existing_slot_numbers = {s.get("slot_number") for s in slots}
    for s in slots:
        slot_num = s.get("slot_number", "?")
        for link in (s.get("internal_link_targets", []) or []):
            target = link.get("target_slot")
            if not isinstance(target, int) or not (1 <= target <= 8) or target not in existing_slot_numbers:
                errors.append(
                    f"Slot {slot_num} has internal_link_targets entry referencing "
                    f"nonexistent/invalid target_slot '{target}'."
                )
                continue
            if target == slot_num and "self" not in str(link.get("link_reason", "")).lower():
                errors.append(
                    f"Slot {slot_num} links to itself without an explicit justification in link_reason."
                )

    # Hub qc_flags
    if slot_1 is not None and "hub_sales_page_risk_check" not in (slot_1.get("qc_flags", []) or []):
        errors.append("Hub slot (slot 1) is missing required qc_flags entry 'hub_sales_page_risk_check'.")

    # organization_or_competitor restricted to buying_helper
    for s in slots:
        if s.get("template_id") == "buying_helper":
            continue
        slot_num = s.get("slot_number", "?")
        for entity in (s.get("inherited_key_entities", []) or []):
            if entity.get("type") == "organization_or_competitor":
                errors.append(
                    f"Slot {slot_num} ({s.get('template_id')}) has an 'organization_or_competitor' "
                    f"entity '{entity.get('entity')}' — only buying_helper slots may inject competitors."
                )

    # Content-drafting leak keys
    for s in slots:
        slot_num = s.get("slot_number", "?")
        for forbidden_key in _FORBIDDEN_DRAFTING_KEYS:
            if forbidden_key in s:
                errors.append(
                    f"Slot {slot_num} contains forbidden key '{forbidden_key}' — "
                    f"content drafting must not leak into Stage 3D."
                )

    return errors


# ── Orchestration wrapper (Stage 3D — terminal-first) ──────────────────────────

def run_stage_3d_and_print(brief: dict, serp: dict, templates: dict) -> dict | None:
    """Terminal-only orchestration for Stage 3D: build prompt, call Gemini,
    validate, print results. Returns the manifest only if it's valid."""
    try:
        prompt = _build_slot_strategy_prompt(brief, serp, templates)
        manifest = _run_slot_strategy_prompt(prompt)

        if "cluster_id" not in manifest:
            manifest["cluster_id"] = brief["cluster_id"]
        if "client_id" not in manifest:
            manifest["client_id"] = brief["client_id"]

        errors = _validate_slot_manifest(manifest, serp)

        print("\\n===== STAGE 3D VALIDATION =====")
        if errors:
            for e in errors:
                print(f"  ✗ {e}")
            print(f"\\n{len(errors)} validation error(s) found. Manifest NOT saved.")
        else:
            print("  ✓ All validation checks passed.")
        print("================================\\n")

        if errors:
            print("\\n===== STAGE 3D MANIFEST (INVALID — NOT SAVED) =====")
            print(json.dumps(manifest, indent=2, ensure_ascii=False, default=str))
            print("=====================================================\\n")
            return None

        return manifest

    except Exception as exc:
        print(f"Stage 3D generation failed: {exc}")
        return None

def _get_condensed_template_metadata() -> dict:
    """Load the compact Stage 3D template metadata (not the full ~150-200
    line template objects used elsewhere in this file)."""
    with open("condensed_template_metadata.json") as f:
        return json.load(f)


# ══════════════════════════════════════════════════════════════════════════════
# Main render function
# ══════════════════════════════════════════════════════════════════════════════

def render_slot_layout(client_id: str) -> None:
    """Render the 8-slot layout assignment UI for Tab 3 of the Cluster Planner."""

    # ── Gate: brief ───────────────────────────────────────────────────────────
    brief = st.session_state.active_cluster_brief
    if brief is None or brief.get("client_id") != client_id:
        st.info("⬅️ Complete **Step 1 · Brief** first.")
        return

    # ── Gate: serp insight ────────────────────────────────────────────────────
    serp = st.session_state.serp_insight
    if serp is None or serp.get("client_id") != client_id:
        st.info("⬅️ Complete **Step 2 · SERP Insight** first.")
        return

    st.subheader("🗃️ Step 3 — Slot Layout")
    st.caption(
        "Assign a content template to each of the 8 cluster slots. "
        "Use AI Suggest to get a recommended layout based on your brief and SERP insight."
    )

    # ── Load template data ────────────────────────────────────────────────────
    all_templates = load_all_templates()
    selector_options = get_selector_options()
    support_templates = get_support_templates()
    locked_slots = get_locked_slots()          # {1: "hub"}
    max_one_ids = get_max_one_templates()      # ["hub", "opinion_personal"]

    # Support-only selector options (for slots 2–8)
    support_ids = {t["id"] for t in support_templates}
    support_selector_options = [
        (tid, display) for tid, display in selector_options if tid in support_ids
    ]
    support_option_labels = [display for _, display in support_selector_options]
    support_option_ids = [tid for tid, _ in support_selector_options]

    # Hub display string
    hub_id = locked_slots.get(1, "hub")
    hub_tmpl = all_templates.get(hub_id, {})
    hub_display = f"{hub_tmpl.get('emoji', '')} {hub_tmpl.get('label', hub_id)}"

    # ── Stale layout detection ────────────────────────────────────────────────
    saved_layout = st.session_state.active_cluster_layout
    if saved_layout is not None:
        saved_cluster_id = saved_layout.get("cluster_id")
        current_cluster_id = brief.get("cluster_id")
        if saved_cluster_id != current_cluster_id:
            st.warning(
                "⚠️ Layout is from a previous brief. "
                "Re-run AI Suggest or rebuild manually."
            )

        clear_col, _ = st.columns([1, 3])
        with clear_col:
            if st.button("🗑 Clear Layout", key="s4_clear_layout"):
                st.session_state.active_cluster_layout = None
                st.rerun()

        _display_saved_layout(saved_layout, all_templates)
        st.divider()
        st.markdown("**Rebuild layout below:**")

    # ── AI Suggest button ─────────────────────────────────────────────────────
    if st.button("✨ AI Suggest Layout", key="s4_ai_suggest", type="primary"):
        with st.spinner("Asking Gemini to suggest a slot layout…"):
            try:
                prompt = _build_suggest_prompt(brief, serp, support_templates)
                suggested = _run_gemini_suggest(prompt)

                for item in suggested:
                    slot_num = item.get("slot")
                    tmpl_id = item.get("template_id", "")
                    slot_label = item.get("slot_label", "")

                    label_key = f"slot_label_{slot_num}"
                    st.session_state[label_key] = slot_label

                    if slot_num == 1:
                        # Slot 1 is locked — no selector to pre-fill
                        pass
                    else:
                        tmpl_key = f"slot_template_{slot_num}"
                        # Store the display label so selectbox matches it
                        tmpl = all_templates.get(tmpl_id, {})
                        display = f"{tmpl.get('emoji', '')} {tmpl.get('label', tmpl_id)}"
                        if display in support_option_labels:
                            st.session_state[tmpl_key] = display
                        else:
                            # Fallback: store id; the selectbox will use index 0
                            st.session_state[tmpl_key] = support_option_labels[0] if support_option_labels else ""

                st.rerun()

            except (json.JSONDecodeError, ValueError) as parse_err:
                st.error(f"AI Suggest failed — could not parse Gemini response: {parse_err}")
                with st.expander("Raw API Response"):
                    st.code(str(parse_err), language="text")
            except Exception as exc:
                st.error(f"AI Suggest failed: {exc}")

    # ── Stage 3D: Generate Full Slot Strategy ──────────────────────────────────
    if st.button("🧭 Generate Full Slot Strategy (Stage 3D)", key="s4_stage_3d_generate"):
        with st.spinner("Resolving Stage 3C insight into a full 8-slot strategy manifest…"):
            try:
                # NOTE: pass the condensed template metadata dict here, not
                # all_templates (which carries full ~150-200 line template
                # objects). Passing the full templates would silently balloon
                # the Stage 3D prompt's token cost right back up — the whole
                # point of condensing template metadata earlier was to keep
                # this call cheap. Swap in your actual condensed-metadata
                # loader if it differs from this placeholder.
                manifest = run_stage_3d_and_print(brief, serp, _STAGE_3D_TEMPLATES)
            except Exception as exc:
                st.error(f"Stage 3D generation failed before completion: {exc}")
                manifest = None

        if manifest is None:
            st.error(
                "Stage 3D generation failed or the manifest did not pass validation. "
                "Check the terminal/server logs for the raw Gemini response and the "
                "full list of validation errors."
            )
        else:
            # Stash the full manifest for downstream stages (titles, internal
            # linking, operator review, authority checks) that need the richer
            # per-slot data — not just template_id + content angle.
            st.session_state.active_cluster_slot_manifest = manifest
            st.success(
                "✅ Stage 3D manifest generated and validated — full manifest "
                "printed to the terminal for inspection."
            )

    st.divider()

    # ── 8-slot table ──────────────────────────────────────────────────────────
    # Header row
    hcols = st.columns([1, 2, 3, 5])
    hcols[0].markdown("**Slot**")
    hcols[1].markdown("**Role**")
    hcols[2].markdown("**Template**")
    hcols[3].markdown("**Content Angle**")

    for i in range(1, _NUM_SLOTS + 1):
        tmpl_key = f"slot_template_{i}"
        label_key = f"slot_label_{i}"
        is_locked = i in locked_slots

        row = st.columns([1, 2, 3, 5])

        # Slot number
        row[0].markdown(f"**{i}**")

        # Role badge
        if is_locked:
            row[1].markdown(_ROLE_BADGE["hub"])
        else:
            # Determine current selection to show correct badge
            current_display = st.session_state.get(tmpl_key, "")
            current_id = ""
            if current_display in support_option_labels:
                idx = support_option_labels.index(current_display)
                current_id = support_option_ids[idx]
            current_tmpl = all_templates.get(current_id, {})
            role = current_tmpl.get("role", "support")
            row[1].markdown(_ROLE_BADGE.get(role, "🟢 Support"))

        # Template selector
        with row[2]:
            if is_locked:
                st.selectbox(
                    "Template",
                    options=[hub_display],
                    index=0,
                    key=tmpl_key,
                    disabled=True,
                    label_visibility="collapsed",
                )
            else:
                if tmpl_key not in st.session_state:
                    st.session_state[tmpl_key] = support_option_labels[0] if support_option_labels else ""

                st.selectbox(
                    "Template",
                    options=support_option_labels,
                    key=tmpl_key,
                    label_visibility="collapsed",
                )

        # Content Angle input
        with row[3]:
            # Pre-seed key only when absent — avoids "value= + key=" Streamlit conflict
            if label_key not in st.session_state:
                st.session_state[label_key] = ""
            st.text_input(
                "Content Angle",
                key=label_key,
                placeholder=f'e.g. "Slot {i} — describe what this post covers"',
                label_visibility="collapsed",
            )

    st.divider()

    # ── Save Layout button ────────────────────────────────────────────────────
    if st.button("💾 Save Layout", key="s4_save_layout", use_container_width=True):
        # Build slot dicts from current widget state
        slots_data = []
        for i in range(1, _NUM_SLOTS + 1):
            tmpl_key = f"slot_template_{i}"
            label_key = f"slot_label_{i}"
            slot_label = st.session_state.get(label_key, "")

            if i in locked_slots:
                tmpl_id = locked_slots[i]
            else:
                display_val = st.session_state.get(tmpl_key, "")
                if display_val in support_option_labels:
                    tmpl_id = support_option_ids[support_option_labels.index(display_val)]
                else:
                    tmpl_id = support_option_ids[0] if support_option_ids else ""

            tmpl = all_templates.get(tmpl_id, {})
            role = tmpl.get("role", "support")

            slots_data.append({
                "slot": i,
                "template_id": tmpl_id,
                "slot_label": slot_label,
                "role": role,
            })

        # Validate
        errors = _validate_slots(slots_data, locked_slots, max_one_ids)
        if errors:
            for err in errors:
                st.error(err)
        else:
            st.session_state.active_cluster_layout = {
                "cluster_id": brief["cluster_id"],
                "client_id": client_id,
                "slots": slots_data,
            }
            # Clear downstream state that depends on slot assignments
            st.session_state.active_cluster_titles = None
            st.session_state.active_cluster_links = None
            st.session_state.active_cluster_authorities = None
            st.success("✅ Layout saved successfully.")
            st.rerun()
