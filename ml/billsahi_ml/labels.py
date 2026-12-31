"""The one list of fields that every dataset is mapped to. The names match the web app."""
from app.services.extraction import FIELD_NAMES

FIELDS = [name.upper() for name in FIELD_NAMES]
LABELS = ["O"] + [f"{prefix}-{name}" for name in FIELDS for prefix in ("B", "I")]
LABEL_ID = {label: i for i, label in enumerate(LABELS)}
IGNORE = "?"  # A word that is not used in training, because its label is unclear.

# The fields that each dataset really labels. Everything else is unknown, not "O".
KNOWN = {
    "fatura": {"VENDOR_NAME", "INVOICE_NUMBER", "INVOICE_DATE", "TAXABLE_AMOUNT", "TOTAL"},
    "sroie": {"VENDOR_NAME", "INVOICE_DATE", "TOTAL"},
    "cord": {"TOTAL"},
    "midd": {"VENDOR_NAME", "VENDOR_GSTIN", "BUYER_NAME", "BUYER_GSTIN", "INVOICE_NUMBER", "INVOICE_DATE", "TOTAL"},
    "gst": set(FIELDS),
}


def allowed_labels(source: str, label: str) -> list[int]:
    """The labels that may be correct for a word.

    A word marked "O" in a dataset that does not label CGST could still be CGST. The training loss
    accepts every label that is possible, so the model is never taught that such a word is "O".
    """
    if label != "O":
        return [LABEL_ID[label]]
    unknown = [LABEL_ID[f"{p}-{name}"] for name in FIELDS if name not in KNOWN[source] for p in ("B", "I")]
    return [0] + unknown
