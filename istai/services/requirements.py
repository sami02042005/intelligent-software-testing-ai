"""Empreinte des exigences : détecte les User Stories modifiées."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable


def _as_dict(item: Any) -> dict:
    if isinstance(item, dict):
        return item
    return dict(item)


def compute_requirements_hash(
    story: Any, criteria: Iterable[Any], rules: Iterable[Any]
) -> str:
    story_dict = _as_dict(story)
    payload = {
        "id": story_dict.get("id"),
        "title": story_dict.get("title"),
        "description": story_dict.get("description"),
        "criteria": [
            {"code": c.get("code"), "description": c.get("description")}
            for c in (_as_dict(item) for item in criteria)
        ],
        "rules": [
            {"code": r.get("code"), "description": r.get("description")}
            for r in (_as_dict(item) for item in rules)
        ],
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
