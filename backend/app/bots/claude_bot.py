from typing import Optional

from anthropic import AsyncAnthropic

from app.bots.base import BotPlayer
from app.models import Role

DEFAULT_MODEL = "claude-sonnet-4-6"


class ClaudeBot(BotPlayer):
    def __init__(self, name: str, role: Role, api_key: str, model: Optional[str] = None):
        super().__init__(name, role, api_key, model or DEFAULT_MODEL)
        self._client = AsyncAnthropic(api_key=api_key)

    async def _complete(self, system: str, user: str, max_tokens: int) -> str:
        resp = await self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        parts = [b.text for b in resp.content if getattr(b, "type", None) == "text"]
        return "".join(parts)
