"""Model tiering: the Chief of Staff is deliberately smarter than any one
specialist (Section: "the Chief of Staff needs to be smarter than the
rest"). It's the only agent reasoning across all five domains at once —
combining structured results, catching cross-agent conflicts, deciding
what actually needs the user's attention — so it gets a strictly more
capable model and (when the model supports it) a higher reasoning effort
than the specialists, each of which only ever works one bounded domain at
a time and can run faster/cheaper.
"""
from __future__ import annotations

from typing import Optional

from agents import ModelSettings
from openai.types.shared import Reasoning

from app.config import get_settings


def _model_settings(reasoning_effort: Optional[str]) -> Optional[ModelSettings]:
    if reasoning_effort is None:
        return None
    return ModelSettings(reasoning=Reasoning(effort=reasoning_effort))


def chief_of_staff_model_kwargs() -> dict:
    settings = get_settings()
    kwargs: dict = {"model": settings.chief_of_staff_model}
    model_settings = _model_settings(settings.chief_of_staff_reasoning_effort)
    if model_settings is not None:
        kwargs["model_settings"] = model_settings
    return kwargs


def specialist_model_kwargs() -> dict:
    settings = get_settings()
    kwargs: dict = {"model": settings.specialist_model}
    model_settings = _model_settings(settings.specialist_reasoning_effort)
    if model_settings is not None:
        kwargs["model_settings"] = model_settings
    return kwargs
