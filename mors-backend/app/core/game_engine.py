import random
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.models.enums import (
    ActionType,
    DeathCause,
    SessionStatus,
    WeatherState,
    WEATHER_MODIFIERS,
)
from app.models.game_state import Consumables, GameState, PlayerStats, TurnDeltas
from app.models.roles import RoleSpecialAbility
from app.models.roles_registry import ROLES


def _validate_action(state: GameState, action: ActionType) -> None:
    """Validate that an action is possible given the current game state.
    
    Raises ValueError with a user-friendly message if the action cannot be performed.
    """
    if action == ActionType.EAT and state.consumables.food_rations <= 0:
        raise ValueError("Sin raciones de comida. No podés comer si no tenés provisiones.")
    if action == ActionType.USE_OXYGEN and state.consumables.oxygen_tanks <= 0:
        raise ValueError("Sin tanques de oxígeno. No podés usar oxígeno suplementario sin tanques disponibles.")
    if action == ActionType.SECURE_ROUTE and state.consumables.rope_sections <= 0:
        raise ValueError("Sin cuerdas disponibles. No podés asegurar la ruta sin secciones de cuerda.")
    if action == ActionType.USE_FREE_HEAL:
        if state.role not in ROLES or ROLES[state.role].special_ability != RoleSpecialAbility.MEDICO_FREE_HEAL:
            raise ValueError("Tu rol no tiene la habilidad de curación gratuita.")
        if state.free_heal_used:
            raise ValueError("Curación gratuita ya utilizada. Solo podés usarla una vez por expedición.")
    if action in (ActionType.ADVANCE_NORMAL, ActionType.ADVANCE_AGGRESSIVE):
        weather = WeatherState(state.weather) if isinstance(state.weather, str) else state.weather
        if weather == WeatherState.WHITEOUT and state.consumables.rope_sections == 0:
            raise ValueError(
                "Visibilidad cero por ventisca. No podés avanzar sin una ruta asegurada con cuerdas."
            )


def _check_warnings(state: GameState, action: ActionType) -> list[str]:
    """Check for non-fatal warnings about action consequences.
    
    Returns a list of warning message strings (empty if no warnings).
    """
    warnings: list[str] = []
    weather = WeatherState(state.weather) if isinstance(state.weather, str) else state.weather

    if action == ActionType.CAMP and weather in (WeatherState.STORM, WeatherState.WHITEOUT) and state.consumables.gas_canisters <= 0:
        warnings.append(
            "Acampar sin gas en esta tormenta puede ser letal. Tu carpa no resistirá el frío extremo sin calefacción."
        )

    return warnings


SUMMIT_ALTITUDE = 8611.0
DEATH_ZONE = 8000.0
STARTING_ALTITUDE = 5200.0
BASE_STAMINA_COST = 12.0  # Reduced from 15 → more forgiving base cost
AGGRESSIVE_ALTITUDE_GAIN = 280.0
NORMAL_ALTITUDE_GAIN = 150.0
DESCENT_ALTITUDE = 200.0


@dataclass
class RoleModifiers:
    """Único lugar donde se traducen las habilidades de un rol a números del motor.

    Todos los defaults = comportamiento clásico (sin habilidad).
    """
    stamina_cost_multiplier: float = 1.0
    fall_chance_multiplier: float = 1.0
    altitude_threshold: int = 0
    altitude_stamina_discount: float = 1.0
    free_heal_amount: int = 0
    forecast_reliability_bonus: float = 0.0
    hp_event_mitigation: float = 0.0


def _oxygen_mod(oxygen_pct: float, altitude: float, valve_open: bool = False) -> float:
    if valve_open and oxygen_pct > 0:
        return 0.75
    
    base_mod = 1.0
    if oxygen_pct > 50:
        base_mod = 0.8
    elif oxygen_pct < 30:
        base_mod = 1.4
        
    if altitude >= 7000.0:
        return base_mod * 1.3
    return base_mod


def _willpower_penalty(willpower: float) -> float:
    if willpower >= 30:
        return 1.0
    elif willpower >= 20:
        return 1.05
    elif willpower >= 10:
        return 1.15
    else:
        return 1.25


def _stamina_cost(
    altitude: float,
    weather: WeatherState,
    oxygen_pct: float,
    willpower: float,
    oxygen_valve_open: bool = False,
    stamina_cost_multiplier: float = 1.0,
) -> float:
    altitude_factor = 1 + (altitude / 8000) ** 2
    weather_mod = WEATHER_MODIFIERS[weather]
    ox_mod = _oxygen_mod(oxygen_pct, altitude, oxygen_valve_open)
    wp_mod = _willpower_penalty(willpower)
    return BASE_STAMINA_COST * altitude_factor * weather_mod * ox_mod * wp_mod * stamina_cost_multiplier


def _night_penalty(is_night: bool) -> float:
    return 1.3 if is_night else 1.0


def _body_temp_delta(
    altitude: float,
    weather: WeatherState,
    is_night: bool,
    route_secured: int,
) -> float:
    # Reduced base drop: 0.05°C/turn (was 0.1) — a well-equipped climber manages cold
    base_drop = 0.05
    altitude_factor = (altitude - STARTING_ALTITUDE) / 1000.0
    weather_factor = WEATHER_MODIFIERS[weather] - 1.0
    night_factor = 0.15 if is_night else 0.0  # Night is harsher but not extreme
    secured_reduction = min(0.08, route_secured * 0.015)

    delta = -(base_drop + altitude_factor * 0.03 + weather_factor * 0.08 + night_factor - secured_reduction)
    return max(delta, -4.0)


def _willpower_delta(
    altitude: float,
    turn: int,
    turns_above_8000: int,
    is_night: bool,
    weather: WeatherState,
    oxygen_flowing: bool = False,
) -> float:
    base = 0.5
    altitude_factor = (altitude - STARTING_ALTITUDE) / 1000.0
    night_factor = 0.3 if is_night else 0.0
    death_zone_factor = turns_above_8000 * 0.15

    alt_penalty = altitude_factor * 0.1
    dz_penalty = death_zone_factor
    if oxygen_flowing:
        alt_penalty *= 0.5
        dz_penalty *= 0.5

    delta = -(base + alt_penalty + night_factor + dz_penalty)
    if weather == WeatherState.WHITEOUT:
        delta -= 1.0
    return max(delta, -15.0)


def _camp_stamina_recovery(weather: WeatherState, is_night: bool) -> float:
    """CAMP recovers stamina. Amount depends on conditions."""
    base_recovery = 30.0
    if weather == WeatherState.CLEAR:
        base_recovery = 40.0
    elif weather in (WeatherState.STORM, WeatherState.WHITEOUT):
        base_recovery = 15.0
    if is_night:
        base_recovery *= 0.85
    return base_recovery


def _camp_temp_recovery(has_gas: bool, weather: WeatherState) -> float:
    """CAMP temperature recovery. Gas heats the tent, making a significant difference."""
    base = 3.0
    if has_gas:
        base += 2.0  # Gas canisters provide meaningful heating
    if weather in (WeatherState.STORM, WeatherState.WHITEOUT):
        base -= 1.0  # Storm reduces heating effectiveness
    return max(base, 1.0)


def _eat_stamina_recovery(altitude: float) -> float:
    """EAT recovery scales down at altitude (body absorbs less at high altitude)."""
    if altitude >= DEATH_ZONE:
        return 10.0
    elif altitude >= 7000:
        return 15.0
    return 20.0


def _process_action(
    state: GameState,
    action: ActionType,
    is_night: bool,
    role_mod: RoleModifiers | None = None,
    rng=random,
) -> tuple[GameState, TurnDeltas]:
    if role_mod is None:
        role_mod = RoleModifiers()

    # Copia equivalente a model_copy(deep=True) pero ~5× más barata: player y
    # consumables solo tienen primitivos y narrative_log es una lista de str
    # (inmutables). El deepcopy recorría todo el log en cada turno y su costo
    # crecía con la partida.
    new_state = state.model_copy(update={
        "player": state.player.model_copy(),
        "consumables": state.consumables.model_copy(),
        "narrative_log": list(state.narrative_log),
    })
    deltas = TurnDeltas()

    # TOGGLE_OXYGEN es una acción libre: solo gira la válvula. No pasa el turno,
    # no cuenta como turno en la zona de la muerte, ni avanza clima ni eventos.
    if action == ActionType.TOGGLE_OXYGEN:
        new_state.consumables.oxygen_valve_open = not new_state.consumables.oxygen_valve_open
        return new_state, deltas

    new_state.turn += 1

    if action != ActionType.ADVANCE_AGGRESSIVE:
        new_state.player.consecutive_aggressive_actions = 0

    weather = WeatherState(state.weather) if isinstance(state.weather, str) else state.weather
    weather_mod = WEATHER_MODIFIERS[weather]

    # Check Técnico altitude discount
    altitude_mult = role_mod.stamina_cost_multiplier
    if role_mod.altitude_threshold > 0 and new_state.player.altitude >= role_mod.altitude_threshold:
        altitude_mult *= role_mod.altitude_stamina_discount

    stamina_cost = _stamina_cost(
        altitude=new_state.player.altitude,
        weather=weather,
        oxygen_pct=new_state.consumables.oxygen_pct,
        willpower=new_state.player.willpower,
        oxygen_valve_open=new_state.consumables.oxygen_valve_open,
        stamina_cost_multiplier=altitude_mult,
    )
    night_mult = _night_penalty(is_night)

    match action:
        case ActionType.ADVANCE_NORMAL:
            # WHITEOUT without rope blocks advance
            if weather == WeatherState.WHITEOUT and new_state.consumables.rope_sections == 0:
                # Cannot advance — treat as REST with morale penalty
                deltas.stamina_delta = 5.0
                deltas.willpower_delta = -5.0
            else:
                altitude_gain = NORMAL_ALTITUDE_GAIN
                cost = stamina_cost * 1.0 * night_mult
                deltas.altitude_delta = altitude_gain
                deltas.stamina_delta = -cost

        case ActionType.ADVANCE_AGGRESSIVE:
            # WHITEOUT without rope blocks advance
            if weather == WeatherState.WHITEOUT and new_state.consumables.rope_sections == 0:
                deltas.stamina_delta = 5.0
                deltas.willpower_delta = -8.0
            else:
                altitude_gain = AGGRESSIVE_ALTITUDE_GAIN
                cost = stamina_cost * 1.8 * night_mult
                deltas.altitude_delta = altitude_gain
                deltas.stamina_delta = -cost

                new_state.player.consecutive_aggressive_actions += 1
                consecutive_penalty = new_state.player.consecutive_aggressive_actions * 0.08

                fall_chance = 0.05 + (max(0, (100 - new_state.player.stamina) / 100 * 0.3) + consecutive_penalty) * weather_mod
                fall_chance *= (1 - min(0.3, new_state.route_secured * 0.1))
                # Apply Sherpa fall resistance multiplier
                fall_chance *= role_mod.fall_chance_multiplier
                if rng.random() < fall_chance:
                    # Fall causes damage but does NOT directly kill — let passive damage handle death
                    fall_damage = 20.0 + rng.uniform(0, 15.0)
                    deltas.hp_delta = -fall_damage

        case ActionType.SECURE_ROUTE:
            if new_state.consumables.rope_sections > 0:
                new_state.consumables.rope_sections -= 1
                new_state.route_secured += 3
                deltas.route_secured_delta = 3
                deltas.stamina_delta = -stamina_cost * 0.6
            else:
                # No rope: still takes effort with no benefit
                deltas.stamina_delta = -stamina_cost * 0.3

        case ActionType.CAMP:
            # CAMP recovers stamina (RF-04.4) — does NOT cost stamina
            recovery = _camp_stamina_recovery(weather, is_night)
            deltas.stamina_delta = recovery

            has_gas_for_camp = new_state.consumables.gas_canisters > 0
            
            # Camping letal sin gas en tormenta
            if weather in (WeatherState.STORM, WeatherState.WHITEOUT) and not has_gas_for_camp:
                deltas.stamina_delta = 0.0
                deltas.temp_delta = -4.0
                deltas.hp_delta = -25.0
                deltas.willpower_delta = -15.0
                new_state.death_cause = DeathCause.DEAD_STORM
            else:
                if new_state.consumables.food_rations > 0:
                    new_state.consumables.food_rations -= 1
                    deltas.willpower_delta = 8.0
                else:
                    deltas.willpower_delta = 2.0  # Rest still helps willpower even without food

                if has_gas_for_camp:
                    new_state.consumables.gas_canisters -= 1

                # Temperature recovery: gas provides meaningful heating
                deltas.temp_delta = _camp_temp_recovery(has_gas_for_camp, weather)

        case ActionType.USE_OXYGEN:
            if new_state.consumables.oxygen_tanks > 0:
                new_state.consumables.oxygen_tanks -= 1
                new_state.consumables.oxygen_pct = min(100.0, new_state.consumables.oxygen_pct + 30.0)
                deltas.oxygen_delta = 30.0
                deltas.willpower_delta = 10.0
            else:
                deltas.oxygen_delta = 0.0

        case ActionType.EAT:
            if new_state.consumables.food_rations > 0:
                new_state.consumables.food_rations -= 1
                recovery = _eat_stamina_recovery(new_state.player.altitude)
                deltas.stamina_delta = recovery
                deltas.willpower_delta = 5.0
            # No food: no effect, no error

        case ActionType.DESCEND:
            altitude_loss = DESCENT_ALTITUDE
            cost = stamina_cost * 0.3
            deltas.altitude_delta = -altitude_loss
            deltas.stamina_delta = -cost
            deltas.temp_delta = 0.5
            deltas.willpower_delta = -2.0

        case ActionType.REST:
            deltas.stamina_delta = 10.0
            deltas.temp_delta = 0.3
            deltas.willpower_delta = -3.0

        case ActionType.USE_FREE_HEAL:
            if role_mod.free_heal_amount > 0 and not new_state.free_heal_used:
                deltas.hp_delta = role_mod.free_heal_amount
                new_state.free_heal_used = True
            # If already used or no heal ability, no-op (no error)

    # Apply stamina delta and clamp
    new_state.player.stamina = max(0.0, min(100.0, new_state.player.stamina + deltas.stamina_delta))

    # Apply HP delta from action (fall damage, free heal etc)
    if deltas.hp_delta != 0:
        new_state.player.hp = max(0.0, min(100.0, new_state.player.hp + deltas.hp_delta))
        if action == ActionType.ADVANCE_AGGRESSIVE and new_state.player.hp <= 0 and new_state.death_cause is None:
            new_state.death_cause = DeathCause.DEAD_FALL

    # Apply temperature delta from action
    if deltas.temp_delta != 0:
        new_state.player.body_temp = max(0.0, min(38.0, new_state.player.body_temp + deltas.temp_delta))

    # Apply willpower delta from action
    if deltas.willpower_delta != 0:
        new_state.player.willpower = max(0.0, min(100.0, new_state.player.willpower + deltas.willpower_delta))

    new_state.player.altitude = max(0.0, new_state.player.altitude + deltas.altitude_delta)

    if new_state.player.altitude > new_state.player.max_altitude_reached:
        new_state.player.max_altitude_reached = new_state.player.altitude

    if new_state.player.altitude >= SUMMIT_ALTITUDE and new_state.player.hp > 0:
        new_state.status = SessionStatus.SUMMIT

    # Death zone: +15 willpower bonus ONLY on first entry
    if new_state.player.altitude >= DEATH_ZONE:
        if not new_state.player.entered_death_zone:
            deltas.willpower_delta += 15.0
            new_state.player.willpower = min(100.0, new_state.player.willpower + 15.0)
            new_state.player.entered_death_zone = True
        new_state.player.turns_above_8000 += 1

    return new_state, deltas


def _apply_passive_damage(state: GameState, deltas: TurnDeltas) -> None:
    """Apply damage from environmental and physiological effects."""
    # Hypothermia: below 35°C → HP loss proportional to temperature deficit
    if state.player.body_temp < 35.0:
        hp_loss = (35.0 - state.player.body_temp) * 2.0
        state.player.hp = max(0.0, state.player.hp - hp_loss)
        deltas.hp_delta -= hp_loss
        if state.player.hp <= 0 and state.death_cause is None:
            state.death_cause = DeathCause.DEAD_COLD

    # Exhaustion: zero stamina → HP loss per turn
    if state.player.stamina <= 0:
        hp_loss = 5.0
        state.player.hp = max(0.0, state.player.hp - hp_loss)
        deltas.hp_delta -= hp_loss
        if state.player.hp <= 0 and state.death_cause is None:
            state.death_cause = DeathCause.DEAD_EXHAUSTION

    # Willpower collapse: doubles HP loss rate from exhaustion
    if state.player.willpower <= 0 and state.player.stamina <= 0:
        hp_loss = 2.5
        state.player.hp = max(0.0, state.player.hp - hp_loss)
        deltas.hp_delta -= hp_loss

    # Fallback death cause
    if state.player.hp <= 0 and state.death_cause is None:
        state.death_cause = DeathCause.DEAD_EXHAUSTION


def _tick(state: GameState, deltas: TurnDeltas, is_night: bool) -> None:
    """Apply all passive per-turn effects."""
    weather = WeatherState(state.weather) if isinstance(state.weather, str) else state.weather

    # Body temperature passive decay
    temp_delta = _body_temp_delta(
        state.player.altitude,
        weather,
        is_night,
        state.route_secured,
    )
    state.player.body_temp += temp_delta
    deltas.temp_delta += temp_delta

    # Willpower passive decay
    oxygen_flowing = state.consumables.oxygen_valve_open and state.consumables.oxygen_pct > 0
    wp_delta = _willpower_delta(
        state.player.altitude,
        state.turn,
        state.player.turns_above_8000,
        is_night,
        weather,
        oxygen_flowing,
    )
    state.player.willpower = max(0.0, min(100.0, state.player.willpower + wp_delta))
    deltas.willpower_delta += wp_delta

    # Oxygen passive drain if valve is open and above 7000m
    if state.player.altitude >= 7000.0 and state.consumables.oxygen_valve_open and state.consumables.oxygen_pct > 0:
        o2_drain = 5.0
        old_o2 = state.consumables.oxygen_pct
        state.consumables.oxygen_pct = max(0.0, state.consumables.oxygen_pct - o2_drain)
        actual_drain = old_o2 - state.consumables.oxygen_pct
        deltas.oxygen_delta -= actual_drain

    # Clamp values
    state.player.body_temp = max(0.0, min(38.0, state.player.body_temp))
    state.player.willpower = max(0.0, min(100.0, state.player.willpower))

    _apply_passive_damage(state, deltas)

    # Track consecutive turns without stamina recovery (for SECOND_WIND)
    if deltas.stamina_delta <= 0:
        state.turns_without_stamina_recovery += 1
    else:
        state.turns_without_stamina_recovery = 0

    # Route secured degrades each turn
    if state.route_secured > 0:
        state.route_secured = max(0, state.route_secured - 1)


def role_modifiers(role_id: str) -> RoleModifiers:
    """RoleModifiers para un rol. Agregar un rol nuevo solo requiere tocar aquí."""
    if not role_id or role_id not in ROLES:
        return RoleModifiers()

    role_def = ROLES[role_id]
    params = role_def.ability_params
    mod = RoleModifiers(stamina_cost_multiplier=role_def.stamina_cost_multiplier)

    match role_def.special_ability:
        case RoleSpecialAbility.SHERPA_FALL_RESISTANCE:
            mod.fall_chance_multiplier = params.get("fall_chance_multiplier", 1.0)
        case RoleSpecialAbility.TECNICO_ALTITUDE_DISCOUNT:
            mod.altitude_threshold = params.get("altitude_threshold", 0)
            mod.altitude_stamina_discount = params.get("stamina_discount", 1.0)
        case RoleSpecialAbility.MEDICO_FREE_HEAL:
            mod.free_heal_amount = params.get("free_heal_amount", 0)
            mod.hp_event_mitigation = params.get("hp_event_mitigation", 0.0)
        case RoleSpecialAbility.INVESTIGATOR_FORECAST:
            mod.forecast_reliability_bonus = params.get("forecast_reliability_bonus", 0.0)

    return mod


def _build_role_modifiers(state: GameState) -> RoleModifiers:
    """Compatibilidad: RoleModifiers a partir del rol del estado."""
    return role_modifiers(state.role)


def process(state: GameState, action: ActionType, rng=random) -> tuple[GameState, TurnDeltas, list[str]]:
    """Process a game turn. Returns (new_state, deltas, warnings).

    Solo resuelve la acción y los efectos pasivos. El turno completo (clima y
    eventos) lo arma `app.core.turn.resolve_turn`.

    Raises ValueError if the action is impossible given current state.
    """
    _validate_action(state, action)
    warnings = _check_warnings(state, action)

    is_night = state.turn % 24 >= 12
    role_mod = _build_role_modifiers(state)

    new_state, deltas = _process_action(state, action, is_night, role_mod=role_mod, rng=rng)

    if action != ActionType.TOGGLE_OXYGEN:
        _tick(new_state, deltas, is_night)
        new_state.last_action = action

    # Death check: always overrides summit/alive if HP reaches 0 from passive damage
    if new_state.player.hp <= 0:
        new_state.status = SessionStatus.DEAD
    else:
        # Invariante: death_cause solo existe si el jugador murió. Acampar en
        # tormenta sin gas lo marcaba aunque sobreviviera, y el epitafio de una
        # muerte posterior por otra causa decía "tormenta".
        new_state.death_cause = None

    new_state.updated_at = datetime.now(timezone.utc)

    return new_state, deltas, warnings
