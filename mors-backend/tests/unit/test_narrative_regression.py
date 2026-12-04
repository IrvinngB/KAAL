"""Regresión: generate_narrative fallaba con willpower < 50 y narrativa previa."""
import pytest

from app.services.narrative_service import generate_narrative


@pytest.mark.parametrize("willpower", [5.0, 30.0, 49.0])
def test_low_willpower_with_previous_narrative_does_not_crash(willpower: float) -> None:
    text = generate_narrative(
        action="REST",
        deltas={},
        event=None,
        willpower=willpower,
        altitude=7200.0,
        weather="CLEAR",
        role="medico",
        turn=12,
        last_narrative="Descansás contra la roca.",
    )
    assert isinstance(text, str) and text
