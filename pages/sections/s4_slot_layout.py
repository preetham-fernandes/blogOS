"""sections/s4_slot_layout.py

Renders the Slot Layout tab (Tab 3) of the Cluster Planner wizard.
Allows the operator to assign one of 6 content templates to each of
8 cluster slots, optionally pre-filled via Gemini AI suggestion.
Validates and saves the layout to st.session_state.active_cluster_layout.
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


# ── Gemini prompt builder ─────────────────────────────────────────────────────

def _build_suggest_prompt(brief: dict, serp: dict, support_templates: list[dict]) -> str:
    """Build the Gemini prompt for AI layout suggestion."""
    svc_raw = brief.get("services", [])
    svc_str = ", ".join(svc_raw) if isinstance(svc_raw, list) else str(svc_raw or "—")

    intent_lines = "\n".join(
        f"  - [{item.get('stage', '?')}] {item.get('intent', '')}"
        for item in serp.get("intent_list", [])
    )
    gaps_lines = "\n".join(
        f"  - {g}" for g in serp.get("content_gaps", [])
    )
    rcd = serp.get("recommended_cluster_direction", {})

    template_hints = "\n".join(
        f"  - id: {t['id']}\n"
        f"    label: {t['label']}\n"
        f"    hint: {t['gemini_slot_hint']}"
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


# ── Gemini call ───────────────────────────────────────────────────────────────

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


# ── Validation ────────────────────────────────────────────────────────────────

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


# ── Saved layout preview ──────────────────────────────────────────────────────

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


# ── Main render function ──────────────────────────────────────────────────────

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
    locked_slots = get_locked_slots()        # {1: "hub"}
    max_one_ids = get_max_one_templates()    # ["hub", "opinion_personal"]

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