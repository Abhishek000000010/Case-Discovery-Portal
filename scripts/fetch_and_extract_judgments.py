"""
Fetch real Indian Supreme Court Criminal Judgment PDFs from the public
AWS Open Data Registry S3 bucket (CC-BY-4.0, no AWS account needed),
extract clean text using pypdf, and parse structured crime fields into
a clean, readable JSON format (100% free, zero paid APIs).

Usage:
    # Re-process already downloaded PDFs locally:
    python scripts/fetch_and_extract_judgments.py --local-only

    # Download & extract new PDFs from AWS S3:
    python scripts/fetch_and_extract_judgments.py --year 2023 --limit 10
"""

import argparse
import concurrent.futures
import html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf  # PyMuPDF
import requests

S3_BASE = "https://indian-supreme-court-judgments.s3.amazonaws.com"
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_REAL_DIR = BASE_DIR / "data" / "real"
PDF_DIR = DATA_REAL_DIR / "pdfs"
TEXT_DIR = DATA_REAL_DIR / "extracted_text"
META_DIR = DATA_REAL_DIR / "metadata"
OUTPUT_JSON = DATA_REAL_DIR / "extracted_criminal_cases.json"

CRIMINAL_KEYWORDS = [
    r"\bcriminal\s+appeal\b",
    r"\bcrl\.?\s*a\.?\b",
    r"\bslp\s*\(\s*crl\.?\s*\)",
    r"\bwrit\s+petition\s*\(\s*crl\.?\s*\)",
    r"\bsection\s+302\b",
    r"\bsection\s+307\b",
    r"\bsection\s+376\b",
    r"\bsection\s+392\b",
    r"\bsection\s+395\b",
    r"\bsection\s+379\b",
    r"\bsection\s+420\b",
    r"\bipc\b",
    r"\bindian\s+penal\s+code\b",
    r"\bcrpc\b",
    r"\bmurder\b",
    r"\brobbery\b",
    r"\bdacoity\b",
    r"\bhomicide\b",
    r"\baccused\b",
    r"\bconvicted\b",
    r"\bbail\b",
]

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


def s3_list_keys(prefix: str, max_keys: int = 1000) -> List[str]:
    keys: List[str] = []
    continuation_token: Optional[str] = None
    ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
    while len(keys) < max_keys:
        batch = min(1000, max_keys - len(keys))
        params = {"list-type": "2", "prefix": prefix, "max-keys": str(batch)}
        if continuation_token:
            params["continuation-token"] = continuation_token
        resp = requests.get(f"{S3_BASE}/", params=params, timeout=30)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        page_keys = [el.text for el in root.findall(".//s3:Contents/s3:Key", ns) if el.text]
        keys.extend(page_keys)
        token_el = root.find(".//s3:NextContinuationToken", ns)
        if token_el is None or not token_el.text or not page_keys:
            break
        continuation_token = token_el.text
    return keys


def is_criminal_metadata(meta: Dict) -> bool:
    blob = json.dumps(meta, ensure_ascii=False).lower()
    return any(re.search(pat, blob) for pat in CRIMINAL_KEYWORDS)


def parse_raw_html_metadata(meta: Dict) -> Dict[str, Optional[str]]:
    """Extract clean structured fields from the S3 metadata HTML and discard the HTML."""
    raw_html = meta.get("raw_html", "") or ""
    text = html.unescape(raw_html)

    def _find(pattern: str) -> Optional[str]:
        m = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if not m:
            return None
        val = re.sub(r"<[^>]+>", "", m.group(1))
        return " ".join(val.split()).strip() or None

    title = _find(r"aria-label=\"\s*([^\"]+?)\s*pdf\"")
    if title:
        title = title.replace(" versus ", " v. ")
    decision_date = _find(r"Decision Date\s*:\s*</span>\s*<font[^>]*>\s*([^<]+)")
    case_number = _find(r"Case No\s*:\s*</span>\s*<font[^>]*>\s*([^<]+)")
    disposal_nature = _find(r"Disposal Nature\s*:\s*</span>\s*<font[^>]*>\s*([^<]+)")
    bench = _find(r"Bench\s*:\s*</span>\s*<font[^>]*>\s*([^<]+)")
    coram = _find(r"<strong>\s*Coram\s*:\s*(.*?)</strong>")
    if coram:
        coram = re.sub(r"\*", "", coram)
        coram = " ".join(coram.split())

    # Extract concise headnote summary from HTML if available
    headnote = _find(r"</strong><br>\s*(.*?)<br><strong class='caseDetailsTD'")

    return {
        "title": title,
        "decision_date": decision_date,
        "case_number": case_number,
        "disposal_nature": disposal_nature,
        "bench": bench,
        "coram": coram,
        "headnote": headnote,
    }


def clean_judgment_text(raw: str) -> str:
    """Remove SCR margin letters (A-H), extra spaces, and stray page headers."""
    lines = []
    for line in raw.splitlines():
        s = line.strip()
        # Drop single margin letters A-H or lone page numbers
        if re.fullmatch(r"[A-H]", s):
            continue
        if re.fullmatch(r"\d{3,4}", s):
            continue
        lines.append(s)
    text = "\n".join(lines)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf_text(pdf_path: Path) -> Tuple[str, int]:
    doc = pymupdf.open(str(pdf_path))
    pages = []
    for page in doc:
        try:
            pages.append(page.get_text("text") or "")
        except Exception:
            continue
    num_pages = len(doc)
    doc.close()
    return clean_judgment_text("\n".join(pages)), num_pages


def extract_parties(title: Optional[str], text: str) -> Tuple[Optional[str], Optional[str]]:
    source = title or text[:1500]
    m = re.search(
        r"([A-Z][A-Za-z0-9\s\.\,&\(\)@'-]{2,80}?)\s+(?:v\.?|vs\.?|versus)\s+([A-Z][A-Za-z0-9\s\.\,&\(\)@'-]{2,80}?)(?:$|\n|\()",
        source,
        re.IGNORECASE,
    )
    if m:
        accused = " ".join(m.group(1).split())
        respondent = " ".join(m.group(2).split())
        return accused, respondent
    return None, None


def extract_state(respondent: Optional[str], text: str) -> Optional[str]:
    haystack = (respondent or "") + " " + text[:1500]
    low = haystack.lower()
    for state in INDIAN_STATES:
        if state.lower() in low:
            return state
    return None


def extract_sections(text: str) -> List[str]:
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


def infer_case_types(sections: List[str], text: str) -> List[str]:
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
            ("cheating", "Cheating / Fraud"),
            ("bail", "Bail Matter"),
        ]:
            if kw in low:
                types.append(label)
    return types or ["General Criminal Matter"]


def extract_weapons(text: str) -> List[str]:
    lower = text.lower()
    return sorted({w for w in WEAPON_PATTERNS if re.search(rf"\b{re.escape(w)}s?\b", lower)})


def extract_dates(text: str) -> List[str]:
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
    return out_clean_dates(found)


def out_clean_dates(dates: List[str]) -> List[str]:
    return dates[:8]


def build_clean_summary(headnote: Optional[str], text: str, max_chars: int = 450) -> str:
    if headnote:
        clean = " ".join(headnote.replace("–", "-").split())
        if len(clean) > 60:
            return clean[:max_chars] + ("..." if len(clean) > max_chars else "")
    # Fallback: flatten first substantive paragraph
    flat = " ".join(text.split())
    return flat[:max_chars] + ("..." if len(flat) > max_chars else "")


def process_one_pdf(
    idx: int,
    year: int,
    pdf_path: Path,
    pdf_url: str,
    meta: Dict,
) -> Dict:
    parsed_meta = parse_raw_html_metadata(meta)
    text, num_pages = extract_pdf_text(pdf_path)

    text_path = TEXT_DIR / f"{pdf_path.stem}.txt"
    text_path.write_text(text, encoding="utf-8")

    title = parsed_meta["title"] or pdf_path.stem
    accused, respondent = extract_parties(title, text)
    state = extract_state(respondent, text)
    sections = extract_sections(text)
    case_types = infer_case_types(sections, text)
    weapons = extract_weapons(text)
    dates = extract_dates(text)
    summary = build_clean_summary(parsed_meta["headnote"], text)

    return {
        "case_id": f"SC-{year}-{idx:04d}",
        "title": title,
        "case_number": parsed_meta["case_number"],
        "case_type": ", ".join(case_types),
        "decision_date": parsed_meta["decision_date"],
        "disposal_nature": parsed_meta["disposal_nature"],
        "bench": parsed_meta["bench"],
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
        "source_url": pdf_url,
    }


def main():
    parser = argparse.ArgumentParser(description="Download and extract clean SC criminal judgment JSON.")
    parser.add_argument("--year", type=int, default=2023)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--scan", type=int, default=150)
    parser.add_argument("--local-only", action="store_true", help="Re-process already downloaded PDFs locally")
    args = parser.parse_args()

    PDF_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    META_DIR.mkdir(parents=True, exist_ok=True)

    extracted_cases = []

    if args.local_only:
        pdf_files = sorted(PDF_DIR.glob("*.pdf"))
        print(f"[LOCAL] Re-processing {len(pdf_files)} PDF(s) from {PDF_DIR} ...")
        for i, pdf_path in enumerate(pdf_files, 1):
            stem = pdf_path.stem.replace("_EN", "")
            meta_path = META_DIR / f"{stem}.json"
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
            year_match = re.match(r"(\d{4})_", stem)
            year = int(year_match.group(1)) if year_match else args.year
            pdf_url = f"{S3_BASE}/data/pdf/year={year}/english/{pdf_path.name}"
            print(f"        ({i}/{len(pdf_files)}) {pdf_path.name}")
            extracted_cases.append(process_one_pdf(i, year, pdf_path, pdf_url, meta))
    else:
        print(f"[1/3] Listing metadata keys for year={args.year} from {S3_BASE} ...", flush=True)
        meta_keys = s3_list_keys(f"metadata/json/year={args.year}/", max_keys=args.scan)
        print(f"      Found {len(meta_keys)} metadata files. Scanning in parallel...", flush=True)

        def _fetch_meta(mkey: str):
            try:
                mresp = requests.get(f"{S3_BASE}/{mkey}", timeout=20)
                if mresp.status_code != 200:
                    return None
                meta = mresp.json()
                if not is_criminal_metadata(meta):
                    return None
                (META_DIR / Path(mkey).name).write_text(
                    json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
                )
                stem = Path(mkey).stem
                return (
                    f"data/pdf/year={args.year}/english/{stem}_EN.pdf",
                    f"data/pdf/year={args.year}/english/{stem}.pdf",
                    meta,
                )
            except Exception:
                return None

        selected = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            for idx, res in enumerate(pool.map(_fetch_meta, meta_keys), 1):
                if res is not None:
                    selected.append(res)
                    if len(selected) % 25 == 0 or len(selected) == args.limit:
                        print(f"      Matched {len(selected)}/{args.limit} criminal cases (scanned {idx}/{len(meta_keys)})", flush=True)
                if len(selected) >= args.limit:
                    break

        print(f"[2/3] Downloading & extracting {len(selected)} criminal PDF(s) in parallel...", flush=True)

        def _dl_and_extract(item):
            i, (pdf_key, fallback_key, meta) = item
            pdf_path = PDF_DIR / Path(pdf_key).name
            pdf_url = f"{S3_BASE}/{pdf_key}"
            if not pdf_path.exists():
                try:
                    resp = requests.get(pdf_url, timeout=45)
                    if resp.status_code != 200:
                        pdf_key = fallback_key
                        pdf_url = f"{S3_BASE}/{pdf_key}"
                        pdf_path = PDF_DIR / Path(pdf_key).name
                        resp = requests.get(pdf_url, timeout=45)
                    if resp.status_code != 200:
                        return None
                    pdf_path.write_bytes(resp.content)
                except Exception:
                    return None
            try:
                return process_one_pdf(i, args.year, pdf_path, pdf_url, meta)
            except Exception:
                return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for count, rec in enumerate(pool.map(_dl_and_extract, enumerate(selected, 1)), 1):
                if rec is not None:
                    extracted_cases.append(rec)
                if count % 25 == 0 or count == len(selected):
                    print(f"      Processed {count}/{len(selected)} PDFs (saved {len(extracted_cases)})", flush=True)

    print(f"[DONE] Saving {len(extracted_cases)} clean records to {OUTPUT_JSON}")
    OUTPUT_JSON.write_text(json.dumps(extracted_cases, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
