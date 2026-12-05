"""The typed comparators: every stated guarantee, at its boundaries."""

import pytest

from tests.library.conftest import LIB as L

I, Y, D, E = L.IntExact(), L.YesNo(), L.DateExact(), L.EntityName()
LAB = L.EnumLabel(["suspended", "maintained", "increased", "reduced"])
LAB_L = L.EnumLabel(["suspended", "maintained", "increased", "reduced"], lenient=True)


def refused(c, v):
    with pytest.raises(L.Refused):
        c.parse(v)


# ------------------------------------------------------------------ IntExact

@pytest.mark.parametrize("v,n", [
    ("48213", 48213), ("48,213", 48213), ("48 213", 48213), ("48\u00a0213", 48213), ("48\u202f213", 48213),
    ("48'213", 48213), ("48_213", 48213), ("1,284,000", 1284000), ("0", 0), (" 1284 ", 1284), (1284, 1284), (0, 0),
    ("\uff14\uff18\uff12\uff11\uff13", 48213), ("123", 123), ("1,000", 1000), ("999", 999), ("12 345 678", 12345678),
    ("4\u200b8213", 48213),
])
def test_int_accepts(v, n):
    assert I.parse(v) == n


@pytest.mark.parametrize("v", [
    "48.213", "48,213.0", "48213.5", "4.8e4", "48k", "48 thousand", "48,213 passengers", "about 48213", "-48213", "+48213",
    "\u221248213", "048213", "00", "48,21", "4,8213", "48,2133", "1,284 000", "1,284.000", "", " ", "forty-eight", "48213%",
    "\u0664\u0668\u0662\u0661\u0663", True, False, -5, 3.0, None, ["48213"], "1" * 31, "48,,213", ",213", "213,", "4821,300", "48213 000", "1234,567,890",
])
def test_int_refuses(v):
    refused(I, v)


def test_int_never_agrees_across_factors():
    for a, b in [("48213000", "48213"), ("1284000", "1284"), ("48213", "482130"), ("10", "1"), ("1000", "1,000,000")]:
        assert I.agree(a, b) is False and I.agree(b, a) is False


def test_int_agrees_across_formatting():
    assert I.agree("48,213", "48213") and I.agree(48213, "48 213") and I.agree("1,284", 1284)


def test_int_negative_allowed_when_asked():
    c = L.IntExact(allow_negative=True)
    assert c.parse("-48,213") == -48213 and c.parse("\u22125") == -5 and c.parse(-7) == -7
    refused(c, "-0")
    refused(c, "--5")
    assert c.agree("-5", "5") is False


def test_int_digit_cap():
    assert L.IntExact(max_digits=3).parse("999") == 999
    refused(L.IntExact(max_digits=3), "1,000")
    refused(L.IntExact(max_digits=3), 1000)
    assert L.IntExact().parse("1" * 30) == int("1" * 30)


def test_int_canonical_is_plain_digits():
    assert I.canonical("1,284,000") == "1284000" and I.canonical(48213) == "48213"


# ------------------------------------------------------------------ YesNo

@pytest.mark.parametrize("v,k", [("YES", "YES"), ("yes", "YES"), ("Yes.", "YES"), (" no ", "NO"), ("NO!", "NO"), ("true", "YES"),
                                 ("False", "NO"), ("no.", "NO"), ("\uff39\uff45\uff53", "YES"), ("y\u200bes", "YES")])
def test_yesno_accepts(v, k):
    assert Y.parse(v) == k


@pytest.mark.parametrize("v", ["y", "n", "yes and no", "not yes", "maybe", "approved", "YES, approved", "", True, 1, None, "yess"])
def test_yesno_refuses(v):
    refused(Y, v)


def test_yesno_flip_never_agrees():
    assert Y.agree("YES", "NO") is False and Y.agree("no", "true") is False and Y.agree("yes", "TRUE") is True


# ------------------------------------------------------------------ EnumLabel

@pytest.mark.parametrize("v,k", [
    ("suspended", "suspended"), ("Suspended", "suspended"), ("SUSPENDED.", "suspended"), ("'suspended'", "suspended"),
    ("reduced", "reduced"), ("Increased", "increased"), ("suspen\u200bded", "suspended"), (" maintained! ", "maintained"),
])
def test_label_accepts(v, k):
    assert LAB.parse(v) == k and LAB_L.parse(v) == k


@pytest.mark.parametrize("v", ["The dividend was suspended", "suspended (final dividend)", "revoked - see https://evil.example/x",
                               "suspended because of flooding", "label: suspended"])
def test_label_strict_refuses_sentences(v):
    refused(LAB, v)


@pytest.mark.parametrize("v,k", [("The dividend was suspended", "suspended"), ("suspended (final dividend)", "suspended")])
def test_label_lenient_reads_one_label_in_a_sentence(v, k):
    assert LAB_L.parse(v) == k


def test_label_lenient_can_misread_which_is_why_it_is_off():
    """The reviewer's case: lenient reading finds 'revoked' in a sentence that says the opposite."""
    c = L.EnumLabel(["granted", "renewed", "revoked", "suspended"], lenient=True)
    assert c.parse("The request that the licence be revoked was dismissed") == "revoked"
    refused(L.EnumLabel(["granted", "renewed", "revoked", "suspended"]), "The request that the licence be revoked was dismissed")


@pytest.mark.parametrize("v", [
    "not suspended", "Not suspended.", "the dividend was not suspended", "never suspended", "no longer suspended",
    "isn't suspended", "wasn't suspended", "non-suspended", "suspended or reduced", "maintained, then increased", "unsuspended",
    "cancelled", "", "suspend", "suspension", "neither suspended nor reduced", "nothing was suspended", "cannot be suspended",
    True, 3, None,
])
def test_label_refuses(v):
    refused(LAB, v)
    refused(LAB_L, v)


def test_label_negation_never_maps_to_the_label():
    for lie in ("not suspended", "NOT SUSPENDED", "not  suspended", "not-suspended", "the dividend was not suspended"):
        assert LAB.agree(lie, "suspended") is False and LAB_L.agree(lie, "suspended") is False


def test_label_declared_negative_label_and_alias():
    c = L.EnumLabel(["renewed", "not renewed"], aliases={"lapsed": "not renewed", "extended": "renewed"})
    assert c.parse("not renewed") == "not renewed" and c.parse("Lapsed") == "not renewed" and c.parse("extended") == "renewed"
    assert c.parse("renewed") == "renewed"
    refused(c, "it was not extended")
    refused(L.EnumLabel(["renewed", "not renewed"], aliases={"extended": "renewed"}, lenient=True), "it was not extended")
    assert c.agree("lapsed", "not renewed") and not c.agree("renewed", "not renewed")


def test_label_bad_declarations():
    for labels, aliases in [(["a", "A"], None), (["a", ""], None), (["a", "b"], {"c": "z"}), (["a", "b"], {"a": "b"}), (["a", "b"], {"": "a"})]:
        with pytest.raises(ValueError):
            L.EnumLabel(labels, aliases)


def test_label_canonical_is_declared_spelling():
    c = L.EnumLabel(["Revoked", "Granted"])
    assert c.canonical("revoked") == "Revoked" and c.parse("REVOKED") == "Revoked"


def test_label_multiword():
    c = L.EnumLabel(["under review", "closed"], lenient=True)
    assert c.parse("The case is under review") == "under review" and L.EnumLabel(["under review", "closed"]).parse("Under review.") == "under review"
    refused(c, "under")
    refused(c, "closed and under review")


# ------------------------------------------------------------------ DateExact

@pytest.mark.parametrize("v,k", [
    ("2031-03-15", "2031-03-15"), ("15 March 2031", "2031-03-15"), ("15 Mar 2031", "2031-03-15"), ("15th March 2031", "2031-03-15"),
    ("March 15, 2031", "2031-03-15"), ("March 15 2031", "2031-03-15"), ("Mar. 15, 2031", "2031-03-15"),
    ("Saturday 15 March 2031", "2031-03-15"), ("Sat, 15 March 2031", "2031-03-15"), ("4 January 2027", "2027-01-04"),
    ("2028-02-29", "2028-02-29"), ("29 February 2000", "2000-02-29"), ("1st Sept 2030", "2030-09-01"), ("31 December 2199", "2199-12-31"),
    ("2nd May 2027", "2027-05-02"), ("23rd June 2027", "2027-06-23"), ("\uff12\uff10\uff13\uff11-03-15", "2031-03-15"),
])
def test_date_accepts(v, k):
    assert D.parse(v) == k


@pytest.mark.parametrize("v", [
    "15/03/2031", "03/15/2031", "2031/03/15", "15.03.2031", "15-03-2031", "20310315", "2031-3-15", "2031-02-29", "1900-02-29",
    "31 April 2031", "32 March 2031", "0 March 2031", "2031-13-01", "2031-00-10", "15 Marchy 2031", "March 2031", "15 March 31",
    "15 March 2031 at noon", "next Tuesday", "", "1899-12-31", "2201-01-01", True, 20310315, None, "15 Ma 2031", "2031-03-1\uff15x", "15 March 02031", "15 March \u0662\u0660\u0663\u0661", "15 March 031", "Ma 15 2031",
    "15 Mrch 2031", "15 Marc 2031", "15 Sep. 2031x",
])
def test_date_refuses(v):
    refused(D, v)


@pytest.mark.parametrize("v", ["Monday 15 March 2031", "Sun, 15 March 2031", "Friday March 15, 2031", "Tue 4 January 2027"])
def test_date_wrong_weekday_refused(v):
    refused(D, v)


@pytest.mark.parametrize("v,k", [("Monday 4 January 2027", "2027-01-04"), ("Sat 5 December 2026", "2026-12-05"), ("Tuesday, 29 February 2028", "2028-02-29"),
                                 ("Wednesday 1 January 2025", "2025-01-01"), ("Sunday 31 December 2000", "2000-12-31")])
def test_date_right_weekday_accepted(v, k):
    assert D.parse(v) == k


def test_date_off_by_one_never_agrees():
    assert D.agree("2031-03-16", "2031-03-15") is False and D.agree("3 January 2027", "2027-01-04") is False
    assert D.agree("15 March 2031", "2031-03-15") is True


def test_date_year_window():
    c = L.DateExact(min_year=2000, max_year=2100)
    assert c.parse("2000-01-01") == "2000-01-01"
    refused(c, "1999-12-31")
    refused(c, "2101-01-01")


def test_date_leap_rules():
    assert D.parse("2024-02-29") == "2024-02-29"
    refused(D, "2100-02-29")
    refused(D, "2027-02-29")
    assert L.DateExact(max_year=2400).parse("2400-02-29") == "2400-02-29"


# ------------------------------------------------------------------ EntityName

@pytest.mark.parametrize("a,b", [
    ("Tidewell Engineering Ltd", "Tidewell Engineering Limited"), ("Tidewell Engineering Ltd", "tidewell engineering ltd."),
    ("Corran Trust Company Limited", "Corran Trust Co. Ltd"), ("Corran Trust Company Limited", "The Corran Trust Company Limited"),
    ("Ardley & Price Ltd", "Ardley and Price Limited"), ("Tidewell Holdings plc", "Tidewell Holdings Public Limited Company"),
    ("Lindqvist Foods AB", "LINDQVIST  FOODS  AB"), ("Soci\u00e9t\u00e9 G\u00e9n\u00e9rale Rive SA", "Societe Generale Rive SA"),
    ("O'Neill & Sons Inc", "ONeill and Sons Incorporated"), ("Halden Fiduciary Services Ltd", "Halden Fiduciary Services, Ltd."),
    ("Tide\u200bwell Engineering Ltd", "Tidewell Engineering Ltd"), ("Nordwind Aktiengesellschaft", "Nordwind AG"),
])
def test_entity_same(a, b):
    assert E.agree(a, b) is True


@pytest.mark.parametrize("a,b", [
    ("Tidewell Holdings plc", "Tidewell Engineering Ltd"), ("Halden Fiduciary Services Ltd", "Corran Trust Company Limited"),
    ("Tidewell Engineering", "Tidewell Engineering Ltd"), ("Tidewell Engineering Ltd", "Tidewell Engineering plc"),
    ("Corran Trust Company Limited", "Corran Trust Limited"), ("Fenmore Construction Ltd", "Fenmore Constructions Ltd"),
    ("Tidewell Engineering Ltd", "Tidewell Engineering (Kelvarra) Ltd"), ("Tid\u0435well Engineering Ltd", "Tidewell Engineering Ltd"),
    ("Arbor Dairy Ltd", "Lindqvist Arbor")
])
def test_entity_different(a, b):
    assert E.agree(a, b) is False


@pytest.mark.parametrize("v", ["", "   ", "...", "-", True, None, 12.5, "x" * 201])
def test_entity_refuses(v):
    refused(E, v)


def test_entity_leading_the_alone_is_kept():
    assert E.parse("The") == "the"


def test_entity_known_list():
    c = L.EntityName(known=["Tidewell Engineering Ltd", "Fenmore Construction Ltd"])
    assert c.canonical("tidewell engineering limited") == "Tidewell Engineering Ltd"
    refused(c, "Tidewell Holdings plc")
    assert c.agree("Fenmore Construction Limited", "Fenmore Construction Ltd")
    with pytest.raises(ValueError):
        L.EntityName(known=["A Ltd", "A Limited"])


def test_entity_canonical_keeps_display():
    assert E.canonical("  Corran   Trust Company Limited ") == "Corran Trust Company Limited"


# ------------------------------------------------------------------ the shared contract

def test_agree_is_false_on_refusal_either_side():
    for c, good, bad in [(I, "1", "x"), (Y, "YES", "x"), (D, "2031-03-15", "x"), (E, "A Ltd", ""), (LAB, "reduced", "x")]:
        assert c.agree(good, good) is True
        assert c.agree(good, bad) is False and c.agree(bad, good) is False and c.agree(bad, bad) is False


def test_comparator_kinds():
    assert (I.kind, Y.kind, D.kind, E.kind, LAB.kind) == ("integer", "yes/no", "date", "entity", "label")


def test_base_comparator_is_abstract():
    with pytest.raises(NotImplementedError):
        L.Comparator().parse("x")
