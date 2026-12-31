<div align="center">
  <img src="frontend/public/billsahi-logo.svg" width="245" alt="BillSahi">
  <h1>Invoice Processing &amp; Risk Intelligence</h1>
  <p>From a scanned GST invoice to an auditable accounts payable decision.</p>
  <p>
    <a href="#quick-start">Quick start</a> ·
    <a href="#product-tour">Screenshots</a> ·
    <a href="#project-structure">Project structure</a> ·
    <a href="#evaluation">Evaluation</a> ·
    <a href="docs/api.md">API</a> ·
    <a href="docs/operations.md">Deployment</a>
  </p>
</div>

**BillSahi** helps accounts teams review Indian GST invoices. It reads PDFs and photos, reconciles line items and taxes, and compares bills with purchase orders and goods receipts. Reviewers can see the original document beside the extracted values, correct mistakes and record why they approved or rejected a bill.

**Runs directly on Windows. No Docker or WSL2 required.** The default app uses SQLite and CPU-based OCR. It needs no GPU or paid API. BillSahi records decisions and never initiates payments.

[![BillSahi home page showing the invoice checking workflow](docs/screenshots/home.png)](docs/screenshots/home.png)

## Product tour

The screenshots below come from a Playwright run using [fictional invoices](samples/README.md). Select an image to inspect it at full resolution.

| 01 · Batch upload | 02 · Purchasing |
| --- | --- |
| [![Upload queue showing OCR progress and invoice statuses](docs/screenshots/upload.png)](docs/screenshots/upload.png) | [![Purchase order and goods receipt register](docs/screenshots/orders.png)](docs/screenshots/orders.png) |
| Upload several PDF, PNG or JPEG files and follow each job. | Record agreed prices, ordered units and partial deliveries. |

| 03 · Invoice review | 04 · Financial dashboard |
| --- | --- |
| [![Invoice preview beside extracted fields, confidence and risk flags](docs/screenshots/review.png)](docs/screenshots/review.png) | [![Dashboard showing financial exposure, monthly spend, vendor rankings and searchable invoice register](docs/screenshots/dashboard.png)](docs/screenshots/dashboard.png) |
| Select a field to locate it on the invoice. Save corrections to rerun checks. | Inspect pending exposure, approved spend and vendor risk. Export records as CSV or Excel. |

<details>
<summary><strong>Sign-in and role management screenshots</strong></summary>

| Sign in | Manage accounts |
| --- | --- |
| ![BillSahi sign-in form](docs/screenshots/login.png) | ![User management and role assignments](docs/screenshots/users.png) |

</details>

## Quick start

Install [Python 3.12](https://www.python.org/downloads/), [Node.js 24](https://nodejs.org/) and Git. Run these commands in Windows PowerShell.

```powershell
git clone https://github.com/samiaabid06/BillSahi-AI-Invoice-Checker.git
cd BillSahi-AI-Invoice-Checker
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1
```

Open [BillSahi](http://127.0.0.1:8000) or the [interactive API documentation](http://127.0.0.1:8000/api/docs). Press **Ctrl+C** in the server terminal to stop it.

Setup creates a project virtual environment, builds the frontend and generates a private `.env` file on first use. For later launches, run only `scripts\start.ps1`. Optional setup flags are `-Dev` for test tools and `-Semantic` for MiniLM duplicate detection.

### Try a duplicate invoice

1. Sign in as `uploader@company.example` using the initial `SEED_PASSWORD` in your local `.env`. Select **Demo batch**.
2. Upload [the original PDF](samples/01-correct.pdf). Wait for processing, then upload [the photographed copy](samples/02-duplicate-photo.jpg).
3. Sign in as `reviewer@company.example`. Open the flagged copy, compare its invoice number with the original and record a decision.
4. Sign in as `admin@company.example` to inspect the dashboard, download the register or create an accountant account.

An empty SQLite database starts with these three demo accounts. They share the initial password. Use separate accounts and unique passwords before processing private documents. A fresh PostgreSQL database creates only the bootstrap administrator.

## How to explain BillSahi

1. **Read the invoice.** OCR extracts text and positions from a scan. Rules identify the supplier, amounts and GST details. An optional LayoutLMv3 model suggests missing fields.
2. **Check the bill.** Compare totals, taxes, earlier invoices, purchase orders and delivered quantities. A risk score helps reviewers prioritize exceptions.
3. **Record the decision.** A reviewer can correct values, approve or reject the invoice. The dashboard shows spend, open issues and processing times.

<details>
<summary>Decision flow and technical architecture</summary>


```mermaid
flowchart LR
    A[PDF or photo] --> B[Preprocessing and OCR]
    B --> C[Fields and line items]
    C --> D[GST and risk checks]
    P[Purchase order and receipts] --> D
    D --> E{All checks and policy pass?}
    E -->|Yes| F[Automatic approval]
    E -->|No| G[Reviewer]
    G -->|Correct| D
    G -->|Decide| H[Approve or reject]
    F --> I[Audit history and analytics]
    H --> I
```

| Check | Evidence used |
| --- | --- |
| Document quality | Contrast, blur, OCR confidence and conflicting grand totals |
| GST and arithmetic | GSTIN checksum, tax split, quantities, unit rates, taxable value and total |
| Duplicate detection | File hash, vendor and invoice number, fuzzy text and optional MiniLM similarity |
| Vendor anomalies | Historical approved amounts, z-score and Isolation Forest with sufficient history |
| Three-way matching | Supplier identity, line descriptions, agreed prices, ordered and received quantities |

Risk scores range from **0 to 100**. Low covers 0–29, medium 30–59 and high 60–100. Each distinct flag contributes a configurable weight. A flag asks for review and does not establish fraud. Automatic approval requires zero flags and a passing policy. Set `AUTO_APPROVE=false` for manual review or `REQUIRE_PO=true` to require three-way matching.

## Architecture

| Layer | Implementation |
| --- | --- |
| Web interface | React, Vite, React Router, Recharts |
| API and processing | Python, FastAPI, Pydantic, single background worker |
| Document intelligence | PDFium, OpenCV, RapidOCR, ONNX Runtime and an optional fine-tuned LayoutLMv3 adapter |
| Risk models | RapidFuzz, optional MiniLM embeddings and scikit-learn Isolation Forest |
| Persistence | SQLAlchemy, SQLite locally, PostgreSQL via psycopg, startup migrations |
| Access control | Uploader, accountant, reviewer and admin roles, bcrypt and HTTP-only session cookies |
| Testing | pytest, Playwright and a native PostgreSQL smoke test |

Read the [architecture notes](docs/architecture.md), [API reference](docs/api.md) and [environment settings](env-contract.md).

</details>

## Project structure

The tree shows the main folders and the files you’ll use most often.

```text
BillSahi-AI-Invoice-Checker/
├── backend/                   FastAPI application
│   ├── app/
│   │   ├── main.py            API entry point and worker startup
│   │   ├── routers/           Uploads, reviews, purchasing and admin endpoints
│   │   ├── services/          OCR, field extraction, risk checks and reporting
│   │   └── models.py          Database tables and relationships
│   └── tests/                 Unit and integration tests
├── frontend/                  React web application
│   ├── public/                BillSahi logos and icons
│   └── src/
│       ├── App.jsx            Navigation and role-based routes
│       └── pages/             Upload, review, purchasing and dashboard screens
├── ml/                        Model development and evaluation
│   ├── billsahi_ml/           Data preparation and training utilities
│   ├── fit_adapter.py         LayoutLMv3 fine-tuning
│   ├── notebooks/             Dataset and training experiments
│   └── results/               Measured results on synthetic data
├── models/
│   └── gst-adapter/           Trained adapter weights, labels and model card
├── samples/                   Fictional invoices for demos and testing
├── scripts/
│   ├── setup.ps1              Install dependencies on Windows
│   ├── start.ps1              Start the local application
│   └── test.ps1               Run automated tests
├── docs/                      Architecture, API, training and operations guides
│   └── screenshots/           Images shown in this README
├── deploy/                    Optional Docker and PostgreSQL setup for hosting
├── .github/workflows/         Automated checks on Windows and Linux
├── .env.example               Configuration template without credentials
├── env-contract.md            Environment variables and defaults
└── README.md                  Setup instructions and project overview
```

**Follow one invoice through the code.** Start with the [upload screen](frontend/src/pages/Upload.jsx), follow the [upload endpoint](backend/app/routers/invoices.py) into the [processing pipeline](backend/app/services/pipeline.py), then see how a reviewer [checks and corrects the result](frontend/src/pages/Review.jsx).

## Evaluation

**All reported model results are synthetic.** These are reproducible development checks on generated data. Real-world accuracy remains unmeasured.

### Invoice extraction

The [OCR and rules evaluation](ml/results/synthetic-rules-7301-30.json) processed 30 fictional invoices across familiar layouts. The core fields cover vendor and buyer names and GSTINs, invoice number, date, taxable value, CGST, SGST, IGST and total.

| Metric | Measured result |
| --- | ---: |
| All 11 core fields exact | 29/30 (96.67%) |
| Exact line items by row position | 99.26% |
| Character error rate | 21.78% |
| Word error rate | 28.68% |
| Planted duplicates, incorrect totals and invalid GSTINs found | 9/9 |
| Mean worker processing time | 2.825 s |

Transcription error includes reading-order differences. Line matching compares description, quantity, rate and net amount. The evaluation excludes currency, purchase order references, payment terms and line taxes.

### Vendor amount anomalies

The [Isolation Forest evaluation](ml/results/synthetic-amounts.json) used 240 earlier training amounts and 160 held-out events across four simulated vendors. At a threshold of 0.65, the detector found 27 of 32 planted anomalies and raised seven false positives.

| Precision | Recall | F1 | PR-AUC |
| ---: | ---: | ---: | ---: |
| 0.794 | 0.844 | 0.818 | 0.898 |

<details>
<summary>Reproduce the checks</summary>

Run setup with `-Dev -Semantic` before running the tests.

The local Windows verification completed **75 pytest tests** and the Chromium workflow. The browser script uses a temporary database and regenerates the screenshots shown above.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m playwright install chromium --only-shell
.\.venv\Scripts\python.exe scripts\take_screenshots.py
.\.venv\Scripts\python.exe ml\evaluate_app.py --bills 30 --seed 7301
.\.venv\Scripts\python.exe ml\evaluate_amounts.py
```

</details>

### Fine-tuned LayoutLMv3

The [published checkpoint](models/gst-adapter) contains a rank-16 LoRA update to the final LayoutLMv3 feed-forward projection, a tuned layer normalization and an invoice token classifier. The run trained **265,751 parameters** on CPU for 18 epochs. It used 120 synthetic GST invoices for training, 20 for validation and 20 for testing, with separate layouts in each split. Epoch 6 was the first checkpoint to reach the best validation score.

![Training loss and validation field macro F1 by epoch](docs/layout-training.svg)

**What changed when OCR was included?** With [generator-provided words and boxes](ml/results/layout-adapter.json), both the adapter and rules achieved 1.0000 field macro F1. On the same [20 scans with RapidOCR](ml/results/layout-ocr.json), the adapter missed some tax amounts and GSTINs.

| Extraction method | Field macro F1 | Invoices with all expected fields matched |
| --- | ---: | ---: |
| OCR + rules (default) | 0.9977 | 19/20 |
| OCR + LayoutLMv3 adapter | 0.9799 | 14/20 |
| OCR + rules and adapter suggestions | 0.9977 | 19/20 |

The hybrid matched the rules baseline on this single held-out layout. It preserves rule values and sends confident model suggestions for missing fields to a reviewer. These measurements are separate from the 30-document regression check above.

<details>
<summary>Optional Windows model mode</summary>

After the standard setup, run the following commands for **non-commercial use**. The first command downloads and verifies the pinned Microsoft base weights. The adapter is already included. Use port 8001 with a separate data folder if another instance is running.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup-layout.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -Layout
```

Run only one server per database and document folder. See the [model card](models/gst-adapter/README.md), [training and reproduction guide](docs/training.md) and [non-commercial base license](https://huggingface.co/microsoft/layoutlmv3-base).

</details>

## Deployment

**Docker is optional.** Skip the [deploy folder](deploy) for local use, even if WSL2 is unavailable. It contains a Dockerfile for packaging the app and a Compose configuration for running it with PostgreSQL on a future host. See the [operations guide](docs/operations.md#optional-containers) if you choose that setup.

## Current limits

- Extraction targets printed English invoices. Handwriting, inconsistent layouts and ambiguous currencies require review.
- The purchasing workflow accepts partial deliveries and expects one complete invoice per order. Split invoicing and returns remain future work.
- GSTIN checks validate structure and checksum. Live registration status requires separate verification.
- Risk thresholds need calibration on authorized invoices before operational use.

---

**Developed by [Samia Abid](https://github.com/samiaabid06)**
