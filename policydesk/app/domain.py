from __future__ import annotations

from dataclasses import dataclass


class AppError(Exception):
    """An error that is safe to show to the user."""

    status = 400
    code = "bad_request"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Invalid(AppError):
    status, code = 400, "invalid_input"


class RateLimited(AppError):
    status, code = 429, "rate_limited"

    def __init__(self, message: str, retry_after: int = 60):
        super().__init__(message)
        self.retry_after = retry_after


class ProviderError(AppError):
    status, code = 502, "provider_error"

    def __init__(self, message: str, retryable: bool = True, status: int = 502):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


class Unauthorized(AppError):
    status, code = 401, "not_signed_in"

    def __init__(self, message: str = "Sign in required.", code: str = "not_signed_in"):
        super().__init__(message)
        self.code = code


class Forbidden(AppError):
    status, code = 403, "forbidden"

    def __init__(self, message: str = "You do not have permission for this action.", code: str = "forbidden"):
        super().__init__(message)
        self.code = code


class NotFound(AppError):
    status, code = 404, "not_found"


class PayloadTooLarge(AppError):
    status, code = 413, "too_large"


@dataclass(frozen=True)
class Completion:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


@dataclass(frozen=True)
class User:
    id: str
    tenant_id: str
    email: str
    name: str
    role: str
    department: str
    extra_departments: tuple[str, ...] = ()

    def readable_departments(self) -> set[str]:
        departments = {"general"}
        if self.department:
            departments.add(self.department)
        departments.update(dept for dept in self.extra_departments if dept)
        return departments


@dataclass(frozen=True)
class Chunk:
    id: int | str
    tenant_id: str
    document_id: str
    title: str
    department: str
    section: str
    text: str
    embedding: tuple[float, ...]

    @property
    def doc_title(self) -> str:
        return self.title

    @property
    def doc_id(self) -> str:
        return self.document_id


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    overlap: int
    similarity: float


@dataclass(frozen=True)
class Citation:
    number: int
    doc_id: str
    title: str
    section: str
    excerpt: str


@dataclass(frozen=True)
class Answer:
    status: str
    text: str
    citations: tuple[Citation, ...] = ()
    cached: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    prompt_version: str = ""
    model: str = ""

