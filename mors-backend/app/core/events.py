"""Eventos aleatorios de la montaña (mecánica pura, sin I/O).

Antes vivía en app/services/event_service.py; ese módulo ahora re-exporta esto.
"""
import random

from app import balance
from app.models.enums import EventType, WeatherState

# Textos de cada evento. Los efectos numéricos y los pesos viven en
# app/balance.toml ([events.effects.*] y [events.weights.*]).


EVENT_DEFINITIONS = {
    EventType.DISTANT_AVALANCHE: {
        "narrative": [
            "Una avalancha lejana retumba en el valle. El eco atraviesa la cordillera.",
            "El rugido sordo de una avalancha distante reverbera a través del glaciar. Sentís vibrar la roca bajo tus botas.",
            "A lo lejos, una columna de nieve se desploma en la oscuridad. El K2 te recuerda quién manda acá."
        ],
    },
    EventType.HALLUCINATION: {
        "narrative": [
            "Las sombras danzan en tu visión periférica. La hipoxia te susurra al oído.",
            "Escuchás voces familiares que te llaman por tu nombre desde la ventisca. Pero acá no hay nadie.",
            "El contorno de las rocas se deforma. Creés ver un refugio cálido, pero solo es hielo eterno.",
            "De golpe, sentís que estás escalando junto a alguien más, una presencia silenciosa que imita cada paso."
        ],
    },
    EventType.WIND_GUST: {
        "narrative": [
            "Una ráfaga violenta te golpea. Pierdes el equilibrio por un instante.",
            "El viento aúlla de golpe y te empuja hacia el abismo. Tenés que aferrarte al hielo.",
            "Una ráfaga helada te azota la cara como un látigo, congelándote el aliento instantáneamente."
        ],
    },
    EventType.O2_REGULATOR_FAIL: {
        "narrative": [
            "El regulador de oxígeno emite un silbido agudo. El flujo cae a cero.",
            "De repente, no entra aire en la máscara. Mirás el dial: el regulador se congeló por completo.",
            "Un chasquido metálico en tu mochila y el flujo dulce de oxígeno se interrumpe abruptamente."
        ],
    },
    EventType.FROSTBITE: {
        "narrative": [
            "El frío muerde tus dedos con insistencia. Ya no los sientes.",
            "Tus extremidades pierden toda sensibilidad. La piel se torna blanca y rígida como el cristal.",
            "Un dolor punzante en los pies da paso a una insensibilidad total. El congelamiento avanza."
        ],
    },
    EventType.PULMONARY_EDEMA: {
        "narrative": [
            "Un líquido espeso llena tus pulmones. Cada respiración es una batalla.",
            "Sentís un gorgoteo constante en el pecho al inhalar. Te ahogás en tu propio cuerpo.",
            "Toses con desesperación, pero el aire simplemente no entra. Tus pulmones se están llenando de fluido."
        ],
    },
    EventType.TENT_COLLAPSE: {
        "narrative": [
            "La carpa cede bajo el peso de la nieve. Quedás expuesto a la tormenta.",
            "Un crujido seco y la estructura de la carpa colapsa sobre tu cara, sepultándote en lona y nieve.",
            "El viento desgarra la lona del campamento. El frío de la tormenta invade tu único refugio."
        ],
    },
    EventType.PARTNER_VISION: {
        "narrative": [
            "Creés ver otra figura en la nieve, pero cuando girás no hay nadie.",
            "Una silueta humana te hace señas desde la cresta superior. Parpadeás y desaparece.",
            "A lo lejos, ves a un alpinista descendiendo hacia vos. Cuando te acercás, es solo una roca cubierta de hielo."
        ],
    },
    EventType.EQUIPMENT_DROP: {
        "narrative": [
            "Algo se desliza hacia abajo en la oscuridad. Una sección de cuerda, quizás.",
            "Sentís un tirón leve en el arnés. Al revisar, una de tus cuerdas fijas se ha perdido en la pendiente.",
            "Un tintineo metálico resuena colina abajo. Parte de tu equipo de seguridad se ha ido para siempre."
        ],
    },
    EventType.SECOND_WIND: {
        "narrative": [
            "Una fuerza inesperada te recorre. El cuerpo responde más allá del agotamiento.",
            "El dolor en las piernas da paso a un calor repentino. La voluntad se impone sobre la fatiga.",
            "Un destello de claridad mental disipa el cansancio. Encontrás fuerzas donde no quedaba nada."
        ],
    },
}


_effects_cache: tuple[object, dict[str, dict]] | None = None


def _effects(event_type: EventType) -> dict:
    """Efectos (no nulos) del evento según el balance activo; cacheado por balance."""
    global _effects_cache
    cfg = balance.CURRENT
    if _effects_cache is None or _effects_cache[0] is not cfg:
        table = {
            name: {k: v for k, v in eff.model_dump().items() if v}
            for name, eff in cfg.events.effects.items()
        }
        _effects_cache = (cfg, table)
    return _effects_cache[1][event_type.value]


# Alias con el formato histórico (textos + efectos del balance por defecto),
# para código y tests existentes. roll_event usa balance.CURRENT en cada llamada.
EVENT_DEFINITIONS = {et: {**data, **_effects(et)} for et, data in EVENT_DEFINITIONS.items()}


def _base_event_chance(state) -> float:
    E = balance.CURRENT.events
    base = E.base_chance
    if state.player.turns_above_8000 > 0:
        base += state.player.turns_above_8000 * E.per_death_zone_turn
    # Low willpower increases event chance
    if state.player.willpower < E.low_willpower_threshold:
        base += E.low_willpower_bonus
    return min(base, E.max_chance)


def _can_second_wind(state) -> bool:
    return state.turns_without_stamina_recovery >= balance.CURRENT.events.second_wind_min_turns


def _is_alive(status) -> bool:
    val = status.value if hasattr(status, "value") else status
    return val == "ALIVE"


def _get_weather(state) -> str:
    w = state.weather
    return w.value if hasattr(w, "value") else str(w)


def roll_event(state, last_action: str = "", rng=random) -> dict | None:
    if not _is_alive(state.status):
        return None

    if not last_action and getattr(state, "last_action", None):
        last_action = state.last_action.value if hasattr(state.last_action, "value") else str(state.last_action)

    if rng.random() > _base_event_chance(state):
        return None

    weather = _get_weather(state)
    in_death_zone = state.player.turns_above_8000 > 0

    # SECOND_WIND: only if exhausted for 10+ turns without recovery
    B = balance.CURRENT
    E = B.events
    if rng.random() < E.second_wind_chance and _can_second_wind(state):
        event_type = EventType.SECOND_WIND
        data = EVENT_DEFINITIONS[event_type]
        fx = _effects(event_type)
        return {
            "event_type": event_type.value,
            "narrative": rng.choice(data["narrative"]),
            "stamina_delta": fx.get("stamina_delta", 0),
            "willpower_delta": fx.get("willpower_delta", 0),
        }

    # Build contextual event pool
    if in_death_zone:
        # Death zone: heavy critical events
        dz = E.weights.death_zone
        event_pool = [
            EventType.HALLUCINATION,
            EventType.PULMONARY_EDEMA,
            EventType.FROSTBITE,
        ]
        weights = [dz[e.value] for e in event_pool]
    else:
        # Below death zone: lighter events
        nw = E.weights.normal
        event_pool = []
        weights = []

        # Always possible
        event_pool.append(EventType.DISTANT_AVALANCHE)
        weights.append(nw["DISTANT_AVALANCHE"])

        event_pool.append(EventType.PARTNER_VISION)
        weights.append(nw["PARTNER_VISION"])

        event_pool.append(EventType.EQUIPMENT_DROP)
        weights.append(nw["EQUIPMENT_DROP"])

        # Only if windy/storm conditions
        if weather in ("WIND", "STORM", "WHITEOUT"):
            event_pool.append(EventType.WIND_GUST)
            weights.append(nw["WIND_GUST"])
            # TENT_COLLAPSE only makes sense during CAMP action in a storm
            if last_action == "CAMP":
                event_pool.append(EventType.TENT_COLLAPSE)
                weights.append(nw["TENT_COLLAPSE"])

        # O2_REGULATOR_FAIL only if player has oxygen
        if state.consumables.oxygen_pct > 0:
            event_pool.append(EventType.O2_REGULATOR_FAIL)
            weights.append(nw["O2_REGULATOR_FAIL"])

        # Hallucination possible at high altitude even below death zone
        if state.player.altitude >= B.altitude.high:
            event_pool.append(EventType.HALLUCINATION)
            weights.append(nw["HALLUCINATION"])

        # FROSTBITE more likely when cold
        if state.player.body_temp < E.frostbite_temp_threshold:
            event_pool.append(EventType.FROSTBITE)
            weights.append(nw["FROSTBITE"])

    if not event_pool:
        return None

    # Normalize weights
    total = sum(weights)
    norm_weights = [w / total for w in weights]

    event_type = rng.choices(event_pool, weights=norm_weights, k=1)[0]
    data = EVENT_DEFINITIONS[event_type]
    fx = _effects(event_type)

    return {
        "event_type": event_type.value,
        "narrative": rng.choice(data["narrative"]),
        "hp_delta": fx.get("hp_delta", 0),
        "stamina_delta": fx.get("stamina_delta", 0),
        "temp_delta": fx.get("temp_delta", 0),
        "willpower_delta": fx.get("willpower_delta", 0),
        "oxygen_delta": fx.get("oxygen_delta", 0),
        "rope_delta": fx.get("rope_delta", 0),
    }