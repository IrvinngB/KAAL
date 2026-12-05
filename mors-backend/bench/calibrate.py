"""Herramientas de calibración del balance (sobre mors_core).

- `tune_bot(cfg)`: busca los umbrales del bot `smart` que más ganan con ese
  balance (un "jugador competente" que se adapta a las reglas).
- `rates(cfg, policy)`: tasa de cima por rol.

Uso típico: ver `python -m bench.calibrate --help` o importar desde un script.
"""
from __future__ import annotations

import mors_core

from app import balance

ROLES = ["sherpa", "clasico", "investigador", "tecnico", "medico"]
TARGETS = {"sherpa": 0.60, "tecnico": 0.45, "investigador": 0.35, "medico": 0.35, "clasico": 0.20}

# Bot experto encontrado con tune_bot() sobre el balance calibrado (dic 2026):
# espera el buen clima bajo los 7000 m y desde ahí sube con el combo cuerda fija sin detenerse.
EXPERT_BOT = {"camp": 35, "aggr": 85, "stage": 90, "force": 101, "dzmin": 0, "dzpush": 0, "secure": 9000, "rope": 7000, "ropekeep": 0, "ropeaggr": 20, "window": 1, "stagealt": 7000, "windowbad": 0, "highcamp": -1}

BOT_GRID = {
    "camp": [25, 35, 50, 65],
    "aggr": [70, 85, 101],
    "stage": [60, 75, 90, 101],
    "force": [80, 95, 101],
    "dzmin": [0, 10, 25],
    "dzpush": [0, 30, 60],
    "secure": [7000, 7500, 9000],
    "rope": [6000, 7000, 7600, 99999],
    "ropekeep": [0, 1],
    "ropeaggr": [20, 35, 50],
    "window": [1, 2, 3, 5],
    "stagealt": [7000, 8000],
    "windowbad": [0, 1],
    "highcamp": [-1, 0, 15, 30, 50],
}
BOT_START = {"camp": 50, "aggr": 101, "stage": 95, "force": 101, "dzmin": 10, "dzpush": 0, "secure": 9000,
             "rope": 99999, "ropekeep": 0, "ropeaggr": 35, "window": 1, "stagealt": 8000, "windowbad": 0, "highcamp": -1}


def spec(params: dict) -> str:
    return "smart:" + ",".join(f"{k}={v}" for k, v in params.items())


def rates(cfg: balance.Balance | dict, policy: str, n: int = 50_000, seed: int = 0, roles=ROLES) -> dict[str, float]:
    data = cfg.to_dict() if isinstance(cfg, balance.Balance) else cfg
    return {r: mors_core.simulate(r, policy, n, seed, True, balance=data)["summits"] / n for r in roles}


def tune_bot(
    cfg, n: int = 20_000, start: dict | None = None, passes: int = 2, seed: int = 1000, roles=ROLES
) -> tuple[dict, float]:
    """Búsqueda por coordenadas: maximiza la tasa media de cima de `roles`."""
    data = cfg.to_dict() if isinstance(cfg, balance.Balance) else cfg
    best = dict(start or BOT_START)

    def score(p):
        r = rates(data, spec(p), n, seed, roles=roles)
        return sum(r.values()) / len(r)

    best_score = score(best)
    for _ in range(passes):
        improved = False
        for k, values in BOT_GRID.items():
            for v in values:
                if v == best[k]:
                    continue
                cand = dict(best, **{k: v})
                s = score(cand)
                if s > best_score + 0.002:
                    best, best_score, improved = cand, s, True
        if not improved:
            break
    return best, best_score
