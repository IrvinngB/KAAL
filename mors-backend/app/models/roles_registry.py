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
