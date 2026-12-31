# Architecture

## From upload to decision

```mermaid
sequenceDiagram
    actor U as Uploader
    participant A as API
    participant D as SQLite or PostgreSQL
    participant W as Worker
    actor R as Reviewer
    U->>A: Upload a bill
    A->>A: Check the role, file type and size
    A->>D: Save the bill as queued
    A-->>U: Accepted
    W->>D: Take the oldest queued bill
    W->>W: Clean, read, extract and check
    alt No flags
        W->>D: Approved automatically
    else One or more flags
        W->>D: Needs review, with the reasons
        R->>A: Open the bill
        R->>A: Correct the values
        A->>D: Save the corrections and check again
        R->>A: Approve or reject
        A->>D: Save the decision
    end
```

## Status of a bill

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> processing
    processing --> auto_approved: no flags
    processing --> needs_review: flags
    processing --> failed: not readable
    needs_review --> approved
    needs_review --> rejected
```

## Database

```mermaid
erDiagram
    users ||--o{ invoices : uploads
    vendors ||--o{ invoices : sends
    invoices ||--o{ extracted_fields : has
    invoices ||--o{ line_items : has
    invoices ||--o{ flags : has
    invoices ||--o{ corrections : has
    users ||--o{ corrections : makes
    invoices ||--o{ audit_log : records
```

| Table | Content |
| --- | --- |
| `users` | Email, password hash, role and active status |
| `vendors` | Name and GSTIN. A valid GSTIN identifies the vendor |
| `invoices` | File, status, main values and decision |
| `extracted_fields` | Value, confidence, source and position of each field |
| `line_items` | Description, quantity, rate and amount |
| `flags` | Type and reason of each problem |
| `corrections` | Old and new value, for later training |
| `audit_log` | Who did what, and when |
| purchase_orders | Supplier identity and ordered lines in JSON |
| receipts | Per-line quantities for each delivery |
| benchmarks | Two labeled synthetic reports loaded independently from live transactions |
| schema_versions | Forward migration ledger |

The purchasing router refreshes linked pending invoices in the same transaction as each receipt. Risk flags are persisted, while scores apply current weights on read. The optional semantic encoder and Isolation Forest load on demand. The dashboard queries SQL records, including benchmark summaries imported from the two versioned reports at startup.

Amounts are stored in paise as whole numbers, so sums are exact.

## Design decisions

| Decision | Reason |
| --- | --- |
| The rules decide, not the model | Everyone can check why a bill was flagged |
| Low confidence goes to a person | An uncertain value must not be approved silently |
| RapidOCR instead of the PaddlePaddle package | It runs the PaddleOCR models with less memory, and it does not conflict with PyTorch |
| One worker with SQLite or PostgreSQL | Serial OCR bounds memory. Recovery assumes one process. |
| The rules stay as a fallback | The app works without a model, and when a model cannot be loaded |

## Security

- Passwords are stored as bcrypt hashes.
- The login token is in an httpOnly, SameSite=Strict cookie, so page scripts cannot read it.
- The role is read from the database for every request. A changed role or a disabled account takes effect at once.
- A new password ends the older logins of that user.
- The server checks the content of a file, not only its name, and saves it under a new random name.
- Reviewers cannot decide on a bill that they uploaded themselves.
- Uploads are never served directly. Only reviewers can open page images.
