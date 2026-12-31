# API

While the app is running, an interactive version of this list is at http://127.0.0.1:8000/api/docs.

Login sets a cookie, and all other requests need it. A request without a login returns `401`, and a request with the wrong role returns `403`.

| Method | Path | Role | What it does |
| --- | --- | --- | --- |
| GET | `/api/health` | Everyone | Shows that the server is running |
| POST | `/api/auth/login` | Everyone | Logs in with an email and password |
| POST | `/api/auth/logout` | Everyone | Logs out |
| GET | `/api/auth/me` | Every user | Returns the current user |
| POST | `/api/invoices` | Uploader | Uploads one PDF, JPG or PNG |
| GET | `/api/invoices` | Uploader | Lists the user's own bills |
| GET | `/api/reviews` | Reviewer | Lists the bills that wait for review |
| GET | `/api/reviews/{id}` | Reviewer | Returns one bill with its fields, items and flags |
| GET | `/api/reviews/{id}/pages/{number}` | Reviewer | Returns a page image |
| PATCH | `/api/reviews/{id}` | Reviewer | Saves corrections and checks the bill again |
| POST | `/api/reviews/{id}/decision` | Reviewer | Approves or rejects the bill |
| GET | `/api/admin/dashboard` | Admin | Returns the dashboard numbers |
| GET | `/api/admin/export.xlsx` | Admin | Downloads the Excel file |
| GET | `/api/admin/users` | Admin | Lists the users |
| POST | `/api/admin/users` | Admin | Adds a user |
| PATCH | `/api/admin/users/{id}` | Admin | Changes a role, password or active status |

Correct a bill:

```json
{ "fields": { "invoice_number": "INV-2041", "total": "11,800.00" } }
```

Decide on a bill. A reason is needed for a rejection, and for an approval while flags are open:

```json
{ "decision": "rejected", "note": "Already paid as INV-2041" }
```


## Purchasing and reporting

| Method | Resource | Access | Details |
| --- | --- | --- | --- |
| GET | `/api/orders` | Accountant or admin | Orders and nested receipts |
| POST | `/api/orders` | Accountant or admin | Unique reference, supplier, GSTIN and lines with description, integer quantity and rate in paise |
| POST | `/api/orders/receipts` | Accountant or admin | Unique reference, order_ref and quantities in original line order |
| GET | `/api/admin/register` | Admin | q, status, page starting at 1, sort newest, oldest, vendor or amount. Ten results per page |
| GET | `/api/admin/export.csv` | Admin | All invoices, summarized with risk and demo markers |

Add `?demo=true` to the upload endpoint for fictional batches. The web client queues files individually. Reviewer detail includes risk, level, actions, threshold and history. PATCH accepts `po_number`, `currency`, `payment_terms` and optional item `tax`. Use GET after a save to reload the timeline. The order reference links the bill to receipts. Duplicate order and receipt references return 409. Invalid quantities and overdelivery return 422.
