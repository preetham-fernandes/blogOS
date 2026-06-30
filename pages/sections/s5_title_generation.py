"""sections/s5_title_generation.py

Renders the Title Generation tab (Tab 4) of the Cluster Planner wizard.
Uses Gemini 2.5 Flash to generate working titles, slugs, intent tags, and
word count targets for all 8 cluster slots, based on the active brief,
SERP insight, and slot layout. The operator can review and edit the
results inline before saving.

Gates on: active_cluster_brief, serp_insight, and active_cluster_layout
(all must exist and match the current client_id), plus the layout's
cluster_id must match the active brief's cluster_id.
"""

import json
import re

from google import genai
from google.genai import types as genai_types
import streamlit as st

from utils.config import get_gemini_key
from utils.templates import load_all_templates

# ── Constants ─────────────────────────────────────────────────────────────────
_NUM_SLOTS = 8
_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


# ── Gemini prompt builder ─────────────────────────────────────────────────────

def _build_title_prompt(
    brief: dict, serp: dict, layout: dict, all_templates: dict[str, dict]
) -> str:
    """Build the Gemini prompt for generating titles across all 8 slots."""
    svc_raw = brief.get("services", [])
    svc_str = ", ".join(svc_raw) if isinstance(svc_raw, list) else str(svc_raw or "—")

    intent_lines = "\n".join(
        f"  - [{item.get('stage', '?')}] {item.get('intent', '')}"
        for item in serp.get("intent_list", [])
    )
    pattern_lines = "\n".join(f"  - {p}" for p in serp.get("serp_patterns", []))
    gap_lines = "\n".join(f"  - {g}" for g in serp.get("content_gaps", []))
    rcd = serp.get("recommended_cluster_direction", {})

    slot_blocks = []
    for s in layout.get("slots", []):
        slot_num = s.get("slot")
        tmpl_id = s.get("template_id", "")
        tmpl = all_templates.get(tmpl_id, {})
        slot_blocks.append(
            f"  Slot {slot_num}:\n"
            f"    template_id: {tmpl_id}\n"
            f"    role: {s.get('role', tmpl.get('role', ''))}\n"
            f"    slot_label: {s.get('slot_label', '')}\n"
            f"    template_label: {tmpl.get('label', '')}\n"
            f"    title_pattern: {tmpl.get('title_pattern', '')}\n"
            f"    gemini_slot_hint: {tmpl.get('gemini_slot_hint', '')}\n"
            f"    operator_input_required: {tmpl.get('operator_input_required', False)}"
        )
    slots_block = "\n".join(slot_blocks)

    return f"""\
You are a senior SEO content strategist generating working titles for an \
8-post topic cluster.

## Cluster Brief
- Cluster Name: {brief.get('cluster_name', '')}
- Problem Statement: {brief.get('problem_statement', '')}
- Strategist Notes: {brief.get('strategist_notes', '') or 'None provided'}
- ICP: {brief.get('icp', '')}
- Geo: {brief.get('geo', '')}
- Services: {svc_str}
- Primary Service URL: {brief.get('primary_service_url', '')}
- Conversion Goal: {brief.get('conversion_goal', '')}

## SERP Insight
- Intents:
{intent_lines}
- SERP Patterns:
{pattern_lines}
- Content Gaps:
{gap_lines}
- Recommended Direction: {rcd.get('primary_angle', '—')}
  Secondary Angles: {', '.join(rcd.get('secondary_angles', []))}
  Suggested Hub Type: {rcd.get('suggested_hub_type', '—')}
- Risk Level: {serp.get('risk_level', '—')}

## Slot Layout & Template Metadata
{slots_block}

## Instructions
1. Generate a working title for all 8 slots in a single response.
2. Treat each slot_label as an internal planning angle, not as draft headline wording.
3. Preserve the meaning of the slot_label, but do not repeat it or lightly paraphrase it.
4. Turn each slot_label into a stronger publishable title using the slot's template type, title_pattern, gemini_slot_hint, and SERP insight.
5. Make titles SEO-strong but not spammy.
6. Avoid duplicate angles across the 8 slots.
7. Keep the hub title broad and pillar-worthy — it must work as an umbrella topic for all support posts in the cluster.
8. For the slot with template_id "opinion_personal", make the title more voice-driven and less generic than the others.
9. Build a slug for each title:
- lowercase
- hyphenated
- no leading or trailing hyphens
- concise but readable
- geo can be included if the title warrants it
10. Assign a compact intent object for each slot:
- funnel_stage: one of ["awareness", "consideration", "decision"]
- search_intent: one of ["informational", "how_to", "comparison", "cost", "local", "proof", "opinion"]
- reader_outcome: a short phrase describing what the reader should achieve after reading
- cta_mode: one of ["educate_only", "soft_consultation", "service_evaluation", "proof_to_contact"]
11. Choose intent values that fit the template type, slot angle, and SERP insight.
12. Do not use generic or repetitive intent objects across all 8 slots.
13. Assign a word_count_target (integer) for each slot using these ranges:
- hub: 2000–2600
- informational: 1000–1400
- execution: 1200–1600
- buying_helper: 1200–1700
- case_study: 1000–1400
- opinion_personal: 900–1300
14. Return ONLY a valid JSON array of exactly 8 objects. No markdown, no explanation.

[
  {{
    "slot": 1,
    "title": "...",
    "slug": "...",
    "intent": {{
      "funnel_stage": "consideration",
      "search_intent": "informational",
      "reader_outcome": "help SMB owners understand whether redesign is needed",
      "cta_mode": "soft_consultation"
    }},
    "word_count_target": 2200
  }},
  ...
]
"""


# ── Gemini call ───────────────────────────────────────────────────────────────

def _run_gemini_titles(prompt: str) -> list[dict]:
    """Call Gemini and return the parsed list of 8 title objects."""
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

    # Strip markdown fences if present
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


def _merge_generated_titles(layout: dict, generated: list[dict]) -> list[dict]:
    """Combine layout-owned fields with Gemini-generated title fields, by slot."""
    generated_by_slot = {item.get("slot"): item for item in generated}
    posts = []
    for s in layout.get("slots", []):
        slot_num = s.get("slot")
        gen = generated_by_slot.get(slot_num, {})
        try:
            wc = int(gen.get("word_count_target", 0) or 0)
        except (TypeError, ValueError):
            wc = 0
        posts.append({
            "slot": slot_num,
            "template_id": s.get("template_id", ""),
            "role": s.get("role", ""),
            "slot_label": s.get("slot_label", ""),
            "title": str(gen.get("title", "")).strip(),
            "slug": str(gen.get("slug", "")).strip(),
            "intent": _normalize_intent(gen.get("intent")),
            "word_count_target": wc,
        })
    return posts


# ── Validation ────────────────────────────────────────────────────────────────

def _validate_slug(slug: str) -> bool:
    """Return True if slug is lowercase, hyphenated, with no spaces or
    leading/trailing/double hyphens."""
    return bool(_SLUG_PATTERN.match(slug))


def _validate_posts(posts: list[dict]) -> list[str]:
    """Return a list of validation error messages (empty = valid)."""
    errors = []

    slots = [p.get("slot") for p in posts]
    slots_seen = set(slots)
    missing = set(range(1, _NUM_SLOTS + 1)) - slots_seen
    if missing:
        errors.append(f"Missing slot numbers: {sorted(missing)}.")
    if len(slots_seen) != len(slots):
        errors.append("Duplicate slot numbers found.")

    for p in posts:
        slot = p.get("slot")
        title = str(p.get("title", "")).strip()
        slug = str(p.get("slug", "")).strip()
        wc = p.get("word_count_target")
        intent = _normalize_intent(p.get("intent"))

        if not title:
            errors.append(f"Slot {slot}: title is required.")

        if not slug:
            errors.append(f"Slot {slot}: slug is required.")
        elif not _validate_slug(slug):
            errors.append(
                f"Slot {slot}: slug '{slug}' is invalid — use lowercase "
                f"letters, numbers, and single hyphens only, with no "
                f"leading, trailing, or double hyphens."
            )

        if not intent["funnel_stage"]:
            errors.append(f"Slot {slot}: intent.funnel_stage is required.")
        elif intent["funnel_stage"] not in _ALLOWED_FUNNEL_STAGES:
            errors.append(
                f"Slot {slot}: invalid funnel_stage '{intent['funnel_stage']}'."
            )

        if not intent["search_intent"]:
            errors.append(f"Slot {slot}: intent.search_intent is required.")
        elif intent["search_intent"] not in _ALLOWED_SEARCH_INTENTS:
            errors.append(
                f"Slot {slot}: invalid search_intent '{intent['search_intent']}'."
            )

        if not intent["reader_outcome"]:
            errors.append(f"Slot {slot}: intent.reader_outcome is required.")

        if not intent["cta_mode"]:
            errors.append(f"Slot {slot}: intent.cta_mode is required.")
        elif intent["cta_mode"] not in _ALLOWED_CTA_MODES:
            errors.append(
                f"Slot {slot}: invalid cta_mode '{intent['cta_mode']}'."
            )

        if not isinstance(wc, int) or wc <= 0:
            errors.append(f"Slot {slot}: word count target must be a positive integer.")

    return errors

_ALLOWED_FUNNEL_STAGES = {"awareness", "consideration", "decision"}
_ALLOWED_SEARCH_INTENTS = {
    "informational", "how_to", "comparison", "cost", "local", "proof", "opinion"
}
_ALLOWED_CTA_MODES = {
    "educate_only", "soft_consultation", "service_evaluation", "proof_to_contact"
}

def _normalize_intent(intent_obj: dict | None) -> dict:
    intent_obj = intent_obj or {}
    return {
        "funnel_stage": str(intent_obj.get("funnel_stage", "")).strip(),
        "search_intent": str(intent_obj.get("search_intent", "")).strip(),
        "reader_outcome": str(intent_obj.get("reader_outcome", "")).strip(),
        "cta_mode": str(intent_obj.get("cta_mode", "")).strip(),
    }

def _intent_summary(intent_obj: dict | None) -> str:
    intent_obj = _normalize_intent(intent_obj)
    a = intent_obj.get("funnel_stage", "—")
    b = intent_obj.get("search_intent", "—")
    return f"{a} / {b}"


# ── Saved titles preview ──────────────────────────────────────────────────────

def _display_saved_preview(titles: dict, all_templates: dict[str, dict]) -> None:
    """Render saved titles as a compact, read-only preview table."""
    st.markdown("#### 🗂️ Current Saved Titles")

    header_cols = st.columns([1, 2, 3, 4, 3, 2, 1])
    header_cols[0].markdown("**Slot**")
    header_cols[1].markdown("**Template**")
    header_cols[2].markdown("**Slot Label**")
    header_cols[3].markdown("**Title**")
    header_cols[4].markdown("**Slug**")
    header_cols[5].markdown("**Intent**")
    header_cols[6].markdown("**WC**")

    for p in titles.get("posts", []):
        tmpl = all_templates.get(p.get("template_id", ""), {})
        emoji = tmpl.get("emoji", "")
        label = tmpl.get("label", p.get("template_id", ""))

        row = st.columns([1, 2, 3, 4, 3, 2, 1])
        row[0].markdown(f"**{p.get('slot')}**")
        row[1].markdown(f"{emoji} {label}")
        row[2].markdown(p.get("slot_label", "—"))
        row[3].markdown(p.get("title", "—"))
        row[4].markdown(f"`{p.get('slug', '—')}`")
        row[5].markdown(_intent_summary(p.get("intent")))
        row[6].markdown(str(p.get("word_count_target", "—")))


# ── Main render function ──────────────────────────────────────────────────────

def render_title_generation(client_id: str) -> None:
    """Render the AI-assisted title generation and editing UI for Tab 4."""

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

    # ── Gate: slot layout ─────────────────────────────────────────────────────
    layout = st.session_state.active_cluster_layout
    if layout is None or layout.get("client_id") != client_id:
        st.info("⬅️ Complete **Step 3 · Slot Layout** first.")
        return

    # ── Gate: layout must belong to the active brief ─────────────────────────
    if layout.get("cluster_id") != brief.get("cluster_id"):
        st.warning(
            "⚠️ The saved slot layout is from a previous brief. "
            "Rebuild the layout in **Step 3 · Slot Layout** before generating titles."
        )
        return

    st.subheader("🖋️ Step 4 — Title Generation")
    st.caption(
        "Generate working titles, slugs, structured intent guidance, and word count targets "
        "for the 8 saved slots. You can review and edit everything before saving."
    )
    st.info(
        "AI uses the cluster brief, SERP insight, and slot layout together to "
        "draft a title plan for all 8 posts at once."
    )

    all_templates = load_all_templates()

    # ── Action row ─────────────────────────────────────────────────────────────
    gen_col, clear_col = st.columns([2, 1])
    with gen_col:
        generate_clicked = st.button(
            "✨ Generate Titles",
            key="s5_generate_titles",
            type="primary",
            use_container_width=True,
        )
    with clear_col:
        clear_clicked = st.button(
            "🗑 Clear Titles",
            key="s5_clear_titles",
            use_container_width=True,
        )

    if clear_clicked:
        st.session_state.active_cluster_titles = None
        st.rerun()

    if generate_clicked:
        with st.spinner("Generating titles with Gemini…"):
            try:
                prompt = _build_title_prompt(brief, serp, layout, all_templates)
                generated = _run_gemini_titles(prompt)
                posts = _merge_generated_titles(layout, generated)

                # Overwrite editable widget state so fresh AI output always
                # wins over any previously unsaved edits.
                for p in posts:
                    slot_num = p["slot"]
                    st.session_state[f"title_title_{slot_num}"] = p["title"]
                    st.session_state[f"title_slug_{slot_num}"] = p["slug"]
                    intent_obj = _normalize_intent(p.get("intent"))
                    st.session_state[f"title_funnel_{slot_num}"] = intent_obj["funnel_stage"]
                    st.session_state[f"title_search_intent_{slot_num}"] = intent_obj["search_intent"]
                    st.session_state[f"title_reader_outcome_{slot_num}"] = intent_obj["reader_outcome"]
                    st.session_state[f"title_cta_mode_{slot_num}"] = intent_obj["cta_mode"]
                    st.session_state[f"title_wc_{slot_num}"] = p["word_count_target"]

                st.session_state.active_cluster_titles = {
                    "cluster_id": brief["cluster_id"],
                    "client_id": client_id,
                    "posts": posts,
                }
                st.rerun()

            except (json.JSONDecodeError, ValueError) as parse_err:
                st.error(f"Title generation failed — could not parse Gemini response: {parse_err}")
                with st.expander("Raw API Response"):
                    st.code(str(parse_err), language="text")
            except Exception as exc:
                st.error(f"Title generation failed: {exc}")

    # ── Display saved titles (preview + editable table) ──────────────────────
    titles = st.session_state.active_cluster_titles
    if titles is None:
        return

    is_stale = (
        titles.get("cluster_id") != brief.get("cluster_id")
        or titles.get("client_id") != client_id
    )
    if is_stale:
        st.warning(
            "⚠️ Saved titles belong to a previous cluster context. "
            "Clear and regenerate titles."
        )
        return

    st.divider()
    _display_saved_preview(titles, all_templates)

    st.divider()
    st.markdown("#### ✏️ Edit Titles")

    header_cols = st.columns([1, 2, 3, 4, 3, 2, 1])
    header_cols[0].markdown("**Slot**")
    header_cols[1].markdown("**Template**")
    header_cols[2].markdown("**Slot Label**")
    header_cols[3].markdown("**Title**")
    header_cols[4].markdown("**Slug**")
    header_cols[5].markdown("**Intent**")
    header_cols[6].markdown("**WC**")


    for p in titles.get("posts", []):
        slot_num = p.get("slot")
        tmpl_id = p.get("template_id", "")
        tmpl = all_templates.get(tmpl_id, {})
        emoji = tmpl.get("emoji", "")
        label = tmpl.get("label", tmpl_id)
        intent_obj = _normalize_intent(p.get("intent"))

        title_key = f"title_title_{slot_num}"
        slug_key = f"title_slug_{slot_num}"
        funnel_key = f"title_funnel_{slot_num}"
        search_key = f"title_search_intent_{slot_num}"
        outcome_key = f"title_reader_outcome_{slot_num}"
        cta_key = f"title_cta_mode_{slot_num}"
        wc_key = f"title_wc_{slot_num}"

        if title_key not in st.session_state:
            st.session_state[title_key] = p.get("title", "")
        if slug_key not in st.session_state:
            st.session_state[slug_key] = p.get("slug", "")
        if funnel_key not in st.session_state:
            st.session_state[funnel_key] = intent_obj["funnel_stage"]
        if search_key not in st.session_state:
            st.session_state[search_key] = intent_obj["search_intent"]
        if outcome_key not in st.session_state:
            st.session_state[outcome_key] = intent_obj["reader_outcome"]
        if cta_key not in st.session_state:
            st.session_state[cta_key] = intent_obj["cta_mode"]
        if wc_key not in st.session_state:
            st.session_state[wc_key] = int(p.get("word_count_target", 0) or 0)

        row = st.columns([1, 2, 3, 4, 3, 2, 1])
        row[0].markdown(f"**{slot_num}**")
        row[1].markdown(f"{emoji} {label}")
        row[2].markdown(p.get("slot_label", "—"))

        with row[3]:
            st.text_input("Title", key=title_key, label_visibility="collapsed")

        with row[4]:
            st.text_input("Slug", key=slug_key, label_visibility="collapsed")

        with row[5]:
            st.markdown(
                _intent_summary({
                    "funnel_stage": st.session_state.get(funnel_key, ""),
                    "search_intent": st.session_state.get(search_key, ""),
                })
            )

        with row[6]:
            st.number_input(
                "Word Count",
                key=wc_key,
                min_value=0,
                step=50,
                label_visibility="collapsed",
            )

        with st.expander(f"Intent details — Slot {slot_num}", expanded=False):
            c1, c2 = st.columns(2)
            with c1:
                st.selectbox(
                    "Funnel Stage",
                    options=sorted(_ALLOWED_FUNNEL_STAGES),
                    key=funnel_key,
                )
                st.selectbox(
                    "Search Intent",
                    options=sorted(_ALLOWED_SEARCH_INTENTS),
                    key=search_key,
                )
            with c2:
                st.selectbox(
                    "CTA Mode",
                    options=sorted(_ALLOWED_CTA_MODES),
                    key=cta_key,
                )
                st.text_input(
                    "Reader Outcome",
                    key=outcome_key,
                    help="What should the reader achieve after reading this post?",
                )

        if tmpl.get("operator_input_required"):
            st.caption("💡 This template usually benefits from operator voice refinement.")

        st.divider()

    # ── Save Titles button ────────────────────────────────────────────────────
    if st.button("💾 Save Titles", key="s5_save_titles", use_container_width=True):
        edited_posts = []
        for p in titles.get("posts", []):
            slot_num = p.get("slot")
            wc_raw = st.session_state.get(f"title_wc_{slot_num}", 0)
            try:
                wc_val = int(wc_raw)
            except (TypeError, ValueError):
                wc_val = 0

            edited_posts.append({
                "slot": slot_num,
                "template_id": p.get("template_id", ""),
                "role": p.get("role", ""),
                "slot_label": p.get("slot_label", ""),
                "title": str(st.session_state.get(f"title_title_{slot_num}", "")).strip(),
                "slug": str(st.session_state.get(f"title_slug_{slot_num}", "")).strip(),
                "intent": {
                    "funnel_stage": str(st.session_state.get(f"title_funnel_{slot_num}", "")).strip(),
                    "search_intent": str(st.session_state.get(f"title_search_intent_{slot_num}", "")).strip(),
                    "reader_outcome": str(st.session_state.get(f"title_reader_outcome_{slot_num}", "")).strip(),
                    "cta_mode": str(st.session_state.get(f"title_cta_mode_{slot_num}", "")).strip(),
                },
                "word_count_target": wc_val,
            })

        errors = _validate_posts(edited_posts)
        if errors:
            for err in errors:
                st.error(err)
        else:
            st.session_state.active_cluster_titles = {
                "cluster_id": brief["cluster_id"],
                "client_id": client_id,
                "posts": edited_posts,
            }
            st.session_state.active_cluster_links = None
            st.session_state.active_cluster_authorities = None
            st.success("✅ Titles saved successfully.")
            st.rerun()