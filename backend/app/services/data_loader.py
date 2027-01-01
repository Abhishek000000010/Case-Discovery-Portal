import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Dict, Any, Optional
from backend.app.config import get_dataset_path
from backend.app.models.case_models import CaseModel
from backend.app.models.entity_models import (
    CityEntity,
    CrimeCodeEntity,
    CrimeDescriptionEntity,
    WeaponEntity,
    CrimeDomainEntity,
    EntityListResponse,
)


class CaseDataProvider(ABC):
    """
    Abstract interface for case data ingestion.
    Allows seamlessly plugging in a future DocumentExtractionProvider / OCR pipeline
    without modifying the relationship discovery engine or knowledge graph.
    """

    @abstractmethod
    def load_cases(self) -> List[CaseModel]:
        """Loads and returns all structured case incident records."""
        pass

    @abstractmethod
    def load_metadata(self) -> Dict[str, Any]:
        """Returns provenance, record count, quality metrics, and limitations."""
        pass

    @abstractmethod
    def load_dimension_tables(self) -> Dict[str, Any]:
        """Returns reference dimensions (cities, crime types, weapons, domains)."""
        pass

    @abstractmethod
    def load_entities(self) -> EntityListResponse:
        """Returns typed entity dimension collections."""
        pass


import gc
import os


class IndianCrimeJsonProvider(CaseDataProvider):
    """
    Production data provider loading the cleaned real Indian Crime dataset.
    Preserves raw JSON fidelity with zero data fabrication.
    """

    def __init__(self, file_path: Optional[Path] = None):
        self.file_path = file_path or get_dataset_path()
        self._metadata: Dict[str, Any] = {}
        self._dimension_tables: Dict[str, Any] = {}
        self._cases_raw: List[Dict[str, Any]] = []
        self._load_raw()

    def _load_raw(self):
        if not self.file_path.exists():
            raise FileNotFoundError(f"Dataset file not found at: {self.file_path}")
        with open(self.file_path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)

        self._metadata = raw_data.get("metadata", {})
        self._dimension_tables = raw_data.get("dimension_tables", {})
        self._cases_raw = raw_data.pop("cases", [])
        del raw_data
        gc.collect()

        # Support MAX_CASES for low-memory deployment tiers (e.g. Render 512MB free tier)
        max_cases_env = os.getenv("MAX_CASES")
        if max_cases_env and max_cases_env.strip():
            max_cases = int(max_cases_env)
            if max_cases > 0:
                self._cases_raw = self._cases_raw[:max_cases]
        elif os.getenv("RENDER"):
            # Render Free tier provides only 512MB RAM; cap at 20,000 cases to guarantee stability
            self._cases_raw = self._cases_raw[:20000]

    def load_cases(self) -> List[CaseModel]:
        if not hasattr(self, "_cases_raw") or not self._cases_raw:
            self._load_raw()
        cases = [CaseModel(**c) for c in self._cases_raw]
        self._cases_raw = []
        gc.collect()
        return cases

    def load_metadata(self) -> Dict[str, Any]:
        return self._metadata

    def load_dimension_tables(self) -> Dict[str, Any]:
        return self._dimension_tables

    def load_entities(self) -> EntityListResponse:
        dims = self.load_dimension_tables()

        cities = [CityEntity(**c) for c in dims.get("cities", [])]
        crime_codes = [CrimeCodeEntity(**cc) for cc in dims.get("crime_codes", [])]
        crime_descs = [CrimeDescriptionEntity(**cd) for cd in dims.get("crime_descriptions", [])]
        weapons = [WeaponEntity(**w) for w in dims.get("weapons", [])]
        domains = [CrimeDomainEntity(**d) for d in dims.get("crime_domains", [])]

        return EntityListResponse(
            cities=cities,
            crime_descriptions=crime_descs,
            weapons=weapons,
            crime_domains=domains,
            crime_codes=crime_codes,
        )


# Backward-compatible alias
JSONCaseDataProvider = IndianCrimeJsonProvider
RealIndianCrimeDataProvider = IndianCrimeJsonProvider


class JudgmentCasesProvider(CaseDataProvider):
    """
    Data provider loading real Supreme Court criminal judgment records extracted
    from public PDFs into data/real/extracted_criminal_cases.json.
    """

    def __init__(self, file_path: Optional[Path] = None):
        self.file_path = file_path or (
            Path(__file__).resolve().parent.parent.parent.parent
            / "data"
            / "real"
            / "extracted_criminal_cases.json"
        )
        self._records: List[Dict[str, Any]] = []
        self._cases: List[CaseModel] = []
        self._load_raw()

    def _infer_domain(self, case_type: str) -> str:
        low = (case_type or "").lower()
        if any(k in low for k in ["murder", "homicide", "assault", "hurt", "kidnapping", "sexual", "cruelty"]):
            return "Violent Crime"
        if any(k in low for k in ["robbery", "dacoity", "theft", "trespass"]):
            return "Property Crime"
        if any(k in low for k in ["cheating", "fraud", "breach of trust"]):
            return "Financial / Cyber Crime"
        if any(k in low for k in ["motor accident", "rash driving", "negligence"]):
            return "Public Order / Negligence"
        return "Criminal Law"

    def _load_raw(self):
        if not self.file_path.exists():
            raise FileNotFoundError(f"Extracted judgments JSON not found at: {self.file_path}")
        with open(self.file_path, "r", encoding="utf-8") as f:
            self._records = json.load(f)

        from backend.app.models.case_models import (
            SourceInfo,
            IncidentInfo,
            LocationInfo,
            VictimInfo,
            WeaponInfo,
            InvestigationInfo,
            DerivedFeatures,
            GraphEntities,
        )
        import re

        cases: List[CaseModel] = []
        for idx, rec in enumerate(self._records, 1):
            case_id = rec.get("case_id") or f"SC-2023-{idx:04d}"
            raw_type = rec.get("case_type") or "General Criminal Matter"
            primary_crime = raw_type.split(",")[0].strip()
            domain = self._infer_domain(raw_type)
            city = rec.get("location_state") or "India"
            weapons = rec.get("weapons_mentioned") or []
            weapon_used = weapons[0].title() if weapons else "Unspecified"
            sections = rec.get("sections_cited") or []
            first_code = 0
            for s in sections:
                m = re.match(r"(\d+)", str(s))
                if m:
                    first_code = int(m.group(1))
                    break

            decision_date = rec.get("decision_date")
            dates = rec.get("dates_mentioned") or []
            occ_date = dates[0] if dates else decision_date
            summary = rec.get("summary") or ""
            title = rec.get("title") or case_id

            semantic_text = " ".join(
                filter(None, [title, raw_type, domain, city, weapon_used, " ".join(sections), summary])
            )

            cases.append(
                CaseModel(
                    case_id=case_id,
                    source=SourceInfo(
                        dataset="Supreme Court Criminal Judgments (Real PDFs)",
                        source_file=rec.get("source_pdf") or "",
                        source_report_number=idx,
                        data_type="real_court_judgment_pdf",
                        source_url=rec.get("source_url"),
                    ),
                    incident=IncidentInfo(
                        crime_code=first_code,
                        crime_description=primary_crime,
                        crime_domain=domain,
                        date_of_occurrence=occ_date,
                        date_reported=decision_date,
                        time_of_occurrence=None,
                    ),
                    location=LocationInfo(city=city),
                    victim=VictimInfo(age=None, age_band=None, gender=None),
                    weapon=WeaponInfo(used=weapon_used),
                    investigation=InvestigationInfo(
                        police_deployed=None,
                        case_closed=True,
                        date_case_closed=decision_date,
                        closure_duration_days=None,
                    ),
                    derived_features=DerivedFeatures(
                        semantic_text=semantic_text,
                        city_key=city.lower().replace(" ", "_"),
                        crime_key=primary_crime.lower().replace(" ", "_"),
                        crime_domain_key=domain.lower().replace(" ", "_"),
                        weapon_key=weapon_used.lower().replace(" ", "_"),
                    ),
                    graph_entities=GraphEntities(
                        case_node=f"CASE:{case_id}",
                        city_node=f"CITY:{city}",
                        crime_node=f"CRIME:{primary_crime}",
                        domain_node=f"DOMAIN:{domain}",
                        weapon_node=f"WEAPON:{weapon_used}",
                    ),
                    tags=[t for t in [rec.get("case_number"), rec.get("disposal_nature")] if t],
                )
            )
        self._cases = cases

    def load_cases(self) -> List[CaseModel]:
        return list(self._cases)

    def load_metadata(self) -> Dict[str, Any]:
        return {
            "dataset": "Supreme Court Criminal Judgments (Real PDFs)",
            "total_records": len(self._cases),
            "source_file": str(self.file_path),
        }

    def load_dimension_tables(self) -> Dict[str, Any]:
        return {}

    def load_entities(self) -> EntityListResponse:
        from collections import Counter

        city_counts = Counter(c.location.city for c in self._cases)
        crime_counts = Counter(c.incident.crime_description for c in self._cases)
        weapon_counts = Counter((c.weapon.used or "Unspecified") for c in self._cases)
        domain_counts = Counter(c.incident.crime_domain for c in self._cases)

        return EntityListResponse(
            cities=[
                CityEntity(city_id=f"CITY:{k}", name=k, case_count=v)
                for k, v in city_counts.most_common()
            ],
            crime_descriptions=[
                CrimeDescriptionEntity(crime_description_id=f"CRIME:{k}", name=k, case_count=v)
                for k, v in crime_counts.most_common()
            ],
            weapons=[
                WeaponEntity(weapon_id=f"WEAPON:{k}", name=k, case_count=v)
                for k, v in weapon_counts.most_common()
            ],
            crime_domains=[
                CrimeDomainEntity(domain_id=f"DOMAIN:{k}", name=k, case_count=v)
                for k, v in domain_counts.most_common()
            ],
            crime_codes=[],
        )
