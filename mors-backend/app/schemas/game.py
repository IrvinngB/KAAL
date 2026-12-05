from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.core.preview import ActionPreview
from app.models.game_state import GameState, TurnDeltas, RandomEvent


class NewGameRequest(BaseModel):
    role: str = ""
    # Opcional: misma semilla + mismas acciones = misma partida (retos diarios,
    # reproducir bugs). Si no se envía, el servidor genera una al azar.
    seed: Optional[int] = Field(default=None, ge=0, lt=2**63)


class NewGameResponse(BaseModel):
    session_id: str
    state: GameState
    narrative: str
    role_display_name: str = ""
    role_difficulty: str = ""
    previews: dict[str, ActionPreview] = {}


class TurnRequest(BaseModel):
    session_id: str
    action: str


class TurnResponse(BaseModel):
    new_state: GameState
    deltas: TurnDeltas
    event: Optional[RandomEvent] = None
    narrative: str
    epitaph: Optional[str] = None
    is_terminal: bool
    warnings: list[str] = []
    previews: dict[str, ActionPreview] = {}



class StateResponse(BaseModel):
    state: GameState
    turn_count: int
    max_altitude_reached: float
    total_play_time: Optional[str] = None