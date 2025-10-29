

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

STRUCTURE_FILE_EXAMPLE = {
    "id": "f09044d5-4c59-4ab8-9fe8-69fd686b2a61",
    "kind": "POSCAR",
    "uri": "s3://fenc-datasets/FeN4C10/POSCAR",
    "bytes": 2048,
    "created_at": "2024-02-11T08:00:00Z",
}

ADSORPTION_CREATE_EXAMPLE = {
    "species": "OH",
    "side": "top",
    "count": 1,
    "coverage_ML": 0.25,
    "site_label": "Fe-top",
    "binding_energy_eV": -0.87,
    "dipole_correction_applied": True,
    "geom_json": {"atoms": [{"element": "O", "xyz": [0.12, 0.34, 6.78]}]},
}

ADSORPTION_READ_EXAMPLE = {
    **ADSORPTION_CREATE_EXAMPLE,
    "id": "dbe6c4a7-59bf-4cef-8ce7-cd3f178d1b5d",
    "structure_id": "01767dc0-2ed0-4fdf-8c6d-f24e7aa8f779",
    "created_at": "2024-02-11T08:35:00Z",
}

STRUCTURE_CREATE_EXAMPLE = {
    "formula": "FeN4C10",
    "site_type": "FeN4C10",
    "tags": ["benchmark", "PBE"],
    "magnetic_moment": 2.1,
    "energy_eV": -523.45,
    "spin_state": "high",
    "code": "VASP",
    "calc_settings_hash": "sha256:9a1c74f56699c3b5",
    "slab_layers": 5,
    "vacuum_thickness_ang": 15.0,
    "slab_normal": [0, 0, 1],
    "is_symmetric_slab": True,
}

STRUCTURE_READ_EXAMPLE = {
    **STRUCTURE_CREATE_EXAMPLE,
    "id": "01767dc0-2ed0-4fdf-8c6d-f24e7aa8f779",
    "computed_at": "2024-02-11T08:30:00Z",
    "files": [STRUCTURE_FILE_EXAMPLE],
    "adsorptions": [ADSORPTION_READ_EXAMPLE],
}


# -----------------------------
# Files (read-only, produced after uploads)
# -----------------------------
class StructureFileRead(BaseModel):
    id: UUID
    kind: str = Field(description="File type: POSCAR/CIF/JSON/PNG")
    uri: str = Field(description="Local path or s3://bucket/key")
    bytes: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": STRUCTURE_FILE_EXAMPLE},
    )


# -----------------------------
# Structure (substrate-level, no adsorbates here)
# -----------------------------
class StructureBase(BaseModel):
    formula: str = Field(..., description="Substrate-only reduced formula, e.g., FeN4C10")
    site_type: Optional[str] = Field(None, description="FeN4C10 / FeN4C11 / FeN4C12, etc.")
    tags: Optional[List[str]] = None

    # Computed properties
    magnetic_moment: Optional[float] = None
    energy_eV: Optional[float] = None
    spin_state: Optional[str] = None

    # Provenance / code
    code: Optional[str] = Field("VASP", description="DFT code used")
    calc_settings_hash: Optional[str] = Field(
        None, description="Digest of INCAR/KPOINTS/POTCAR to ensure reproducibility"
    )

    # Slab metadata (helpful for differentiating one- vs two-sided setups)
    slab_layers: Optional[int] = None
    vacuum_thickness_ang: Optional[float] = None
    slab_normal: Optional[List[float]] = Field(
        None, description="Surface normal as a 3-vector, e.g., [0,0,1]"
    )
    is_symmetric_slab: Optional[bool] = None


class StructureCreate(StructureBase):
    model_config = ConfigDict(json_schema_extra={"examples": [STRUCTURE_CREATE_EXAMPLE]})


class StructureRead(StructureBase):
    id: UUID
    computed_at: datetime
    files: List[StructureFileRead] = Field(default_factory=list)
    adsorptions: List["AdsorptionConfigRead"] = Field(default_factory=list)

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": STRUCTURE_READ_EXAMPLE},
    )


class StructureUpdate(BaseModel):
    # All fields optional for partial update (PATCH)
    formula: Optional[str] = None
    site_type: Optional[str] = None
    tags: Optional[List[str]] = None

    magnetic_moment: Optional[float] = None
    energy_eV: Optional[float] = None
    spin_state: Optional[str] = None

    code: Optional[str] = None
    calc_settings_hash: Optional[str] = None

    slab_layers: Optional[int] = None
    vacuum_thickness_ang: Optional[float] = None
    slab_normal: Optional[List[float]] = None
    is_symmetric_slab: Optional[bool] = None

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"tags": ["production"], "magnetic_moment": 1.9}]}
    )


# -----------------------------
# Adsorption configs (one row per adsorbate instance)
# -----------------------------
class AdsorptionConfigBase(BaseModel):
    species: str = Field(..., description='e.g., "OH", "O", "OOH", "H2O"')
    side: Literal["top", "bottom"]
    count: int = Field(1, ge=1, description="Number of this species in the cell")
    coverage_ML: Optional[float] = Field(
        None, description="Coverage in monolayers (θ), optional"
    )
    site_label: Optional[str] = Field(
        None, description="Human-friendly label like Fe-top, bridge-C, vacancy-1"
    )
    binding_energy_eV: Optional[float] = None
    dipole_correction_applied: bool = False
    geom_json: Optional[Dict] = Field(
        None, description="Optional minimal geometry snapshot for the adsorbate atoms"
    )


class AdsorptionConfigCreate(AdsorptionConfigBase):
    model_config = ConfigDict(
        json_schema_extra={"examples": [ADSORPTION_CREATE_EXAMPLE]}
    )


class AdsorptionConfigRead(AdsorptionConfigBase):
    id: UUID
    structure_id: UUID
    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={"example": ADSORPTION_READ_EXAMPLE},
    )


class AdsorptionConfigUpdate(BaseModel):
    # All optional for partial update
    species: Optional[str] = None
    side: Optional[Literal["top", "bottom"]] = None
    count: Optional[int] = Field(None, ge=1)
    coverage_ML: Optional[float] = None
    site_label: Optional[str] = None
    binding_energy_eV: Optional[float] = None
    dipole_correction_applied: Optional[bool] = None
    geom_json: Optional[Dict] = None

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"binding_energy_eV": -0.95, "dipole_correction_applied": False}
            ]
        }
    )


StructureRead.model_rebuild()
AdsorptionConfigRead.model_rebuild()
