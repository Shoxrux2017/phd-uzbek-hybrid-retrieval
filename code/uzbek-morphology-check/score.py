# -*- coding: utf-8 -*-
"""Считает показатели по outputs.csv. Регистр и знак апострофа в сравнении не учитываются."""
import csv, collections, itertools, json
AP = "‘'`ʻ’ʼ´"
def norm(s):
    for a in AP: s = s.replace(a, "'")
    return s.casefold().strip()
rows = list(csv.DictReader(open("outputs.csv", encoding="utf-8")))
test = list(csv.DictReader(open("testset.csv", encoding="utf-8")))
runs = collections.OrderedDict()
def out_(r):  # словарная форма глагола на -moq (yozmoq) — тоже верный ответ; у существительных (yurak -> yurmoq) — ошибка
    o = norm(r["output"])
    return o[:-3] if r["category"] == "глаголы" and o.endswith("moq") else o
for r in rows: runs.setdefault((r["tool"], r["apostrophe"]), []).append((r["category"], norm(r["lemma"]), norm(r["word"]), out_(r)))
base = [(r["category"], norm(r["lemma"]), norm(r["word"])) for r in test]
runs[("без обработки (словоформы)", "-")] = [(c, l, w, w) for c, l, w in base]
for k in (4, 5, 6): runs[(f"усечение до {k} букв", "-")] = [(c, l, w, w[:k]) for c, l, w in base]
def score(R):
    out = {w: o for _, _, w, o in R}; s = collections.OrderedDict()
    s["верно"] = sum(o == l for _, l, _, o in R) / len(R)
    b = [o == l for _, l, w, o in R if w == l]; s["начальная форма не испорчена"] = sum(b) / len(b)
    f = [o == out[l] for _, l, w, o in R if w != l]; s["форма сведена к своему слову"] = sum(f) / len(f)
    L = collections.defaultdict(set)
    for _, l, _, o in R: L[l].add(o)
    s["склеено разных слов"] = [f"{a}+{b}" for a, b in itertools.combinations(L, 2) if L[a] & L[b]]
    s["по группам"] = {c: round(sum(o == l for cc, l, _, o in R if cc == c) / sum(cc == c for cc, *_ in R), 2) for c in dict.fromkeys(x[0] for x in R)}
    return s
res = {f"{t} | {a}": score(R) for (t, a), R in runs.items()}
json.dump(res, open("scores.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for k, s in res.items():
    print(f"{k:45s} верно {s['верно']:.0%}  база цела {s['начальная форма не испорчена']:.0%}  сведено {s['форма сведена к своему слову']:.0%}  склеек {len(s['склеено разных слов'])} {s['склеено разных слов'][:6]}")
    if "U+2018" in k or k.endswith("-"): print("      ", s["по группам"])
