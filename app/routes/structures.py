from __future__ import annotations

from collections import Counter
import io
import json
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from fastapi.responses import StreamingResponse
import matplotlib
from sqlalchemy.orm import Session

from .. import crud, schemas
from ..db import get_db

matplotlib.use("Agg")
import matplotlib.pyplot as plt

router = APIRouter(prefix="/structures", tags=["structures"])

STRUCTURE_NOT_FOUND = {
    404: {
        "description": "Structure not found",
        "content": {"application/json": {"example": {"detail": "Structure not found"}}},
    }
}


def _fetch_structures(
    db: Session,
    *,
    skip: int,
    limit: int,
    formula: Optional[str] = None,
    tag: Optional[str] = None,
    adsorbate: Optional[str] = None,
) -> List[schemas.StructureRead]:
    """Fetch structures applying optional filters and return as Pydantic models."""
    structures = crud.get_structures(db, skip=skip, limit=limit)

    if formula:
        needle = formula.lower()
        structures = [s for s in structures if needle in s.formula.lower()]

    if tag:
        needle = tag.lower()
        filtered: List = []
        for s in structures:
            tags = [t.lower() for t in (s.tags or [])]
            if needle in tags:
                filtered.append(s)
        structures = filtered

    if adsorbate:
        needle = adsorbate.lower()
        filtered = []
        for s in structures:
            ads_list = list(s.adsorptions or [])
            if any((ads.species or "").lower() == needle for ads in ads_list):
                filtered.append(s)
        structures = filtered

    result: List[schemas.StructureRead] = []
    for s in structures:
        # Touch relationships before serialization
        _ = list(s.files or [])
        _ = list(s.adsorptions or [])
        result.append(schemas.StructureRead.model_validate(s))
    return result


@router.get(
    "/",
    response_model=List[schemas.StructureRead],
    response_model_exclude_none=True,
    summary="List stored structures",
    responses={
        200: {
            "description": "Paginated list of Fe-N-C substrate structures.",
        }
    },
)
def list_structures(
    skip: int = Query(0, ge=0, description="Number of items to skip for pagination"),
    limit: int = Query(
        100, ge=1, le=500, description="Maximum number of items returned per page"
    ),
    formula: Optional[str] = Query(None, description="Filter by formula substring"),
    tag: Optional[str] = Query(None, description="Filter by exact tag match"),
    adsorbate: Optional[str] = Query(
        None, description="Filter structures that include this adsorbate species"
    ),
    db: Session = Depends(get_db),
):
    """Return a paginated list of structures ordered by computation time."""
    return _fetch_structures(
        db,
        skip=skip,
        limit=limit,
        formula=formula,
        tag=tag,
        adsorbate=adsorbate,
    )


@router.get(
    "/{structure_id}",
    response_model=schemas.StructureRead,
    response_model_exclude_none=True,
    summary="Fetch a structure by id",
    responses=STRUCTURE_NOT_FOUND,
)
def get_structure(
    structure_id: UUID = Path(..., description="Structure UUID"),
    db: Session = Depends(get_db),
):
    obj = crud.get_structure(db, structure_id)
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Structure not found"
        )
    return obj


@router.post(
    "/",
    response_model=schemas.StructureRead,
    response_model_exclude_none=True,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new structure entry",
)
def create_structure(payload: schemas.StructureCreate, db: Session = Depends(get_db)):
    return crud.create_structure(db, payload)


@router.patch(
    "/{structure_id}",
    response_model=schemas.StructureRead,
    response_model_exclude_none=True,
    summary="Partially update structure metadata",
    responses=STRUCTURE_NOT_FOUND,
)
def patch_structure(
    payload: schemas.StructureUpdate,
    structure_id: UUID = Path(..., description="Structure UUID"),
    db: Session = Depends(get_db),
):
    updated = crud.update_structure(db, structure_id, payload)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Structure not found"
        )
    return updated


@router.delete(
    "/{structure_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a structure",
    responses=STRUCTURE_NOT_FOUND,
)
def delete_structure(
    structure_id: UUID = Path(..., description="Structure UUID"),
    db: Session = Depends(get_db),
):
    deleted = crud.delete_structure(db, structure_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Structure not found"
        )


@router.get(
    "/export",
    response_class=StreamingResponse,
    summary="Export structures as JSON",
)
def export_structures(
    skip: int = Query(0, ge=0, description="Number of items to skip for pagination"),
    limit: int = Query(
        1000, ge=1, le=5000, description="Maximum number of items exported"
    ),
    formula: Optional[str] = Query(None, description="Filter by formula substring"),
    tag: Optional[str] = Query(None, description="Filter by exact tag match"),
    adsorbate: Optional[str] = Query(
        None, description="Filter structures that include this adsorbate species"
    ),
    db: Session = Depends(get_db),
):
    """Return a downloadable JSON export of structures (with files and adsorptions)."""
    structures = _fetch_structures(
        db,
        skip=skip,
        limit=limit,
        formula=formula,
        tag=tag,
        adsorbate=adsorbate,
    )
    payload = [item.model_dump(mode="json") for item in structures]

    buffer = io.BytesIO()
    buffer.write(json.dumps(payload, indent=2).encode("utf-8"))
    buffer.seek(0)

    headers = {
        "Content-Disposition": 'attachment; filename="structures_export.json"',
        "Cache-Control": "no-store",
    }
    return StreamingResponse(buffer, media_type="application/json", headers=headers)


@router.get(
    "/{structure_id}/plot",
    response_class=StreamingResponse,
    summary="Visualize adsorption distribution for a structure",
    responses=STRUCTURE_NOT_FOUND,
)
def plot_structure(
    structure_id: UUID = Path(..., description="Structure UUID"),
    db: Session = Depends(get_db),
):
    structure = crud.get_structure(db, structure_id)
    if not structure:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Structure not found"
        )

    adsorptions = list(structure.adsorptions or [])
    fig, ax = plt.subplots(figsize=(6, 4))

    if adsorptions:
        counts = Counter(
            f"{ads.species} ({ads.side[0].upper()})"
            for ads in adsorptions
            if ads.species and ads.side
        )
        labels = list(counts.keys())
        values = [counts[label] for label in labels]

        ax.bar(range(len(labels)), values, color="#1976d2", alpha=0.8)
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, rotation=45, ha="right")
        ax.set_ylabel("Count")
        ax.set_title(f"Adsorbate distribution for {structure.formula}")
        ax.grid(axis="y", linestyle="--", alpha=0.3)
    else:
        ax.text(
            0.5,
            0.5,
            "No adsorptions recorded",
            ha="center",
            va="center",
            fontsize=12,
        )
        ax.set_axis_off()

    fig.tight_layout()

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=150)
    plt.close(fig)
    buffer.seek(0)

    headers = {
        "Content-Disposition": f'inline; filename="{structure_id}-adsorption.png"',
        "Cache-Control": "no-store",
    }
    return StreamingResponse(buffer, media_type="image/png", headers=headers)
