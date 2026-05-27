from typing import Optional

from openai import AsyncOpenAI

from app.bots.base import BotPlayer
from app.models import Role

DEFAULT_MODEL = "gpt-4o-mini"


class OpenAIBot(BotPlayer):
    def __init__(self, name: str, role: Role, api_key: str, model: Optional[str] = None):
        super().__init__(name, role, api_key, model or DEFAULT_MODEL)
        self._client = AsyncOpenAI(api_key=api_key)

    async def _complete(self, system: str, user: str, max_tokens: int) -> str:
        resp = await self._client.chat.completions.create(
            model=self.model,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content or ""
