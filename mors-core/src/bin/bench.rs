//! Benchmark nativo (sin Python): turnos/seg y partidas/seg.
//!
//! cargo run --release --bin bench -- [n_games]

use std::time::Instant;

use mors_core::balance::Balance;
use mors_core::sim::{simulate, Policy};

const ROLES: [&str; 5] = ["sherpa", "clasico", "investigador", "tecnico", "medico"];

fn main() {
    let n: u64 = std::env::args().nth(1).and_then(|a| a.parse().ok()).unwrap_or(100_000);
    println!("mors-core bench — {n} partidas por combinación\n");
    println!("{:<9} {:<13} {:>7} {:>10} {:>12} {:>11} {:>11}", "política", "rol", "cima %", "turnos", "ns/turno", "1 hilo s", "N hilos s");

    for policy in [Policy::Balanced, Policy::Rush] {
        for role in ROLES {
            let t = Instant::now();
            let seq = simulate(role, policy, n, 0, false, Balance::builtin());
            let t_seq = t.elapsed().as_secs_f64();

            let t = Instant::now();
            let par = simulate(role, policy, n, 0, true, Balance::builtin());
            let t_par = t.elapsed().as_secs_f64();
            assert_eq!(seq, par, "paralelo y secuencial deben dar lo mismo");

            println!(
                "{:<9} {:<13} {:>6.1}% {:>10} {:>12.1} {:>11.3} {:>11.3}",
                format!("{policy:?}").to_lowercase(),
                role,
                100.0 * seq.summits as f64 / seq.games as f64,
                seq.total_turns,
                t_seq * 1e9 / seq.total_turns as f64,
                t_seq,
                t_par,
            );
        }
    }
}
