"""Roles del juego, construidos desde app/balance.toml (sección [roles])."""
from app import balance

from .roles import RoleDefinition, RoleSpecialAbility


def build_roles(cfg: balance.Balance | None = None) -> dict[str, RoleDefinition]:
    cfg = cfg or balance.CURRENT
    return {
        role_id: RoleDefinition(
            id=role_id,
            display_name=r.display_name,
            difficulty=r.difficulty,
            hp_delta=r.hp_delta,
            stamina_delta=r.stamina_delta,
            willpower_delta=r.willpower_delta,
            stamina_cost_multiplier=r.stamina_cost_multiplier,
            starting_equipment=dict(r.starting_equipment),
            special_ability=RoleSpecialAbility(r.special_ability),
            ability_params=dict(r.ability_params),
            description=r.description,
        )
        for role_id, r in cfg.roles.items()
    }


# Catálogo para la API (nombres, dificultad, descripción). El motor lee balance.CURRENT.
ROLES: dict[str, RoleDefinition] = build_roles()


def ability_text(role_id: str, cfg: balance.Balance | None = None) -> str:
    """Descripción de la habilidad con sus números reales (sale del balance)."""
    cfg = cfg or balance.CURRENT
    r = cfg.roles[role_id]
    p = r.ability_params
    match r.special_ability:
        case "sherpa_fall_resistance":
            return f"Pie firme: riesgo de caída ×{p.get('fall_chance_multiplier', 1):g}"
        case "investigator_forecast":
            window = cfg.weather.forecast.window + int(p.get("forecast_window_bonus", 0))
            bonus = p.get("forecast_reliability_bonus", 0) * 100
            acclimatization = (1 - p.get("hypoxia_mult", 1)) * 100
            text = f"Científico de altura: pronóstico de {window} turnos (+{bonus:.0f}% de fiabilidad)"
            if acclimatization > 0:
                text += f" y −{acclimatization:.0f}% de daño por hipoxia"
            return text
        case "tecnico_altitude_discount":
            discount = (1 - p.get("stamina_discount", 1)) * 100
            return f"Técnica vertical: −{discount:.0f}% de stamina sobre {p.get('altitude_threshold', 0):.0f} m"
        case "medico_free_heal":
            return (
                f"Botiquín: curación única de +{p.get('free_heal_amount', 0):g} HP "
                f"y −{p.get('hp_event_mitigation', 0) * 100:.0f}% de daño de eventos"
            )
        case _:
            return "Sin habilidad especial"


def role_catalog(cfg: balance.Balance | None = None) -> list[dict]:
    """Lo que la pantalla de selección necesita, con los máximos y el equipo reales."""
    cfg = cfg or balance.CURRENT
    st = cfg.start
    out = []
    for role_id, r in cfg.roles.items():
        eq = r.starting_equipment
        out.append({
            "id": role_id,
            "display_name": r.display_name,
            "difficulty": r.difficulty,
            "description": r.description,
            "max_hp": st.hp + r.hp_delta,
            "max_stamina": st.stamina + r.stamina_delta,
            "max_willpower": st.willpower + r.willpower_delta,
            "stamina_cost_multiplier": r.stamina_cost_multiplier,
            "equipment": {
                "food_rations": st.food_rations + eq.get("food_rations", 0),
                "gas_canisters": st.gas_canisters + eq.get("gas_canisters", 0),
                "oxygen_tanks": st.oxygen_tanks + eq.get("oxygen_tanks", 0),
                "rope_sections": st.rope_sections + eq.get("rope_sections", 0),
            },
            "ability": ability_text(role_id, cfg),
        })
    return out
