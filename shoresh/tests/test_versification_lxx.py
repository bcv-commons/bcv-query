"""The lxx versification scheme: the rows written by hand for Daniel and Nehemiah (2026-11-22), checked against Brenton; the chapters mended on 2026-12-08.
  python -m pytest shoresh/tests/test_versification_lxx.py -q   (or run the file: python shoresh/tests/test_versification_lxx.py)"""
import collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LXX = ROOT / "resources" / "versification" / "schemes" / "lxx.tsv"
ENG = ROOT / "shoresh" / "versification" / "data" / "vrs" / "eng.vrs"


def rows():
    out = []
    for ln in LXX.read_text(encoding="utf-8").splitlines():
        if ln.startswith("#") or ln.startswith("source_ref"):
            continue
        out.append(ln.split("\t"))
    return out


def kjv_shape():
    shape = {}
    for ln in ENG.read_text(encoding="utf-8").splitlines():
        p = ln.split()
        if p and not ln.startswith("#") and len(p) > 1 and ":" in p[1]:
            shape[p[0]] = {int(t.split(":")[0]): int(t.split(":")[1]) for t in p[1:]}
    return shape


def test_daniel_and_nehemiah_rows():
    m = {s: d for s, d, _ in rows()}
    assert m["DAN 3:91"] == "DAN 3:24" and m["DAN 3:97"] == "DAN 3:30"
    assert m["DAN 6:1"] == "DAN 5:31" and m["DAN 6:2"] == "DAN 6:1" and m["DAN 6:29"] == "DAN 6:28"
    assert m["NEH 10:1"] == "NEH 9:38" and m["NEH 10:40"] == "NEH 10:39"
    assert "DAN 3:24" not in m and "DAN 4:4" not in m and "DAN 5:30" not in m   # the Song has no row; ch. 4-5 as KJV
    assert not any(s.startswith("EST ") for s in m)                              # Esther left out on purpose


def test_daniel_nehemiah_one_to_one_onto_kjv():
    shape = kjv_shape()
    for book in ("DAN", "NEH"):
        rr = [(s, d) for s, d, _ in rows() if s.startswith(book + " ")]
        assert len({s for s, _ in rr}) == len(rr)                                 # one target per source verse
        targets = collections.Counter(d for _, d in rr)
        assert max(targets.values()) == 1                                         # read in reverse, unambiguous
        for _, d in rr:
            c, v = map(int, d.split(" ")[1].split(":"))
            assert 1 <= v <= shape[book][c]                                       # a real KJV verse


def test_one_target_per_verse():
    rr = rows()
    assert len({r[0] for r in rr}) == len(rr)


def test_chapters_numbered_as_the_hebrew():
    m = {s: d for s, d, _ in rows()}
    assert m["DEU 13:1"] == "DEU 12:32" and m["DEU 23:1"] == "DEU 22:30" and m["DEU 28:69"] == "DEU 29:1" and m["DEU 29:3"] == "DEU 29:4"
    assert m["LEV 5:20"] == "LEV 6:1" and m["LEV 6:1"] == "LEV 6:8" and m["NUM 17:1"] == "NUM 16:36" and m["EXO 7:26"] == "EXO 8:1"
    assert m["JOB 40:25"] == "JOB 41:1" and m["JOB 41:1"] == "JOB 41:9"
    assert m["GEN 32:1"] == "GEN 31:55" and m["GEN 32:2"] == "GEN 32:1" and m["EXO 21:37"] == "EXO 22:1" and m["EXO 22:1"] == "EXO 22:2" and m["PSA 12:6"] == "PSA 13:6"
    assert "JER 32:2" not in m and "JER 25:35" not in m and "1KI 3:1" not in m and m["JER 32:16"] == "JER 25:16" and m["JER 25:15"] == "JER 49:35" and m["JER 32:13"] == "JER 25:13"
    assert m["EXO 21:16"] == "EXO 21:17" and m["EXO 21:17"] == "EXO 21:16" and "GEN 37:1" not in m and "JOB 39:31" not in m
    assert m["JER 29:7"] == "JER 47:7" and "JER 29:8" not in m and m["JER 30:1"] == "JER 49:7" and m["JER 30:33"] == "JER 49:27" and m["JER 32:15"] == "JER 25:15"
    assert not any(s.startswith(("EXO 25:", "EXO 28:", "EXO 35:", "EXO 40:", "NUM 13:", "HOS 6:", "HAG 2:", "ZEC 3:", "LEV 7:", "DEU 14:", "DEU 24:", "NUM 6:")) for s in m)      # as KJV
    assert m["DEU 23:25"] == "DEU 23:25" and m["DEU 23:26"] == "DEU 23:24" and m["1SA 21:1"] == "1SA 20:42" and "ZEP 3:1" not in m
    assert (m["MAL 3:22"], m["MAL 3:23"], m["MAL 3:24"]) == ("MAL 4:5", "MAL 4:6", "MAL 4:4")


def test_the_store_has_its_own_numbers():
    import sys
    sys.path.insert(0, str(ROOT / "shoresh"))
    from lxx.glaux_numbering import standard
    assert standard("2SA", 19, 5) == ("2SA", 19, 5) and standard("GEN", 43, 1) == ("GEN", 43, 2) and standard("GEN", 32, 9) == ("GEN", 32, 9) and standard("NUM", 13, 2) == ("NUM", 13, 1) and standard("JER", 25, 14) == ("JER", 49, 35)
    assert standard("JER", 32, 1) == ("JER", 25, 15) and standard("JER", 30, 16) == ("JER", 49, 27) and standard("EXO", 35, 16) == ("EXO", 35, 14)
    assert standard("GEN", 1, 1) is None and standard("ISA", 9, 15) is None


def test_store_refs():
    from lxx.glaux_numbering import store_refs
    one = lambda kjv, lxx: store_refs([kjv])
    assert one(("GEN", 1, 1), ("GEN", 1, 1)) == [("GEN", 1, 1)] and one(("PSA", 23, 1), ("PSA", 22, 1)) == [("PSA", 22, 1)]      # the standard numbering holds
    assert one(("2SA", 19, 5), ("2SA", 19, 6)) == [("2SA", 19, 5)] and one(("2SA", 18, 33), ("2SA", 19, 1)) == [("2SA", 18, 33)]   # numbered as KJV
    assert one(("GEN", 31, 55), ("GEN", 32, 1)) == [("GEN", 31, 55)] and one(("JER", 25, 15), ("JER", 32, 15)) == [("JER", 32, 1)]
    assert one(("NUM", 27, 4), ("NUM", 27, 4)) == [("NUM", 27, 3)] and one(("AMO", 6, 10), ("AMO", 6, 10)) == [("AMO", 6, 10), ("AMO", 6, 11)]
    assert store_refs([("DEU", 29, 2)]) == [("DEU", 29, 1)] and store_refs([("MAL", 4, 5)]) == [("MAL", 4, 4)]
    assert store_refs([("1SA", 20, 42)]) == [("1SA", 20, 42), ("1SA", 21, 1)] and store_refs([("ZEP", 2, 15)]) == [("ZEP", 2, 15)] and store_refs([("DEU", 23, 24)]) == [("DEU", 23, 26)]
    assert one(("EXO", 36, 20), ("EXO", 36, 20)) == []                      # not in the Greek text: no words rather than another verse's


if __name__ == "__main__":
    test_daniel_and_nehemiah_rows()
    test_daniel_nehemiah_one_to_one_onto_kjv()
    test_one_target_per_verse()
    test_chapters_numbered_as_the_hebrew()
    test_the_store_has_its_own_numbers()
    test_store_refs()
    print("ok")
