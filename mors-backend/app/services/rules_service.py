"""Reglas del juego para mostrar (guía). Salen de balance.toml: la guía no copia números."""
from app import balance


def rules_summary(cfg: balance.Balance | None = None) -> dict:
    B = cfg or balance.CURRENT
    A = B.actions
    return {
        "altitude": {
            "start": B.altitude.start,
            "high": B.altitude.high,
            "death_zone": B.altitude.death_zone,
            "summit": B.altitude.summit,
        },
        "night": {
            "starts": B.time.night_starts,
            "day_length": B.time.day_length,
            "stamina_multiplier": B.stamina.night_multiplier,
        },
        "advance_gain": A.advance_normal.altitude_gain,
        "aggressive": {
            "gain": A.advance_aggressive.altitude_gain,
            "stamina_multiplier": A.advance_aggressive.stamina_mult,
            "damage_min": A.fall.damage_min,
            "damage_max": A.fall.damage_min + A.fall.damage_range,
        },
        "fixed_ropes": {
            # route_turns incluye el turno en que se aseguran
            "advances": A.secure_route.route_turns - 1,
            "risk_multiplier": A.fall.fixed_rope_mult,
            "stamina_multiplier": A.advance_aggressive.fixed_rope_stamina_mult,
        },
        "descend_loss": A.descend.altitude_loss,
        "camp": {
            "clear": A.camp.recovery_clear,
            "default": A.camp.recovery_default,
            "bad_weather": A.camp.recovery_bad_weather,
            "without_food_multiplier": A.camp.recovery_without_food_mult,
            "lethal_hp": A.camp.lethal_hp,
        },
        "eat": {
            "low": A.eat.recovery_low,
            "high": A.eat.recovery_high,
            "death_zone": A.eat.recovery_death_zone,
        },
        "rest_stamina": A.rest.stamina,
        "oxygen": {
            "tank_refill": B.oxygen.tank_refill,
            "drain_per_turn": B.oxygen.drain_per_turn,
            "hypoxia_multiplier": B.hypoxia.oxygen_factor,
        },
        "hypoxia": {
            "high": B.hypoxia.hp_per_turn_high,
            "death_zone": B.hypoxia.hp_per_turn_death_zone,
        },
        "exhaustion_hp": B.passive.exhaustion_hp,
        "hypothermia": {
            "threshold": B.body_temp.hypothermia_threshold,
            "hp_per_degree": B.body_temp.hypothermia_hp_per_degree,
        },
        "low_willpower": B.willpower.penalty_tiers[0][0],
        "death_zone_willpower": B.willpower.death_zone_bonus,
        "weather": dict(B.weather.modifiers),
        "forecast_turns": B.weather.forecast.window,
    }
