"""Tests for reading OpenStreetMap opening hours."""

from datetime import datetime

import pytest

from app.services.opening_hours import is_open, next_change

# 2026-11-30 is a Monday.
MON_NOON = datetime(2026, 11, 30, 12, 0)
MON_3PM = datetime(2026, 11, 30, 15, 0)
SUN_NOON = datetime(2026, 12, 6, 12, 0)
TUE_2AM = datetime(2026, 12, 1, 2, 0)


@pytest.mark.parametrize(
    ("spec", "when", "expected"),
    [
        ("Mo-Fr 08:00-20:00; Sa-Su 10:00-18:00", MON_NOON, True),
        ("Mo-Fr 08:00-20:00; Sa-Su 10:00-18:00", datetime(2026, 11, 30, 21, 0), False),
        ("Mo-Sa 11:30-22:00, Su 13:30-22:00", SUN_NOON, False),
        ("Mo-Th 12:00-14:30,17:30-22:00; Fr,Sa 12:00-23:00", MON_3PM, False),
        ("Mo-Th 12:00-14:30,17:30-22:00; Fr,Sa 12:00-23:00", MON_NOON, True),
        ("Mo-Sa 17:00-04:00", TUE_2AM, True),  # still open from Monday night
        ("Su-Th 11:00-23:00; Fr,Sa 11:00-24:00", MON_NOON, True),
        ("Tu 14:00-23:00+; We-Sa 12:00-23:00+", MON_NOON, False),
        ("Mo-Su 06:00+", MON_NOON, True),
        ("24/7", TUE_2AM, True),
        ("Mo-Fr 09:00-17:00; Mo off", MON_NOON, False),
        ("10:45-22:00", SUN_NOON, True),  # no days means every day
        ("Mo-Fr 06:00-19:00; Sa, Su 07:00-16:00", SUN_NOON, True),
        ("Mo closed, Tu-Th 07:00-18:00", MON_NOON, False),
        ("Mo-Fr 07:00-18:00; Jan 01 off; Dec 25 off", MON_NOON, True),
    ],
)
def test_is_open(spec, when, expected):
    assert is_open(spec, when) is expected


@pytest.mark.parametrize("spec", [None, "", "by appointment", "Mo-Fr sunrise-sunset", "PH off"])
def test_unknown(spec):
    assert is_open(spec, MON_NOON) is None


def test_next_change():
    spec = "Mo-Th 12:00-14:30,17:30-22:00; Fr,Sa 12:00-23:00"
    assert next_change(spec, MON_NOON) == (True, datetime(2026, 11, 30, 14, 30))
    assert next_change(spec, MON_3PM) == (False, datetime(2026, 11, 30, 17, 30))
    # Sunday is not listed: the next opening is Monday noon.
    assert next_change(spec, SUN_NOON) == (False, datetime(2026, 12, 7, 12, 0))
    # Open past midnight: closes at 4 AM.
    assert next_change("Mo-Sa 17:00-04:00", TUE_2AM) == (True, datetime(2026, 12, 1, 4, 0))
    is_open_then, closes = next_change("24/7", MON_NOON)
    assert is_open_then and closes > datetime(2026, 12, 6)
    assert next_change("by appointment", MON_NOON) is None
