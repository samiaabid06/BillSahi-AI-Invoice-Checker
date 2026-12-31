# Operating BillSahi

## Native Windows

Open PowerShell in the folder containing README.md. Docker and WSL2 are optional. Install Python 3.12 and Node 24 or newer before a fresh setup. The setup script uses a local virtual environment and frontend dependencies. The optional -Semantic switch downloads the pinned quantized MiniLM model into models/minilm. Omit it for the smallest install. A restart is needed after a model change.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1
```

The API and compiled UI share http://127.0.0.1:8000. Stop the foreground server with Ctrl+C. For local development, run npm.cmd run dev from frontend in another terminal. The production build uses the same origin for authenticated requests.

SQLite is the default. On an empty SQLite installation the uploader, reviewer and admin accounts use the seed password in the ignored .env file. Sign in as admin@company.example to create an accountant. Changing the seed variable leaves existing passwords unchanged. Set unique passwords and disable unused accounts before handling sensitive records.

## Optional PostgreSQL

1. Back up the database and DATA_DIR together. Stop all application processes before replacing either. Set DB_URL to a dedicated database URL of the form postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME with encoded credentials and appropriate TLS parameters. Store credentials only in the environment or a secret manager.
2. Start one instance. Startup creates missing tables and applies the additive upgrade in backend/app/migrations.py. A fresh PostgreSQL database gets only the bootstrap admin. Rotate that password in Users and provision individual users. The existing SQLite file remains separate. Switching URLs does not transfer documents or users.
3. Use a distinct persistent DATA_DIR for each database. Never serve the data directory as static content. Restrict access using filesystem permissions, encrypted volumes and encrypted backups. The database and page images contain confidential text. Keep logs and exports private.
4. Use a single API worker. The background thread recovers interrupted jobs on boot and reads one bill at a time. Multiple instances can process the same row. Move queue claiming to a separate transactional worker before horizontal scaling.

## Optional containers

Skip this section on a native Windows install. The files in [deploy](../deploy) are for future container hosting. Compose needs the same .env plus a separate URL-safe POSTGRES_PASSWORD in the shell environment. The database password is a Compose substitution, outside the application settings contract. Use a randomly generated value and retain it privately for the lifetime of the volume. If Docker is already available, run the following from the project root.

```powershell
docker compose -p billsahi -f deploy/compose.yaml up --build -d
docker compose -p billsahi -f deploy/compose.yaml ps
docker compose -p billsahi -f deploy/compose.yaml down
```

The app binds the host loopback interface. The two named volumes retain the database and files. The lightweight image leaves out optional model weights. To add them, mount the appropriate model folders read-only under /app/models. For a small hosted installation use one persistent VM or a single container with a persistent volume and PostgreSQL. Avoid ephemeral filesystems and scale-to-zero workers. Keep the app private behind an HTTPS reverse proxy, set COOKIE_SECURE=true, limit request sizes and login traffic there, and disable access logging of query values. Check health at /api/health and run an upload smoke test using a fictional invoice. Set AUTO_APPROVE=false during validation. Hosting and model license suitability require separate review.

## Checks

Install test dependencies once with `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup.ps1 -Dev -Semantic`. The default test workflow runs without Docker.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m playwright install chromium --only-shell
.\.venv\Scripts\python.exe scripts\take_screenshots.py
.\.venv\Scripts\python.exe ml\evaluate_app.py --bills 30 --seed 7301
.\.venv\Scripts\python.exe ml\evaluate_amounts.py
.\.venv\Scripts\python.exe ml\local_layout.py --count 24
```

The browser fixture starts a temporary server on port 8123 and writes fictional screenshots to docs/screenshots. Tests and document evaluation force a disposable SQLite database. For a disposable Windows PostgreSQL smoke test using local binaries, run the following. This creates a temporary password-protected cluster on loopback port 55483, runs API checks and stops it. No Windows service is installed.

```powershell
npm.cmd install --prefix .venv/pg --ignore-scripts @embedded-postgres/windows-x64@17.12.0-beta.19
.\.venv\Scripts\python.exe scripts\check_postgres.py .venv/pg/node_modules/@embedded-postgres/windows-x64/native/bin
```

## Policies and interpretation

* Default auto-approval requires no flags. REQUIRE_PO=true adds a mandatory purchase order. APPROVAL_LIMIT sets a maximum in whole INR, with zero disabling the cap. Confidence uses CONFIDENCE_THRESHOLD. A policy hold can have zero risk. A reviewer needs a reason to override a flag or reject. The app never moves money.
* Orders use unique descriptions, integer units and integer paise internally. Each receipt lists units in order-line sequence. The register accepts partial deliveries and checks cumulative quantities. The current matcher expects one full invoice per order and compares supplier name, GSTIN, item descriptions, quantities, unit prices and amounts. A reviewer can correct the PO number. New deliveries refresh pending exceptions without approving them. Corrections to historical orders, returns and split invoicing need a separate workflow.
* Risk adds weights once per distinct flag and caps at 100. Low is 0–29, medium 30–59 and high 60–100. For example RISK_WEIGHTS={"duplicate":80,"quality":20}. The displayed score uses the current configuration. Vendor ranking averages current invoice scores. These are review priorities. No flag establishes fraud.
* MiniLM compares OCR wording on matching vendor, total and date after exact and fuzzy checks. Cosine similarity of at least 0.88 triggers review. Long inputs truncate at the tokenizer limit. If the model is missing, exact and fuzzy matching continue. Isolation Forest uses up to 500 earlier approved same-vendor amounts after at least 20 observations with four distinct values. Its negative score_samples cutoff is 0.65. Both thresholds need calibration on representative data.
* Processing success excludes queued and processing jobs. Automation divides auto-approvals by successfully processed invoices. Open exposure sums positive pending totals with a positive score. Spend uses approved documents by invoice month. Non-INR amounts are excluded. Unmarked currency assumes INR. Demo batches are explicitly marked at upload and included in the operational display. Use a separate database for demos.
* Use the invoice register controls to search, filter and page records. CSV and Excel export all records. Reviewers see an audit timeline on invoice detail. Historical invoices created before migration can lack optional fields, confidence metrics or demo tags.
* No public upload endpoint, cloud OCR service or payment gateway is required. Malware scanning, document forensic verification, retention enforcement, penetration testing and independent backup recovery validation remain deployment responsibilities.
