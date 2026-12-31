# BillSahi upgrade
- [x] Inspect application, tests, assets, model paths and docs. Existing queue, OCR, rules, review, batch upload and Excel remain the foundation.
- [x] Baseline in .venv, 62 passed in 61.43s, one Starlette warning
- [x] Extend extraction and quality
- [x] Add hybrid risk and configurable policy
- [x] Integrate purchasing, receipts and status history
- [x] Extend analytics, exports and accessible UI
- [x] Add PostgreSQL support, migrations and role controls
- [x] Evaluate synthetic documents and review data sources
- [x] Verify tests, browser flows, build and native launch
- [x] Package CI, optional deployment and handover

## Verification record, 31 December 2026

| Check | Observed |
| --- | --- |
| Existing tests | 62 passed in 61.43 s, one test client deprecation warning |
| Final pytest | 75 passed in 125.87 s on native Windows, Python 3.12.10 |
| Browser | Chromium passed fictional batch upload, access denial, rejection, correction, approval, Excel and CSV downloads, pagination, search, ordering, receipt entry and a 390px width check on purchasing |
| PostgreSQL | Temporary native 17.12 instance passed startup, authenticated ordering, receipt, listing, dashboard and register checks. Cluster stopped. |
| Native app | PowerShell setup and start passed. UI HTTP 200, health ok, schema version 1, SQLite integrity ok. No demo invoices inserted into local ledger. |
| Tooling | Vite build, pip check and Ruff F checks passed. Docker is optional. Hosting configuration lives in deploy/. |
| ML | Trained a rank-16 LayoutLMv3 adapter for 18 epochs with 120 training, 20 validation and 20 test invoices. Selected epoch 6. Held-out OCR field macro F1 was 0.9799 for the adapter and 0.9977 for both rules and hybrid. Synthetic data only. |
| Model smoke test | scripts/check_layout.py verified PDF upload, RapidOCR, adapter inference, invoice INV-2041, and database-backed dashboard metrics in a temporary app instance. |

## Release checklist

- [x] Exclude private uploads, credentials, pretrained base weights, generated data and build dependencies. Publish the synthetic-trained adapter under models/gst-adapter with attribution and license.
- [x] Include sample documents, scripts, evaluation reports and upgraded screenshots. Configure Windows and Linux CI.
- [x] Verified a dedicated BillSahi Git root and the existing GitHub repository.
- [x] Keep one set of screenshots and separate optional container files from native Windows setup.
- [ ] Validate containers on a Docker host before choosing that deployment path.
- [ ] Provision deployment secrets, TLS, durable storage, backups and separate user accounts. Review approval policy on representative authorized invoices before enabling automatic approvals.
- [x] Train the LayoutLMv3 adapter on CPU, plot the learning curves and evaluate the held-out synthetic layout using RapidOCR.
- [ ] Evaluate generalization to authorized real invoices before operational use.
