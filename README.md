# Local Payment Verification

Open-source, self-hosted Ethiopian bank and mobile-money receipt verification API built with **FastAPI**.

Supports **Telebirr**, **Dashen Bank**, **Commercial Bank of Ethiopia (CBE)**, and **Bank of Abyssinia (BOA)** with:
- **Pluggable OCR**: Reference-only (free), Google Gemini Vision, or OpenAI Vision.
- **Live Bank Portal Verification**: Fetches and parses official public bank receipt pages/PDFs.
- **Multi-Vendor Ready**: Stateless per-request matching for `expected_amount`, `expected_receiver_account` (including masked accounts like `09421**828` or `2519****0111`), Ethiopian 2-vs-3 name tokens, and `settled_amount` vs. fee-inclusive totals.

> **Disclaimer:** This project verifies transactions using official public receipt pages/PDFs exposed by Ethiopian banks and wallets. It is not affiliated with or endorsed by any bank, and public receipt formats may change without notice. Never commit `.env` files or real customer receipts.
