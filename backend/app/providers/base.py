from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderChunk:
    text: str = ""
    tokens_in: int | None = None
    tokens_out: int | None = None


@dataclass(frozen=True)
class ProviderResult:
    reply: str
    tokens_in: int
    tokens_out: int
    model: str
    company: str


class Provider(ABC):
    company: str

    @abstractmethod
    def stream_chat(self, model: str, messages: list[dict[str, str]]) -> AsyncIterator[ProviderChunk]:
        """Yield reply pieces and final token counts from the provider."""

    async def chat(self, model: str, messages: list[dict[str, str]]) -> ProviderResult:
        pieces: list[str] = []
        tokens_in = 0
        tokens_out = 0

        async for chunk in self.stream_chat(model, messages):
            if chunk.text:
                pieces.append(chunk.text)
            if chunk.tokens_in is not None:
                tokens_in = chunk.tokens_in
            if chunk.tokens_out is not None:
                tokens_out = chunk.tokens_out

        return ProviderResult(
            reply="".join(pieces),
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            model=model,
            company=self.company,
        )
