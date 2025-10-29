# app/models.py
import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Float, DateTime, ForeignKey, Integer, Boolean, Enum, JSON
)
from sqlalchemy.types import TypeDecorator, CHAR
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, ARRAY as PG_ARRAY
from sqlalchemy.orm import relationship
from .db import Base

# ------------------------------------------------------------------
# Portable column types so this works on both Postgres and SQLite
# ------------------------------------------------------------------
class GUID(TypeDecorator):
    """Platform-independent GUID/UUID.
    Uses PostgreSQL UUID when available, otherwise stores as CHAR(36).
    """
    impl = CHAR
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return str(value)
        return str(uuid.UUID(value))

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        return uuid.UUID(value)

class StringList(TypeDecorator):
    """Stores a list[str] portably (Postgres JSON/SQLite TEXT-JSON)."""
    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, list):
            # ensure all items are strings
            return [str(x) for x in value]
        raise TypeError("StringList expects a list of strings or None")

class FloatList(TypeDecorator):
    """Stores a list[float] portably via JSON."""
    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, (list, tuple)):
            return [float(x) for x in value]
        raise TypeError("FloatList expects a list/tuple of floats or None")

# ----------------------------
# Core substrate (no adsorbate)
# ----------------------------
class Structure(Base):
    __tablename__ = "structure"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)

    # Composition / identity
    formula = Column(String, index=True, nullable=False)     # e.g., FeN4C10 (substrate only)
    site_type = Column(String, index=True)                   # e.g., FeN4C10/11/12
    tags = Column(StringList())                             # custom labels

    # Computed properties (substrate-level)
    magnetic_moment = Column(Float)
    energy_eV = Column(Float, index=True)
    spin_state = Column(String)
    code = Column(String, default="VASP")
    calc_settings_hash = Column(String)
    computed_at = Column(DateTime, default=datetime.utcnow)

    # Slab metadata (useful for distinguishing surface models)
    slab_layers = Column(Integer)                            # number of atomic layers in slab
    vacuum_thickness_ang = Column(Float)                     # Å
    slab_normal = Column(FloatList())                       # e.g., [0,0,1]
    is_symmetric_slab = Column(Boolean, default=False)       # symmetric A/B surfaces?

    # Files (POSCAR/CIF/JSON/PNG…)
    files = relationship("StructureFile", back_populates="structure", cascade="all, delete-orphan")

    # Adsorption configs linked to this substrate
    adsorptions = relationship("AdsorptionConfig", back_populates="structure", cascade="all, delete-orphan")


class StructureFile(Base):
    __tablename__ = "structure_file"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    structure_id = Column(GUID(), ForeignKey("structure.id", ondelete="CASCADE"), index=True)
    kind = Column(String)                       # "POSCAR", "CIF", "JSON", "PNG"
    uri = Column(String, nullable=False)        # local path or s3://bucket/key
    sha256 = Column(String, index=True)
    bytes = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)

    structure = relationship("Structure", back_populates="files")


# ----------------------------
# Adsorbate instances per side
# ----------------------------
class AdsorbateSide(str):
    TOP = "top"
    BOTTOM = "bottom"

AdsorbateSideEnum = Enum(
    AdsorbateSide.TOP, AdsorbateSide.BOTTOM,
    name="adsorbate_side_enum"
)

class AdsorptionConfig(Base):
    """
    One row per adsorbate instance on a given structure.
    Two-sided adsorption => two rows (top + bottom).
    """
    __tablename__ = "adsorption_config"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    structure_id = Column(GUID(), ForeignKey("structure.id", ondelete="CASCADE"), index=True)

    species = Column(String, nullable=False)                 # e.g., "OH", "O", "OOH", "H2O"
    count = Column(Integer, default=1)                       # number of that species in the cell
    coverage_ML = Column(Float)                              # optional: monolayer fraction (θ)
    side = Column(AdsorbateSideEnum, nullable=False)         # "top" or "bottom"
    site_label = Column(String)                              # e.g., "Fe-top", "bridge-C", "vacancy-1"

    # Optional physics metadata
    binding_energy_eV = Column(Float)                        # if you compute/store it
    dipole_correction_applied = Column(Boolean, default=False)

    # Optional geometry snapshot for reproducibility (positions of adsorbate atoms)
    geom_json = Column(JSON)                                 # e.g., minimal atoms list or PMG as_dict()

    created_at = Column(DateTime, default=datetime.utcnow)

    structure = relationship("Structure", back_populates="adsorptions")