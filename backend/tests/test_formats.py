from datetime import date

import pytest

from app.services.formats import clean_gstin, format_amount, gstin_problem, number_key, parse_amount, parse_date


@pytest.mark.parametrize("text, paise", [
    ("₹1,84,000.50", 18400050), ("Rs. 11,800", 1180000), ("900.00", 90000), ("12.5", 1250), ("0.00", 0), ("1,250/-", 125000), ("(500.00)", -50000),
    ("1.84.000,50", 18400050), ("9%", None), ("INV-20", None), ("", None), (None, None)])
def test_amounts(text, paise):
    assert parse_amount(text) == paise


def test_indian_digit_groups():
    assert [format_amount(x) for x in (18400050, 1234567800, 5, -99900)] == ["1,84,000.50", "1,23,45,678.00", "0.05", "-999.00"]


@pytest.mark.parametrize("text", ["10/12/2026", "10-12-26", "10 Dec 2026", "10-Dec-26", "10th December 2026", "Dec 10, 2026", "2026-12-10", "Dated: 10.12.2026"])
def test_dates_are_day_first(text):
    assert parse_date(text) == date(2026, 12, 10)


def test_impossible_date():
    assert parse_date("31/02/2026") is None


def test_gstin():
    assert gstin_problem("27UDMZV1950J1ZW") is None
    assert "check character" in gstin_problem("27UDMZV1951J1ZW")
    assert "15" in gstin_problem("27UDMZV1950J1Z")
    assert clean_gstin("27 UDMZV 195O J1ZW") == "27UDMZV1950J1ZW"  # The letter O was read in place of a zero.


def test_similar_invoice_numbers():
    assert number_key("INV-1O1") == number_key("inv 101")
    assert number_key("INV-101") != number_key("INV-102")
