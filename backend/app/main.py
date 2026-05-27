import secrets
import uuid
from contextlib import asynccontextmanager

import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import SQLModel

from app import repositories as repo
from app.auth.routes import router as auth_router
from app.auth.security import decode_token
from app.config import settings
from app.db import async_session_maker, engine
from app.game.engine import GameEngine
from app.models import GameSession, Phase, Player, SessionStatus
from app.sessions import get_engine, set_engine

# Bot credentials live only in memory (never persisted): session_id -> {player_id: cfg}
_bot_creds: dict[uuid.UUID, dict[uuid.UUID, dict]] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Dev convenience: ensure tables exist. Production uses Alembic migrations.
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield


api = FastAPI(title="Moonfall", lifespan=lifespan)
api.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
api.include_router(auth_router)


@api.get("/health")
async def health():
    return {"status": "ok"}


sio = socketio.AsyncServer(
    async_mode="asgi", cors_allowed_origins=[settings.frontend_origin]
)
app = socketio.ASGIApp(sio, other_asgi_app=api)


def _make_emit():
    async def emit(event: str, data: dict, room: str):
        await sio.emit(event, data, room=room)

    return emit


def _gen_code() -> str:
    return secrets.token_hex(3).upper()


async def _players_payload(session_id: uuid.UUID) -> list[dict]:
    async with async_session_maker() as db:
        players = await repo.list_players(db, session_id)
    return [
        {
            "id": str(p.id),
            "name": p.name,
            "is_bot": p.is_bot,
            "is_alive": p.is_alive,
            "bot_provider": p.bot_provider,
        }
        for p in players
    ]


# ---------------- socket handlers ----------------
@sio.event
async def connect(sid, environ, auth):
    token = (auth or {}).get("token")
    payload = decode_token(token) if token else None
    if not payload:
        return False  # reject unauthenticated sockets
    await sio.save_session(
        sid, {"user_id": payload["sub"], "username": payload["username"]}
    )
    return True


@sio.event
async def disconnect(sid):
    pass


@sio.event
async def create_session(sid, data):
    sess = await sio.get_session(sid)
    user_id = uuid.UUID(sess["user_id"])
    username = sess["username"]
    max_players = int(data.get("max_players", 8))
    bots = data.get("bots", [])

    async with async_session_maker() as db:
        code = _gen_code()
        while await repo.get_session_by_code(db, code):
            code = _gen_code()
        gs = await repo.create_session(
            db,
            GameSession(
                code=code,
                creator_id=user_id,
                max_players=max_players,
                status=SessionStatus.LOBBY,
            ),
        )
        creator = await repo.add_player(
            db,
            Player(
                session_id=gs.id,
                user_id=user_id,
                name=username,
                is_bot=False,
                seat_order=0,
            ),
        )
        _bot_creds[gs.id] = {}
        seat = 1
        for b in bots:
            bot_row = await repo.add_player(
                db,
                Player(
                    session_id=gs.id,
                    name=b["name"],
                    is_bot=True,
                    bot_provider=b.get("provider"),
                    seat_order=seat,
                ),
            )
            _bot_creds[gs.id][bot_row.id] = {
                "provider": b.get("provider"),
                "api_key": b.get("api_key"),
                "model": b.get("model"),
            }
            seat += 1

    await sio.save_session(
        sid,
        {
            **sess,
            "session_id": str(gs.id),
            "code": gs.code,
            "player_id": str(creator.id),
        },
    )
    await sio.enter_room(sid, gs.code)
    await sio.enter_room(sid, str(creator.id))
    await sio.emit(
        "session_created",
        {
            "session_code": gs.code,
            "session_id": str(gs.id),
            "player_id": str(creator.id),
            "players": await _players_payload(gs.id),
        },
        to=sid,
    )


@sio.event
async def join_session(sid, data):
    sess = await sio.get_session(sid)
    user_id = uuid.UUID(sess["user_id"])
    username = sess["username"]
    code = (data.get("session_code") or "").upper()

    async with async_session_maker() as db:
        gs = await repo.get_session_by_code(db, code)
        if not gs:
            return await sio.emit("error", {"message": "Session not found"}, to=sid)
        players = await repo.list_players(db, gs.id)
        existing = next((p for p in players if p.user_id == user_id), None)
        if existing:
            player = existing
        else:
            if gs.status != SessionStatus.LOBBY:
                return await sio.emit(
                    "error", {"message": "Game already started"}, to=sid
                )
            player = await repo.add_player(
                db,
                Player(
                    session_id=gs.id,
                    user_id=user_id,
                    name=username,
                    is_bot=False,
                    seat_order=len(players),
                ),
            )

    await sio.save_session(
        sid,
        {**sess, "session_id": str(gs.id), "code": gs.code, "player_id": str(player.id)},
    )
    await sio.enter_room(sid, gs.code)
    await sio.enter_room(sid, str(player.id))

    payload = await _players_payload(gs.id)
    await sio.emit(
        "session_joined",
        {
            "session_code": gs.code,
            "session_id": str(gs.id),
            "player_id": str(player.id),
            "players": payload,
            "status": gs.status.value,
        },
        to=sid,
    )
    await sio.emit("player_joined", {"players": payload}, room=gs.code)

    # Late joiner of an active game: replay current state + history.
    eng = get_engine(gs.id)
    if eng and eng.phase != Phase.LOBBY:
        await sio.emit(
            "state_replay",
            {
                "phase": eng.phase.value,
                "day_number": eng.day_number,
                "chat": eng.chat,
                "players": payload,
            },
            to=sid,
        )


@sio.event
async def start_game(sid, data):
    sess = await sio.get_session(sid)
    session_id = uuid.UUID(sess["session_id"])

    async with async_session_maker() as db:
        gs = await repo.get_session(db, session_id)
        if not gs or gs.creator_id != uuid.UUID(sess["user_id"]):
            return await sio.emit(
                "error", {"message": "Only the host can start"}, to=sid
            )
        if gs.status != SessionStatus.LOBBY:
            return
        players = await repo.list_players(db, session_id)

    if len(players) < 3:
        return await sio.emit(
            "error", {"message": "Need at least 3 players to start"}, to=sid
        )

    eng = GameEngine(session_id=session_id, code=gs.code, emit=_make_emit())
    set_engine(session_id, eng)
    await eng.start(players, _bot_creds.get(session_id, {}))


@sio.event
async def send_message(sid, data):
    sess = await sio.get_session(sid)
    eng = get_engine(uuid.UUID(sess["session_id"]))
    if eng:
        await eng.submit_message(uuid.UUID(sess["player_id"]), data.get("text", ""))


@sio.event
async def cast_vote(sid, data):
    sess = await sio.get_session(sid)
    eng = get_engine(uuid.UUID(sess["session_id"]))
    if eng and data.get("target_id"):
        await eng.submit_vote(
            uuid.UUID(sess["player_id"]), uuid.UUID(data["target_id"])
        )


@sio.event
async def night_action(sid, data):
    sess = await sio.get_session(sid)
    eng = get_engine(uuid.UUID(sess["session_id"]))
    if eng and data.get("target_id"):
        eng.submit_night_action(
            uuid.UUID(sess["player_id"]),
            data.get("action_type", ""),
            uuid.UUID(data["target_id"]),
        )


@sio.event
async def marksman_shot(sid, data):
    sess = await sio.get_session(sid)
    eng = get_engine(uuid.UUID(sess["session_id"]))
    if eng and data.get("target_id"):
        eng.submit_marksman_shot(
            uuid.UUID(sess["player_id"]), uuid.UUID(data["target_id"])
        )
