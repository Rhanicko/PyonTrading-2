from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StrictBool

from app.api.routes import require_operator_token

router = APIRouter(prefix="/api/research/power", tags=["research-power"])


class PowerControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


@router.get("")
def status(request: Request):
    return request.app.state.keep_awake.snapshot()


@router.post("/control")
def control(payload: PowerControl, request: Request, _owner: None = Depends(require_operator_token)):
    try:
        return request.app.state.keep_awake.set_enabled(payload.enabled)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
