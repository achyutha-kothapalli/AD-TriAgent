"""Small FastAPI dependencies shared across route modules."""

from typing import Any

from fastapi import Request


def service(request: Request, name: str) -> Any:
    """Return a lifespan-owned service without leaking construction into routes."""

    return getattr(request.app.state, name)
