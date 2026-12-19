# Local Payment Verification

Open-source, self-hosted Ethiopian bank and mobile-money receipt verification API built with **FastAPI**.

Supports **Telebirr**, **Dashen Bank**, **Commercial Bank of Ethiopia (CBE)**, and **Bank of Abyssinia (BOA)** with:
- **Pluggable OCR**: Reference-only (`noop`, 100% free), Google Gemini Vision (`gemini`), or OpenAI Vision (`openai`).
- **Live Bank Portal Verification**: Fetches and parses official public bank receipt pages/PDFs.
- **Multi-Vendor Ready**: Stateless per-request matching for `expected_amount`, `expected_receiver_account` (including masked accounts like `09421**828`, `+251******828`, `2519****0111`, `1****5704`), Ethiopian 2-vs-3 name tokens, and `settled_amount` vs. fee-inclusive totals.

## Quick Start

```bash
python -m venv .venv
.venv\Scripts\activate  # or source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload --port 8010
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
