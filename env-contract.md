# Environment contract

This file lists every environment variable that BillSahi uses. The code, `.env.example` and this file must always match. The test `backend/tests/test_env_contract.py` checks this.

## Variables

| Name | Purpose | Type | Required | Default | Safe example | Used by | Secret |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `DB_URL` | PostgreSQL URL using postgresql+psycopg or blank for local SQLite | str | Optional | empty | empty | Backend | Yes |
| `REQUIRE_PO` | Require a matched order for automatic approval | bool | Optional | false | false | Backend | No |
| `AUTO_APPROVE` | Allow automatic approval only for unflagged invoices | bool | Optional | true | true | Backend | No |
| `APPROVAL_LIMIT` | Automatic approval maximum INR, zero for unlimited | int | Optional | 0 | 0 | Backend | No |
| `RISK_WEIGHTS` | JSON overrides of points by flag type | dict[str, | Optional | {} | {} | Backend | No |
| `JWT_SECRET` | Signs the login tokens | Text, 32 characters or more | Required | None | Create one, see below | Backend | Yes |
| `SEED_PASSWORD` | First password of the SQLite demo users or PostgreSQL bootstrap admin, used only when the database is empty | Text, 10 characters or more | Required | None | Create one, see below | Backend | Yes |
| `JWT_EXPIRE_MINUTES` | How long a login lasts | Whole number, 5 to 10080 | Optional | `480` | `60` | Backend | No |
| `COOKIE_SECURE` | Sends the login cookie over HTTPS only. Keep `false` on your own computer. Set `true` on any HTTPS server | `true` or `false` | Optional | `false` | `true` | Backend | No |
| `DATA_DIR` | Folder for the database, uploads and page images | Path | Optional | `data` | `D:/billsahi-data` | Backend | No |
| `MAX_UPLOAD_MB` | Largest file size | Whole number, 1 to 50 | Optional | `10` | `5` | Backend | No |
| `MAX_PDF_PAGES` | Most pages in one bill | Whole number, 1 to 20 | Optional | `5` | `3` | Backend | No |
| `CONFIDENCE_THRESHOLD` | Fields below this confidence go to review | Number, 0 to 1 | Optional | `0.80` | `0.90` | Backend | No |
| `AMOUNT_TOLERANCE` | Allowed rounding difference, in rupees | Number, 0 to 100 | Optional | `1.0` | `0.5` | Backend | No |
| `UNUSUAL_Z_SCORE` | How far from the vendor's average a total must be to get a flag | Number above 0 | Optional | `3.0` | `2.5` | Backend | No |
| `UNUSUAL_MIN_HISTORY` | Approved bills a vendor needs before unusual amounts are checked | Whole number, 3 or more | Optional | `5` | `10` | Backend | No |
| `MODEL_DIR` | Folder of the trained LayoutLMv3 model. The rules are used when it is empty | Path | Optional | `models/layoutlmv3-billsahi` | `D:/models/billsahi` | Backend | No |
| `MODEL_DEVICE` | Where the model runs | `auto`, `cpu` or `cuda` | Optional | `auto` | `cpu` | Backend | No |
| `VITE_API_TARGET` | Backend address for the web app during development | URL | Optional | `http://127.0.0.1:8000` | `http://127.0.0.1:9000` | Frontend | No |

A path that is not absolute starts at the project folder.

## Create the .env file

`scripts\setup.ps1` creates `.env` with new random secrets and keeps the seed password there. To do it by hand:

```powershell
Copy-Item .env.example .env
.\.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the printed text after `JWT_SECRET=`. Write a password of your own after `SEED_PASSWORD=`.

## When a value is missing or wrong

The backend checks every variable before it starts. If one is missing, has the wrong type or still has its example value, the app stops and prints the variable name and the reason. It never starts with an unsafe default.

- **New `JWT_SECRET`:** every user must log in again.
- **New `SEED_PASSWORD`:** nothing changes for existing users. An admin sets new passwords on the Users page.

## Rules

1. Real secrets go only in `.env`. Git ignores this file.
2. Variables that start with `VITE_` are visible to anyone who opens the web app. Never put a secret in them.
3. When you add, rename or remove a variable, change `backend/app/config.py` or `frontend/vite.config.js`, `.env.example` and this file together. Then run the tests.
