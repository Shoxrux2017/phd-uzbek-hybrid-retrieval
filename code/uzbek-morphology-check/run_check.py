# -*- coding: utf-8 -*-
"""Запускает программы на testset.csv при разных знаках апострофа и пишет outputs.csv."""
import csv, time, sys, io, contextlib
from UzMorphAnalyser import UzMorphAnalyser as UMA
from UzbekLemmatizer import UzbekLemmatizer as UL
from UzbekStemmer import UzbekStemmer as US
import UzbekLemma
A = UMA() if callable(UMA) else UMA.UzMorphAnalyser()
def us(w):
    with contextlib.redirect_stdout(io.StringIO()): r = US.UzStemmer(w)
    return r
T = {"UzMorphAnalyser.stem": lambda w: A.stem(w), "UzMorphAnalyser.lemmatize": lambda w: A.lemmatize(w),
     "UzbekLemmatizer": lambda w: UL.Lemma(w), "UzbekStemmer": us, "UzbekLemma": lambda w: UzbekLemma.lemmatize(w)}
AP = {"‘ U+2018": "‘", "' U+0027": "'", "` U+0060": "`", "ʻ U+02BB": "ʻ", "’ U+2019": "’"}
rows = list(csv.DictReader(open("testset.csv", encoding="utf-8")))
out = csv.writer(open("outputs.csv", "w", newline="", encoding="utf-8")); out.writerow(["tool", "apostrophe", "category", "lemma", "word", "input", "output"])
for t, f in T.items():
    for an, a in AP.items():
        s = time.time()
        for r in rows:
            x = r["word"].replace("‘", a) if an != "‘ U+2018" else r["word"]
            try: y = f(x)
            except Exception as e: y = "ОШИБКА " + type(e).__name__
            out.writerow([t, an, r["category"], r["lemma"], r["word"], x, y if isinstance(y, str) else repr(y)])
        print(t, an, round((time.time() - s) / len(rows) * 1000, 1), "мс на слово", flush=True)
