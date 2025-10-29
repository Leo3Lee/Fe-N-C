from __future__ import annotations

import uuid
from typing import Iterable, Optional

from sqlalchemy.orm import Session

from . import models, schemas


# ---------------------------------------------------------------------------
# Structure helpers
# ---------------------------------------------------------------------------
def get_structures(db: Session, skip: int = 0, limit: int = 100) -> Iterable[models.Structure]:
    return (
        db.query(models.Structure)
        .order_by(models.Structure.computed_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_structure(db: Session, structure_id: uuid.UUID) -> Optional[models.Structure]:
    return (
        db.query(models.Structure)
        .filter(models.Structure.id == structure_id)
        .first()
    )


def create_structure(db: Session, structure: schemas.StructureCreate) -> models.Structure:
    db_obj = models.Structure(**structure.model_dump())
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj


def update_structure(
    db: Session, structure_id: uuid.UUID, payload: schemas.StructureUpdate
) -> Optional[models.Structure]:
    db_obj = get_structure(db, structure_id)
    if not db_obj:
        return None

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(db_obj, field, value)

    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj


def delete_structure(db: Session, structure_id: uuid.UUID) -> bool:
    db_obj = get_structure(db, structure_id)
    if not db_obj:
        return False
    db.delete(db_obj)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Adsorption helpers (per structure)
# ---------------------------------------------------------------------------
def list_adsorptions(
    db: Session, structure_id: uuid.UUID, skip: int = 0, limit: int = 100
) -> Iterable[models.AdsorptionConfig]:
    return (
        db.query(models.AdsorptionConfig)
        .filter(models.AdsorptionConfig.structure_id == structure_id)
        .order_by(models.AdsorptionConfig.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_adsorption(
    db: Session, structure_id: uuid.UUID, adsorption_id: uuid.UUID
) -> Optional[models.AdsorptionConfig]:
    return (
        db.query(models.AdsorptionConfig)
        .filter(
            models.AdsorptionConfig.structure_id == structure_id,
            models.AdsorptionConfig.id == adsorption_id,
        )
        .first()
    )


def create_adsorption(
    db: Session,
    structure_id: uuid.UUID,
    payload: schemas.AdsorptionConfigCreate,
) -> models.AdsorptionConfig:
    db_obj = models.AdsorptionConfig(
        structure_id=structure_id, **payload.model_dump()
    )
    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj


def update_adsorption(
    db: Session,
    structure_id: uuid.UUID,
    adsorption_id: uuid.UUID,
    payload: schemas.AdsorptionConfigUpdate,
) -> Optional[models.AdsorptionConfig]:
    db_obj = get_adsorption(db, structure_id, adsorption_id)
    if not db_obj:
        return None

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(db_obj, field, value)

    db.add(db_obj)
    db.commit()
    db.refresh(db_obj)
    return db_obj


def delete_adsorption(
    db: Session, structure_id: uuid.UUID, adsorption_id: uuid.UUID
) -> bool:
    db_obj = get_adsorption(db, structure_id, adsorption_id)
    if not db_obj:
        return False
    db.delete(db_obj)
    db.commit()
    return True
