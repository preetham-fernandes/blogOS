"""sections/s4_slot_layout.py

Stage 3D - Slot Strategy Engine.

Resolves the full Stage 3C SERP insight object into a complete 8-slot
cluster manifest (template assignment, subtopic distribution,
internal-linking blueprint, working titles, operator-status flags) via
a dedicated Gemini call. This tab is generate-and-review only - there
is no manual slot editor; "Generate Full Slot Strategy" is the sole
path to producing a layout.
"""

import json
from functools import lru_cache
from pathlib import Path

from google import genai
from google.genai import types as genai_types
import streamlit as st

from utils.config import get_gemini_key

# Constants

_STAGE_3D_TEMPLATES = {
    "hub": {"id": "hub"},
    "informational": {"id": "informational"},
    "execution": {"id": "execution"},
    "buying_helper": {"id": "buying_helper"},
    "case_study": {"id": "case_study"},
    "opinion_personal": {"id": "opinion_personal"},
}


# STAGE 3D - Slot Strategy Engine

@lru_cache(maxsize=1)
def _load_slot_strategy_prompt_template() -> str:
    """Load the Stage 3D slot-strategy prompt template from disk.

    Cached for the lifetime of the process (mirrors the caching pattern
    used by load_all_templates()). Path is anchored to this file's
    location, matching the convention used elsewhere in this codebase for
    data/templates and data/metadata (see utils/templates.py).
    """
    prompt_path = (
        Path(__file__).resolve().parent.parent.parent
        / "data" / "prompts" / "stage_3d_slot_strategy.txt"
    )
    return prompt_path.read_text(encoding="utf-8")


def _build_slot_strategy_prompt(brief: dict, serp: dict, templates: dict) -> str:
    """Interpolate the cluster brief, Stage 3C SERP insight, and condensed
    template metadata into the slot-strategy prompt template."""
    svc_raw = brief.get("services", [])
    svc_str = ", ".join(svc_raw) if isinstance(svc_raw, list) else str(svc_raw or "-")

    values = {
        "cluster_id": brief["cluster_id"],
        "client_id": brief["client_id"],
        "cluster_name": brief.get("cluster_name", ""),
        "problem_statement": brief.get("problem_statement", ""),
        "strategist_notes": brief.get("strategist_notes", "") or "None provided",
        "icp": brief.get("icp", ""),
        "geo": brief.get("geo", ""),
        "services": svc_str,
        "primary_service_url": brief.get("primary_service_url", ""),
        "conversion_goal": brief.get("conversion_goal", ""),
        "seed_query_used": serp.get("seed_query_used") or serp.get("seed_query", ""),
        "risk_level": serp.get("risk_level", ""),
        "risk_notes": serp.get("risk_notes", "") or "None provided",
        "recommended_cluster_direction_json": json.dumps(
            serp.get("recommended_cluster_direction", {}), separators=(",", ":")
        ),
        "intent_list_json": json.dumps(serp.get("intent_list", []), separators=(",", ":")),
        "suggested_slot_distribution_json": json.dumps(
            serp.get("suggested_slot_distribution", {}), separators=(",", ":")
        ),
        "subtopic_checklist_json": json.dumps(
            serp.get("subtopic_checklist", []), separators=(",", ":")
        ),
        "key_entities_json": json.dumps(serp.get("key_entities", []), separators=(",", ":")),
        "operator_field_candidates_json": json.dumps(
            serp.get("operator_field_candidates", {}), separators=(",", ":")
        ),
        "templates_json": json.dumps(templates or {}, separators=(",", ":")),
    }

    prompt = _load_slot_strategy_prompt_template()
    for placeholder, value in values.items():
        prompt = prompt.replace(f"<<{placeholder}>>", value)
    return prompt


def _extract_first_json_object(text: str) -> str:
    """Bracket-depth-aware extraction of the first complete JSON object in text.

    Walks forward from the first open brace, tracking nesting depth while
    ignoring braces that appear inside quoted strings (respecting backslash
    escapes), and returns the substring spanning the first fully-balanced
    object.
    """
    start = text.find("{")
    if start == -1:
        raise ValueError(
            "Gemini response did not contain a JSON object. "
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
            elif ch == chr(92):
                escape = True
            elif ch == chr(34):
                in_string = False
            continue
        if ch == chr(34):
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]

    raise ValueError(
        "Gemini response contained an unbalanced JSON object. "
        f"Raw response (first 300 chars): {text[:300]}"
    )


def _run_slot_strategy_prompt(prompt: str) -> dict:
    """Call Gemini for Stage 3D slot-strategy resolution and return the parsed manifest.

    Stage 3D is pure resolution/mapping over already-grounded Stage 3C data -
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

    raw = (response.text or "").strip()

    if raw.startswith("```"):
        raw = raw.strip("`").strip()
        if raw.lower().startswith("json"):
            raw = raw[4:].strip()

    json_str = _extract_first_json_object(raw)
    parsed = json.loads(json_str)

    print()
    print("===== STAGE 3D PARSED MANIFEST =====")
    print(json.dumps(parsed, indent=2, ensure_ascii=False, default=str))
    print("=====================================")
    print()

    return parsed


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
            "manifest['slots'] must contain exactly 8 entries; found "
            f"{len(slots) if isinstance(slots, list) else type(slots).__name__}."
        )

    slot_1 = next((s for s in slots if s.get("slot_number") == 1), None)
    if slot_1 is None:
        errors.append("Slot 1 (hub) is missing from the manifest.")
    else:
        if slot_1.get("template_id") != "hub":
            found = slot_1.get("template_id")
            errors.append(f"Slot 1 must have template_id='hub'; found '{found}'.")
        if slot_1.get("role") != "hub":
            found = slot_1.get("role")
            errors.append(f"Slot 1 must have role='hub'; found '{found}'.")

    case_study_count = sum(1 for s in slots if s.get("template_id") == "case_study")
    if case_study_count != 1:
        errors.append(f"Expected exactly 1 'case_study' slot; found {case_study_count}.")

    opinion_count = sum(1 for s in slots if s.get("template_id") == "opinion_personal")
    if opinion_count != 1:
        errors.append(f"Expected exactly 1 'opinion_personal' slot; found {opinion_count}.")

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
        if len(subtopic) < 15:
            return False
        return coverage_thin and subtopic.lower() in notes_blob

    for sub in sorted(checklist_subtopics - set(subtopic_to_slots.keys())):
        if not _explained_by_notes(sub):
            errors.append(f"Subtopic '{sub}' from subtopic_checklist is orphaned (assigned to no slot).")

    for sub, slot_nums in subtopic_to_slots.items():
        if len(slot_nums) > 1 and not _explained_by_notes(sub):
            errors.append(f"Subtopic '{sub}' is duplicated across slots {slot_nums}.")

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

    if slot_1 is not None and "hub_sales_page_risk_check" not in (slot_1.get("qc_flags", []) or []):
        errors.append("Hub slot (slot 1) is missing required qc_flags entry 'hub_sales_page_risk_check'.")

    for s in slots:
        if s.get("template_id") == "buying_helper":
            continue
        slot_num = s.get("slot_number", "?")
        for entity in (s.get("inherited_key_entities", []) or []):
            if entity.get("type") == "organization_or_competitor":
                tmpl_id = s.get("template_id")
                ent_name = entity.get("entity")
                errors.append(
                    f"Slot {slot_num} ({tmpl_id}) has an 'organization_or_competitor' "
                    f"entity '{ent_name}' - only buying_helper slots may inject competitors."
                )

    for s in slots:
        slot_num = s.get("slot_number", "?")
        for forbidden_key in _FORBIDDEN_DRAFTING_KEYS:
            if forbidden_key in s:
                errors.append(
                    f"Slot {slot_num} contains forbidden key '{forbidden_key}' - "
                    f"content drafting must not leak into Stage 3D."
                )

    return errors


def run_stage_3d_and_print(brief: dict, serp: dict, templates: dict) -> dict | None:
    """Terminal-only orchestration for Stage 3D: build prompt, call Gemini,
    validate, print results. Returns the manifest only if it is valid."""
    try:
        prompt = _build_slot_strategy_prompt(brief, serp, templates)
        manifest = _run_slot_strategy_prompt(prompt)

        if "cluster_id" not in manifest:
            manifest["cluster_id"] = brief["cluster_id"]
        if "client_id" not in manifest:
            manifest["client_id"] = brief["client_id"]

        errors = _validate_slot_manifest(manifest, serp)

        print()
        print("===== STAGE 3D VALIDATION =====")
        if errors:
            for e in errors:
                print(f"  x {e}")
            print(f"{len(errors)} validation error(s) found. Manifest NOT saved.")
        else:
            print("  OK - All validation checks passed.")
        print("================================")
        print()

        if errors:
            print("===== STAGE 3D MANIFEST (INVALID - NOT SAVED) =====")
            print(json.dumps(manifest, indent=2, ensure_ascii=False, default=str))
            print("=====================================================")
            print()
            return None

        return manifest

    except Exception as exc:
        print(f"Stage 3D generation failed: {exc}")
        return None


def _get_condensed_template_metadata() -> dict:
    """Load the compact Stage 3D template metadata (not the full ~150-200
    line template objects used elsewhere in this file).

    NOTE: currently unused by render_slot_layout() below - the button
    still calls _STAGE_3D_TEMPLATES (an id-only stub), preserving current
    working behavior exactly. Swapping to this real loader is a
    deliberate follow-up decision, not something this cleanup changes.
    """
    with open("condensed_template_metadata.json") as f:
        return json.load(f)


def render_slot_layout(client_id: str) -> None:
    """Render Stage 3D - Slot Strategy for Tab 3 of the Cluster Planner.

    Generate-and-review only: "Generate Full Slot Strategy" is the sole
    action. There is no manual template assignment, no editable slot
    table, and no separate save step.
    """

    brief = st.session_state.active_cluster_brief
    if brief is None or brief.get("client_id") != client_id:
        st.info(":arrow_left: Complete **Step 1 - Brief** first.")
        return

    serp = st.session_state.serp_insight
    if serp is None or serp.get("client_id") != client_id:
        st.info(":arrow_left: Complete **Step 2 - SERP Insight** first.")
        return

    st.subheader("Step 3 - Slot Strategy")
    st.caption(
        "Generate the full 8-slot cluster manifest - template assignment, "
        "subtopic distribution, internal links, and operator-review flags - "
        "resolved directly from your SERP insight."
    )

    if st.button("Generate Full Slot Strategy (Stage 3D)", key="s4_stage_3d_generate"):
        with st.spinner("Resolving Stage 3C insight into a full 8-slot strategy manifest..."):
            try:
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
            st.session_state.active_cluster_slot_manifest = manifest
            st.success(
                "Stage 3D manifest generated and validated - full manifest "
                "printed to the terminal for inspection."
            )