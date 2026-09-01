"""Utility functions for loading and querying BlogOS template definitions."""

import json
from pathlib import Path
from functools import lru_cache


TEMPLATES_DIR = Path(__file__).parent.parent / "data" / "templates"
METADATA_DIR = Path(__file__).parent.parent / "data" / "metadata"


def load_template(template_id: str) -> dict:
    """Load and return a single template dict by its id string."""
    path = TEMPLATES_DIR / f"{template_id}.json"
    if not path.exists():
        raise FileNotFoundError(
            f"Template '{template_id}' not found. Expected file: {path}"
        )
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def load_all_templates() -> dict[str, dict]:
    """Load and return all 6 templates as a dict keyed by id, sorted alphabetically.

    data/templates/ must contain ONLY the six real template definitions.
    If a file here is missing an 'id' key, that's a real bug — fail loudly
    rather than silently skipping it, so a broken or misplaced file is
    never hidden. Non-template metadata (e.g. condensed Stage 3D metadata)
    belongs in data/metadata/, loaded via get_condensed_template_metadata().
    """
    templates: dict[str, dict] = {}
    for path in sorted(TEMPLATES_DIR.glob("*.json")):
        with path.open("r", encoding="utf-8") as f:
            template = json.load(f)
        if "id" not in template:
            raise KeyError(
                f"Template file '{path.name}' is missing a top-level 'id' key. "
                f"data/templates/ must contain only the six template definitions — "
                f"if this is metadata or a non-template file, move it to "
                f"data/metadata/ instead."
            )
        templates[template["id"]] = template
    return templates


@lru_cache(maxsize=1)
def get_condensed_template_metadata() -> dict:
    """Load the compact Stage 3D template metadata.

    This is a separate, smaller dataset (only ~12 fields per template)
    used exclusively by Stage 3D's slot-strategy prompt, keeping that
    Gemini call's token cost low. It intentionally lives outside
    data/templates/ so it is never picked up by load_all_templates().
    """
    path = METADATA_DIR / "condensed_template_metadata.json"
    if not path.exists():
        raise FileNotFoundError(
            f"Condensed template metadata not found. Expected file: {path}"
        )
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def get_selector_options() -> list[tuple[str, str]]:
    """Return (id, 'emoji label') tuples for all templates, for use in st.selectbox."""
    templates = load_all_templates()
    return [
        (t["id"], f"{t['emoji']} {t['label']}")
        for t in templates.values()
    ]


def get_support_templates() -> list[dict]:
    """Return only templates where role == 'support'."""
    templates = load_all_templates()
    return [t for t in templates.values() if t["role"] == "support"]


def get_locked_slots() -> dict[int, str]:
    """Return {slot_number: template_id} for all templates with a locked_to_slot value."""
    templates = load_all_templates()
    return {
        t["locked_to_slot"]: t["id"]
        for t in templates.values()
        if t["locked_to_slot"] is not None
    }


def get_max_one_templates() -> list[str]:
    """Return list of template ids where max_per_cluster == 1."""
    templates = load_all_templates()
    return [t["id"] for t in templates.values() if t["max_per_cluster"] == 1]


def get_slot_hint(template_id: str) -> str:
    """Return the gemini_slot_hint for a given template id."""
    return load_template(template_id).get("gemini_slot_hint", "")