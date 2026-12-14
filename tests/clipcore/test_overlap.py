"""Duplicate classification: byte-identical, identical source cut, substantially overlapping, alternative headline, distinct."""
from clipcore import overlap as O

A = {"sha": "a", "start": 1000.0, "end": 1035.0, "headline": "From $99 a month to $6M a year"}


def test_byte_identical_wins():
    assert O.classify(A, {**A, "headline": "x"}) == "byte_identical"


def test_same_cut_other_bytes_same_headline_is_identical_cut():
    assert O.classify(A, {**A, "sha": "b", "start": 1000.4, "end": 1034.8}) == "identical_cut"


def test_same_cut_other_headline_is_alternative_headline():
    assert O.classify(A, {**A, "sha": "b", "headline": "What are they getting for 6M a year?"}) == "alternative_headline"


def test_mostly_overlapping_moment_is_substantial_overlap():
    b = {"sha": "c", "start": 1009.0, "end": 1063.0, "headline": "other"}   # 26 of A's 35 s are inside b
    assert O.classify(A, b) == "substantial_overlap"


def test_small_overlap_is_distinct_and_disjoint_is_distinct():
    assert O.classify(A, {"sha": "d", "start": 1030.0, "end": 1080.0, "headline": "z"}) == "distinct"
    assert O.classify(A, {"sha": "e", "start": 2000.0, "end": 2040.0, "headline": "z"}) == "distinct"


def test_report_counts_distinct_new_moments_only():
    new = [{**A, "id": "n1"}, {"sha": "q", "start": 3000.0, "end": 3040.0, "headline": "new", "id": "n2"}]
    prior = [{**A, "sha": "p", "label": "bench Clip 02"}]
    r = O.report(new, prior)
    assert r["distinct_new"] == 1 and r["items"][0]["class"] == "identical_cut" and r["items"][1]["class"] == "distinct"
