"""Laboratorio de balance: compara una variante contra el balance actual.

Simula con mors_core (Rust) todos los roles con ambos bots, usando las mismas
semillas para la base y la variante, e imprime cuánto cambia cada tasa.

Ejemplos (desde la raíz del repo):

    PYTHONPATH=mors-backend python mors-backend/bench/balance_lab.py \\
        --set events.weights.death_zone.PULMONARY_EDEMA=0.3 \\
        --set roles.medico.ability_params.hp_event_mitigation=0.1

    PYTHONPATH=mors-backend python mors-backend/bench/balance_lab.py --file mi_variante.toml --games 500000

Los cambios se validan con el mismo esquema que el juego (app/balance.py).
"""
from __future__ import annotations

import argparse
import json
import time

import mors_core

from app import balance

POLICIES = ("balanced", "rush")


def parse_set(expr: str) -> dict:
    """'a.b.c=1.5' → {'a': {'b': {'c': 1.5}}}. El valor se lee como JSON si se puede."""
    path, _, raw = expr.partition("=")
    if not path or not _:
        raise argparse.ArgumentTypeError(f"esperaba clave=valor, recibí {expr!r}")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        value = raw
    out: dict = {}
    node = out
    keys = path.split(".")
    for k in keys[:-1]:
        node = node.setdefault(k, {})
    node[keys[-1]] = value
    return out


def merge(a: dict, b: dict) -> dict:
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict):
            merge(a[k], v)
        else:
            a[k] = v
    return a


def run(cfg: balance.Balance, games: int, seed: int) -> dict:
    data = cfg.to_dict()
    results = {}
    for policy in POLICIES:
        for role in cfg.roles:
            r = mors_core.simulate(role, policy, games, seed, True, balance=data)
            g = r["games"]
            results[(policy, role)] = {
                "summit": r["summits"] / g,
                "turns": r["total_turns"] / g,
                **{k.removeprefix("DEAD_").lower(): v / g for k, v in r["death_causes"].items()},
            }
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", action="append", default=[], type=parse_set, metavar="CLAVE=VALOR")
    ap.add_argument("--file", help="TOML completo de la variante")
    ap.add_argument("--games", type=int, default=200_000, help="partidas por rol y bot (default 200k)")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    base = balance.CURRENT
    variant = balance.load_balance(args.file) if args.file else base
    if args.set:
        changes: dict = {}
        for c in args.set:
            merge(changes, c)
        variant = variant.with_changes(changes)

    t = time.perf_counter()
    before = run(base, args.games, args.seed)
    after = run(variant, args.games, args.seed)
    total = 2 * len(POLICIES) * len(base.roles) * args.games

    print(f"{total:,} partidas en {time.perf_counter() - t:.1f}s\n")
    print(f"{'bot':<9}{'rol':<13}{'cima':>16}{'Δ':>8}   {'edema':>14}   {'caída':>14}   {'agotam.':>14}")
    for (policy, role), b in before.items():
        a = after[(policy, role)]
        print(
            f"{policy:<9}{role:<13}{b['summit']:>7.1%} → {a['summit']:>6.1%}{a['summit'] - b['summit']:>+8.1%}"
            f"   {b['edema']:>5.1%} → {a['edema']:>5.1%}   {b['fall']:>5.1%} → {a['fall']:>5.1%}"
            f"   {b['exhaustion']:>5.1%} → {a['exhaustion']:>5.1%}"
        )


if __name__ == "__main__":
    main()
