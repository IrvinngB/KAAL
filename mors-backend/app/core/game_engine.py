import random
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app import balance
from app.models.enums import (
    ActionType,
    DeathCause,
    SessionStatus,
    WeatherState,
)
from app.models.game_state import Consumables, GameState, PlayerStats, TurnDeltas
from app.models.roles import RoleSpecialAbility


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
        role_cfg = balance.CURRENT.roles.get(state.role)
        if role_cfg is None or role_cfg.special_ability != RoleSpecialAbility.MEDICO_FREE_HEAL.value:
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


# Todos los números del motor salen de app/balance.toml (balance.CURRENT), que
# se lee en cada llamada para que balance.use_balance() funcione. Estas
# constantes son solo alias del balance por defecto, para código existente.
SUMMIT_ALTITUDE = balance.CURRENT.altitude.summit
DEATH_ZONE = balance.CURRENT.altitude.death_zone
STARTING_ALTITUDE = balance.CURRENT.altitude.start


def _weather_mod(weather: WeatherState) -> float:
    # WeatherState es (str, Enum): el miembro y su string tienen el mismo hash
    return balance.CURRENT.weather.modifiers[weather]


@dataclass(frozen=True, slots=True)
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
    forecast_window_bonus: int = 0
    hp_event_mitigation: float = 0.0
    hypoxia_mult: float = 1.0          # Investigador: aclimatación (menos daño por hipoxia)


def _oxygen_mod(oxygen_pct: float, altitude: float, valve_open: bool = False) -> float:
    B = balance.CURRENT
    O = B.oxygen
    if valve_open and oxygen_pct > 0:
        return O.valve_open_mod

    base_mod = 1.0
    if oxygen_pct > O.high_pct:
        base_mod = O.high_pct_mod
    elif oxygen_pct < O.low_pct:
        base_mod = O.low_pct_mod

    if altitude >= B.altitude.high:
        return base_mod * O.high_altitude_mult
    return base_mod


def _willpower_penalty(willpower: float) -> float:
    W = balance.CURRENT.willpower
    for threshold, multiplier in W.penalty_tiers:
        if willpower >= threshold:
            return multiplier
    return W.penalty_floor


def _stamina_cost(
    altitude: float,
    weather: WeatherState,
    oxygen_pct: float,
    willpower: float,
    oxygen_valve_open: bool = False,
    stamina_cost_multiplier: float = 1.0,
) -> float:
    B = balance.CURRENT
    altitude_factor = 1 + (altitude / B.altitude.stamina_scale) ** 2
    weather_mod = _weather_mod(weather)
    ox_mod = _oxygen_mod(oxygen_pct, altitude, oxygen_valve_open)
    wp_mod = _willpower_penalty(willpower)
    return B.stamina.base_cost * altitude_factor * weather_mod * ox_mod * wp_mod * stamina_cost_multiplier


def _night_penalty(is_night: bool) -> float:
    return balance.CURRENT.stamina.night_multiplier if is_night else 1.0


def _body_temp_delta(
    altitude: float,
    weather: WeatherState,
    is_night: bool,
    route_secured: int,
) -> float:
    B = balance.CURRENT
    T = B.body_temp
    base_drop = T.drop_base
    altitude_factor = (altitude - B.altitude.start) / 1000.0
    weather_factor = _weather_mod(weather) - 1.0
    night_factor = T.drop_night if is_night else 0.0
    secured_reduction = min(T.route_reduction_max, route_secured * T.route_reduction_per_turn)

    delta = -(base_drop + altitude_factor * T.drop_per_km + weather_factor * T.drop_per_weather + night_factor - secured_reduction)
    return max(delta, -T.drop_max)


def _willpower_delta(
    altitude: float,
    turn: int,
    turns_above_8000: int,
    is_night: bool,
    weather: WeatherState,
    oxygen_flowing: bool = False,
) -> float:
    B = balance.CURRENT
    W = B.willpower
    base = W.decay_base
    altitude_factor = (altitude - B.altitude.start) / 1000.0
    night_factor = W.decay_night if is_night else 0.0
    death_zone_factor = turns_above_8000 * W.decay_per_death_zone_turn

    alt_penalty = altitude_factor * W.decay_per_km
    dz_penalty = death_zone_factor
    if oxygen_flowing:
        alt_penalty *= W.decay_oxygen_factor
        dz_penalty *= W.decay_oxygen_factor

    delta = -(base + alt_penalty + night_factor + dz_penalty)
    if weather == WeatherState.WHITEOUT:
        delta -= W.decay_whiteout
    return max(delta, -W.decay_max)


def _camp_stamina_recovery(weather: WeatherState, is_night: bool) -> float:
    """CAMP recovers stamina. Amount depends on conditions."""
    C = balance.CURRENT.actions.camp
    base_recovery = C.recovery_default
    if weather == WeatherState.CLEAR:
        base_recovery = C.recovery_clear
    elif weather in (WeatherState.STORM, WeatherState.WHITEOUT):
        base_recovery = C.recovery_bad_weather
    if is_night:
        base_recovery *= C.recovery_night_mult
    return base_recovery


def _camp_temp_recovery(has_gas: bool, weather: WeatherState) -> float:
    """CAMP temperature recovery. Gas heats the tent, making a significant difference."""
    C = balance.CURRENT.actions.camp
    base = C.temp_base
    if has_gas:
        base += C.temp_gas_bonus
    if weather in (WeatherState.STORM, WeatherState.WHITEOUT):
        base -= C.temp_bad_weather_penalty
    return max(base, C.temp_min)


def _eat_stamina_recovery(altitude: float) -> float:
    """EAT recovery scales down at altitude (body absorbs less at high altitude)."""
    B = balance.CURRENT
    E = B.actions.eat
    if altitude >= B.altitude.death_zone:
        return E.recovery_death_zone
    elif altitude >= B.altitude.high:
        return E.recovery_high
    return E.recovery_low


def has_fixed_ropes(state: GameState) -> bool:
    """Hay cuerdas fijas activas (asegurar ruta las deja por unos turnos)."""
    return state.route_secured > 0


def aggressive_fall_chance(
    stamina: float,
    max_stamina: float,
    consecutive: int,
    weather_mod: float,
    fixed_ropes: bool,
    fall_chance_multiplier: float = 1.0,
) -> float:
    """Probabilidad de caída de un avance agresivo. `consecutive` ya incluye este avance."""
    F = balance.CURRENT.actions.fall
    tiredness = max(0, (max_stamina - stamina) / max_stamina * F.exhaustion_factor)
    chance = F.base_chance + (tiredness + consecutive * F.consecutive_penalty) * weather_mod
    if fixed_ropes:
        chance *= F.fixed_rope_mult
    return chance * fall_chance_multiplier


def hypoxia_rate(
    altitude: float,
    oxygen_flowing: bool,
    weather: WeatherState | None = None,
    role_mult: float = 1.0,
) -> float:
    """HP que se pierden por turno por hipoxia a esta altitud (0 bajo altitude.high).

    Con tormenta o ventisca la presión baja y la hipoxia se multiplica.
    `role_mult` es la aclimatación del rol (Investigador < 1).
    """
    B = balance.CURRENT
    if altitude < B.altitude.high:
        return 0.0
    H = B.hypoxia
    loss = H.hp_per_turn_death_zone if altitude >= B.altitude.death_zone else H.hp_per_turn_high
    if weather in (WeatherState.STORM, WeatherState.WHITEOUT):
        loss *= H.bad_weather_mult
    if oxygen_flowing:
        loss *= H.oxygen_factor
    return loss * role_mult


def _process_action(
    state: GameState,
    action: ActionType,
    is_night: bool,
    role_mod: RoleModifiers | None = None,
    rng=random,
) -> tuple[GameState, TurnDeltas]:
    if role_mod is None:
        role_mod = RoleModifiers()
    B = balance.CURRENT
    A = B.actions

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
    weather_mod = _weather_mod(weather)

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
                deltas.stamina_delta = A.advance_normal.blocked_stamina
                deltas.willpower_delta = A.advance_normal.blocked_willpower
            else:
                altitude_gain = A.advance_normal.altitude_gain
                cost = stamina_cost * A.advance_normal.stamina_mult * night_mult
                deltas.altitude_delta = altitude_gain
                deltas.stamina_delta = -cost

        case ActionType.ADVANCE_AGGRESSIVE:
            # WHITEOUT without rope blocks advance
            if weather == WeatherState.WHITEOUT and new_state.consumables.rope_sections == 0:
                deltas.stamina_delta = A.advance_aggressive.blocked_stamina
                deltas.willpower_delta = A.advance_aggressive.blocked_willpower
            else:
                ropes = has_fixed_ropes(new_state)
                altitude_gain = A.advance_aggressive.altitude_gain
                cost = stamina_cost * A.advance_aggressive.stamina_mult * night_mult
                if ropes:
                    cost *= A.advance_aggressive.fixed_rope_stamina_mult
                deltas.altitude_delta = altitude_gain
                deltas.stamina_delta = -cost

                new_state.player.consecutive_aggressive_actions += 1
                F = A.fall
                fall_chance = aggressive_fall_chance(
                    new_state.player.stamina,
                    new_state.player.max_stamina,
                    new_state.player.consecutive_aggressive_actions,
                    weather_mod,
                    ropes,
                    role_mod.fall_chance_multiplier,
                )
                if rng.random() < fall_chance:
                    # Fall causes damage but does NOT directly kill — let passive damage handle death
                    fall_damage = F.damage_min + rng.uniform(0, F.damage_range)
                    deltas.hp_delta = -fall_damage

        case ActionType.SECURE_ROUTE:
            if new_state.consumables.rope_sections > 0:
                new_state.consumables.rope_sections -= 1
                new_state.route_secured += A.secure_route.route_turns
                deltas.route_secured_delta = A.secure_route.route_turns
                deltas.stamina_delta = -stamina_cost * A.secure_route.stamina_mult
            else:
                # No rope: still takes effort with no benefit
                deltas.stamina_delta = -stamina_cost * A.secure_route.no_rope_stamina_mult

        case ActionType.CAMP:
            # CAMP recovers stamina (RF-04.4) — does NOT cost stamina
            recovery = _camp_stamina_recovery(weather, is_night)
            deltas.stamina_delta = recovery

            has_gas_for_camp = new_state.consumables.gas_canisters > 0
            
            # Camping letal sin gas en tormenta
            if weather in (WeatherState.STORM, WeatherState.WHITEOUT) and not has_gas_for_camp:
                deltas.stamina_delta = 0.0
                deltas.temp_delta = A.camp.lethal_temp
                deltas.hp_delta = A.camp.lethal_hp
                deltas.willpower_delta = A.camp.lethal_willpower
                new_state.death_cause = DeathCause.DEAD_STORM
            else:
                if new_state.consumables.food_rations > 0:
                    new_state.consumables.food_rations -= 1
                    deltas.willpower_delta = A.camp.willpower_with_food
                else:
                    deltas.willpower_delta = A.camp.willpower_without_food  # Rest still helps willpower even without food
                    deltas.stamina_delta *= A.camp.recovery_without_food_mult  # sin comida se recupera menos

                if has_gas_for_camp:
                    new_state.consumables.gas_canisters -= 1

                # Temperature recovery: gas provides meaningful heating
                deltas.temp_delta = _camp_temp_recovery(has_gas_for_camp, weather)

        case ActionType.USE_OXYGEN:
            if new_state.consumables.oxygen_tanks > 0:
                new_state.consumables.oxygen_tanks -= 1
                new_state.consumables.oxygen_pct = min(100.0, new_state.consumables.oxygen_pct + B.oxygen.tank_refill)
                deltas.oxygen_delta = B.oxygen.tank_refill
                deltas.willpower_delta = B.oxygen.tank_willpower
            else:
                deltas.oxygen_delta = 0.0

        case ActionType.EAT:
            if new_state.consumables.food_rations > 0:
                new_state.consumables.food_rations -= 1
                recovery = _eat_stamina_recovery(new_state.player.altitude)
                deltas.stamina_delta = recovery
                deltas.willpower_delta = A.eat.willpower
            # No food: no effect, no error

        case ActionType.DESCEND:
            altitude_loss = A.descend.altitude_loss
            cost = stamina_cost * A.descend.stamina_mult
            deltas.altitude_delta = -altitude_loss
            deltas.stamina_delta = -cost
            deltas.temp_delta = A.descend.temp
            deltas.willpower_delta = A.descend.willpower

        case ActionType.REST:
            deltas.stamina_delta = A.rest.stamina
            deltas.temp_delta = A.rest.temp
            deltas.willpower_delta = A.rest.willpower

        case ActionType.USE_FREE_HEAL:
            if role_mod.free_heal_amount > 0 and not new_state.free_heal_used:
                deltas.hp_delta = role_mod.free_heal_amount
                new_state.free_heal_used = True
            # If already used or no heal ability, no-op (no error)

    # Apply stamina delta and clamp
    pl = new_state.player
    pl.stamina = max(0.0, min(pl.max_stamina, pl.stamina + deltas.stamina_delta))

    # Apply HP delta from action (fall damage, free heal etc)
    if deltas.hp_delta != 0:
        new_state.player.hp = max(0.0, min(pl.max_hp, new_state.player.hp + deltas.hp_delta))
        if action == ActionType.ADVANCE_AGGRESSIVE and new_state.player.hp <= 0 and new_state.death_cause is None:
            new_state.death_cause = DeathCause.DEAD_FALL

    # Apply temperature delta from action
    if deltas.temp_delta != 0:
        new_state.player.body_temp = max(0.0, min(B.body_temp.max, new_state.player.body_temp + deltas.temp_delta))

    # Apply willpower delta from action
    if deltas.willpower_delta != 0:
        new_state.player.willpower = max(0.0, min(pl.max_willpower, new_state.player.willpower + deltas.willpower_delta))

    new_state.player.altitude = max(0.0, new_state.player.altitude + deltas.altitude_delta)

    if new_state.player.altitude >= B.altitude.high:
        new_state.player.entered_high_altitude = True

    if new_state.player.altitude > new_state.player.max_altitude_reached:
        new_state.player.max_altitude_reached = new_state.player.altitude

    if new_state.player.altitude >= B.altitude.summit and new_state.player.hp > 0:
        new_state.status = SessionStatus.SUMMIT

    # Death zone: willpower bonus ONLY on first entry
    if new_state.player.altitude >= B.altitude.death_zone:
        if not new_state.player.entered_death_zone:
            bonus = B.willpower.death_zone_bonus
            deltas.willpower_delta += bonus
            new_state.player.willpower = min(pl.max_willpower, new_state.player.willpower + bonus)
            new_state.player.entered_death_zone = True
        new_state.player.turns_above_8000 += 1

    return new_state, deltas


def _apply_passive_damage(state: GameState, deltas: TurnDeltas) -> None:
    """Apply damage from environmental and physiological effects."""
    B = balance.CURRENT
    T = B.body_temp
    # Hypothermia: HP loss proportional to temperature deficit
    if state.player.body_temp < T.hypothermia_threshold:
        hp_loss = (T.hypothermia_threshold - state.player.body_temp) * T.hypothermia_hp_per_degree
        state.player.hp = max(0.0, state.player.hp - hp_loss)
        deltas.hp_delta -= hp_loss
        if state.player.hp <= 0 and state.death_cause is None:
            state.death_cause = DeathCause.DEAD_COLD

    # Exhaustion: zero stamina → HP loss per turn
    if state.player.stamina <= 0:
        hp_loss = B.passive.exhaustion_hp
        state.player.hp = max(0.0, state.player.hp - hp_loss)
        deltas.hp_delta -= hp_loss
        if state.player.hp <= 0 and state.death_cause is None:
            state.death_cause = DeathCause.DEAD_EXHAUSTION

    # Willpower collapse: doubles HP loss rate from exhaustion
    if state.player.willpower <= 0 and state.player.stamina <= 0:
        hp_loss = B.passive.collapse_hp
        state.player.hp = max(0.0, state.player.hp - hp_loss)
        deltas.hp_delta -= hp_loss

    # Fallback death cause
    if state.player.hp <= 0 and state.death_cause is None:
        state.death_cause = DeathCause.DEAD_EXHAUSTION


def _tick(state: GameState, deltas: TurnDeltas, is_night: bool) -> None:
    """Apply all passive per-turn effects."""
    B = balance.CURRENT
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
    state.player.willpower = max(0.0, min(state.player.max_willpower, state.player.willpower + wp_delta))
    deltas.willpower_delta += wp_delta

    # Oxygen passive drain if valve is open at high altitude
    if state.player.altitude >= B.altitude.high and state.consumables.oxygen_valve_open and state.consumables.oxygen_pct > 0:
        o2_drain = B.oxygen.drain_per_turn
        old_o2 = state.consumables.oxygen_pct
        state.consumables.oxygen_pct = max(0.0, state.consumables.oxygen_pct - o2_drain)
        actual_drain = old_o2 - state.consumables.oxygen_pct
        deltas.oxygen_delta -= actual_drain

    # Clamp values
    state.player.body_temp = max(0.0, min(B.body_temp.max, state.player.body_temp))
    state.player.willpower = max(0.0, min(state.player.max_willpower, state.player.willpower))

    # Hipoxia: el tiempo en altura desgasta. El oxígeno la reduce.
    if state.player.altitude >= B.altitude.high:
        hp_loss = hypoxia_rate(state.player.altitude, oxygen_flowing, weather, role_modifiers(state.role).hypoxia_mult)
        if hp_loss > 0:
            state.player.hp = max(0.0, state.player.hp - hp_loss)
            deltas.hp_delta -= hp_loss
            deltas.hypoxia_delta -= hp_loss
            if state.player.hp <= 0 and state.death_cause is None:
                state.death_cause = DeathCause.DEAD_EDEMA

    _apply_passive_damage(state, deltas)

    # Track consecutive turns without stamina recovery (for SECOND_WIND)
    if deltas.stamina_delta <= 0:
        state.turns_without_stamina_recovery += 1
    else:
        state.turns_without_stamina_recovery = 0

    # Route secured degrades each turn
    if state.route_secured > 0:
        state.route_secured = max(0, state.route_secured - 1)


def is_night_turn(turn: int) -> bool:
    t = balance.CURRENT.time
    return turn % t.day_length >= t.night_starts


_NO_ROLE = RoleModifiers()
_role_mods_cache: tuple[object, dict[str, RoleModifiers]] | None = None


def role_modifiers(role_id: str) -> RoleModifiers:
    """RoleModifiers para un rol (cacheado por balance activo; devuelve una copia)."""
    global _role_mods_cache
    cfg = balance.CURRENT
    if _role_mods_cache is None or _role_mods_cache[0] is not cfg:
        _role_mods_cache = (cfg, {rid: _build_mods(rid) for rid in cfg.roles})
    mods = _role_mods_cache[1].get(role_id) if role_id else None
    return mods if mods is not None else _NO_ROLE


def _build_mods(role_id: str) -> RoleModifiers:
    """Traduce la habilidad de un rol a números. Agregar un rol solo requiere balance.toml."""
    role_cfg = balance.CURRENT.roles[role_id]

    params = role_cfg.ability_params
    kw: dict = {"stamina_cost_multiplier": role_cfg.stamina_cost_multiplier}

    match RoleSpecialAbility(role_cfg.special_ability):
        case RoleSpecialAbility.SHERPA_FALL_RESISTANCE:
            kw["fall_chance_multiplier"] = params.get("fall_chance_multiplier", 1.0)
        case RoleSpecialAbility.TECNICO_ALTITUDE_DISCOUNT:
            kw["altitude_threshold"] = params.get("altitude_threshold", 0)
            kw["altitude_stamina_discount"] = params.get("stamina_discount", 1.0)
        case RoleSpecialAbility.MEDICO_FREE_HEAL:
            kw["free_heal_amount"] = params.get("free_heal_amount", 0)
            kw["hp_event_mitigation"] = params.get("hp_event_mitigation", 0.0)
        case RoleSpecialAbility.INVESTIGATOR_FORECAST:
            kw["forecast_reliability_bonus"] = params.get("forecast_reliability_bonus", 0.0)
            kw["forecast_window_bonus"] = int(params.get("forecast_window_bonus", 0))
            kw["hypoxia_mult"] = params.get("hypoxia_mult", 1.0)

    return RoleModifiers(**kw)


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

    is_night = is_night_turn(state.turn)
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
