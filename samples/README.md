# Sample invoices

All companies, GSTINs and amounts are made up. Upload the vendor history first, because the unusual amount check needs five earlier bills.

| File | Expected result |
| --- | --- |
| `vendor-history/` (5 files) | Approved automatically |
| `01-correct.pdf` | Approved automatically |
| `02-duplicate-photo.jpg` | Possible duplicate of `01-correct.pdf` |
| `03-correct-igst.png` | Approved automatically, with IGST |
| `04-wrong-total.pdf` | Total does not match |
| `05-wrong-gstin.png` | GSTIN is not valid |
| `06-unreadable.jpg` | Not processed, with a request for a clearer photo |
| `07-unusual-amount.png` | Unusual amount for this vendor |

Uploading the same files a second time marks them as duplicates. These results are for the fixed rules. A trained model can be less sure about a field and send more bills to review.

Create the files again with `.venv\Scripts\python ml\make_samples.py`.
