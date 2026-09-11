from __future__ import annotations

from string import Formatter
from typing import Any

from system.settings import PROMPT_CONFIG_PATH, load_yaml

REPORT_TEMPLATE_FIELDS = {
    "report_title",
    "generated_at",
    "generated_at_iso",
    "signal_count",
    "sections",
}
DEFAULT_REPORT_TITLE = "Rapport de veille RSS"

REQUIRED_PROMPTS = {
    ("assistant", "system"): {"context"},
    ("retrieval", "query_plan"): {"categories", "sources", "keys", "question"},
    ("summary", "section"): {"title", "references"},
    ("summary", "plan"): {"profile", "signals"},
}


def validate_prompt_config(config: Any) -> list[str]:
    if not isinstance(config, dict):
        return ["La racine des prompts doit être un objet"]
    errors = []
    report_title = config.get("summary", {}).get("report_title")
    if not isinstance(report_title, str) or not report_title.strip():
        errors.append("summary.report_title est requis")
    for (section, name), expected in REQUIRED_PROMPTS.items():
        prompts = config.get(section)
        template = prompts.get(name) if isinstance(prompts, dict) else None
        if not isinstance(template, str) or not template.strip():
            errors.append(f"{section}.{name} est requis")
            continue
        try:
            fields = {
                field
                for _, field, _, _ in Formatter().parse(template)
                if field is not None
            }
        except ValueError as exc:
            errors.append(f"{section}.{name} est invalide : {exc}")
            continue
        if fields != expected:
            errors.append(
                f"{section}.{name} attend les variables {sorted(expected)}, "
                f"reçu {sorted(fields)}"
            )
    return errors


def load_report_title() -> str:
    config = load_yaml(PROMPT_CONFIG_PATH)
    summary = config.get("summary") if isinstance(config, dict) else None
    title = summary.get("report_title") if isinstance(summary, dict) else None
    if not isinstance(title, str) or not title.strip():
        return DEFAULT_REPORT_TITLE
    return title.strip()


def validate_report_template(template: Any) -> list[str]:
    if not isinstance(template, str) or not template.strip():
        return ["Le template de rapport doit être une chaîne non vide"]
    try:
        fields = {
            field for _, field, _, _ in Formatter().parse(template) if field is not None
        }
    except ValueError as exc:
        return [f"Template de rapport invalide : {exc}"]
    if fields != REPORT_TEMPLATE_FIELDS:
        return [
            f"Le template attend les variables {sorted(REPORT_TEMPLATE_FIELDS)}, "
            f"reçu {sorted(fields)}"
        ]
    return []


def load_prompt(section: str, name: str, **values: Any) -> str:
    config = load_yaml(PROMPT_CONFIG_PATH)
    prompts = config.get(section)
    template = prompts.get(name) if isinstance(prompts, dict) else None
    if not isinstance(template, str) or not template.strip():
        raise ValueError(f"Prompt manquant ou vide : {section}.{name}")
    try:
        return template.format(**values)
    except (KeyError, ValueError) as exc:
        raise ValueError(
            f"Variables invalides dans le prompt {section}.{name}: {exc}"
        ) from exc
