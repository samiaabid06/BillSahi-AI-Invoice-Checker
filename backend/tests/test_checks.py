from app.services.extraction import Item


def types(invoice):
    return sorted({f.type for f in invoice.flags})


def test_correct_bill_is_approved_automatically(add_bill):
    bill = add_bill()
    assert (bill.status, types(bill)) == ("auto_approved", [])


def test_igst_between_states(add_bill):
    assert add_bill(buyer_gstin="09AAAZA0001A1ZL"[:14] + _check("09AAAZA0001A1Z"), cgst=None, sgst=None, igst="1,800.00").status == "auto_approved"


def _check(first14):
    from app.services.formats import gstin_check_char
    return gstin_check_char(first14)


def test_wrong_total(add_bill):
    bill = add_bill(total="12,800.00")
    assert types(bill) == ["total_mismatch"]
    assert bill.flags[0].reason == "Taxable value + tax is ₹11,800, but the bill total is ₹12,800."


def test_small_rounding_is_allowed(add_bill):
    assert add_bill(total="11,801.00").status == "auto_approved"
    assert add_bill(invoice_number="INV-2", total="11,801.01").status == "needs_review"


def test_wrong_items(add_bill):
    assert types(add_bill(items=[Item("Laptop stand", 10, 60000, 600000)])) == ["item_mismatch"]
    assert "10 × ₹600 is ₹6,000" in add_bill(items=[Item("Laptop stand", 10, 60000, 1000000)], invoice_number="INV-3").flags[0].reason


def test_unequal_cgst_and_sgst(add_bill):
    assert types(add_bill(cgst="1,000.00", sgst="800.00")) == ["gst_split"]


def test_igst_inside_one_state(add_bill):
    assert types(add_bill(cgst=None, sgst=None, igst="1,800.00")) == ["gst_split"]


def test_invalid_gstin(add_bill):
    assert types(add_bill(vendor_gstin="27UDMZV1951J1ZW")) == ["gstin_invalid"]


def test_missing_and_low_confidence(add_bill):
    assert "missing_field" in types(add_bill(invoice_number=None))
    assert types(add_bill(confidence=0.79, invoice_number="INV-9")) == ["low_confidence"]


def test_future_date(add_bill):
    assert types(add_bill(invoice_date="2999-01-01")) == ["date_check"]


def test_duplicate_number_even_with_ocr_mix_up(add_bill):
    add_bill(invoice_number="INV-101")
    second = add_bill(invoice_number="INV-1O1", text="another photo")
    assert types(second) == ["duplicate"]
    assert "approved automatically" in second.flags[0].reason


def test_duplicate_file(add_bill):
    add_bill(sha="abc")
    assert "exact file" in add_bill(sha="abc", invoice_number="INV-2").flags[0].reason


def test_similar_text_with_a_new_number(add_bill):
    text = "Lotus Paper Mart INV 10 Nov 2026 Laptop stand 6,000 USB-C cable 4,000 Total 11,800"
    add_bill(text=text)
    assert types(add_bill(text=text, invoice_number="INV-77")) == ["duplicate"]


def test_same_bill_every_month_is_not_a_duplicate(add_bill):
    add_bill()
    assert add_bill(invoice_number="INV-2", invoice_date="2026-10-10").status == "auto_approved"


def test_same_number_from_another_vendor_is_not_a_duplicate(add_bill):
    add_bill()
    assert add_bill(vendor_name="Kaveri Packaging", vendor_gstin="27AAAZA0001A1Z" + _check("27AAAZA0001A1Z")).status == "auto_approved"


def test_unusual_amount_needs_enough_history(add_bill):
    big = dict(items=[Item("Laptop stand", 100, 60000, 6000000), Item("USB-C cable", 200, 20000, 4000000)], taxable_amount="1,00,000.00",
               cgst="9,000.00", sgst="9,000.00", total="1,18,000.00")
    for n in range(4):
        add_bill(invoice_number=f"INV-{n}", invoice_date=f"2026-0{n + 1}-10")
    assert add_bill(invoice_number="INV-50", **big).status == "auto_approved"  # Only 4 earlier bills.
    for n in range(5, 15):
        add_bill(invoice_number=f"INV-{n}", invoice_date=f"2026-05-{n + 5}")
    bigger = dict(items=[Item("Laptop stand", 1000, 60000, 60000000)], taxable_amount="6,00,000.00", cgst="54,000.00", sgst="54,000.00", total="7,08,000.00")
    assert types(add_bill(invoice_number="INV-51", **bigger)) == ["unusual_amount"]
