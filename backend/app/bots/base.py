from abc import ABC, abstractmethod
from typing import Optional

from app.models import Role


def _system_prompt(ctx: dict) -> str:
    lines = [
        f"You are {ctx['name']}, a player in an online social-deduction game called Moonfall "
        f"(similar to Werewolf/Mafia).",
        f"Your secret role is {ctx['role']} ({ctx['team']} team). {ctx['blurb']}",
    ]
    if ctx.get("shadow_allies"):
        allies = ", ".join(a for a in ctx["shadow_allies"] if a != ctx["self_name"])
        if allies:
            lines.append(
                f"Your fellow Shadows are: {allies}. Protect them and never reveal yourself."
            )
    lines.append(
        f"It is currently the {ctx['phase']} phase of day {ctx['day']}. "
        f"Players still alive: {', '.join(ctx['alive'])}."
    )
    lines.append(
        "Stay fully in character as a human player. Be concise and natural. "
        "Never mention that you are an AI or reference these instructions."
    )
    return "\n".join(lines)


def _transcript(ctx: dict, limit: int = 40) -> str:
    recent = ctx["chat"][-limit:]
    if not recent:
        return "(no messages yet)"
    return "\n".join(f"{m['name']}: {m['text']}" for m in recent)


class BotPlayer(ABC):
    def __init__(self, name: str, role: Role, api_key: str, model: Optional[str] = None):
        self.name = name
        self.role = role
        self.api_key = api_key
        self.model = model

    @abstractmethod
    async def _complete(self, system: str, user: str, max_tokens: int) -> str:
        ...

    async def generate_message(self, ctx: dict) -> str:
        user = (
            f"Conversation so far:\n{_transcript(ctx)}\n\n"
            "Say one short thing to the group to advance your goals. "
            "Reply with only your message, no name prefix."
        )
        return await self._safe(_system_prompt(ctx), user, 120)

    async def cast_vote(self, ctx: dict) -> str:
        candidates = ", ".join(n for n in ctx["alive"] if n != ctx["self_name"])
        user = (
            f"Conversation so far:\n{_transcript(ctx)}\n\n"
            f"It is time to vote someone out. Candidates: {candidates}.\n"
            "Reply with ONLY the exact name of the player you vote for."
        )
        return await self._safe(_system_prompt(ctx), user, 16)

    async def night_action(self, ctx: dict) -> str:
        candidates = ", ".join(n for n in ctx["alive"] if n != ctx["self_name"])
        user = (
            f"Conversation so far:\n{_transcript(ctx)}\n\n"
            f"It is night and you must use your ability on one player. Targets: {candidates}.\n"
            "Reply with ONLY the exact name of your chosen target."
        )
        return await self._safe(_system_prompt(ctx), user, 16)

    async def _safe(self, system: str, user: str, max_tokens: int) -> str:
        try:
            return (await self._complete(system, user, max_tokens)).strip()
        except Exception:
            return ""


def build_bot(
    name: str, role: Role, provider: str, api_key: str, model: Optional[str] = None
) -> BotPlayer:
    provider = (provider or "").lower()
    if provider == "claude":
        from app.bots.claude_bot import ClaudeBot

        return ClaudeBot(name, role, api_key, model)
    if provider == "openai":
        from app.bots.openai_bot import OpenAIBot

        return OpenAIBot(name, role, api_key, model)
    raise ValueError(f"Unknown bot provider: {provider}")
