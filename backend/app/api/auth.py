"""Authenticated identity endpoint for the React workspace and support tooling."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import current_principal
from app.models import Principal

router = APIRouter(prefix="/api/auth", tags=["authentication"])
CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


@router.get("/me", response_model=Principal)
async def me(principal: CurrentPrincipal) -> Principal:
    return principal
