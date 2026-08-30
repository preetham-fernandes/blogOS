"""Utility functions for loading and querying BlogOS template definitions."""

import json
from pathlib import Path
from functools import lru_cache

TEMPLATES_DIR = Path(__file__).parent.parent / "data" / "templates"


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
    """Load and return all templates as a dict keyed by id, sorted alphabetically."""
    templates: dict[str, dict] = {}
    for path in sorted(TEMPLATES_DIR.glob("*.json")):
        with path.open("r", encoding="utf-8") as f:
            template = json.load(f)
        # Skip any non-template JSON (e.g. condensed metadata) that doesn't have an 'id'
        if "id" not in template:
            # Optional: print a one-time warning so you know which file is being skipped
            print(f"[templates] Skipping non-template JSON file without 'id': {path.name}")
            continue
        templates[template["id"]] = template
    return templates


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