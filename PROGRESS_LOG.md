# Project Progress Log — 2026-12-31

## Summary of Improvements Made Today

### 1. Shifted From Synthetic/Tabular Data to Real Court Judgment PDFs
- Identified **Indian Supreme Court Criminal Judgments** on the free public AWS Open Data Registry (`s3://indian-supreme-court-judgments/`, CC-BY-4.0, no AWS account or cost required) as the best bulk source of real criminal case PDFs.
- Built [scripts/fetch_and_extract_judgments.py](scripts/fetch_and_extract_judgments.py) with:
  - Parallel S3 metadata scanning (12 threads) and PDF download/extraction (8 threads).
  - Automatic filtering for criminal cases (`Criminal Appeal`, `IPC`, `Section 302/307/376/392/395/420`, `murder`, `robbery`, etc.).
  - Clean HTML metadata parsing (`title`, `case_number`, `decision_date`, `disposal_nature`, `bench`) — removed noisy `raw_metadata` / `raw_html`.
  - Automatic `case_type` mapping from cited IPC sections and `location_state` extraction.
  - `--local-only` flag to re-process already downloaded PDFs without re-downloading.
- Downloaded & extracted **244 real Supreme Court criminal judgments** from `year=2023` into:
  - `data/real/pdfs/` (original PDFs)
  - `data/real/extracted_text/` (clean extracted text)
  - `data/real/extracted_criminal_cases.json` (structured JSON)
- Kept the previous dataset intact without deleting it (controlled by `USE_JUDGMENTS_DATASET`).

### 2. Upgraded PDF Text Extraction to PyMuPDF (`pymupdf`)
- Replaced `pypdf` with **PyMuPDF** (`pymupdf`) to fix broken font-kerning spaces inside Supreme Court PDFs (e.g., `C riminal` → `Criminal`, `c o-accused` → `co-accused`, `testimo ny` → `testimony`).
- Stripped `A–H` SCR margin markers and stray page numbers for cleaner NLP and readability.

### 3. Connected Real Judgments to Backend & Portal
- Added `JudgmentCasesProvider` in [backend/app/services/data_loader.py](backend/app/services/data_loader.py) and switched [backend/app/state.py](backend/app/state.py) to load `data/real/extracted_criminal_cases.json` automatically.
- Fixed `EntityListResponse` Pydantic mappings (`city_id`, `crime_description_id`, `weapon_id`, `domain_id`, `name`).
- Verified startup: **244+ real cases**, 25 states/locations, 17 crime types, and 30 recurrent patterns loaded cleanly.

### 4. Built End-to-End "Upload Report (PDF)" Feature
- Installed `python-multipart` and added `POST /api/cases/upload-pdf` in [backend/app/api/routes_upload.py](backend/app/api/routes_upload.py) (registered in [backend/app/main.py](backend/app/main.py)).
- Pipeline: **Upload PDF → PyMuPDF text extraction → structured JSON parsing → save to disk & append to `extracted_criminal_cases.json` → live re-index into TF-IDF, `RelationshipEngine`, and `GraphService` → return similar existing cases.**
- Added **SHA-256 duplicate PDF detection** so re-uploading the same PDF returns the existing case instead of creating duplicates.
- Removed 2 duplicate test uploads (`SC-UPLOAD-0246`, `SC-UPLOAD-0247`) from the dataset.
- Created [frontend/src/pages/UploadReport.tsx](frontend/src/pages/UploadReport.tsx) with file picker, optional title override, extracted entity summary, similar cases list, and one-click **View Case Details** / **Explore Graph** buttons.
- Wired the new **Upload Report (PDF)** tab into [frontend/src/components/Sidebar.tsx](frontend/src/components/Sidebar.tsx), [frontend/src/App.tsx](frontend/src/App.tsx), and [frontend/src/services/api.ts](frontend/src/services/api.ts).
- Fixed field mapping bug in `UploadReport.tsx` (`target_case`, `confidence`, `relationship_type_label`) so matched case IDs and percentages display accurately.
- Downloaded a real 2022 criminal judgment as `test.pdf` for end-to-end upload testing.

### 5. Migrated Case Intelligence & Entity Graph to Real Judgments
- Added `RealJudgmentEntityGraphProvider` in [backend/app/services/case_entity_graph_provider.py](backend/app/services/case_entity_graph_provider.py) and switched `intelligence_provider` from the 15 synthetic demo cases to the real extracted Supreme Court judgments.
- Aligned all Pydantic fields (`severity`, `counts`, `location`, `is_synthetic_demo=False`, `type`, `sublabel`, `role`, `relationship_mode`, `time_display`, `date_display`, `title`).

### 6. Fixed Case AI Assistant Context & Formatting
- Fixed `UnifiedCaseContextProvider` in [backend/app/chatbot/case_context_provider.py](backend/app/chatbot/case_context_provider.py) by adding `_build_from_judgment()` so the chatbot (Ollama / Local Analyzer) receives real judgment fields (`title`, `summary`, `accused_or_appellant`, `respondent`, `weapons_mentioned`, `sections_cited`, `dates_mentioned`, and top similar cases) instead of an empty synthetic template.
- Added lightweight markdown formatting (`### Headings`, `**bold**`, `*italic*`) in [frontend/src/components/CaseChatbotPanel.tsx](frontend/src/components/CaseChatbotPanel.tsx) to eliminate raw `**` and `###` characters in chat responses.

## Current Dataset Status
- **Active Dataset:** `data/real/extracted_criminal_cases.json` (**245 clean real cases** — 244 from 2023 + 1 uploaded 2022 test case)
- **Old Dataset:** Preserved untouched for reference (`USE_JUDGMENTS_DATASET=false` to revert).
