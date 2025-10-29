#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from app import models
from app.db import Base, engine, session_scope


logger = logging.getLogger("ingestion")


@dataclass
class IngestionStats:
    structures_created: int = 0
    structure_files_added: int = 0
    adsorptions_created: int = 0

    def increment(
        self,
        *,
        structures: int = 0,
        files: int = 0,
        adsorptions: int = 0,
    ) -> None:
        self.structures_created += structures
        self.structure_files_added += files
        self.adsorptions_created += adsorptions


def sha256sum(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_structure(
    session: Session,
    *,
    formula: str,
    site_type: str,
    tags: Optional[Iterable[str]] = None,
) -> Tuple[models.Structure, bool]:
    """
    Fetch an existing Structure entry or create one if not present.
    Returns (structure, created_flag).
    """
    structure = (
        session.query(models.Structure)
        .filter(models.Structure.formula == formula, models.Structure.site_type == site_type)
        .first()
    )

    created = False
    tags_list = sorted({t for t in (tags or []) if t})

    if structure is None:
        structure = models.Structure(
            formula=formula,
            site_type=site_type,
            tags=tags_list,
            code="VASP",
        )
        session.add(structure)
        session.flush()  # populate PK for relationship attachments
        created = True
        logger.info("Created structure %s (%s)", formula, site_type)
    else:
        if tags_list:
            existing_tags = set(structure.tags or [])
            if not set(tags_list).issubset(existing_tags):
                structure.tags = sorted(existing_tags.union(tags_list))

    return structure, created


def ensure_structure_file(
    session: Session,
    structure: models.Structure,
    *,
    file_path: Path,
    kind: str,
) -> bool:
    """
    Create a StructureFile entry referencing the on-disk artifact if absent.
    Returns True when a new record is inserted.
    """
    uri = str(file_path.resolve())
    checksum = sha256sum(file_path)
    existing = next(
        (f for f in structure.files if f.uri == uri or (f.sha256 and f.sha256 == checksum)),
        None,
    )
    if existing:
        return False

    structure_file = models.StructureFile(
        structure_id=structure.id,
        kind=kind,
        uri=uri,
        sha256=checksum,
        bytes=file_path.stat().st_size,
    )
    session.add(structure_file)
    session.flush()
    logger.info("  attached file %s (%s)", uri, kind)
    return True


def ensure_adsorption(
    session: Session,
    structure: models.Structure,
    *,
    species: str,
    side: str,
    site_label: Optional[str],
    source_file: Path,
    metadata: Optional[Dict] = None,
) -> bool:
    """
    Create an AdsorptionConfig if there is no existing record that matches the given
    structure/species/side/site_label combination. Returns True when new row inserted.
    """
    existing = (
        session.query(models.AdsorptionConfig)
        .filter(
            models.AdsorptionConfig.structure_id == structure.id,
            models.AdsorptionConfig.species == species,
            models.AdsorptionConfig.side == side,
            models.AdsorptionConfig.site_label == site_label,
        )
        .first()
    )
    if existing:
        return False

    payload = {
        "species": species,
        "side": side,
        "site_label": site_label,
        "geom_json": {
            "source_file": str(source_file.resolve()),
            **(metadata or {}),
        },
    }
    adsorption = models.AdsorptionConfig(structure_id=structure.id, **payload)
    session.add(adsorption)
    session.flush()
    logger.info(
        "  created adsorption %s (%s side) for structure %s",
        species,
        side,
        structure.id,
    )
    return True


def load_pristine_structures(
    session: Session,
    base_dir: Path,
    formula: str,
) -> IngestionStats:
    stats = IngestionStats()

    pristine_dir = base_dir / "pristine"
    if pristine_dir.is_dir():
        structure, created = ensure_structure(
            session, formula=formula, site_type="pristine", tags=["pristine"]
        )
        files_added = 0
        for file_path in pristine_dir.glob("*.vasp"):
            if ensure_structure_file(
                session,
                structure,
                file_path=file_path,
                kind="POSCAR_PRISTINE",
            ):
                files_added += 1
        stats.increment(structures=int(created), files=files_added)

    dissolved_dir = base_dir / "Fe-dissolved"
    if dissolved_dir.is_dir():
        structure, created = ensure_structure(
            session,
            formula=formula,
            site_type="Fe-dissolved",
            tags=["Fe-dissolved", "vacancy"],
        )
        files_added = 0
        for file_path in dissolved_dir.glob("*.vasp"):
            if ensure_structure_file(
                session,
                structure,
                file_path=file_path,
                kind="POSCAR_FE_DISSOLVED",
            ):
                files_added += 1
        stats.increment(structures=int(created), files=files_added)

    return stats


def parse_one_sided_species(file_name: str) -> str:
    # Expect names like "OH-FeN4C10.vasp"
    stem = Path(file_name).stem
    if "-" in stem:
        return stem.split("-", 1)[0].upper()
    return stem.upper()


def parse_two_sided_species(file_name: str) -> Tuple[str, str]:
    stem_tokens = [token for token in Path(file_name).stem.split("-") if token]
    try:
        fe_index = stem_tokens.index("Fe")
    except ValueError:
        fe_index = 1 if len(stem_tokens) >= 2 else 0
    top = stem_tokens[0].upper() if stem_tokens else "UNKNOWN"
    bottom = (
        stem_tokens[fe_index + 1].upper()
        if fe_index + 1 < len(stem_tokens)
        else (stem_tokens[-1].upper() if stem_tokens else "UNKNOWN")
    )
    return top, bottom


def load_adsorbates(
    session: Session,
    base_dir: Path,
    formula: str,
) -> IngestionStats:
    stats = IngestionStats()

    structure = (
        session.query(models.Structure)
        .filter(models.Structure.formula == formula, models.Structure.site_type == "pristine")
        .first()
    )
    if structure is None:
        logger.warning(
            "Skipping adsorbate ingestion for %s because pristine structure is missing.",
            formula,
        )
        return stats

    one_sided_dir = base_dir / "one_sided_adsorbates"
    if one_sided_dir.is_dir():
        for file_path in one_sided_dir.glob("*.vasp"):
            species = parse_one_sided_species(file_path.name)
            added_file = ensure_structure_file(
                session,
                structure,
                file_path=file_path,
                kind=f"POSCAR_ONE_SIDE_{species}",
            )
            created = ensure_adsorption(
                session,
                structure,
                species=species,
                side="top",
                site_label="top-site",
                source_file=file_path,
                metadata={"configuration": "one-sided"},
            )
            stats.increment(
                files=int(added_file),
                adsorptions=int(created),
            )

    two_sided_dir = base_dir / "two_sided_adsorbates"
    if two_sided_dir.is_dir():
        for file_path in two_sided_dir.glob("*.vasp"):
            top_species, bottom_species = parse_two_sided_species(file_path.name)
            kind_tag = f"POSCAR_TWO_SIDE_{top_species}_{bottom_species}"
            added_file = ensure_structure_file(
                session,
                structure,
                file_path=file_path,
                kind=kind_tag,
            )

            created_top = ensure_adsorption(
                session,
                structure,
                species=top_species,
                side="top",
                site_label="top-site",
                source_file=file_path,
                metadata={"configuration": "two-sided", "paired_with": bottom_species},
            )
            created_bottom = ensure_adsorption(
                session,
                structure,
                species=bottom_species,
                side="bottom",
                site_label="bottom-site",
                source_file=file_path,
                metadata={"configuration": "two-sided", "paired_with": top_species},
            )

            stats.increment(
                files=int(added_file),
                adsorptions=int(created_top) + int(created_bottom),
            )

    return stats


def ingest_dataset(session: Session, dataset_dir: Path) -> IngestionStats:
    formula = dataset_dir.name
    logger.info("Ingesting dataset %s", formula)

    stats = load_pristine_structures(session, dataset_dir, formula)
    ads_stats = load_adsorbates(session, dataset_dir, formula)

    stats.increment(
        structures=ads_stats.structures_created,
        files=ads_stats.structure_files_added,
        adsorptions=ads_stats.adsorptions_created,
    )

    return stats


def aggregate_stats(stat_items: List[IngestionStats]) -> IngestionStats:
    total = IngestionStats()
    for item in stat_items:
        total.increment(
            structures=item.structures_created,
            files=item.structure_files_added,
            adsorptions=item.adsorptions_created,
        )
    return total


def discover_datasets(data_root: Path) -> List[Path]:
    if not data_root.exists():
        raise FileNotFoundError(f"Data directory {data_root} does not exist")
    datasets = [
        path for path in data_root.iterdir() if path.is_dir() and not path.name.startswith(".")
    ]
    datasets.sort()
    return datasets


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest Fe-N-C structure datasets into the local database."
    )
    parser.add_argument(
        "--data-root",
        type=Path,
        default=Path("data"),
        help="Root directory containing structure folders (default: %(default)s)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level.upper()), format="%(message)s")

    # Ensure tables exist
    Base.metadata.create_all(bind=engine)

    datasets = discover_datasets(args.data_root)
    if not datasets:
        logger.warning("No datasets found under %s", args.data_root)
        return

    per_dataset_stats: List[IngestionStats] = []
    with session_scope() as session:
        for dataset_dir in datasets:
            stats = ingest_dataset(session, dataset_dir)
            per_dataset_stats.append(stats)

        # session_scope commits on success

    totals = aggregate_stats(per_dataset_stats)
    logger.info(
        "Ingestion complete. Structures created: %d | Files attached: %d | Adsorptions created: %d",
        totals.structures_created,
        totals.structure_files_added,
        totals.adsorptions_created,
    )


if __name__ == "__main__":
    main()
