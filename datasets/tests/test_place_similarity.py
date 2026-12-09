"""Place comparison and the list of New Testament parallels (query services, first step).
  alim/.venv/bin/python -m pytest datasets/tests/test_place_similarity.py -q"""
import collections
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macula import nt_parallels as N, place_similarity as S  # noqa: E402


def test_equal_scores_share_a_rank():
    assert S.ranks(np.array([0.5, 0.9, 0.5, 0.1])).tolist() == [1.5, 0.0, 1.5, 3.0]


def test_closed_chapters_count_by_hebrew_and_greek_number(tmp_path):
    f = tmp_path / "closed.tsv"
    f.write_text("book\tchapter\nACT\t1\nMRK\tall\n")
    shut = S.closed(f)
    assert S.is_closed({"ref": "MRK 7:1"}, ["MRK 7:1"], shut) and S.is_closed({"ref": "ACT 2:1"}, ["ACT 1:26"], shut)
    assert not S.is_closed({"ref": "ACT 11:1"}, ["ACT 11:1"], shut)


def test_overlap_is_one_for_the_same_place_and_zero_without_shared_values():
    P = [{"class": "noun", "keys": x, "words": set()} for x in ({("a", "1"), ("b", "2")}, {("a", "1")}, {("c", "3")})]
    sc = S.Scorer.__new__(S.Scorer)
    sc.n = collections.Counter(noun=10)
    sc.df = {g: {"noun": collections.Counter(x for p in P for x in p[g])} for g in ("keys", "words")}
    m = sc.overlap(P, P, "keys", "noun")
    assert np.allclose(np.diag(m), 1) and m[0, 2] == 0 and 0 < m[0, 1] < 1
    assert not sc.overlap(P, P, "words", "noun").any()


@pytest.mark.skipif(not N.SRC.exists(), reason="local data")
def test_known_parallels_are_left_out_both_ways():
    verses, _, M, _ = N.build()
    at, every = {v: i for i, v in enumerate(verses)}, np.logical_or.reduce(list(M.values()))
    assert (every == every.T).all() and not every.diagonal().any()
    for a, b in (("MAT 3:12", "LUK 3:17"), ("JHN 6:10", "MRK 6:39"), ("EPH 6:21", "COL 4:7"), ("ACT 9:4", "ACT 26:14")):
        assert every[at[a], at[b]], (a, b)
