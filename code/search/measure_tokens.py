# -*- coding: utf-8 -*-
"""Сколько токенов семантической модели занимает узбекский текст (замер на файле документов).

Зачем: модель multilingual-e5-large читает не больше 512 токенов. От числа токенов на слово зависит,
какую часть документа она увидит и какой длины делать части длинных документов.

Что считается (словарь токенов — tokenizer.json из search-work/models, см. fetch_tokenizers.py):
  1. одинаково ли режут текст две модели (multilingual-e5-large и bge-m3);
  2. токенов на слово по источникам (слово — по правилу words.py), доля документов длиннее 512 токенов
     и доля слов текста, которая попадает в первые 512 токенов;
  3. если документы делить на части по L слов: доля частей длиннее 512 токенов (с заголовком в каждой части и без);
  4. как режутся слова с разными знаками апострофа;
  5. если установлен пакет UzTransliterator: то же число для кириллицы (новости, переведённые программой).

Запуск:   python measure_tokens.py            (пробная выборка search-work/trial/docs.jsonl)
Нужна библиотека tokenizers:  py -m pip install tokenizers
Отчёт: tokens_report.md рядом с файлом документов.
"""
import argparse
import collections
import json
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from words import APOSTROPHES, WORD_RE, clean, split_words  # noqa: E402
from build_index import default_work  # noqa: E402

LIMIT = 512
SOURCES = ("legal", "wiki", "news")
TITLES = {"legal": "Законы", "wiki": "Википедия", "news": "Новости"}
SIGNS = "ʻ‘'`ʼ’"


def main():
    ap = argparse.ArgumentParser(description="Токены семантической модели в узбекском тексте")
    ap.add_argument("--docs", default=os.path.join(default_work(), "docs.jsonl"))
    ap.add_argument("--models", default=os.path.join(os.path.dirname(default_work()), "models"))
    args = ap.parse_args()
    try:
        from tokenizers import Tokenizer
    except ImportError:
        sys.exit("Не установлена библиотека tokenizers. Команда: py -m pip install tokenizers")
    tok = {}
    for m in ("multilingual-e5-large", "bge-m3"):
        path = os.path.join(args.models, m, "tokenizer.json")
        if not os.path.exists(path):
            sys.exit(f"Нет файла {path}. Сначала: py fetch_tokenizers.py")
        tok[m] = Tokenizer.from_file(path)
        tok[m].no_truncation()
        tok[m].no_padding()
    e5, bge = tok["multilingual-e5-large"], tok["bge-m3"]
    count = lambda texts: [len(e.ids) for e in bge.encode_batch(texts)]          # вместе с двумя служебными токенами
    docs = [json.loads(line) for line in open(args.docs, encoding="utf-8") if line.strip()]
    texts = [(d.get("title") or "") + "\n" + (d.get("text") or "") for d in docs]
    L = ["# Токены семантической модели в узбекском тексте", "",
         f"Файл документов: `{args.docs}` ({len(docs)} документов). Словари токенов: `{args.models}`. Предел модели E5: {LIMIT} токенов.", ""]
    enc = bge.encode_batch(texts)
    same = sum(a.ids == b.ids or a.ids == b.ids[:-2] + b.ids[-1:] for a, b in zip(e5.encode_batch(texts), enc))
    L += ["## 1. Две модели", "",
          f"Словари совпадают: {e5.get_vocab() == bge.get_vocab()} ({len(bge.get_vocab())} кусочков). "
          f"Текст режется одинаково у {same} документов из {len(docs)} (пробел в конце текста не считается).", "",
          "## 2. Токены и слова", "",
          "| Источник | Документов | Слов | Токенов на слово | Документов длиннее 512 токенов | Токенов в документе (медиана) | Слов текста в первых 512 токенах |",
          "|---|---|---|---|---|---|---|"]
    rows = collections.defaultdict(lambda: [0, 0, 0, 0, [], 0])
    for d, x, e in zip(docs, texts, enc):
        n = len(split_words(x))
        seen = n if len(e.ids) <= LIMIT else len(split_words(x[:e.offsets[LIMIT - 2][1]]))
        for key in (d.get("source", ""), "все"):
            r = rows[key]
            r[0] += 1
            r[1] += n
            r[2] += len(e.ids) - 2
            r[3] += len(e.ids) > LIMIT
            r[4].append(len(e.ids))
            r[5] += seen
    for key in [s for s in SOURCES if s in rows] + ["все"]:
        n, w, t, over, lens, seen = rows[key]
        L.append(f"| {TITLES.get(key, 'Все')} | {n} | {w} | {t / max(w, 1):.2f} | {over} ({100 * over / n:.0f} %) | {statistics.median(lens):.0f} | {100 * seen / max(w, 1):.1f} % |")
    L += ["", "## 3. Части по L слов", "",
          "Худший случай: в каждой части ровно L слов. Перед текстом стоит метка «passage: » (её требует E5).", "",
          "| L | Частей | Длиннее 512 токенов, с заголовком в каждой части | из них законы / Википедия / новости | Без заголовка |", "|---|---|---|---|---|"]
    for size in (100, 120, 150, 180, 200, 220, 250, 300):
        with_title, bare, src = [], [], []
        for d in docs:
            t = clean(d.get("text") or "")
            spans = [m.start() for m in WORD_RE.finditer(t)]
            for a in range(0, len(spans), size):
                piece = t[(spans[a] if a else 0):(spans[a + size] if a + size < len(spans) else len(t))]
                with_title.append("passage: " + (d.get("title") or "") + "\n" + piece)
                bare.append("passage: " + piece)
                src.append(d.get("source", ""))
        a, b = count(with_title), count(bare)
        per = [f"{100 * sum(x > LIMIT for x, s in zip(a, src) if s == k) / max(1, src.count(k)):.1f}" for k in SOURCES]
        L.append(f"| {size} | {len(a)} | {100 * sum(x > LIMIT for x in a) / len(a):.1f} % | {' / '.join(per)} | {100 * sum(x > LIMIT for x in b) / len(b):.1f} % |")
    L += ["", "## 4. Знаки апострофа", "", "| Слово | Кусочки |", "|---|---|"]
    for word in ("o{}zbek", "to{0}g{0}risida", "tog{}", "ma{}lumot"):
        for s in SIGNS:
            w = word.format(s)
            L.append(f"| {w} (U+{ord(s):04X}) | {' + '.join(bge.encode(w, add_special_tokens=False).tokens)} |")
    inside = {s: sum(1 for p in bge.get_vocab() if s in p and len(p.strip('▁')) > 1) for s in APOSTROPHES}
    L += ["", "Кусочков словаря, где знак апострофа стоит вместе с буквами: " + ", ".join(f"U+{ord(s):04X} — {n}" for s, n in inside.items()) + ".", ""]
    try:
        from UzTransliterator import UzTransliterator
        tr = UzTransliterator()
        rng = random.Random(1)
        news = [d for d in docs if d.get("source") == "news"]
        lat = [(d.get("text") or "")[:3000] for d in rng.sample(news, min(150, len(news)))]
        cyr = [tr.transliterate(x, from_="lat", to="cyr") for x in lat]
        wl, wc = sum(len(split_words(x)) for x in lat), sum(len(split_words(x)) for x in cyr)
        tl, tc = sum(count(lat)) - 2 * len(lat), sum(count(cyr)) - 2 * len(cyr)
        L += ["## 5. Кириллица", "",
              f"Те же {len(lat)} новостей (первые 3 000 знаков), переведённые в кириллицу программой UzTransliterator: "
              f"латиница {tl / wl:.2f} токена на слово, кириллица {tc / wc:.2f}.", ""]
        L += ["| L | Частей | Длиннее 512 токенов (кириллица, без заголовка) |", "|---|---|---|"]
        for size in (80, 100, 120, 150):
            parts = []
            for x in cyr:
                t = clean(x)
                spans = [m.start() for m in WORD_RE.finditer(t)]
                for a in range(0, len(spans), size):
                    parts.append("passage: " + t[(spans[a] if a else 0):(spans[a + size] if a + size < len(spans) else len(t))])
            n = count(parts)
            L.append(f"| {size} | {len(n)} | {100 * sum(k > LIMIT for k in n) / len(n):.1f} % |")
        L.append("")
    except ImportError:
        L += ["## 5. Кириллица", "", "Пакет UzTransliterator не установлен: замер пропущен.", ""]
    out = os.path.join(os.path.dirname(os.path.abspath(args.docs)), "tokens_report.md")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L))
    for s in (sys.stdout,):
        try:
            s.reconfigure(errors="replace")
        except Exception:
            pass
    print("\n".join(L))
    print(f"Отчёт: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
