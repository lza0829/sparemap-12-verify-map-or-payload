from __future__ import annotations
from pydantic import BaseModel, Field
from fastapi import APIRouter
from app.db import db
from app.services.remap import (
    fabricate_aligned_empty,
    get_truth,
    list_verify,
    refresh_verify,
    set_truth,
)

router = APIRouter()


class TruthIn(BaseModel):
    truth: str


class FabricateIn(BaseModel):
    lba: int = Field(ge=0)


@router.get("/核读")
def verify_list():
    with db() as conn:
        return list_verify(conn)


@router.post("/核读/刷新")
def verify_refresh():
    with db() as conn:
        return refresh_verify(conn)


@router.get("/核读/真源")
def verify_truth():
    with db() as conn:
        return {"truth": get_truth(conn)}


@router.put("/核读/真源")
def verify_truth_put(body: TruthIn):
    with db() as conn:
        return set_truth(conn, body.truth)


@router.post("/核读/造块空")
def verify_fabricate(body: FabricateIn):
    with db() as conn:
        return fabricate_aligned_empty(conn, body.lba)
