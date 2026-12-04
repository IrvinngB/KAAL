"""Benchmarks Python vs Rust para el motor de MORS/KAAL.

    cd mors-core && maturin develop --release
    PYTHONPATH=mors-backend python mors-backend/bench/run_benchmarks.py

Mide tres cosas:
  1. Latencia de UN turno (lo que pasa en cada request de la API).
  2. Latencia del endpoint HTTP completo, para ver qué parte es el motor.
  3. Throughput de simulación masiva (partidas completas con bots).
"""
from __future__ import annotations

import json
import os
import platform
import random
import statistics
import sys
import time
from pathlib import Path

import mors_core

from bench.rust_adapter import MECHANIC_FIELDS, rust_play_turn, rust_turn_dict
from app.core.turn import resolve_turn
from bench.sim_py import POLICY_FNS, ROLE_IDS, new_game, play_game, play_turn

random.seed(1234)
OUT = Path(__file__).with_name("results.json")


def ns_per_call(fn, items, repeat: int = 5) -> float:
    """Mediana de `repeat` corridas, en ns por llamada."""
    runs = []
    for _ in range(repeat):
        t = time.perf_counter_ns()
        for it in items:
            fn(it)
        runs.append((time.perf_counter_ns() - t) / len(items))
    return statistics.median(runs)


def sample_states(n: int = 300):
    """Estados reales de mitad de partida (todas las fases y roles)."""
    out = []
    while len(out) < n:
        role = random.choice(ROLE_IDS)
        s = new_game(role)
        while s.status.value == "ALIVE" and s.turn < 200:
            a = POLICY_FNS["balanced"](s)
            if random.random() < 0.15:
                out.append((s, a))
            s = play_turn(s, a)
    return out[:n]


def bench_single_turn() -> dict:
    items = sample_states()
    dict_items = [(s.model_dump(include=MECHANIC_FIELDS), a.value) for s, a in items]

    # Igual que en producción: resolve_turn deriva el azar de (seed, rng_step)
    py = ns_per_call(lambda it: resolve_turn(it[0], it[1]), items)
    rs_pyd = ns_per_call(lambda it: rust_play_turn(it[0], it[1].value), items)
    rs_dict = ns_per_call(lambda it: rust_turn_dict(it[0], it[1]), dict_items)
    dump_only = ns_per_call(lambda it: it[0].model_dump(include=MECHANIC_FIELDS), items)

    r = mors_core.simulate("medico", "balanced", 20_000, 0, False)
    t = time.perf_counter_ns()
    r = mors_core.simulate("medico", "balanced", 20_000, 0, False)
    native = (time.perf_counter_ns() - t) / r["total_turns"]
    return {
        "python_engine_ns": py,
        "rust_via_pydantic_ns": rs_pyd,
        "rust_via_dict_ns": rs_dict,
        "pydantic_dump_only_ns": dump_only,
        "rust_native_ns": native,
    }


def bench_http(n: int = 1500) -> dict:
    from fastapi.testclient import TestClient
    from app.main import api

    with TestClient(api) as client:
        lat = []
        sid = None
        for _ in range(n):
            if sid is None:
                sid = client.post("/game/new", json={"role": "medico"}).json()["session_id"]
            t = time.perf_counter_ns()
            res = client.post("/game/turn", json={"session_id": sid, "action": "REST"})
            lat.append(time.perf_counter_ns() - t)
            if res.status_code != 200 or res.json().get("is_terminal"):
                sid = None
    lat.sort()
    return {"http_turn_p50_ns": lat[len(lat) // 2], "http_turn_p95_ns": lat[int(len(lat) * 0.95)]}


def bench_monte_carlo(py_games: int = 1000, rs_games: int = 1_000_000) -> list[dict]:
    rows = []
    for role in ROLE_IDS:
        t = time.perf_counter()
        py_res = [play_game(role, "balanced") for _ in range(py_games)]
        py_s = time.perf_counter() - t
        py_turns = sum(r["turns"] for r in py_res)

        t = time.perf_counter()
        mors_core.simulate(role, "balanced", py_games, 0, False)
        rs_seq_s = time.perf_counter() - t

        t = time.perf_counter()
        big = mors_core.simulate(role, "balanced", rs_games, 0, True)
        rs_big_s = time.perf_counter() - t

        rows.append({
            "role": role,
            "python_games_per_s": py_games / py_s,
            "python_us_per_turn": py_s / py_turns * 1e6,
            "rust_1thread_games_per_s": py_games / rs_seq_s,
            "rust_parallel_games_per_s": rs_games / rs_big_s,
            "rust_big_seconds": rs_big_s,
            "summit_rate": big["summits"] / big["games"],
            "avg_turns": big["total_turns"] / big["games"],
            "death_causes": {k: v / big["games"] for k, v in big["death_causes"].items()},
        })
    return rows


def main() -> None:
    env = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cpus": os.cpu_count(),
    }
    print("Entorno:", env)
    single = bench_single_turn()
    print("\n== Un turno ==")
    for k, v in single.items():
        print(f"  {k:<26} {v / 1000:>10.2f} µs")
    http = bench_http()
    print("\n== Endpoint POST /game/turn (TestClient) ==")
    for k, v in http.items():
        print(f"  {k:<26} {v / 1000:>10.2f} µs")
    mc = bench_monte_carlo()
    print("\n== Monte Carlo (bot balanced) ==")
    for r in mc:
        print(
            f"  {r['role']:<13} py {r['python_games_per_s']:>8.0f} p/s | rs 1h {r['rust_1thread_games_per_s']:>10.0f} p/s"
            f" | rs Nh {r['rust_parallel_games_per_s']:>10.0f} p/s | cima {r['summit_rate']:.1%}"
        )
    OUT.write_text(json.dumps({"env": env, "single_turn": single, "http": http, "monte_carlo": mc}, indent=2))
    print(f"\nGuardado en {OUT}")


if __name__ == "__main__":
    main()
