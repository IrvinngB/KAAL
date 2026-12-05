from datetime import datetime, timezone

from app.core.turn import resolve_turn
from app.models.enums import ActionType
from app.models.game_state import GameState, TurnResult
from app.repositories.memory_repo import MemorySessionRepository
from app.services.narrative_service import generate_narrative, generate_epitaph, generate_summit_narrative
from app.services.session_service import SessionService


class SessionExpiredError(Exception):
    """Raised when a session exists but has exceeded its TTL."""
    pass


class GameService:
    def __init__(self) -> None:
        self._repo = MemorySessionRepository.get_instance()
        self._session_service = SessionService()

    def new_game(self, role_id: str = "", seed: int | None = None) -> tuple[GameState, str]:
        state = self._session_service.create_session(role_id=role_id, seed=seed)

        intro_narrative = generate_narrative(
            action="intro",
            deltas={},
            event=None,
            willpower=state.player.willpower,
            altitude=state.player.altitude,
            weather=state.weather.value if hasattr(state.weather, 'value') else str(state.weather),
            role=role_id,
        )
        state.narrative_log.append(intro_narrative)
        self._repo.save(state)

        return state, intro_narrative

    def process_turn(self, session_id: str, action_str: str) -> TurnResult:
        if self._repo.is_expired(session_id):
            raise SessionExpiredError("Session expired")
        state = self._repo.get(session_id)
        if state is None:
            raise ValueError(f"Session {session_id} not found")
        if state.status.value != "ALIVE":
            raise ValueError(f"Session {session_id} is not active")

        try:
            action = ActionType(action_str)
        except ValueError:
            raise ValueError(f"Invalid action: {action_str}")

        prev_event_type = state.last_event_type

        # Toda la mecánica (acción, clima, evento) vive en app.core
        outcome = resolve_turn(state, action)
        new_state, deltas, event, warnings = outcome.new_state, outcome.deltas, outcome.event, outcome.warnings

        is_terminal = new_state.status.value in ("DEAD", "SUMMIT", "ABANDONED")

        # Generate turn narrative — pass role for voice modifier
        # Anti-repetition: pass the last narrative so the engine can avoid repeating
        last_narrative = state.narrative_log[-1] if state.narrative_log else None
        narrative = generate_narrative(
            action=action_str,
            deltas=deltas.model_dump(),
            event=event,
            willpower=new_state.player.willpower,
            altitude=new_state.player.altitude,
            weather=new_state.weather.value if hasattr(new_state.weather, 'value') else str(new_state.weather),
            role=new_state.role,
            last_event_type=prev_event_type,
            turn=new_state.turn,
            last_narrative=last_narrative,
            oxygen_flowing=new_state.consumables.oxygen_valve_open and new_state.consumables.oxygen_pct > 0,
        )

        # Generate epitaph or summit narrative separately (not appended to narrative)
        epitaph = None
        if is_terminal and new_state.status.value == "DEAD":
            epitaph = generate_epitaph(
                death_cause=new_state.death_cause.value if hasattr(new_state.death_cause, 'value') else str(new_state.death_cause),
                max_altitude=new_state.player.max_altitude_reached,
                turn=new_state.turn,
                worst_moment="",
                role=new_state.role,
            )
        elif is_terminal and new_state.status.value == "SUMMIT":
            epitaph = generate_summit_narrative(
                role=new_state.role,
                stamina=new_state.player.stamina,
                hp=new_state.player.hp,
            )

        new_state.narrative_log.append(narrative)
        new_state.updated_at = datetime.now(timezone.utc)
        self._repo.save(new_state)

        return TurnResult(
            new_state=new_state,
            deltas=deltas,
            event=event,
            narrative=narrative,
            epitaph=epitaph,
            is_terminal=is_terminal,
            warnings=warnings,
        )

    def get_state(self, session_id: str) -> GameState | None:
        if self._repo.is_expired(session_id):
            raise SessionExpiredError("Session expired")
        return self._repo.get(session_id)
