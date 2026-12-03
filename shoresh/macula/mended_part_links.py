"""Carry Salkinson's Greek -> Hebrew part links (hebrew-nt-part-links, eflomal wp1 runs on hebrew-nt-analysis keys) onto the
mended word table of hebrew-nt-source (2026-12-02), through its id_map.tsv. No link is made or judged again: an old part's
links go to every new part its id maps to (`same`, `same_letters`: one; `moved`, `split`: each of its new parts; `merged`:
the parts merged share the new one, and links that then repeat are kept once, with the larger `runs` and `both`). A link
to a whole word (`part` -1) is kept as it is: the mended table keeps every word and its id.
`hebrew_class` is the new part's class. heb_mod and the inputs are copied as they are.

    cd shoresh && .venv/bin/python -m macula.mended_part_links --links DIR --source DIR --out DIR

--links is a hebrew-nt-part-links folder (<edition>/part_links.parquet), --source a hebrew-nt-source release folder
(heb_scg/id_map.tsv, heb_scg/words.parquet, heb_scg/parts.parquet). Writes OUT/heb_scg/part_links.parquet and build.json, and
copies OUT/heb_mod and OUT/inputs from --links.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import shutil
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from macula.build_text_ids import wid


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--links", type=Path, required=True)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.out.exists():
        raise SystemExit(f"{a.out} exists")
    src = a.source / "heb_scg"
    idmap = {r["old_id"]: (r["new_ids"].split(), r["change"])
             for r in csv.DictReader(open(src / "id_map.tsv", encoding="utf-8"), delimiter="\t")}
    words = {w["id"]: (w["book"], w["chapter"], w["verse"], w["position"])
             for w in pq.read_table(src / "words.parquet", columns=["id", "book", "chapter", "verse", "position"]).to_pylist()}
    new = {}                                                   # new part id -> (key, class)
    for p in pq.read_table(src / "parts.parquet", columns=["part_id", "level", "word_id", "n", "class"]).to_pylist():
        if p["level"] == 1:
            new[p["part_id"]] = (words[p["word_id"]] + (p["n"] - 1,), p["class"])

    links = pq.read_table(a.links / "heb_scg" / "part_links.parquet")
    cols = links.column_names
    out: dict[tuple, dict] = {}
    n = collections.Counter()
    word_keys = set(words.values())
    for r in links.to_pylist():
        if r["part"] == -1:                                    # a link to the whole word (part -1): word ids do not change
            if (r["book"], r["chapter"], r["verse"], r["i"]) not in word_keys:
                raise SystemExit(f"a word link on a word the mended table lacks: {r}")
            n["links on a whole word (kept)"] += 1
            out[(r["book"], r["chapter"], r["verse"], r["i"], -1, r["greek_id"], r["greek_n"])] = dict(r)
            continue
        old = wid("scg", r["book"], r["chapter"], r["verse"], r["i"]) + str(r["part"] + 1)
        if old not in idmap:
            n["old part not in the map"] += 1
            continue
        ids, change = idmap[old]
        n[f"links on a {change} part"] += 1
        for nid in ids:
            (b, c, v, i, part), cls = new[nid]
            row = dict(r, book=b, chapter=c, verse=v, i=i, part=part, hebrew_class=cls)
            k = (b, c, v, i, part, r["greek_id"], r["greek_n"])
            if k in out:
                n["repeated after the map (kept once)"] += 1
                out[k]["runs"] = max(out[k]["runs"], r["runs"])
                out[k]["both"] = max(out[k]["both"], r["both"])
                out[k]["in_word_link"] = out[k]["in_word_link"] or r["in_word_link"]
            else:
                out[k] = row
    rows = sorted(out.values(), key=lambda r: (r["book"], r["chapter"], r["verse"], r["i"], r["part"], r["greek_id"], r["greek_n"]))
    (a.out / "heb_scg").mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=links.schema), a.out / "heb_scg" / "part_links.parquet")
    for d in ("heb_mod", "inputs"):
        if (a.links / d).exists():
            shutil.copytree(a.links / d, a.out / d)
    build = {"from": {"links": str(a.links), "links_sha256": sha(a.links / "heb_scg" / "part_links.parquet"),
                      "id_map": str(src / "id_map.tsv"), "id_map_sha256": sha(src / "id_map.tsv")},
             "links_before": links.num_rows, "links_after": len(rows), "counts": dict(n), "columns": cols}
    (a.out / "heb_scg" / "build.json").write_text(json.dumps(build, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(build["counts"], ensure_ascii=False), build["links_before"], "->", build["links_after"])


if __name__ == "__main__":
    main()
