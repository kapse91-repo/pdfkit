# AGENTS.md — PDFKit (iLovePDF-style document toolkit)

> Always-on project memory for Antigravity. READ this file fully before any task.
> UPDATE this file after any change (see "Self-Update Protocol" below). Never leave it stale.

## 1. Project Overview
- **Name:** PDFKit
- **Goal:** Web app with 50+ PDF/document tools (merge, split, compress, convert, edit, secure, OCR, AI), like iLovePDF.
- **Owner:** Aditya Kapse (Indore, India). UI languages: English & Hindi (`EN` / `हिं` switcher).
- **Current phase:** Complete — Phases 1–4B + Monetization & SEO implemented (57 tools, Razorpay/Stripe billing, daily quotas, dynamic SEO)
- **Last updated:** 2026-12-15

## 2. Tech Stack
- Backend: Python 3.11, FastAPI, Pydantic, Celery + Redis
- Frontend: Next.js (App Router), TypeScript, Tailwind CSS
- Infra: Docker + docker-compose (services: api, worker, redis, web)
- System tools in image: LibreOffice, Ghostscript, Tesseract (eng+hin), Poppler, qpdf
- Libraries: pypdf, pikepdf, pdf2docx, img2pdf, Pillow, pillow-heif, PyMuPDF, OCRmyPDF, slowapi, kombu, openpyxl, python-pptx, python-docx, httpx, markdown, segno, google-auth, requests (pinned in `backend/requirements.txt`; frontend deps pinned in `frontend/package.json`)

## 3. Architecture (do not break)
- **Tool registry pattern:** every tool = ONE small file in `backend/tools/<category>/`, registered with `@tool(slug, title, category, accepts, multiple, options)` from `backend/core/registry.py`.
- `backend/main.py` auto-imports all tool modules and exposes:
  - `GET /api/tools` — tool list + option schema
  - `POST /api/run/{slug}` — upload files + JSON options
  - `GET /api/jobs/{id}` — status/progress
  - `GET /api/download/{id}` — result file
- Frontend uses ONE dynamic page `app/tools/[slug]/page.tsx` that renders dropzone, options form, progress, download from `/api/tools`. Never create per-tool pages.
- Home page: searchable grid of tools grouped by category.

## 4. Folder Structure
```
backend/{main.py, core/{registry,jobs,storage,validate}.py, tools/{organize,convert,edit,security,optimize,ai,utility}/}
frontend/{app, components, lib}
Dockerfile, docker-compose.yml, README.md, .env.example, AGENTS.md
```

## 5. Rules & Conventions
- Type hints everywhere; small functions; docstrings on registry and tools.
- New tool = new file only. Do not refactor existing tools unless asked.
- Every tool needs a pytest test with a small sample file.
- Subprocess calls (LibreOffice/Ghostscript): list args, no `shell=True`, always with timeout.
- UI strings go through i18n helper (no hardcoded text in components).
- Commit style: `feat(tool): add rotate`, `fix(api): ...`, `docs: update AGENTS.md`.

## 6. Security & Reliability Requirements
- Max upload 25 MB/file, max 20 files (env configurable).
- Validate MIME AND magic bytes; never trust extensions.
- UUID temp filenames; sanitize names; prevent path traversal.
- Auto-delete uploads/outputs after 30 minutes.
- Rate limit per IP (slowapi). CORS via env. Structured logging. JSON errors.
- Unlock tool requires the user's correct password (no cracking).

## 7. How to Run / Test
- Run: `docker-compose up --build` (local) or `docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build` (HTTPS production via Caddy)
- Backend tests (Docker, includes Ghostscript): `docker-compose exec api pytest`
- Backend tests (local): `cd backend && pytest`
- Frontend: `cd frontend && npm run dev`

## 8. Feature Roadmap & Status
Legend: [ ] todo, [~] in progress, [x] done

### Phase 1 — Foundation + 10 tools
- [x] Registry, jobs, storage, validate, auto-delete
- [x] Frontend: home grid, dynamic tool page, dark mode
- [x] Organize: merge, split, rotate, delete-pages, extract-pages, reorder
- [x] Convert: images-to-pdf (JPG/PNG/WebP/HEIC; page size, orientation, margin; EXIF fix; alpha->white), pdf-to-images (DPI, zip)
- [x] Optimize: compress (low/med/high via Ghostscript)
- [x] Edit: page-numbers

### Phase 2
- [x] word-to-pdf, excel-to-pdf, ppt-to-pdf, html-to-pdf
- [x] pdf-to-word, pdf-to-excel, pdf-to-ppt
- [x] protect, unlock, watermark, header-footer, crop, resize

### Phase 3
- [x] OCR (Hindi+English), edit-pdf, e-sign, redact, sanitize, compare, repair, PDF/A, form-fill, metadata, bookmarks

### Phase 4
- [x] AI: summarize, chat-with-pdf, translate, table/invoice extraction
- [x] Accounts, premium plans, API keys, batch workflows, Drive/Dropbox import

### Full target list (50+)
Organize: merge, split, extract, delete, reorder, rotate, crop, resize, page-numbers, blank-page-remove, multi-page layout, booklet
Convert to PDF: image, Word, Excel, PPT, HTML, Markdown, text, eBook
Convert from PDF: Word, Excel, PPT, JPG, PNG, text, HTML, PDF/A
Edit: watermark, header/footer, add text/image, annotate, form fill, metadata, bookmarks, links
Security: protect, unlock, permissions, sign, redact, sanitize, compare
Optimize: compress, repair, linearize, grayscale, target-size (e.g. 200 KB)
AI: OCR, summarize, chat, translate, table extract, invoice extract
Utility: QR/barcode, passport photo/signature resize (20–50 KB for govt forms), scan-to-pdf, flatten

## 9. Tool Catalog (agent keeps this table current)
| Slug | Category | Status | File | Options | Notes |
|---|---|---|---|---|---|
| merge | organize | done | `backend/tools/organize/merge.py` | — | Merges 2+ PDFs in upload order |
| split | organize | done | `backend/tools/organize/split.py` | `mode`, `every_n`, `ranges` | Outputs single PDF or ZIP of PDFs |
| rotate | organize | done | `backend/tools/organize/rotate.py` | `angle`, `pages` | Clockwise 90/180/270 on selected pages |
| delete-pages | organize | done | `backend/tools/organize/delete_pages.py` | `pages` | Prevents deleting all pages |
| extract-pages | organize | done | `backend/tools/organize/extract_pages.py` | `pages` | Extracts pages in requested order |
| reorder | organize | done | `backend/tools/organize/reorder.py` | `order` | Supports reverse ranges (e.g. `4-1`) |
| images-to-pdf | convert | done | `backend/tools/convert/images_to_pdf.py` | `page_size`, `orientation`, `margin` | JPG/PNG/WebP/HEIC, EXIF transpose, alpha->white |
| pdf-to-images | convert | done | `backend/tools/convert/pdf_to_images.py` | `format`, `dpi` | Renders PNG/JPG pages into ZIP |
| compress | optimize | done | `backend/tools/optimize/compress.py` | `level` | Ghostscript (`low`/`medium`/`high`), list args + timeout |
| page-numbers | edit | done | `backend/tools/edit/page_numbers.py` | `position`, `start_number`, `font_size`, `format_style` | PyMuPDF page-number stamping |
| word-to-pdf | convert | done | `backend/tools/convert/word_to_pdf.py` | — | DOCX/DOC -> PDF via LibreOffice isolated profile |
| excel-to-pdf | convert | done | `backend/tools/convert/excel_to_pdf.py` | — | XLSX/XLS -> PDF via LibreOffice isolated profile |
| ppt-to-pdf | convert | done | `backend/tools/convert/ppt_to_pdf.py` | — | PPTX/PPT -> PDF via LibreOffice isolated profile |
| html-to-pdf | convert | done | `backend/tools/convert/html_to_pdf.py` | `page_size` | Sanitizes scripts/external URLs; renders via PyMuPDF Story |
| pdf-to-word | convert | done | `backend/tools/convert/pdf_to_word.py` | — | PDF -> DOCX via `pdf2docx` |
| pdf-to-excel | convert | done | `backend/tools/convert/pdf_to_excel.py` | `sheet_mode` | Extracts tables/lines via PyMuPDF + `openpyxl` |
| pdf-to-ppt | convert | done | `backend/tools/convert/pdf_to_ppt.py` | `dpi` | Renders PDF pages onto matching-aspect PPTX slides |
| protect | security | done | `backend/tools/security/protect.py` | `user_password`, `owner_password`, `allow_printing`, `allow_copying` | AES-256 (`R=6`) via `pikepdf` |
| unlock | security | done | `backend/tools/security/unlock.py` | `password` | Decrypts PDF with user's supplied password (no cracking) |
| watermark | edit | done | `backend/tools/edit/watermark.py` | `text`, `position`, `opacity`, `font_size`, `color` | PyMuPDF `TextWriter` watermark stamping |
| header-footer | edit | done | `backend/tools/edit/header_footer.py` | `header_text`, `footer_text`, `align`, `font_size` | Supports `{page}` and `{total}` tokens |
| crop | organize | done | `backend/tools/organize/crop.py` | `top_mm`, `right_mm`, `bottom_mm`, `left_mm`, `pages` | Millimeter cropbox trimming |
| resize | organize | done | `backend/tools/organize/resize.py` | `page_size`, `orientation` | Proportional scaling to A4/Letter/Legal/A3/A5 |
| ocr | ai | done | `backend/tools/ai/ocr.py` | `language`, `mode` | Hindi+English OCR via PyMuPDF/Tesseract (`skip_text`) & OCRmyPDF (`force_ocr`) |
| edit-pdf | edit | done | `backend/tools/edit/edit_pdf.py` | `action`, `text`, `pages`, `x_percent`, `y_percent`, `font_size`, `color` | Insert text or highlight matching phrases |
| e-sign | security | done | `backend/tools/security/e_sign.py` | `signer_name`, `reason`, `position`, `pages`, `color` | Visual signature block with UTC timestamp |
| redact | security | done | `backend/tools/security/redact.py` | `terms`, `case_sensitive`, `pages` | Irreversible `apply_redactions()` text removal |
| sanitize | security | done | `backend/tools/security/sanitize.py` | `remove_metadata`, `remove_javascript`, `remove_attachments`, `remove_annotations`, `remove_links` | PyMuPDF `scrub()` + annotation/metadata removal |
| compare | security | done | `backend/tools/security/compare.py` | `output_mode` | Visual diff highlight PDF or unified text diff report PDF |
| repair | optimize | done | `backend/tools/optimize/repair.py` | `mode` | `qpdf --warning-exit-0` or PyMuPDF deep rebuild |
| pdf-to-pdfa | convert | done | `backend/tools/convert/pdf_to_pdfa.py` | `conformance` | Archival PDF/A-1b/2b/3b via Ghostscript |
| form-fill | edit | done | `backend/tools/edit/form_fill.py` | `field_values`, `flatten` | Fills AcroForm text/checkbox widgets; optional `doc.bake()` flatten |
| metadata | edit | done | `backend/tools/edit/metadata.py` | `action`, `title`, `author`, `subject`, `keywords`, `creator` | Updates or clears PDF metadata & XMP |
| bookmarks | edit | done | `backend/tools/edit/bookmarks.py` | `action`, `entries` | Add outline entries, auto-detect headings, or clear TOC |
| summarize | ai | done | `backend/tools/ai/summarize.py` | `style`, `language`, `output_format` | OpenAI-compatible PDF summary (Markdown or PDF) |
| chat-with-pdf | ai | done | `backend/tools/ai/chat_with_pdf.py` | `question`, `pages`, `output_format` | Page-cited Q&A grounded in PDF text via OpenAI-compatible API |
| translate | ai | done | `backend/tools/ai/translate.py` | `target_language`, `pages`, `output_format` | Page-by-page AI translation (Markdown or PDF) |
| table-extract | ai | done | `backend/tools/ai/table_extract.py` | `pages`, `output_format` | AI structured table extraction to XLSX, JSON, or CSV |
| invoice-extract | ai | done | `backend/tools/ai/invoice_extract.py` | `output_format` | AI invoice extraction (with OCR fallback) to JSON or XLSX |
| blank-page-remove | organize | done | `backend/tools/organize/blank_page_remove.py` | `sensitivity` | Removes blank/near-white PDF pages |
| nup-layout | organize | done | `backend/tools/organize/nup_layout.py` | `pages_per_sheet`, `orientation` | 2-up, 4-up, 6-up, or 9-up grid per sheet |
| booklet | organize | done | `backend/tools/organize/booklet.py` | `sheet_size` | 2-up saddle-stitch booklet imposition |
| markdown-to-pdf | convert | done | `backend/tools/convert/markdown_to_pdf.py` | `page_size` | Renders Markdown (tables/code) to PDF |
| text-to-pdf | convert | done | `backend/tools/convert/text_to_pdf.py` | `page_size`, `font_size` | Converts plain UTF-8 text to PDF |
| ebook-to-pdf | convert | done | `backend/tools/convert/ebook_to_pdf.py` | `page_size` | Extracts EPUB spine chapters cleanly to PDF |
| pdf-to-text | convert | done | `backend/tools/convert/pdf_to_text.py` | `include_page_headers` | Extracts UTF-8 text from PDF |
| pdf-to-html | convert | done | `backend/tools/convert/pdf_to_html.py` | — | Exports PDF pages as self-contained HTML |
| links | edit | done | `backend/tools/edit/links.py` | `action`, `match_text`, `url`, `pages` | Adds clickable HTTPS links or strips all hyperlinks |
| annotate | edit | done | `backend/tools/edit/annotate.py` | `kind`, `text`, `pages` | Sticky-note comments, underline, or strikeout |
| permissions | security | done | `backend/tools/security/permissions.py` | `owner_password`, `allow_printing`, `allow_copying`, `allow_modifying`, `allow_annotations` | Granular usage permissions via `pikepdf` |
| linearize | optimize | done | `backend/tools/optimize/linearize.py` | — | Fast Web View linearization via `pikepdf` |
| grayscale | optimize | done | `backend/tools/optimize/grayscale.py` | — | Converts PDF colorspace to DeviceGray via Ghostscript |
| target-size | optimize | done | `backend/tools/optimize/target_size.py` | `target_kb` | Iterative Ghostscript + raster fallback compression |
| qr-barcode | utility | done | `backend/tools/utility/qr_barcode.py` | `content`, `position`, `size_mm`, `pages` | Stamps QR codes onto PDF pages via `segno` |
| passport-photo | utility | done | `backend/tools/utility/passport_photo.py` | `preset`, `target_kb` | 300 DPI photo/signature resizer (20-50 KB govt forms) |
| scan-to-pdf | utility | done | `backend/tools/utility/scan_to_pdf.py` | `enhancement` | Document photo contrast/B&W cleanup to A4 PDF |
| flatten | utility | done | `backend/tools/utility/flatten.py` | `mode` | Bakes forms/annotations or rasterizes pages |

## 10. Decisions Log (newest first)
| Date | Decision | Reason |
|---|---|---|
| 2026-12-15 | Added Google Sign-In (`POST /api/auth/google`, `GET /api/auth/config`, `google-auth` ID-token verification) and gated `POST /api/auth/register` behind `PDFKIT_ALLOW_PASSWORD_REGISTER` (default `false` in Docker/env) | Prevents unverified arbitrary email+password self-signups and enables verified Google OAuth sign-in via `GOOGLE_CLIENT_ID` without rebuilding frontend images |
| 2026-12-15 | Added Razorpay & Stripe billing (`backend/core/billing.py`), atomic SQLite daily standard/AI quotas (`accounts.py`), and production SEO (`robots.ts`, `sitemap.ts`, `generateMetadata`), gating `POST /api/auth/plan` behind `PDFKIT_ALLOW_DEMO_PLAN_SWITCH` | Prevents unverified free Pro upgrades and AI API key abuse, enables real INR/USD Pro payments via verified HMAC webhooks, and makes all 57 dynamic tool URLs crawlable |
| 2026-12-14 | Added 18 tools (57 total), Phase 4B SQLite accounts/API keys (`accounts.py`), SSRF-safe Drive/Dropbox import (`cloud_import.py`), `/api/batch` pipeline, Hindi i18n (`LocaleProvider`), and upgraded Next.js to `14.2.35` | Reaches full 50+ catalog, delivers Phase 4B without extra DB services, protects cloud imports with host allowlist + public-IP checks, adds EN/HI switching, and patches Next.js security warning |
| 2026-12-14 | Implemented Phase 4A AI tools via OpenAI-compatible `/chat/completions` (`_llm.py` using `httpx` + `OPENAI_API_KEY`) and added inline text preview in `ToolWorkspace.tsx` | Avoids extra AI SDK dependencies, supports OpenAI-compatible endpoints via `OPENAI_BASE_URL`/`OPENAI_MODEL`, and lets users read `.md`/`.json`/`.csv` outputs directly in the dynamic tool page |
| 2026-12-14 | Implemented `ocr` `skip_text` via PyMuPDF `pdfocr_tobytes` and `force_ocr` via `ocrmypdf --force-ocr --output-type pdf`, and `repair` via `qpdf --warning-exit-0` with PyMuPDF fallback | OCRmyPDF 16.7 blocks `--skip-text` on Debian Bookworm's Ghostscript 10.0.0 due to upstream GS regression; PyMuPDF + Tesseract avoids it while preserving vector pages |
| 2026-12-14 | Used isolated LibreOffice profiles (`_libreoffice.py`), PyMuPDF `Story` for `html-to-pdf`, `find_tables()` + `openpyxl` for `pdf-to-excel`, and `python-pptx` image slides for `pdf-to-ppt` | Prevents parallel LibreOffice profile locks, avoids blank `writer_web_pdf_Export` output & SSRF/LFI on HTML, and keeps conversions reliable |
| 2026-12-14 | Added `frontend/Dockerfile`, shared `_pages.py` helper, and pinned `kombu==5.4.2` | Needed for `web` container build, DRY page-range parsing (ignored by tool discovery), and Celery 5.4 + Redis 5.2 compatibility |
| YYYY-MM-DD | Chose registry pattern, one dynamic tool page | Scales to 50+ tools without per-tool UI code |

## 11. Known Issues / TODO
- Running `cd backend && pytest` directly on Windows skips Ghostscript/LibreOffice/Tesseract tests unless `gs`, `soffice`, `tesseract`, and `ocrmypdf` are on `PATH`; `docker-compose exec api pytest` runs all 54 tests.
- Live Google Sign-In is configured in local `.env` (`GOOGLE_CLIENT_ID`); ensure `http://localhost:3000` (and production origins) plus Test Users (while OAuth app is in Testing mode) are added in Google Cloud Console. `test_phase4b_platform.py` mocks `_verify_google_id_token` for unit tests.
- Live Razorpay/Stripe checkouts require configuring gateway keys (`RAZORPAY_KEY_ID`/`RAZORPAY_KEY_SECRET` or `STRIPE_SECRET_KEY` + webhook secrets) in `.env`; `test_billing_quota.py` verifies signature HMACs and mocks gateway HTTP calls.
- Phase 4A AI tools require `OPENAI_API_KEY` set in `.env` (or environment) for live calls; `test_tools_phase4_ai.py` mocks `/chat/completions` HTTP responses.
- Live Google Drive / Dropbox cloud import requires public sharing links and outbound HTTPS; `test_phase4b_platform.py` mocks external HTTP streams while testing real SSRF checks.

## 12. Changelog (newest first)
- 2026-12-15 — Added free 24x7 cloud deploy config (`netlify.toml`, Netlify-aware `next.config.mjs`, `Dockerfile.hf` + `backend/start_hf.sh` for Hugging Face Spaces port `7860`, and guide in `README.md`).
- 2026-12-15 — Added Production HTTPS Deploy Pack (`Caddyfile`, `docker-compose.prod.yml`, updated `.env`/`.env.example` with `PDFKIT_DOMAIN`/`CADDY_EMAIL`, and production VPS/SSL/webhook guide in `README.md`).
- 2026-12-15 — Added visual PDF page thumbnail preview (`POST /api/preview/pages` via PyMuPDF + immediate workspace cleanup) and interactive click-to-select / drag-and-drop reorder UI (`PdfPagePreview.tsx` in `ToolWorkspace.tsx`, 54 tests passing).
- 2026-12-15 — Added **Recent Conversions** client history with live 30-minute expiry countdown and one-click re-download (`recentJobs.ts`, `RecentJobsCard.tsx`) across Home, Tool workspaces, and Batch workflow.
- 2026-12-15 — Added per-tool SEO How-To guide, FAQs, Related Tools internal links (`ToolSeoSection.tsx`), canonical URLs, and `SoftwareApplication` / `FAQPage` JSON-LD schema across all 57 tools in `app/tools/[slug]/page.tsx`.
- 2026-12-15 — Added dedicated `/pricing` page (`frontend/app/pricing/page.tsx`) with live Free vs Pro comparison + FAQ, `UpgradeModal` on 402/quota errors in `ToolWorkspace.tsx` & `batch/page.tsx`, and added `/pricing` to `Navbar.tsx`, `sitemap.ts`, and `robots.ts`.
- 2026-12-15 — Added **Profile** section next to **Account** in `Navbar.tsx` (with live signed-in user dropdown & `pdfkit-auth-change` sync), created dedicated `/profile` page (`frontend/app/profile/page.tsx`), and disallowed `/profile` in `robots.ts`.
- 2026-12-15 — Fixed CORS `DELETE` preflight in `main.py` (for API key revocation), fixed Google Sign-In DOM slot persistence across auth transitions, and redesigned `account/page.tsx` dashboard UI (53 tests passing).
- 2026-12-15 — Locked UI to light mode only and removed the EN/HI language switcher and dark-mode toggle from `Navbar.tsx` (`ThemeProvider` & `LocaleProvider` enforce light/English).
- 2026-12-15 — Configured `GOOGLE_CLIENT_ID` in local `.env`, restarted Docker stack, and verified `/api/auth/config` reports `google_enabled: true`.
- 2026-12-15 — Added Google Identity Services Sign-In (`google-auth`, `/api/auth/config`, `/api/auth/google`, account UI button) and closed open unverified email signup via `PDFKIT_ALLOW_PASSWORD_REGISTER=false` (53 tests passing).
- 2026-12-15 — Added `.gitignore` and local `.env` template instance with generated `PDFKIT_SECRET_KEY`.
- 2026-12-15 — Implemented Razorpay (INR/UPI) & Stripe (USD) checkout + HMAC webhook verification (`billing.py`), atomic daily standard & AI usage quotas (`accounts.py`), `/api/billing/*` endpoints, account UI checkout & usage bars (`account/page.tsx`), production SEO (`robots.ts`, `sitemap.ts`, `generateMetadata`), and `test_billing_quota.py` (51 tests passing).
- 2026-12-14 — Completed 57 tools (+18 organize/convert/edit/security/optimize/utility tools), Phase 4B (accounts, Free/Pro plans, API keys, batch workflows, Drive/Dropbox cloud import), Hindi+English UI i18n (`EN/हिं`), upgraded Next.js to `14.2.35`, and added `test_tools_50plus.py` & `test_phase4b_platform.py` (47 tests passing).
- 2026-12-14 — Implemented Phase 4A: 5 AI tools (summarize, chat-with-pdf, translate, table-extract, invoice-extract) using OpenAI-compatible API (`OPENAI_API_KEY`), frontend inline preview for `.md`/`.json`/`.csv`, and `test_tools_phase4_ai.py` (38 tests passing).
- 2026-12-14 — Implemented Phase 3: 11 tools (OCR Hindi+English, edit-pdf, e-sign, redact, sanitize, compare, repair, pdf-to-pdfa, form-fill, metadata, bookmarks), frontend Phase 3 icons, and `test_tools_phase3.py` (34 tests passing).
- 2026-12-14 — Implemented Phase 2: 13 tools (Office/HTML <-> PDF, protect/unlock, watermark, header-footer, crop, resize), OOXML/OLE2/HTML MIME + magic-byte validation, password input support, and 7 Phase 2 pytest suites (27 tests total).
- 2026-12-14 — Implemented Phase 1: backend core (streaming upload checks, UUID storage, Celery+Redis jobs, 30-min cleanup), 10 tools, Docker stack, Next.js frontend with dark mode & i18n, and 20 pytest tests.
- YYYY-MM-DD — Project initialised.

---

## SELF-UPDATE PROTOCOL (MANDATORY)
After EVERY task that changes code, config, dependencies, architecture, or behaviour, the agent MUST, before finishing:
1. Update **Last updated** and **Current phase** in section 1.
2. Tick/untick items in section 8 and add/modify rows in section 9 (Tool Catalog).
3. Add a line to section 12 (Changelog) with date and a one-line summary.
4. If a design/library/architecture choice was made or changed, add a row to section 10.
5. Move fixed bugs out of section 11; add newly found ones.
6. Update section 7 if run/test commands changed, and section 2 if dependencies changed.
7. Keep this file accurate and concise; never delete history, never invent features that do not exist.
8. Mention in the final reply: "AGENTS.md updated: <what changed>".
If a task changes nothing relevant, state "AGENTS.md: no update needed".
