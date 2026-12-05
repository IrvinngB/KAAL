//! mors-core: motor de MORS/KAAL en Rust.
//!
//! - `engine`, `weather`, `events`: port 1:1 de la mecánica de `mors-backend`.
//! - `balance`: los números del juego, desde `mors-backend/app/balance.toml`.
//! - `sim`: turno completo, bots y simulación masiva (Monte Carlo).
//! - Con la feature `python`, se compila como módulo `mors_core` vía PyO3.

pub mod balance;
pub mod engine;
pub mod events;
pub mod model;
pub mod rng;
pub mod sim;
pub mod weather;

#[cfg(feature = "python")]
mod python {
    use pyo3::exceptions::PyValueError;
    use pyo3::prelude::*;
    use pyo3::types::PyDict;
    use pythonize::{depythonize, pythonize};

    use crate::balance::{Balance, RawBalance};
    use crate::model::{ActionType, GameState};
    use crate::rng::SplitMix64;
    use crate::sim::{self, Policy};

    /// `None` → balance incluido al compilar. Si no, un dict con el esquema de
    /// balance.toml (p. ej. `app.balance.CURRENT.to_dict()`).
    fn resolve_balance(balance: Option<&Bound<'_, PyAny>>) -> PyResult<Balance> {
        match balance {
            None => Ok(Balance::builtin().clone()),
            Some(obj) => {
                let raw: RawBalance =
                    depythonize(obj).map_err(|e| PyValueError::new_err(format!("balance inválido: {e}")))?;
                Balance::from_raw(raw).map_err(PyValueError::new_err)
            }
        }
    }

    fn parse_policy(p: &str) -> PyResult<Policy> {
        Policy::parse(p).ok_or_else(|| PyValueError::new_err(format!("Política inválida: {p}")))
    }

    fn final_summary<'py>(py: Python<'py>, s: &GameState) -> PyResult<Bound<'py, PyDict>> {
        let d = PyDict::new(py);
        d.set_item("status", s.status.as_str())?;
        d.set_item("death_cause", s.death_cause.map(|c| c.as_str()).unwrap_or(""))?;
        d.set_item("turns", s.turn)?;
        d.set_item("max_altitude", s.player.max_altitude_reached)?;
        d.set_item("hp", s.player.hp)?;
        d.set_item("stamina", s.player.stamina)?;
        d.set_item("body_temp", s.player.body_temp)?;
        d.set_item("willpower", s.player.willpower)?;
        d.set_item("altitude", s.player.altitude)?;
        d.set_item("food", s.consumables.food_rations)?;
        d.set_item("gas", s.consumables.gas_canisters)?;
        d.set_item("oxygen_tanks", s.consumables.oxygen_tanks)?;
        d.set_item("oxygen_pct", s.consumables.oxygen_pct)?;
        d.set_item("rope", s.consumables.rope_sections)?;
        Ok(d)
    }

    /// Juega una partida completa con un bot y devuelve el resumen final.
    #[pyfunction]
    #[pyo3(signature = (role, policy, seed, balance=None))]
    fn play_game<'py>(
        py: Python<'py>,
        role: &str,
        policy: &str,
        seed: u64,
        balance: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyDict>> {
        let pol = parse_policy(policy)?;
        let cfg = resolve_balance(balance)?;
        let s = sim::play_game(role, pol, seed, &cfg);
        final_summary(py, &s)
    }

    /// Simula `n_games` partidas (Monte Carlo). Libera el GIL mientras corre.
    #[pyfunction]
    #[pyo3(signature = (role, policy, n_games, seed=0, parallel=true, balance=None))]
    fn simulate<'py>(
        py: Python<'py>,
        role: &str,
        policy: &str,
        n_games: u64,
        seed: u64,
        parallel: bool,
        balance: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyDict>> {
        let pol = parse_policy(policy)?;
        let cfg = resolve_balance(balance)?;
        let role_owned = role.to_string();
        let r = py.detach(move || sim::simulate(&role_owned, pol, n_games, seed, parallel, &cfg));
        let d = PyDict::new(py);
        d.set_item("games", r.games)?;
        d.set_item("summits", r.summits)?;
        d.set_item("deaths", r.deaths)?;
        d.set_item("abandoned", r.abandoned)?;
        d.set_item("total_turns", r.total_turns)?;
        d.set_item("avg_max_altitude", r.sum_max_altitude / r.games.max(1) as f64)?;
        let causes = PyDict::new(py);
        for (name, n) in ["DEAD_EXHAUSTION", "DEAD_COLD", "DEAD_FALL", "DEAD_STORM", "DEAD_EDEMA"]
            .iter()
            .zip(r.death_causes)
        {
            causes.set_item(*name, n)?;
        }
        d.set_item("death_causes", causes)?;
        let actions = PyDict::new(py);
        let names = [
            "ADVANCE_NORMAL", "ADVANCE_AGGRESSIVE", "SECURE_ROUTE", "CAMP", "USE_OXYGEN",
            "EAT", "DESCEND", "REST", "USE_FREE_HEAL", "TOGGLE_OXYGEN",
        ];
        for (name, n) in names.iter().zip(r.action_counts) {
            actions.set_item(*name, n)?;
        }
        d.set_item("action_counts", actions)?;
        d.set_item("turns_high", r.turns_high)?;
        Ok(d)
    }

    /// Un turno completo (motor + clima + evento) sobre un estado en dict.
    /// Pensado para que FastAPI lo llame por request.
    #[pyfunction]
    #[pyo3(signature = (state, action, seed, balance=None))]
    fn process_turn<'py>(
        py: Python<'py>,
        state: &Bound<'py, PyAny>,
        action: &str,
        seed: u64,
        balance: Option<&Bound<'py, PyAny>>,
    ) -> PyResult<Bound<'py, PyDict>> {
        let cfg_owned;
        let cfg: &Balance = match balance {
            None => Balance::builtin(),
            Some(_) => {
                cfg_owned = resolve_balance(balance)?;
                &cfg_owned
            }
        };
        let mut s: GameState = depythonize(state).map_err(|e| PyValueError::new_err(e.to_string()))?;
        let act = ActionType::parse(action).ok_or_else(|| PyValueError::new_err(format!("Invalid action: {action}")))?;
        let mut rng = SplitMix64::new(seed);
        let out = sim::play_turn(&mut s, act, &mut rng, cfg).map_err(|e| PyValueError::new_err(e.message()))?;

        let d = PyDict::new(py);
        d.set_item("state", pythonize(py, &s).map_err(|e| PyValueError::new_err(e.to_string()))?)?;
        d.set_item("deltas", pythonize(py, &out.deltas).map_err(|e| PyValueError::new_err(e.to_string()))?)?;
        match out.event {
            Some(ev) => {
                let e = PyDict::new(py);
                e.set_item("event_type", pythonize(py, &ev.event_type).map_err(|e| PyValueError::new_err(e.to_string()))?)?;
                e.set_item("narrative_idx", ev.narrative_idx)?;
                e.set_item("hp_delta", ev.effect.hp_delta)?;
                e.set_item("stamina_delta", ev.effect.stamina_delta)?;
                e.set_item("temp_delta", ev.effect.temp_delta)?;
                e.set_item("willpower_delta", ev.effect.willpower_delta)?;
                e.set_item("oxygen_delta", ev.effect.oxygen_delta)?;
                e.set_item("rope_delta", ev.effect.rope_delta)?;
                d.set_item("event", e)?;
            }
            None => d.set_item("event", py.None())?,
        }
        d.set_item("warnings", out.warnings)?;
        Ok(d)
    }

    #[pymodule]
    fn mors_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
        m.add_function(wrap_pyfunction!(play_game, m)?)?;
        m.add_function(wrap_pyfunction!(simulate, m)?)?;
        m.add_function(wrap_pyfunction!(process_turn, m)?)?;
        Ok(())
    }
}
