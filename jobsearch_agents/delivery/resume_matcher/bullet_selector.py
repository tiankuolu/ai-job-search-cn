"""Resume Matcher bullet selection, adapted from srbhr/Resume-Matcher 959e4587."""
# Apache License 2.0. See LICENSE in this directory.

import copy
from dataclasses import dataclass
from typing import Any

SELECTABLE_SECTIONS = ("workExperience", "personalProjects")
BulletKey = tuple[str, int, int]  # (section, entry_index, bullet_index)


@dataclass
class BulletSelection:
    data: dict[str, Any]
    scores: dict[BulletKey, float]
    bullets_before: int
    bullets_after: int


def bullet_path(section: str, entry_index: int, bullet_index: int) -> str:
    """Diff-style path for one bullet, e.g. workExperience[0].description[2]."""
    return f"{section}[{entry_index}].description[{bullet_index}]"


def _entries(
    data: dict[str, Any], section: str
) -> list[tuple[int, dict[str, Any], list[Any]]]:
    entries = data.get(section)
    if not isinstance(entries, list):
        return []
    found: list[tuple[int, dict[str, Any], list[Any]]] = []
    for entry_index, entry in enumerate(entries):
        if isinstance(entry, dict) and isinstance(entry.get("description"), list):
            found.append((entry_index, entry, entry["description"]))
    return found


def iter_bullet_rows(
    data: dict[str, Any],
) -> list[tuple[BulletKey, str, dict[str, Any]]]:
    """Every bullet in the selectable sections with its key, text and entry."""
    rows: list[tuple[BulletKey, str, dict[str, Any]]] = []
    for section in SELECTABLE_SECTIONS:
        for entry_index, entry, description in _entries(data, section):
            for bullet_index, row in enumerate(description):
                rows.append(((section, entry_index, bullet_index), str(row), entry))
    return rows


def _keep_rows(entry: dict[str, Any], keep: list[int]) -> None:
    rows = entry["description"]
    styles = entry.get("descriptionStyles")
    entry["description"] = [rows[i] for i in keep]
    if isinstance(styles, list):
        entry["descriptionStyles"] = [
            styles[i] if i < len(styles) else "bullet" for i in keep
        ]


def select_bullets(
    data: dict[str, Any],
    scores: dict[BulletKey, float],
    max_per_entry: int | None,
) -> BulletSelection:
    """Keep the top-N bullets per entry by (score desc, index asc), in original order.

    ``max_per_entry=None`` keeps every bullet (scores are still carried over for
    page fitting).
    """
    result = copy.deepcopy(data)
    new_scores: dict[BulletKey, float] = {}
    before = 0
    after = 0
    for section in SELECTABLE_SECTIONS:
        for entry_index, entry, description in _entries(result, section):
            before += len(description)
            ranked = sorted(
                range(len(description)),
                key=lambda i: (-scores.get((section, entry_index, i), 0.0), i),
            )
            keep = sorted(ranked[:max_per_entry])
            if len(keep) < len(description):
                _keep_rows(entry, keep)
            for new_index, old_index in enumerate(keep):
                new_scores[(section, entry_index, new_index)] = scores.get(
                    (section, entry_index, old_index), 0.0
                )
            after += len(keep)
    return BulletSelection(result, new_scores, before, after)

