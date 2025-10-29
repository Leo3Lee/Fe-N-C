from __future__ import annotations

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from .. import crud, schemas
from ..db import get_db

router = APIRouter(
    prefix="/structures/{structure_id}/adsorptions", tags=["adsorptions"]
)

STRUCTURE_NOT_FOUND = {
    404: {
        "description": "Structure not found",
        "content": {"application/json": {"example": {"detail": "Structure not found"}}},
    }
}

ADSORPTION_NOT_FOUND = {
    404: {
        "description": "Adsorption configuration not found",
        "content": {
            "application/json": {"example": {"detail": "Adsorption not found"}}
        },
    }
}


@router.get(
    "/",
    response_model=List[schemas.AdsorptionConfigRead],
    response_model_exclude_none=True,
    summary="List adsorptions on a structure",
    responses=STRUCTURE_NOT_FOUND,
)
def list_adsorptions(
    structure_id: UUID = Path(..., description="Parent structure UUID"),
    skip: int = Query(0, ge=0, description="Number of items to skip for pagination"),
    limit: int = Query(
        100, ge=1, le=200, description="Maximum number of items returned per page"
    ),
    db: Session = Depends(get_db),
):
    parent = crud.get_structure(db, structure_id)
    if not parent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Structure not found"
        )
    return crud.list_adsorptions(db, structure_id, skip=skip, limit=limit)


@router.post(
    "/",
    response_model=schemas.AdsorptionConfigRead,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    summary="Create an adsorption configuration",
    responses=STRUCTURE_NOT_FOUND,
)
def create_adsorption(
    payload: schemas.AdsorptionConfigCreate,
    structure_id: UUID = Path(..., description="Parent structure UUID"),
    db: Session = Depends(get_db),
):
    parent = crud.get_structure(db, structure_id)
    if not parent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Structure not found"
        )
    return crud.create_adsorption(db, structure_id, payload)


@router.get(
    "/{adsorption_id}",
    response_model=schemas.AdsorptionConfigRead,
    response_model_exclude_none=True,
    summary="Fetch a specific adsorption configuration",
    responses={**STRUCTURE_NOT_FOUND, **ADSORPTION_NOT_FOUND},
)
def get_adsorption(
    structure_id: UUID = Path(..., description="Parent structure UUID"),
    adsorption_id: UUID = Path(..., description="Adsorption UUID"),
    db: Session = Depends(get_db),
):
    obj = crud.get_adsorption(db, structure_id, adsorption_id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Adsorption not found"
        )
    return obj


@router.patch(
    "/{adsorption_id}",
    response_model=schemas.AdsorptionConfigRead,
    response_model_exclude_none=True,
    summary="Partially update an adsorption configuration",
    responses={**STRUCTURE_NOT_FOUND, **ADSORPTION_NOT_FOUND},
)
def patch_adsorption(
    payload: schemas.AdsorptionConfigUpdate,
    structure_id: UUID = Path(..., description="Parent structure UUID"),
    adsorption_id: UUID = Path(..., description="Adsorption UUID"),
    db: Session = Depends(get_db),
):
    updated = crud.update_adsorption(db, structure_id, adsorption_id, payload)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Adsorption not found"
        )
    return updated


@router.delete(
    "/{adsorption_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an adsorption configuration",
    responses={**STRUCTURE_NOT_FOUND, **ADSORPTION_NOT_FOUND},
)
def delete_adsorption(
    structure_id: UUID = Path(..., description="Parent structure UUID"),
    adsorption_id: UUID = Path(..., description="Adsorption UUID"),
    db: Session = Depends(get_db),
):
    deleted = crud.delete_adsorption(db, structure_id, adsorption_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Adsorption not found"
        )
