"""El balance de balance.toml cumple los objetivos de dificultad.

Si cambiás el balance a propósito, recalibrá (bench/calibrate.py) y ajustá
TARGETS/EXPERT_BOT. Si falla sin que hayas querido cambiar la dificultad,
algo en el motor o en balance.toml movió el juego.
"""
import pytest

mors_core = pytest.importorskip("mors_core")

from bench.calibrate import EXPERT_BOT, TARGETS, rates, spec  # noqa: E402
from app import balance  # noqa: E402

TOLERANCE = 0.025


def test_expert_summit_rate_matches_difficulty_targets():
    got = rates(balance.CURRENT, spec(EXPERT_BOT), n=80_000, seed=99)
    off = {r: f"{got[r]:.1%} (objetivo {t:.0%})" for r, t in TARGETS.items() if abs(got[r] - t) > TOLERANCE}
    assert not off, f"roles fuera de objetivo: {off}"


def test_difficulty_order_is_respected():
    got = rates(balance.CURRENT, spec(EXPERT_BOT), n=80_000, seed=7)
    assert got["sherpa"] > got["tecnico"] > max(got["investigador"], got["medico"]) > got["clasico"]
