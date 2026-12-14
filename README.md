# PDFKit

Modular, self-hosted PDF & document toolkit (57 tools) built with **FastAPI**, **Celery + Redis**, and **Next.js**.

## Architecture
- **Backend (`backend/`)**: FastAPI API + Celery worker using a `@tool` decorator registry (`backend/core/registry.py`) with automatic module discovery under `backend/tools/<category>/`.
- **Frontend (`frontend/`)**: Next.js (App Router), TypeScript, and Tailwind CSS with a searchable home grid (`app/page.tsx`), visual PDF page preview (`components/PdfPagePreview.tsx`), centralized `i18n` helper (`lib/i18n.ts`), `/pricing`, `/account`, `/profile`, `/batch`, and one dynamic tool page (`app/tools/[slug]/page.tsx`).
- **Auth & Monetization**: Verified Google Sign-In (`GOOGLE_CLIENT_ID`), atomic SQLite daily standard/AI quotas, Razorpay (INR/UPI) + Stripe (USD) checkouts & HMAC webhooks, and dynamic `robots.txt` / `sitemap.xml` / JSON-LD SEO.
- **Security**: Streaming uploads with 25 MB/file and 20-file limits, MIME + magic-byte validation, UUID workspace isolation, path traversal guards, IP rate limiting (`slowapi`), SSRF-safe cloud imports, and automatic 30-minute cleanup.

## Quick Start (Local Docker)

```bash
cp .env.example .env
docker-compose up -d --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000/api/health

## Production HTTPS Deployment (VPS + Domain)

1. Point your domain's DNS `A` record (`yourdomain.com`) to your VPS public IP (ports `80` and `443` open).
2. Update `.env`:
   ```env
   PDFKIT_DOMAIN=yourdomain.com
   CADDY_EMAIL=you@yourdomain.com
   NEXT_PUBLIC_SITE_URL=https://yourdomain.com
   NEXT_PUBLIC_API_URL=https://yourdomain.com
   PDFKIT_CORS_ORIGINS=https://yourdomain.com
   PDFKIT_SECRET_KEY=<strong-64-char-random-hex>
   PDFKIT_ALLOW_PASSWORD_REGISTER=false
   PDFKIT_ALLOW_DEMO_PLAN_SWITCH=false
   GOOGLE_CLIENT_ID=<your-client-id>.apps.googleusercontent.com
   ```
3. Add `https://yourdomain.com` to Google Cloud Console **Authorized JavaScript origins** (and click **Publish App** on OAuth Consent Screen).
4. Configure Razorpay webhook (`https://yourdomain.com/api/billing/razorpay/webhook`) and/or Stripe webhook (`https://yourdomain.com/api/billing/stripe/webhook`) in `.env`.
5. Launch with automatic Let's Encrypt HTTPS via Caddy:
   ```bash
   docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
   ```

## Free 24x7 Testing Deploy (Netlify + Hugging Face Spaces — No Card Needed)

When you want your app online 24x7 without buying a domain or VPS:

### 1. Deploy Backend on Hugging Face Spaces (16 GB RAM Free)
1. Create a new Space on https://huggingface.co/new-space → choose **Docker** → **Blank** → **Public**.
2. Add these files to the Space repo:
   - Copy `backend/` folder into the Space root as `backend/`
   - Copy `Dockerfile.hf` into the Space root as **`Dockerfile`**
   - Set Space `README.md` frontmatter to:
     ```yaml
     ---
     title: PDFKit API
     sdk: docker
     app_port: 7860
     ---
     ```
3. In Space **Settings → Variables and secrets**, set:
   - `PDFKIT_SECRET_KEY` (strong random string)
   - `PDFKIT_ALLOW_PASSWORD_REGISTER=false`
   - `PDFKIT_ALLOW_DEMO_PLAN_SWITCH=false`
   - `GOOGLE_CLIENT_ID=<your-client-id>`
   - `PDFKIT_CORS_ORIGINS=https://<your-site>.netlify.app`
4. Copy your Space URL (e.g., `https://<username>-<space>.hf.space`).

### 2. Deploy Frontend on Netlify (Free)
1. Connect this repo in Netlify (`netlify.toml` auto-selects `base = "frontend"`).
2. Add Netlify **Environment variables**:
   - `NEXT_PUBLIC_API_URL=https://<username>-<space>.hf.space`
   - `INTERNAL_API_URL=https://<username>-<space>.hf.space`
   - `NEXT_PUBLIC_SITE_URL=https://<your-site>.netlify.app`
3. Deploy! Add `https://<your-site>.netlify.app` to Google Cloud Console **Authorized JavaScript origins** (and click **Publish App** when ready for public testers). *(Optional: add a free uptime ping every 10 minutes to `/api/health` so HF Space never sleeps after 48h idle.)*

## Running Tests

Inside Docker (includes Ghostscript, LibreOffice, Tesseract, qpdf):

```bash
docker-compose exec -T api pytest -v
```

Or locally in `backend/`:

```bash
cd backend && pytest
```
