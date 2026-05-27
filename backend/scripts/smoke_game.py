"""End-to-end socket smoke test: 3 human players, no bots.

Registers 3 users, connects sockets, creates+joins a session, starts the game,
auto-submits night actions, and waits for game_over.
"""
import asyncio
import time
import uuid

import httpx
import socketio

BASE = "http://localhost:8000"


async def make_user(name: str) -> str:
    async with httpx.AsyncClient() as c:
        suffix = uuid.uuid4().hex[:6]
        r = await c.post(
            f"{BASE}/auth/register",
            json={"username": f"{name}{suffix}", "email": f"{name}{suffix}@t.com", "password": "secret123"},
        )
        r.raise_for_status()
        return r.json()["access_token"]


class Client:
    def __init__(self, label: str, token: str):
        self.label = label
        self.token = token
        self.sio = socketio.AsyncClient()
        self.player_id = None
        self.code = None
        self.role_key = None
        self.players = []
        self.done = asyncio.Event()
        self.result = None
        self._wire()

    def _wire(self):
        sio = self.sio

        @sio.on("session_created")
        async def _(d):
            self.code = d["session_code"]
            self.player_id = d["player_id"]
            self.players = d["players"]

        @sio.on("session_joined")
        async def _(d):
            self.player_id = d["player_id"]
            self.players = d["players"]

        @sio.on("player_joined")
        async def _(d):
            self.players = d["players"]

        @sio.on("game_started")
        async def _(d):
            self.role_key = d["role_key"]
            print(f"[{self.label}] role = {d['your_role']}")

        @sio.on("phase_changed")
        async def _(d):
            self.players = self.players  # noop
            if d["phase"] == "night":
                await self._do_night()
            elif d["phase"] == "vote":
                await self._do_vote()

        @sio.on("elimination")
        async def _(d):
            print(f"   ☠️  {d['player_name']} eliminated ({d['role']})")

        @sio.on("game_over")
        async def _(d):
            self.result = d
            print(f"[{self.label}] GAME OVER → {d['winner']}: {d['reason']}")
            self.done.set()

        @sio.on("error")
        async def _(d):
            print(f"[{self.label}] ERROR: {d['message']}")

    def _other_alive(self):
        return [p for p in self.players if p["id"] != self.player_id and p["is_alive"]]

    async def _do_night(self):
        action = {
            "shadow_walker": "kill",
            "oracle": "inspect",
            "guardian": "protect",
            "alchemist": "heal",
        }.get(self.role_key)
        if not action:
            return
        others = self._other_alive()
        if others:
            await self.sio.emit(
                "night_action", {"action_type": action, "target_id": others[0]["id"]}
            )

    async def _do_vote(self):
        others = self._other_alive()
        if others:
            await self.sio.emit("cast_vote", {"target_id": others[0]["id"]})

    async def connect(self):
        await self.sio.connect(BASE, auth={"token": self.token}, transports=["websocket"])


async def main():
    tokens = await asyncio.gather(make_user("alice"), make_user("bob"), make_user("carol"))
    a, b, c = (Client(l, t) for l, t in zip("ABC", tokens))
    for cl in (a, b, c):
        await cl.connect()

    await a.sio.emit("create_session", {"max_players": 6, "bots": []})
    await asyncio.sleep(1.0)
    assert a.code, "no session code"
    print(f"session code = {a.code}")

    await b.sio.emit("join_session", {"session_code": a.code})
    await c.sio.emit("join_session", {"session_code": a.code})
    await asyncio.sleep(1.0)

    await a.sio.emit("start_game", {})

    start = time.time()
    try:
        await asyncio.wait_for(a.done.wait(), timeout=180)
    except asyncio.TimeoutError:
        print("TIMEOUT — game did not finish")
    print(f"elapsed: {time.time() - start:.1f}s")

    for cl in (a, b, c):
        await cl.sio.disconnect()

    assert a.result and a.result["winner"], "no winner reported"
    print("SMOKE TEST PASSED")


if __name__ == "__main__":
    asyncio.run(main())
