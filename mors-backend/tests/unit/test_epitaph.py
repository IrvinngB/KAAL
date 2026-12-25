from app.services.narrative_service import generate_epitaph


def test_epitaph_never_goes_above_the_summit():
    text = generate_epitaph(death_cause="DEAD_FALL", max_altitude=8730.0, turn=30, role="investigador")
    assert "8611m" in text
    assert "8730" not in text


def test_epitaph_keeps_real_altitude_below_the_summit():
    text = generate_epitaph(death_cause="DEAD_COLD", max_altitude=7160.0, turn=12)
    assert "7160m" in text
