"""Versioned, provider-independent prompt builder (FR-14, FR-21, NFR-08)."""

from pathlib import Path
from typing import Mapping, Any

PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "config" / "prompts"

# Explicit allowlist ensures test-only fields like ground_truth_risk are never sent.
ALLOWED_CASE_FIELDS = (
    "case_id",
    "student_reference",
    "leave_type",
    "start_date",
    "end_date",
    "days_requested",
    "supporting_document_provided",
    "submission_date",
    "reason",
)


def load_prompt_template(version: str = "v1") -> str:
    """Load a versioned prompt template from config/prompts/<version>.txt."""
    safe_version = Path(version).name
    if safe_version != version or not safe_version:
        raise ValueError("Invalid prompt version identifier.")
    path = PROMPTS_DIR / f"{safe_version}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Prompt template not found: {path.name}")
    return path.read_text(encoding="utf-8")


def build_prompt(case_data: Mapping[str, Any], version: str = "v1") -> str:
    """Build the assessment prompt using only approved leave request fields."""
    template = load_prompt_template(version)
    rendered = template
    for field_name in ALLOWED_CASE_FIELDS:
        value = case_data.get(field_name, "")
        rendered = rendered.replace("{" + field_name + "}", str(value))
    return rendered
