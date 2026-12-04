"""Compatibilidad: la lógica de eventos ahora vive en app.core.events."""
from app.core.events import (  # noqa: F401
    EVENT_DEFINITIONS,
    _base_event_chance,
    _can_second_wind,
    roll_event,
)
