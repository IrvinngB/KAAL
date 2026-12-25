from fastapi.testclient import TestClient

from app import balance
from app.main import api
from app.services.rules_service import rules_summary


def test_rules_come_from_the_balance_file():
    r = rules_summary()
    B = balance.CURRENT
    assert r["altitude"]["summit"] == B.altitude.summit
    assert r["hypoxia"]["high"] == B.hypoxia.hp_per_turn_high
    assert r["fixed_ropes"]["advances"] == B.actions.secure_route.route_turns - 1
    assert r["aggressive"]["damage_max"] == B.actions.fall.damage_min + B.actions.fall.damage_range
    assert set(r["weather"]) == {"CLEAR", "CLOUDY", "WIND", "STORM", "WHITEOUT"}


def test_rules_endpoint():
    res = TestClient(api).get("/game/rules")
    assert res.status_code == 200
    assert res.json() == rules_summary()
