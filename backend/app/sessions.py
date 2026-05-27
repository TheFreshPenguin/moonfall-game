import uuid
from typing import Optional

from app.game.engine import GameEngine

# Active in-memory game engines keyed by session_id.
_engines: dict[uuid.UUID, GameEngine] = {}


def get_engine(session_id: uuid.UUID) -> Optional[GameEngine]:
    return _engines.get(session_id)


def set_engine(session_id: uuid.UUID, engine: GameEngine) -> None:
    _engines[session_id] = engine


def remove_engine(session_id: uuid.UUID) -> None:
    _engines.pop(session_id, None)
