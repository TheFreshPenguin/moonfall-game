import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now() -> datetime:
    # Naive UTC to match TIMESTAMP WITHOUT TIME ZONE columns.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Role(str, Enum):
    TOWNSFOLK = "townsfolk"
    SHADOW_WALKER = "shadow_walker"
    ORACLE = "oracle"
    GUARDIAN = "guardian"
    MARKSMAN = "marksman"
    ALCHEMIST = "alchemist"
    FOOL = "fool"
    ACOLYTE = "acolyte"


# Roles that belong to the Shadow team for win-condition purposes.
SHADOW_TEAM = {Role.SHADOW_WALKER, Role.ACOLYTE}


class SessionStatus(str, Enum):
    LOBBY = "lobby"
    ACTIVE = "active"
    FINISHED = "finished"


class Phase(str, Enum):
    LOBBY = "lobby"
    NIGHT = "night"
    DAY = "day"
    VOTE = "vote"
    GAME_OVER = "game_over"


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: uuid.UUID = Field(default_factory=_uuid, primary_key=True)
    username: str = Field(index=True, unique=True)
    email: str = Field(index=True, unique=True)
    password_hash: str
    games_played: int = 0
    wins: int = 0
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class GameSession(SQLModel, table=True):
    __tablename__ = "sessions"

    id: uuid.UUID = Field(default_factory=_uuid, primary_key=True)
    code: str = Field(index=True, unique=True)
    creator_id: uuid.UUID = Field(foreign_key="users.id")
    status: SessionStatus = Field(default=SessionStatus.LOBBY)
    max_players: int = 8
    config: dict = Field(default_factory=dict, sa_column=Column(JSONB))
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class Player(SQLModel, table=True):
    __tablename__ = "players"

    id: uuid.UUID = Field(default_factory=_uuid, primary_key=True)
    session_id: uuid.UUID = Field(foreign_key="sessions.id", index=True)
    user_id: Optional[uuid.UUID] = Field(default=None, foreign_key="users.id")
    name: str
    role: Optional[Role] = None
    is_alive: bool = True
    is_bot: bool = False
    seat_order: int = 0
    bot_provider: Optional[str] = None  # "claude" | "openai" | None
    created_at: datetime = Field(default_factory=_now)


class GameState(SQLModel, table=True):
    __tablename__ = "game_states"

    id: uuid.UUID = Field(default_factory=_uuid, primary_key=True)
    session_id: uuid.UUID = Field(foreign_key="sessions.id", unique=True, index=True)
    phase: Phase = Field(default=Phase.LOBBY)
    day_number: int = 0
    winner: Optional[str] = None  # "village" | "shadows" | "fool"
    updated_at: datetime = Field(default_factory=_now)


class Message(SQLModel, table=True):
    __tablename__ = "messages"

    id: uuid.UUID = Field(default_factory=_uuid, primary_key=True)
    session_id: uuid.UUID = Field(foreign_key="sessions.id", index=True)
    player_id: Optional[uuid.UUID] = Field(default=None, foreign_key="players.id")
    text: str
    phase: Phase = Field(default=Phase.DAY)
    day_number: int = 0
    created_at: datetime = Field(default_factory=_now)


class Vote(SQLModel, table=True):
    __tablename__ = "votes"

    id: uuid.UUID = Field(default_factory=_uuid, primary_key=True)
    session_id: uuid.UUID = Field(foreign_key="sessions.id", index=True)
    day_number: int = 0
    voter_id: uuid.UUID = Field(foreign_key="players.id")
    target_id: uuid.UUID = Field(foreign_key="players.id")
    created_at: datetime = Field(default_factory=_now)


class NightAction(SQLModel, table=True):
    __tablename__ = "night_actions"

    id: uuid.UUID = Field(default_factory=_uuid, primary_key=True)
    session_id: uuid.UUID = Field(foreign_key="sessions.id", index=True)
    day_number: int = 0
    actor_id: uuid.UUID = Field(foreign_key="players.id")
    action_type: str  # kill | inspect | protect | heal | poison
    target_id: Optional[uuid.UUID] = Field(default=None, foreign_key="players.id")
    result: dict = Field(default_factory=dict, sa_column=Column(JSONB))
    created_at: datetime = Field(default_factory=_now)
