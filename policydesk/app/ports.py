from typing import Protocol, runtime_checkable

from app.domain import Completion


@runtime_checkable
class ChatModel(Protocol):
    name: str

    def complete(self, system: str, user: str) -> Completion: ...


@runtime_checkable
class Embedder(Protocol):
    name: str
    min_similarity: float

    def embed(self, texts: list[str], kind: str) -> list[list[float]]: ...


__all__ = ["ChatModel", "Completion", "Embedder"]
