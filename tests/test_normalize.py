import pytest

from common.normalize import parse_date, parse_money, parse_quantity, parse_time


@pytest.mark.parametrize("text, expected", [
    ("9.00", 9.0),
    ("RM 4.95", 4.95),
    ("RM.9.00", 9.0),
    ("25,000", 25000.0),
    ("40,000.", 40000.0),
    ("45.000", 45000.0),
    ("Rp. 75.000", 75000.0),
    ("1,234.56", 1234.56),
    ("1.234,56", 1234.56),
    ("12,50", 12.5),
    ("-5.00", -5.0),
    (".50", 0.5),
    ("abc", None),
    (None, None),
])
def test_parse_money(text, expected):
    assert parse_money(text) == expected


@pytest.mark.parametrize("text, dayfirst, expected", [
    ("25/12/2018", True, "2018-12-25"),
    ("03/04/2015", True, "2015-04-03"),
    ("03/04/2015", False, "2015-03-04"),
    ("03/14/2015", True, "2015-03-14"),
    ("12-01-19", True, "2019-01-12"),
    ("2018-12-25", True, "2018-12-25"),
    ("20180304", True, "2018-03-04"),
    ("14-Mar-15", True, "2015-03-14"),
    ("Mar 14, 2015", True, "2015-03-14"),
    ("DATE: 25 DEC 2018 10:22", True, "2018-12-25"),
    ("HC03-7 - 15", True, None),
    ("MAYBANK 12 34", True, None),
    ("25/12/201", True, None),
])
def test_parse_date(text, dayfirst, expected):
    assert parse_date(text, dayfirst) == expected


@pytest.mark.parametrize("text, expected", [
    ("13:05:22", "13:05"),
    ("1:05 PM", "13:05"),
    ("12:30 AM", "00:30"),
    ("10.30 pm", "22:30"),
    ("TOTAL 9.00", None),
    ("25:00", None),
])
def test_parse_time(text, expected):
    assert parse_time(text) == expected


@pytest.mark.parametrize("text, expected", [("1 x", 1.0), ("x2", 2.0), ("3X", 3.0), ("1.00", 1.0), ("0", None)])
def test_parse_quantity(text, expected):
    assert parse_quantity(text) == expected
