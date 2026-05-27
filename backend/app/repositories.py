import uuid
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models import (
    GameSession,
    GameState,
    Message,
    NightAction,
    Phase,
    Player,
    Role,
    SessionStatus,
    User,
    Vote,
)


# ---- Users ----
async def get_user_by_username(db: AsyncSession, username: str) -> Optional[User]:
    res = await db.execute(select(User).where(User.username == username))
    return res.scalar_one_or_none()


async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
    res = await db.execute(select(User).where(User.email == email))
    return res.scalar_one_or_none()


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> Optional[User]:
    return await db.get(User, user_id)


async def create_user(db: AsyncSession, user: User) -> User:
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


# ---- Sessions ----
async def get_session_by_code(db: AsyncSession, code: str) -> Optional[GameSession]:
    res = await db.execute(select(GameSession).where(GameSession.code == code))
    return res.scalar_one_or_none()


async def get_session(db: AsyncSession, session_id: uuid.UUID) -> Optional[GameSession]:
    return await db.get(GameSession, session_id)


async def create_session(db: AsyncSession, session: GameSession) -> GameSession:
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


async def update_session_status(
    db: AsyncSession, session_id: uuid.UUID, status: SessionStatus
) -> None:
    session = await db.get(GameSession, session_id)
    if session:
        session.status = status
        db.add(session)
        await db.commit()


# ---- Players ----
async def add_player(db: AsyncSession, player: Player) -> Player:
    db.add(player)
    await db.commit()
    await db.refresh(player)
    return player


async def list_players(db: AsyncSession, session_id: uuid.UUID) -> list[Player]:
    res = await db.execute(
        select(Player)
        .where(Player.session_id == session_id)
        .order_by(Player.seat_order)
    )
    return list(res.scalars().all())


async def get_player(db: AsyncSession, player_id: uuid.UUID) -> Optional[Player]:
    return await db.get(Player, player_id)


async def update_player(db: AsyncSession, player: Player) -> Player:
    db.add(player)
    await db.commit()
    await db.refresh(player)
    return player


# ---- Game state ----
async def get_game_state(db: AsyncSession, session_id: uuid.UUID) -> Optional[GameState]:
    res = await db.execute(
        select(GameState).where(GameState.session_id == session_id)
    )
    return res.scalar_one_or_none()


async def upsert_game_state(
    db: AsyncSession,
    session_id: uuid.UUID,
    phase: Phase,
    day_number: int,
    winner: Optional[str] = None,
) -> GameState:
    state = await get_game_state(db, session_id)
    if state is None:
        state = GameState(session_id=session_id)
    state.phase = phase
    state.day_number = day_number
    state.winner = winner
    db.add(state)
    await db.commit()
    await db.refresh(state)
    return state


# ---- Messages ----
async def add_message(db: AsyncSession, message: Message) -> Message:
    db.add(message)
    await db.commit()
    await db.refresh(message)
    return message


async def list_messages(db: AsyncSession, session_id: uuid.UUID) -> list[Message]:
    res = await db.execute(
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at)
    )
    return list(res.scalars().all())


# ---- Votes ----
async def add_vote(db: AsyncSession, vote: Vote) -> Vote:
    db.add(vote)
    await db.commit()
    await db.refresh(vote)
    return vote


# ---- Night actions ----
async def add_night_action(db: AsyncSession, action: NightAction) -> NightAction:
    db.add(action)
    await db.commit()
    await db.refresh(action)
    return action
