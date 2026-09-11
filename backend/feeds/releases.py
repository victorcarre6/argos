from __future__ import annotations

import re

VISIBLE_RELEASE_IMPORTANCE = {"major", "important"}

_PRERELEASE = re.compile(
    r"\b(alpha|beta|preview|nightly|snapshot|canary|experimental)\b|"
    r"(?:^|[.\-_])(?:rc|dev)\d*(?:$|[.\-_\s])",
    re.IGNORECASE,
)
_CRITICAL_SECURITY = re.compile(
    r"\b(critical security|critical vulnerability|remote code execution|rce|"
    r"privilege escalation|authentication bypass|actively exploited|zero[ -]day)\b|"
    r"\bcritical\b.{0,40}\bCVE-\d{4}-\d+\b|"
    r"\bCVE-\d{4}-\d+\b.{0,40}\bcritical\b",
    re.IGNORECASE,
)
_STRUCTURAL = re.compile(
    r"\b(breaking changes?|backwards? incompatible|migration required|"
    r"new architecture|architecture overhaul|complete rewrite|API redesign|"
    r"end of support|end of life|long[- ]term support|LTS release)\b",
    re.IGNORECASE,
)
_MAINTENANCE = re.compile(
    r"\b(bug fixes?|maintenance release|dependency updates?|documentation fixes?|"
    r"patch release|hotfix|chores?)\b",
    re.IGNORECASE,
)
_SEMVER = re.compile(r"(?<![\w.])v?(\d+)\.(\d+)(?:\.(\d+))?(?![\w.])", re.I)
_MAJOR_LABEL = re.compile(
    r"(?<!\w)(?:v|version\s+|release\s+)(\d+)(?![\w.])", re.IGNORECASE
)


def classify_release(title: str, summary: str) -> tuple[str, str]:
    text = f"{title}\n{summary}"
    if _PRERELEASE.search(text):
        return "prerelease", "prerelease_marker"
    if _CRITICAL_SECURITY.search(text):
        return "important", "critical_security_fix"
    if _STRUCTURAL.search(text):
        return "important", "structural_change"

    versions = [
        (int(match.group(1)), int(match.group(2)), int(match.group(3) or 0))
        for match in _SEMVER.finditer(text)
        if int(match.group(1)) < 100
    ]
    if versions:
        major, minor, patch = versions[0]
        if major >= 20 and 1 <= minor <= 12 and patch == 0:
            return "unknown", "calendar_version"
        if major >= 1 and minor == 0 and patch == 0:
            return "major", "stable_major_version"
        if patch > 0:
            return "patch", "patch_version"
        return "minor", "minor_version"
    labelled_major = _MAJOR_LABEL.search(text)
    if labelled_major and 1 <= int(labelled_major.group(1)) < 100:
        return "major", "stable_major_version"
    if _MAINTENANCE.search(text):
        return "patch", "maintenance_keywords"
    return "unknown", "no_recognized_version"


def release_classification(
    title: str, summary: str, tags: list[str]
) -> tuple[str | None, str | None]:
    if "releases" not in tags:
        return None, None
    return classify_release(title, summary)
