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
| Tooling | Vite build, pip check and Ruff F checks passed. Compose and CI YAML parsed. Docker and hosted Actions were not run. |
| ML | Trained a rank-16 LayoutLMv3 adapter for 18 epochs with 120 training, 20 validation and 20 test invoices. Selected epoch 6. Held-out OCR field macro F1 was 0.9799 for the adapter and 0.9977 for both rules and hybrid. Synthetic data only. |
| Model smoke test | scripts/check_layout.py verified PDF upload, RapidOCR, adapter inference, invoice INV-2041, and database-backed dashboard metrics in a temporary app instance. |

## File inventory

Paths below are relative to the existing billsahi application. Generated dependencies, caches, database sidecars and frontend build chunks are excluded.

**Added**
- PROGRESS.md, docs/operations.md, docs/screenshots/upgrade/{home,login,upload,review,dashboard,orders,users}.png
- backend/app/migrations.py, backend/app/routers/orders.py, backend/app/services/{analytics,risk}.py, backend/tests/test_upgrade.py
- frontend/src/pages/{Orders,Register}.jsx
- scripts/{semantic,check_postgres}.py, ml/{local_layout,evaluate_amounts}.py, ml/results/{synthetic-amounts,synthetic-rules-7301-30}.json
- .github/workflows/test.yml, Dockerfile, .dockerignore, compose.yaml

**Updated**
- README.md, docs/{api,architecture}.md, env-contract.md, .env.example, .gitignore
- backend/requirements.txt, backend/tests/conftest.py, backend/app/{config,database,main,models,schemas,security,seed}.py
- backend/app/routers/{admin,invoices,reviews}.py, backend/app/services/{checks,exports,extraction,formats,images,layoutlm,pipeline,worker}.py
- frontend/src/{App.jsx,api.js,styles.css}, frontend/src/pages/{Dashboard,Review,ReviewList,Upload,Users}.jsx
- ml/evaluate_app.py, scripts/setup.ps1, scripts/take_screenshots.py

**Local artifacts** include the ignored MiniLM model in models/minilm, generated splits in ml/data/local-421-24, the upgraded SQLite schema and benchmark rows, frontend/dist, frontend/node_modules and .venv. The existing .env, original screenshots, logos, sample files, training notebooks and archived benchmark were retained.

## Release checklist

- [x] Exclude private uploads, credentials, pretrained base weights, generated data and build dependencies. Publish the synthetic-trained adapter under models/gst-adapter with attribution and license.
- [x] Include sample documents, scripts, evaluation reports and upgraded screenshots. Configure Windows and Linux CI.
- [x] Verified a dedicated BillSahi Git root and the existing GitHub repository.
- [ ] Review the intended file list and licenses, run hosted CI and validate container builds in a Docker environment.
- [ ] Provision deployment secrets, TLS, durable storage, backups and separate user accounts. Review approval policy on representative authorized invoices before enabling automatic approvals.
- [x] Train the LayoutLMv3 adapter on CPU, plot the learning curves and evaluate the held-out synthetic layout using RapidOCR.
- [ ] Evaluate generalization to authorized real invoices before operational use.
