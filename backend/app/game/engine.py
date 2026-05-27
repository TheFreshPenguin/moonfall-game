import asyncio
import random
import uuid
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

from app import repositories as repo
from app.bots.base import BotPlayer, build_bot
from app.db import async_session_maker
from app.game.roles import ROLE_INFO, assign_roles
from app.models import (
    SHADOW_TEAM,
    Message,
    NightAction,
    Phase,
    Player,
    Role,
    SessionStatus,
    Vote,
)

# Phase timers (seconds). Kept short enough to feel lively.
NIGHT_SECONDS = 45
DISCUSSION_SECONDS = 90
VOTE_SECONDS = 30
POLL_INTERVAL = 0.5

EmitFn = Callable[..., Awaitable[None]]


@dataclass
class PlayerView:
    id: uuid.UUID
    name: str
    role: Role
    is_bot: bool
    is_alive: bool = True
    # Alchemist potion tracking
    heal_used: bool = False
    poison_used: bool = False


@dataclass
class GameEngine:
    session_id: uuid.UUID
    code: str
    emit: EmitFn
    players: list[PlayerView] = field(default_factory=list)
    bots: dict[uuid.UUID, BotPlayer] = field(default_factory=dict)
    phase: Phase = Phase.LOBBY
    day_number: int = 0
    winner: Optional[str] = None
    chat: list[dict] = field(default_factory=list)

    # transient per-phase human input
    _night_actions: dict[uuid.UUID, dict] = field(default_factory=dict)
    _votes: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)
    _marksman_target: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)
    _rng: random.Random = field(default_factory=random.Random)
    _loop_task: Optional[asyncio.Task] = None

    # ---------- helpers ----------
    def get(self, pid: uuid.UUID) -> Optional[PlayerView]:
        return next((p for p in self.players if p.id == pid), None)

    @property
    def alive(self) -> list[PlayerView]:
        return [p for p in self.players if p.is_alive]

    def alive_names(self) -> list[str]:
        return [p.name for p in self.alive]

    def shadow_allies(self) -> list[str]:
        return [p.name for p in self.players if p.role in SHADOW_TEAM]

    async def _persist_state(self, winner: Optional[str] = None):
        async with async_session_maker() as db:
            await repo.upsert_game_state(
                db, self.session_id, self.phase, self.day_number, winner
            )

    async def _save_message(self, player: Optional[PlayerView], text: str):
        self.chat.append({"name": player.name if player else "Narrator", "text": text})
        async with async_session_maker() as db:
            await repo.add_message(
                db,
                Message(
                    session_id=self.session_id,
                    player_id=player.id if player else None,
                    text=text,
                    phase=self.phase,
                    day_number=self.day_number,
                ),
            )
        await self.emit(
            "message",
            {
                "player_name": player.name if player else "Narrator",
                "text": text,
                "is_system": player is None,
            },
            room=self.code,
        )

    def _ctx(self, viewer: PlayerView) -> dict:
        """Context handed to a bot for decision-making."""
        info = ROLE_INFO[viewer.role]
        return {
            "name": viewer.name,
            "role": info["label"],
            "team": info["team"],
            "blurb": info["blurb"],
            "phase": self.phase.value,
            "day": self.day_number,
            "alive": self.alive_names(),
            "shadow_allies": self.shadow_allies()
            if viewer.role in SHADOW_TEAM
            else [],
            "chat": list(self.chat),
            "self_name": viewer.name,
        }

    # ---------- lifecycle ----------
    async def start(self, lobby_players: list[Player], bot_configs: dict[uuid.UUID, dict]):
        """lobby_players: DB Player rows. bot_configs: player_id -> {provider, api_key, model}."""
        roles = assign_roles(len(lobby_players), self._rng)
        async with async_session_maker() as db:
            for pl, role in zip(lobby_players, roles):
                pl.role = role
                await repo.update_player(db, pl)
                pv = PlayerView(
                    id=pl.id, name=pl.name, role=role, is_bot=pl.is_bot
                )
                self.players.append(pv)
                if pl.is_bot and pl.id in bot_configs:
                    cfg = bot_configs[pl.id]
                    self.bots[pl.id] = build_bot(
                        name=pl.name,
                        role=role,
                        provider=cfg["provider"],
                        api_key=cfg["api_key"],
                        model=cfg.get("model"),
                    )
            await repo.update_session_status(db, self.session_id, SessionStatus.ACTIVE)

        # Private role reveal to each player.
        for p in self.players:
            await self.emit(
                "game_started",
                {
                    "your_role": ROLE_INFO[p.role]["label"],
                    "role_key": p.role.value,
                    "blurb": ROLE_INFO[p.role]["blurb"],
                    "team": ROLE_INFO[p.role]["team"],
                    "shadow_allies": self.shadow_allies()
                    if p.role in SHADOW_TEAM
                    else [],
                },
                room=str(p.id),
            )
        self._loop_task = asyncio.create_task(self._run())

    async def _run(self):
        try:
            await asyncio.sleep(2)
            while self.winner is None:
                await self._night_phase()
                if self._check_win():
                    break
                await self._day_phase()
                if self._check_win():
                    break
            self.phase = Phase.GAME_OVER
            await self._persist_state(self.winner)
            await self.emit(
                "game_over",
                {"winner": self.winner, "reason": self._win_reason()},
                room=self.code,
            )
            await self._finalize_stats()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # surface engine errors to the room
            await self.emit("error", {"message": f"Engine error: {exc}"}, room=self.code)

    # ---------- night ----------
    async def _night_phase(self):
        self.day_number += 1
        self.phase = Phase.NIGHT
        self._night_actions = {}
        await self._persist_state()
        await self.emit(
            "phase_changed",
            {"phase": "night", "day_number": self.day_number, "timer_seconds": NIGHT_SECONDS},
            room=self.code,
        )
        await self._save_message(None, f"Night {self.day_number} falls. The village sleeps.")

        # Bots act immediately, in parallel.
        await asyncio.gather(*[self._bot_night(p) for p in self.alive if p.is_bot])

        # Wait for human night-action roles to submit (or timeout).
        await self._wait_for(self._humans_done_night, NIGHT_SECONDS)
        await self._resolve_night()

    def _needs_night_action(self, p: PlayerView) -> bool:
        return p.is_alive and ROLE_INFO[p.role]["has_night_action"]

    def _humans_done_night(self) -> bool:
        for p in self.alive:
            if p.is_bot or not self._needs_night_action(p):
                continue
            if p.id not in self._night_actions:
                return False
        return True

    async def _bot_night(self, p: PlayerView):
        if not self._needs_night_action(p):
            return
        bot = self.bots.get(p.id)
        if not bot:
            return
        target_name = await bot.night_action(self._ctx(p))
        target = self._by_name(target_name)
        action_type = self._action_type_for(p.role)
        if target and action_type:
            self._night_actions[p.id] = {
                "action_type": action_type,
                "target_id": target.id,
            }

    def _action_type_for(self, role: Role) -> Optional[str]:
        return {
            Role.SHADOW_WALKER: "kill",
            Role.ORACLE: "inspect",
            Role.GUARDIAN: "protect",
            Role.ALCHEMIST: "heal",  # bots default to heal; humans pick heal/poison
        }.get(role)

    async def _resolve_night(self):
        kill_targets: list[uuid.UUID] = []
        protected: set[uuid.UUID] = set()
        poison_targets: list[uuid.UUID] = []

        for actor_id, act in self._night_actions.items():
            actor = self.get(actor_id)
            at = act["action_type"]
            target = self.get(act["target_id"]) if act.get("target_id") else None
            if not actor or not target:
                continue
            async with async_session_maker() as db:
                await repo.add_night_action(
                    db,
                    NightAction(
                        session_id=self.session_id,
                        day_number=self.day_number,
                        actor_id=actor_id,
                        action_type=at,
                        target_id=target.id,
                    ),
                )
            if at == "kill":
                kill_targets.append(target.id)
            elif at == "protect":
                protected.add(target.id)
            elif at == "heal":
                if not actor.heal_used:
                    actor.heal_used = True
                    protected.add(target.id)
            elif at == "poison":
                if not actor.poison_used:
                    actor.poison_used = True
                    poison_targets.append(target.id)
            elif at == "inspect":
                alignment = "shadow" if target.role == Role.SHADOW_WALKER else "village"
                await self.emit(
                    "oracle_result",
                    {"target_name": target.name, "alignment": alignment},
                    room=str(actor_id),
                )

        # Shadow kill: pick the majority-voted target.
        deaths: list[uuid.UUID] = []
        if kill_targets:
            victim_id = self._majority(kill_targets)
            if victim_id and victim_id not in protected:
                deaths.append(victim_id)
        for pid in poison_targets:
            if pid not in deaths:
                deaths.append(pid)

        killed_names = []
        for pid in deaths:
            victim = self.get(pid)
            if victim and victim.is_alive:
                killed_names.append(victim.name)
                await self._eliminate(victim, reveal=True)

        if killed_names:
            await self._save_message(
                None, f"Dawn breaks. The village lost: {', '.join(killed_names)}."
            )
        else:
            await self._save_message(None, "Dawn breaks. Everyone survived the night.")
        await self.emit("night_result", {"killed": killed_names}, room=self.code)

    # ---------- day ----------
    async def _day_phase(self):
        self.phase = Phase.DAY
        await self._persist_state()
        await self.emit(
            "phase_changed",
            {"phase": "day", "day_number": self.day_number, "timer_seconds": DISCUSSION_SECONDS},
            room=self.code,
        )
        await self._save_message(None, "The village gathers to debate.")

        # Bots chat during discussion, staggered.
        bot_chatter = [
            asyncio.create_task(self._bot_chatter(p))
            for p in self.alive
            if p.is_bot
        ]
        await asyncio.sleep(DISCUSSION_SECONDS)
        for t in bot_chatter:
            t.cancel()

        await self._vote_phase()

    async def _bot_chatter(self, p: PlayerView):
        bot = self.bots.get(p.id)
        if not bot:
            return
        try:
            for _ in range(self._rng.randint(1, 3)):
                await asyncio.sleep(self._rng.uniform(4, 18))
                if not p.is_alive or self.phase != Phase.DAY:
                    return
                text = await bot.generate_message(self._ctx(p))
                if text:
                    await self._save_message(p, text.strip())
        except asyncio.CancelledError:
            return

    async def _vote_phase(self):
        self.phase = Phase.VOTE
        self._votes = {}
        await self._persist_state()
        await self.emit(
            "phase_changed",
            {"phase": "vote", "day_number": self.day_number, "timer_seconds": VOTE_SECONDS},
            room=self.code,
        )
        await self._save_message(None, "Voting has opened. Choose who to banish.")

        await asyncio.gather(*[self._bot_vote(p) for p in self.alive if p.is_bot])
        await self._wait_for(self._humans_done_voting, VOTE_SECONDS)
        await self._resolve_votes()

    def _humans_done_voting(self) -> bool:
        for p in self.alive:
            if p.is_bot:
                continue
            if p.id not in self._votes:
                return False
        return True

    async def _bot_vote(self, p: PlayerView):
        bot = self.bots.get(p.id)
        if not bot:
            return
        target_name = await bot.cast_vote(self._ctx(p))
        target = self._by_name(target_name)
        if target and target.id != p.id:
            await self.submit_vote(p.id, target.id, announce=True)

    async def _resolve_votes(self):
        if not self._votes:
            await self._save_message(None, "No votes were cast. No one is banished.")
            return
        tally: dict[uuid.UUID, int] = {}
        for tgt in self._votes.values():
            tally[tgt] = tally.get(tgt, 0) + 1
        top = max(tally.values())
        leaders = [pid for pid, c in tally.items() if c == top]
        if len(leaders) != 1:
            await self._save_message(None, "The vote is tied. No one is banished.")
            return
        victim = self.get(leaders[0])
        if not victim:
            return
        await self._save_message(
            None, f"The village banishes {victim.name} ({ROLE_INFO[victim.role]['label']})."
        )
        # Fool wins if voted out.
        if victim.role == Role.FOOL:
            await self._eliminate(victim, reveal=True)
            self.winner = "fool"
            return
        await self._eliminate(victim, reveal=True)

    # ---------- elimination ----------
    async def _eliminate(self, victim: PlayerView, reveal: bool):
        if not victim.is_alive:
            return
        victim.is_alive = False
        async with async_session_maker() as db:
            row = await repo.get_player(db, victim.id)
            if row:
                row.is_alive = False
                await repo.update_player(db, row)
        await self.emit(
            "elimination",
            {"player_name": victim.name, "role": ROLE_INFO[victim.role]["label"]},
            room=self.code,
        )
        # Marksman retaliation.
        if victim.role == Role.MARKSMAN:
            await self._marksman_retaliate(victim)

    async def _marksman_retaliate(self, marksman: PlayerView):
        await self.emit(
            "marksman_prompt", {"player_name": marksman.name}, room=str(marksman.id)
        )
        target: Optional[PlayerView] = None
        if marksman.is_bot and (bot := self.bots.get(marksman.id)):
            name = await bot.cast_vote(self._ctx(marksman))
            target = self._by_name(name)
        else:
            await self._wait_for(lambda: marksman.id in self._marksman_target, 20)
            tid = self._marksman_target.get(marksman.id)
            target = self.get(tid) if tid else None
        if not target or not target.is_alive:
            target = next((p for p in self.alive if p.id != marksman.id), None)
        if target:
            await self._save_message(
                None, f"{marksman.name}'s dying shot strikes {target.name}!"
            )
            await self._eliminate(target, reveal=True)

    # ---------- win checks ----------
    def _check_win(self) -> bool:
        if self.winner:
            return True
        shadow_walkers = [p for p in self.alive if p.role == Role.SHADOW_WALKER]
        non_shadow = [p for p in self.alive if p.role not in SHADOW_TEAM]
        if not shadow_walkers:
            self.winner = "village"
            return True
        if len(shadow_walkers) >= len(non_shadow):
            self.winner = "shadows"
            return True
        return False

    def _win_reason(self) -> str:
        return {
            "village": "All Shadows have been eliminated.",
            "shadows": "The Shadows reached parity with the village.",
            "fool": "The Fool was banished and wins alone.",
        }.get(self.winner or "", "")

    async def _finalize_stats(self):
        async with async_session_maker() as db:
            for p in self.players:
                row = await repo.get_player(db, p.id)
                if not row or not row.user_id:
                    continue
                user = await repo.get_user(db, row.user_id)
                if not user:
                    continue
                user.games_played += 1
                team = ROLE_INFO[p.role]["team"]
                won = (
                    (self.winner == "village" and team == "village")
                    or (self.winner == "shadows" and team == "shadows")
                    or (self.winner == "fool" and p.role == Role.FOOL)
                )
                if won:
                    user.wins += 1
                db.add(user)
            await db.commit()

    # ---------- external input from sockets ----------
    async def submit_message(self, player_id: uuid.UUID, text: str):
        p = self.get(player_id)
        if not p or not p.is_alive or self.phase not in (Phase.DAY, Phase.VOTE):
            return
        await self._save_message(p, text.strip())

    def submit_night_action(self, player_id: uuid.UUID, action_type: str, target_id: uuid.UUID):
        p = self.get(player_id)
        if not p or not p.is_alive or self.phase != Phase.NIGHT:
            return
        self._night_actions[player_id] = {
            "action_type": action_type,
            "target_id": target_id,
        }

    async def submit_vote(self, voter_id: uuid.UUID, target_id: uuid.UUID, announce: bool = True):
        voter = self.get(voter_id)
        target = self.get(target_id)
        if not voter or not voter.is_alive or self.phase != Phase.VOTE or not target:
            return
        self._votes[voter_id] = target_id
        async with async_session_maker() as db:
            await repo.add_vote(
                db,
                Vote(
                    session_id=self.session_id,
                    day_number=self.day_number,
                    voter_id=voter_id,
                    target_id=target_id,
                ),
            )
        if announce:
            await self.emit(
                "vote_cast",
                {"voter_name": voter.name, "target_name": target.name},
                room=self.code,
            )

    def submit_marksman_shot(self, marksman_id: uuid.UUID, target_id: uuid.UUID):
        self._marksman_target[marksman_id] = target_id

    # ---------- utilities ----------
    def _by_name(self, name: Optional[str]) -> Optional[PlayerView]:
        if not name:
            return None
        name = name.strip().lower()
        for p in self.alive:
            if p.name.lower() == name:
                return p
        # tolerate fuzzy "vote for X" style answers
        for p in self.alive:
            if p.name.lower() in name:
                return p
        return None

    def _majority(self, ids: list[uuid.UUID]) -> Optional[uuid.UUID]:
        tally: dict[uuid.UUID, int] = {}
        for i in ids:
            tally[i] = tally.get(i, 0) + 1
        if not tally:
            return None
        top = max(tally.values())
        leaders = [pid for pid, c in tally.items() if c == top]
        return self._rng.choice(leaders)

    async def _wait_for(self, predicate: Callable[[], bool], timeout: float):
        elapsed = 0.0
        while elapsed < timeout:
            if predicate():
                return
            await asyncio.sleep(POLL_INTERVAL)
            elapsed += POLL_INTERVAL
