# Local Payment Verification

Open-source, self-hosted Ethiopian bank and mobile-money receipt verification API built with **FastAPI**.

Designed for **single-merchant apps and multi-vendor marketplaces** alike: it verifies transfers directly against official public bank receipt portals without forcing you to pre-register every vendor bank account in a third-party dashboard.

## Supported Providers

| Provider | Code | Verification Method |
| :--- | :--- | :--- |
| **Telebirr** | `TELEBIRR` | `transactioninfo.ethiotelecom.et` HTML receipt (checks `Settled Amount`, not fee-inclusive total) |
| **Dashen Bank** | `DASHEN` | `receipts.dashenbanksc.com` HTML receipt |
| **Commercial Bank of Ethiopia** | `CBE` | `mbreciept.cbe.com.et` link or `apps.cbe.com.et` PDF receipt (with 8-digit account suffix) |
| **Bank of Abyssinia** | `BOA` | `cs.bankofabyssinia.com` slip lookup |

## Key Features

- **Pluggable OCR:** Reference-only (`noop`, $0 AI cost), Google Gemini Vision (`gemini`), or OpenAI Vision (`openai`).
- **Bring Your Own Key (BYOK):** Configure OCR globally in `.env` or override per request via `X-OCR-Provider` and `X-OCR-API-Key` headers.
- **Multi-Vendor Matching:** Stateless per-request matching for `expected_amount`, `expected_receiver_account` (masked formats like `+251******828`, `09421**828`, `2519****0111`, `1********5704`), Ethiopian 2-vs-3 name tokens, and `Africa/Addis_Ababa` (`+03:00`) timestamp checks.

## Quick Start (Local)

```bash
python -m venv .venv
.venv\Scripts\activate  # or source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload --port 8010
```

## Quick Start (Docker)

```bash
cp .env.example .env
docker compose up -d --build
```

Interactive API documentation:
- **Scalar API Reference:** `http://127.0.0.1:8010/docs`
- **Swagger UI:** `http://127.0.0.1:8010/swagger`
- **ReDoc:** `http://127.0.0.1:8010/redoc`

## Endpoints

### 1. Verify by Reference (Zero OCR Cost)
```bash
curl -X POST http://127.0.0.1:8010/v1/verify/reference \
  -H "Content-Type: application/json" \
  -d '{
    "bank": "TELEBIRR",
    "reference_number": "DLG7NE2OV3",
    "expected_amount": "10.00",
    "expected_receiver_account": "0921810111",
    "expected_receiver_name": "Hirut Mengistu"
  }'
```

### 2. Verify by Receipt Image (OCR + Live Bank Portal)
```bash
curl -X POST http://127.0.0.1:8010/v1/verify \
  -H "X-OCR-Provider: openai" \
  -H "X-OCR-API-Key: sk-..." \
  -F "file=@receipt.jpg" \
  -F "expected_amount=100.00" \
  -F "expected_receiver_account=0942190828" \
  -F "expected_receiver_name=Kaleb Tesfaye Ayele"
```

## Running Tests

```bash
pytest -v
```

> **Disclaimer:** This project verifies transactions using official public receipt pages/PDFs exposed by Ethiopian banks and wallets. It is not affiliated with or endorsed by any bank, and public receipt formats may change without notice. Never commit `.env` files or real customer receipts.
