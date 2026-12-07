"""Part ids of an earlier hebrew-nt-source release on a new one, level 1 and level 2 (lexeme-aligner's request of 2026-12-07). Used by release_hebrew_nt_source.

write(old parts, new parts, path) -> counts. One row per old part id: old_id, new_ids (space-separated), change, old_text, new_text, level, old_id_now.
Parts are compared by the letters they cover in the word (points follow their letter); a level-1 id is compared with level-1 parts, a level-2 id with level-2.
change      same          one new part, the same letters, text and id
            same_letters  the same letters and id, a point moved
            renumbered    the same letters under another id
            split         several new parts, together exactly its letters
            merged        one new part that covers it and other whole old parts
            moved         the boundaries differ otherwise
            gone          no new part (an unwritten article no longer there)
old_id_now  what the OLD id names in the new release: same (the same letters), other (the id exists and names other letters: do not carry by id), none (no such id)
Only a row whose old_id_now is `same` may be carried by its id alone.
"""
from __future__ import annotations

import collections

KEYS = ("old_id", "new_ids", "change", "old_text", "new_text", "level", "old_id_now")


def n_letters(t):
    return sum("א" <= c <= "ת" for c in t)


def spans(parts, level):
    """{word_id: [(part_id, start, end, text)]} in reading order, letters counted from the word's start"""
    words = collections.defaultdict(list)
    for p in parts:
        if p["level"] == level:
            words[p["word_id"]].append(p)
    out = {}
    for w, ps in words.items():
        at, rows = 0, []
        for p in sorted(ps, key=lambda p: (p["parent_id"], p["n"])):
            e = at + n_letters(p["text"])
            rows.append((p["part_id"], at, e, p["text"]))
            at = e
        out[w] = rows
    return out


def rows(old_parts, new_parts):
    for level in (1, 2):
        old, new = spans(old_parts, level), spans(new_parts, level)
        for w in sorted(old):
            o, n = old[w], new.get(w, [])
            by_id = {q[0]: q for q in n}
            bounds = {x for p in o for x in p[1:3]}
            empty_new = [q for q in n if q[1] == q[2]]
            for pid, s, e, text in o:
                if s == e:                                                   # an unwritten article: the one at the same place, if there is one
                    hit = [q for q in empty_new if q[1] == s]
                    if hit and any(q[0] == pid for q in hit):
                        hit = [by_id[pid]]
                    hit = hit[:1]
                else:
                    hit = [q for q in n if q[1] < q[2] and q[1] < e and s < q[2]]
                if not hit:
                    change = "gone"
                elif len(hit) == 1 and hit[0][1:3] == (s, e):
                    change = "renumbered" if hit[0][0] != pid else "same" if hit[0][3] == text else "same_letters"
                elif len(hit) > 1 and hit[0][1] == s and hit[-1][2] == e:
                    change = "split"
                elif len(hit) == 1 and hit[0][1] <= s and e <= hit[0][2] and {hit[0][1], hit[0][2]} <= bounds:
                    change = "merged"
                else:
                    change = "moved"
                now = by_id.get(pid)
                yield pid, " ".join(q[0] for q in hit), change, text, " ".join(q[3] for q in hit), level, "none" if not now else "same" if now[1:3] == (s, e) else "other"


def write(old_parts, new_parts, path):
    cnt = collections.Counter()
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(KEYS) + "\n")
        for r in rows(old_parts, new_parts):
            cnt[f"level {r[5]}: {r[2]}, old id now {r[6]}"] += 1
            f.write("\t".join(map(str, r)) + "\n")
    return dict(sorted(cnt.items()))
