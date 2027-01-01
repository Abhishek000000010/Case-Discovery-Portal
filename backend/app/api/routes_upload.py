import hashlib
import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import pymupdf
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from backend.app.models.case_models import (
    CaseModel,
    DerivedFeatures,
    GraphEntities,
    IncidentInfo,
    InvestigationInfo,
    LocationInfo,
    SourceInfo,
    VictimInfo,
    WeaponInfo,
)
from backend.app.state import app_state

router = APIRouter(prefix="/api/cases", tags=["PDF Upload & Ingestion"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
DATA_REAL_DIR = BASE_DIR / "data" / "real"
PDF_DIR = DATA_REAL_DIR / "pdfs"
TEXT_DIR = DATA_REAL_DIR / "extracted_text"
EXTRACTED_JSON_PATH = DATA_REAL_DIR / "extracted_criminal_cases.json"

WEAPON_PATTERNS = [
    "firearm", "pistol", "revolver", "gun", "rifle", "country-made pistol",
    "knife", "dagger", "sword", "axe", "blade", "sharp weapon", "chaku",
    "lathi", "stick", "iron rod", "rod", "hammer", "stone", "brick", "blunt",
    "bomb", "explosive", "poison", "acid", "rope", "strangulation",
]

IPC_TO_CASE_TYPE = {
    "302": "Murder",
    "304": "Culpable Homicide / Negligent Death",
    "304A": "Death by Negligence / Motor Accident",
    "307": "Attempted Murder",
    "306": "Abetment of Suicide",
    "323": "Voluntarily Causing Hurt",
    "324": "Assault with Dangerous Weapon",
    "326": "Grievous Hurt",
    "363": "Kidnapping",
    "364": "Kidnapping for Murder",
    "376": "Sexual Offence",
    "379": "Theft",
    "392": "Robbery",
    "395": "Dacoity",
    "406": "Criminal Breach of Trust",
    "420": "Cheating / Fraud",
    "449": "House Trespass",
    "498A": "Cruelty / Domestic Violence",
    "279": "Rash Driving / Motor Accident",
}

INDIAN_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
    "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
    "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
    "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Delhi", "NCT of Delhi", "Jammu and Kashmir", "Ladakh", "Puducherry",
    "Chandigarh",
]


def _upload_pdf_to_cloudinary(pdf_path: Path, public_id: str) -> Optional[str]:
    """
    Upload ONLY user-uploaded PDF reports to Cloudinary (resource_type='raw').
    Pre-existing Supreme Court judgments continue using their free AWS Open Data source_url.
    Returns the secure public URL if configured and successful, otherwise None.
    """
    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME", "").strip()
    api_key = os.getenv("CLOUDINARY_API_KEY", "").strip()
    api_secret = os.getenv("CLOUDINARY_API_SECRET", "").strip()
    if not (cloud_name and api_key and api_secret):
        return None
    try:
        import cloudinary
        import cloudinary.uploader

        cloudinary.config(
            cloud_name=cloud_name,
            api_key=api_key,
            api_secret=api_secret,
            secure=True,
        )
        folder = os.getenv("CLOUDINARY_UPLOAD_FOLDER", "crime_portal_uploads").strip() or "crime_portal_uploads"
        result = cloudinary.uploader.upload(
            str(pdf_path),
            resource_type="raw",
            folder=folder,
            public_id=public_id,
            overwrite=True,
        )
        return result.get("secure_url")
    except Exception as exc:
        print(f"[UPLOAD WARNING] Cloudinary upload failed (continuing locally): {exc}")
        return None


def _clean_text(raw: str) -> str:
    lines = []
    for line in raw.splitlines():
        s = line.strip()
        if re.fullmatch(r"[A-H]", s):
            continue
        if re.fullmatch(r"\d{3,4}", s):
            continue
        lines.append(s)
    text = "\n".join(lines)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_sections(text: str) -> List[str]:
    matches = re.findall(
        r"(?:Section|Sec\.?|ss?\.?|u/s\.?)\s+(\d{1,3}[A-Z]?(?:\s*[,/&]\s*\d{1,3}[A-Z]?)*)",
        text,
        re.IGNORECASE,
    )
    sections = set()
    for m in matches:
        for num in re.findall(r"\d{1,3}[A-Z]?", m):
            base = int(re.match(r"\d+", num).group())
            if 1 <= base <= 511:
                sections.add(num.upper())
    return sorted(sections)[:20]


def _infer_case_types(sections: List[str], text: str) -> List[str]:
    types = []
    for sec in sections:
        if sec in IPC_TO_CASE_TYPE:
            label = IPC_TO_CASE_TYPE[sec]
            if label not in types:
                types.append(label)
    if not types:
        low = text[:5000].lower()
        for kw, label in [
            ("murder", "Murder"),
            ("motor accident", "Motor Accident"),
            ("robbery", "Robbery"),
            ("theft", "Theft"),
            ("cheating", "Cheating / Fraud"),
            ("bail", "Bail Matter"),
        ]:
            if kw in low:
                types.append(label)
    return types or ["General Criminal Matter"]


def _infer_domain(case_type: str) -> str:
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


def _extract_weapons(text: str) -> List[str]:
    lower = text.lower()
    return sorted({w for w in WEAPON_PATTERNS if re.search(rf"\b{re.escape(w)}s?\b", lower)})


def _extract_dates(text: str) -> List[str]:
    patterns = [
        r"\b\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d{2}\b",
        r"\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s*,?\s*(?:19|20)\d{2}\b",
    ]
    found, seen = [], set()
    for pat in patterns:
        for d in re.findall(pat, text, re.IGNORECASE):
            norm = " ".join(d.split())
            if norm not in seen:
                seen.add(norm)
                found.append(norm)
    return found[:8]


def _extract_parties(title: Optional[str], text: str):
    source = title or text[:1500]
    m = re.search(
        r"([A-Z][A-Za-z0-9\s\.\,&\(\)@'-]{2,80}?)\s+(?:v\.?|vs\.?|versus)\s+([A-Z][A-Za-z0-9\s\.\,&\(\)@'-]{2,80}?)(?:$|\n|\()",
        source,
        re.IGNORECASE,
    )
    if m:
        return " ".join(m.group(1).split()), " ".join(m.group(2).split())
    return None, None


def _extract_state(respondent: Optional[str], text: str) -> str:
    haystack = ((respondent or "") + " " + text[:2000]).lower()
    for state in INDIAN_STATES:
        if state.lower() in haystack:
            return state
    return "India"


@router.post("/upload-pdf", summary="Upload a real crime report PDF, extract entities, save & index it")
async def upload_case_pdf(
    file: UploadFile = File(...),
    title_override: Optional[str] = Form(default=None),
) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    file_hash = hashlib.sha256(content).hexdigest()
    # Check for duplicate PDF against existing records
    existing_records_check: List[Dict[str, Any]] = []
    if EXTRACTED_JSON_PATH.exists():
        try:
            existing_records_check = json.loads(EXTRACTED_JSON_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing_records_check = []
    for rec in existing_records_check:
        if rec.get("file_hash") == file_hash:
            existing_id = rec.get("case_id")
            related = []
            if app_state.engine is not None and existing_id in app_state.case_map:
                rels = app_state.engine.get_related_cases(existing_id, limit=8)
                related = [r.model_dump() if hasattr(r, "model_dump") else r for r in rels]
            return {
                "status": "duplicate",
                "message": f"This exact PDF is already in the database as {existing_id}.",
                "case_id": existing_id,
                "extracted_record": rec,
                "total_cases_now": len(app_state.cases),
                "related_cases_count": len(related),
                "related_cases": related,
            }

    PDF_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_DIR.mkdir(parents=True, exist_ok=True)

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(file.filename).name)
    unique_prefix = uuid.uuid4().hex[:6].upper()
    saved_pdf_name = f"UPLOAD_{unique_prefix}_{safe_name}"
    pdf_path = PDF_DIR / saved_pdf_name
    pdf_path.write_bytes(content)

    # Extract text with PyMuPDF
    try:
        doc = pymupdf.open(stream=content, filetype="pdf")
        pages_text = [page.get_text("text") or "" for page in doc]
        num_pages = len(doc)
        doc.close()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read PDF: {e}")

    clean_text = _clean_text("\n".join(pages_text))
    if not clean_text:
        raise HTTPException(status_code=400, detail="No extractable text found in the PDF (it may be scanned).")

    text_path = TEXT_DIR / f"{pdf_path.stem}.txt"
    text_path.write_text(clean_text, encoding="utf-8")

    # Parse structured fields
    accused, respondent = _extract_parties(title_override, clean_text)
    if title_override and title_override.strip():
        title = title_override.strip()
    elif accused and respondent:
        title = f"{accused} v. {respondent}"
    else:
        title = Path(file.filename).stem.replace("_", " ")

    sections = _extract_sections(clean_text)
    case_types = _infer_case_types(sections, clean_text)
    primary_crime = case_types[0]
    domain = _infer_domain(", ".join(case_types))
    state = _extract_state(respondent, clean_text)
    weapons = _extract_weapons(clean_text)
    weapon_used = weapons[0].title() if weapons else "Unspecified"
    dates = _extract_dates(clean_text)
    summary = " ".join(clean_text.split())[:500] + ("..." if len(clean_text) > 500 else "")
    today_str = datetime.now().strftime("%d-%m-%Y")
    occ_date = dates[0] if dates else today_str

    # Generate new case_id
    next_num = len(app_state.cases) + 1
    case_id = f"SC-UPLOAD-{next_num:04d}"
    while case_id in app_state.case_map:
        next_num += 1
        case_id = f"SC-UPLOAD-{next_num:04d}"

    # Upload ONLY this newly uploaded PDF to Cloudinary (AWS cases stay on AWS)
    cloudinary_url = _upload_pdf_to_cloudinary(pdf_path, case_id)

    record = {
        "case_id": case_id,
        "title": title,
        "case_number": f"UPLOADED ({safe_name})",
        "case_type": ", ".join(case_types),
        "decision_date": today_str,
        "disposal_nature": "Uploaded Report",
        "bench": "Uploaded PDF",
        "accused_or_appellant": accused,
        "respondent": respondent,
        "location_state": state,
        "sections_cited": sections,
        "weapons_mentioned": weapons,
        "dates_mentioned": dates,
        "summary": summary,
        "pages": num_pages,
        "source_pdf": str(pdf_path.relative_to(BASE_DIR)).replace("\\", "/"),
        "text_file": str(text_path.relative_to(BASE_DIR)).replace("\\", "/"),
        "source_url": cloudinary_url,
        "pdf_storage": "cloudinary" if cloudinary_url else "local",
        "file_hash": file_hash,
    }

    # Append to extracted_criminal_cases.json
    existing_records: List[Dict[str, Any]] = []
    if EXTRACTED_JSON_PATH.exists():
        try:
            existing_records = json.loads(EXTRACTED_JSON_PATH.read_text(encoding="utf-8"))
        except Exception:
            existing_records = []
    existing_records.append(record)
    EXTRACTED_JSON_PATH.write_text(json.dumps(existing_records, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build CaseModel & inject directly into live app_state
    first_code = 0
    for s in sections:
        m = re.match(r"(\d+)", str(s))
        if m:
            first_code = int(m.group(1))
            break

    semantic_text = " ".join(
        filter(None, [title, ", ".join(case_types), domain, state, weapon_used, " ".join(sections), summary])
    )
    new_case = CaseModel(
        case_id=case_id,
        source=SourceInfo(
            dataset="Uploaded Crime Report (PDF)",
            source_file=record["source_pdf"],
            source_report_number=next_num,
            data_type="uploaded_pdf",
            source_url=cloudinary_url,
        ),
        incident=IncidentInfo(
            crime_code=first_code,
            crime_description=primary_crime,
            crime_domain=domain,
            date_of_occurrence=occ_date,
            date_reported=today_str,
            time_of_occurrence=None,
        ),
        location=LocationInfo(city=state),
        victim=VictimInfo(age=None, age_band=None, gender=None),
        weapon=WeaponInfo(used=weapon_used),
        investigation=InvestigationInfo(
            police_deployed=None,
            case_closed=False,
            date_case_closed=None,
            closure_duration_days=None,
        ),
        derived_features=DerivedFeatures(
            semantic_text=semantic_text,
            city_key=state.lower().replace(" ", "_"),
            crime_key=primary_crime.lower().replace(" ", "_"),
            crime_domain_key=domain.lower().replace(" ", "_"),
            weapon_key=weapon_used.lower().replace(" ", "_"),
        ),
        graph_entities=GraphEntities(
            case_node=f"CASE:{case_id}",
            city_node=f"CITY:{state}",
            crime_node=f"CRIME:{primary_crime}",
            domain_node=f"DOMAIN:{domain}",
            weapon_node=f"WEAPON:{weapon_used}",
        ),
        tags=["Uploaded PDF", record["case_type"]],
    )

    # Refresh in-memory indexes so the new case is immediately searchable & comparable
    app_state.cases.append(new_case)
    app_state.case_map[case_id] = new_case
    app_state.semantic_service.fit_corpus(app_state.cases)
    if app_state.engine is not None:
        app_state.engine.index_corpus(app_state.cases)
    app_state.graph_service.initialize(app_state.cases, app_state.entities)

    related = []
    if app_state.engine is not None:
        rels = app_state.engine.get_related_cases(case_id, limit=8)
        related = [r.model_dump() if hasattr(r, "model_dump") else r for r in rels]

    return {
        "status": "success",
        "case_id": case_id,
        "extracted_record": record,
        "total_cases_now": len(app_state.cases),
        "related_cases_count": len(related),
        "related_cases": related,
    }
