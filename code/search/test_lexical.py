# -*- coding: utf-8 -*-
"""Проверка лексического поиска: python test_lexical.py [папка индекса] [файл docs.jsonl]
Без параметров берутся пробная выборка и её индекс (search-work/trial), если они есть.

1. Пример из текста 2.1 (три документа, запрос «qishloq maktabi») должен дать числа таблиц 2.8 и 2.9.
2. Если указаны индекс и документы: оценки программы сравниваются с прямым расчётом по формуле (2.10),
   сделанным другим способом (простыми циклами по словам документа), на случайных запросах из самих текстов.
3. Если установлена библиотека bm25s, с ней сравниваются первые 100 мест (её оценки умножаются на k1 + 1:
   в её варианте Lucene этого множителя нет).
"""
import json
import math
import os
import random
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lexical  # noqa: E402
from word_cards import WordCards  # noqa: E402

EXAMPLE = [{"id": "D1", "title": "", "text": "Qishloq maktabi yangi binoga ko‘chdi"},
           {"id": "D2", "title": "", "text": "Қишлоғимизда мактаб қурилди"},
           {"id": "D3", "title": "", "text": "Toshkent maktablarida qishki ta’til boshlandi"}]
TABLE_2_9 = {"u": (1.85, 0.0, 0.0), "stem": (1.05, 0.15, 0.13), "lemma": (0.57, 0.69, 0.13)}
TABLE_2_8 = {("u", "qishloq"): (1, 0.98), ("u", "maktabi"): (1, 0.98), ("stem", "qishloq"): (1, 0.98),
             ("stem", "maktab"): (3, 0.13), ("lemma", "qishloq"): (2, 0.47), ("lemma", "maktab"): (3, 0.13)}
ORDER_2_9 = {"u": ["D1"], "stem": ["D1", "D2", "D3"], "lemma": ["D2", "D1", "D3"]}


def direct(docs_terms, lengths, q, k1, b):
    """Формула (2.10) напрямую: для каждого документа и каждого слова запроса."""
    n_docs, avgdl = len(docs_terms), sum(lengths) / len(lengths)
    df = {t: sum(1 for d in docs_terms if t in d) for t in set(q)}
    out = []
    for d, ld in zip(docs_terms, lengths):
        s = 0.0
        for t in q:
            f = d.get(t, 0)
            if f:
                s += math.log(1 + (n_docs - df[t] + 0.5) / (df[t] + 0.5)) * f * (k1 + 1) / (f + k1 * (1 - b + b * ld / avgdl))
        out.append(s)
    return out


def test_example(cards):
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        lexical.build(EXAMPLE, cards, tmp)
        ix = lexical.Index(tmp)
        for v, want in TABLE_2_9.items():
            q = lexical.query_terms("qishloq maktabi", cards, v)
            s = ix.scores(v, q, 1.2, 0.75)
            got = tuple(round(float(s[ix.ids.index(i)]), 2) for i in ("D1", "D2", "D3"))
            order = [i for i, _ in ix.search(v, q, 10, 1.2, 0.75)]
            ok = got == want and order == ORDER_2_9[v]
            bad += not ok
            print(f"  {lexical.VARIANT_TITLES[v]:28} {q}  D1, D2, D3 = {got}  порядок {order}  {'совпало с таблицей 2.9' if ok else 'НЕ СОВПАЛО: нужно ' + str(want)}")
        for (v, t), (n, idf) in TABLE_2_8.items():
            if ix.df(v, t) != n or round(ix.idf(v, t), 2) != idf:
                bad += 1
                print(f"  НЕ СОВПАЛО с таблицей 2.8: {v} {t}: n = {ix.df(v, t)}, IDF = {ix.idf(v, t):.2f}")
        q0 = lexical.query_terms("qishloq maktabi", cards, "u0")
        print(f"  {lexical.VARIANT_TITLES['u0']:28} найдено: {[i for i, _ in ix.search('u0', q0)]} (D2 написан кириллицей)")
        twice = ix.search("lemma", ["maktab", "maktab"], 10)                         # слово запроса дважды — вклад дважды
        once = ix.search("lemma", ["maktab"], 10)
        bad += not all(abs(a[1] - 2 * b[1]) < 1e-12 for a, b in zip(twice, once))
    return bad


def sample_queries(docs, rng, n):
    out = []
    while len(out) < n:
        d = rng.choice(docs)
        w = lexical.split_words((d.get("title") or "") + "\n" + (d.get("text") or ""))
        if len(w) < 8:
            continue
        k = rng.randint(1, 6)
        a = rng.randrange(len(w) - k)
        out.append(" ".join(w[a:a + k]))
    return out


def test_collection(cards, index_dir, docs_path, n_queries=200):
    docs = [json.loads(line) for line in open(docs_path, encoding="utf-8")]
    ix = lexical.Index(index_dir)
    rng = random.Random(20261222)
    queries = sample_queries(docs, rng, n_queries)
    same = {}                                           # одно и то же слово хранится один раз: меньше памяти на большой коллекции
    words = {d["id"]: [same.setdefault(w, w) for w in lexical.doc_words(d)] for d in docs}
    del docs, same
    bad, worst = 0, 0.0
    try:
        import bm25s
    except ImportError:
        bm25s = None
    for v in lexical.VARIANTS:
        terms = [[cards.term(w, v) for w in words[i]] for i in ix.ids]
        counts = []
        for t in terms:
            c = {}
            for x in t:
                c[x] = c.get(x, 0) + 1
            counts.append(c)
        lengths = [len(t) for t in terms]
        same_order = diff_max = 0
        for k1, b in ((1.2, 0.75), (0.6, 0.3), (1.5, 0.5)):
            for q in queries[:60]:
                qt = lexical.query_terms(q, cards, v)
                ref = direct(counts, lengths, qt, k1, b)
                got = ix.scores(v, qt, k1, b)
                diff_max = max(diff_max, max(abs(a - float(g)) for a, g in zip(ref, got)))
                want = sorted((i for i in range(len(ref)) if ref[i] > 0), key=lambda i: (-ref[i], i))[:100]
                same_order += [ix.ids[i] for i in want] == [i for i, _ in ix.search(v, qt, 100, k1, b)]
        worst = max(worst, diff_max)
        line = f"  {lexical.VARIANT_TITLES[v]:42} прямой расчёт: наибольшая разница оценок {diff_max:.1e}; первые 100 мест совпали у {same_order} запросов из 180"
        bad += diff_max > 1e-9
        if bm25s is not None:
            m = bm25s.BM25(method="lucene", k1=1.2, b=0.75)
            m.index(terms, show_progress=False)
            same = close = 0
            for q in queries:
                qt = lexical.query_terms(q, cards, v)
                mine = ix.scores(v, qt, 1.2, 0.75)
                known = [t for t in qt if t in m.vocab_dict]
                theirs = m.get_scores(known) * 2.2 if known else mine * 0
                close += float(abs(mine - theirs).max()) < 1e-3
                top = [ix.ids.index(i) for i, _ in ix.search(v, qt, 100, 1.2, 0.75)]
                # bm25s считает с меньшей точностью, поэтому сравнение с допуском: мой порядок не должен
                # противоречить её оценкам, и вне моей сотни не должно быть документа с оценкой выше последнего
                ok = all(theirs[a] + 1e-4 >= theirs[b] for a, b in zip(top, top[1:]))
                if len(top) == 100:
                    rest = np.ones(len(theirs), bool)
                    rest[top] = False
                    ok = ok and float(theirs[rest].max(initial=0.0)) <= float(theirs[top[-1]]) + 1e-4
                same += ok
            line += f"; bm25s: оценки совпали у {close}, первые 100 мест у {same} запросов из {len(queries)}"
            bad += close != len(queries)
        print(line, flush=True)
        terms = counts = None                           # освободить память до следующего варианта
    if bm25s is None:
        print("  Библиотека bm25s не установлена: сравнение с ней пропущено.")
    return bad


def main():
    cards = WordCards()
    print("1. Пример из текста 2.1 (k1 = 1,2; b = 0,75):")
    bad = test_example(cards)
    from build_index import default_work
    index_dir, docs_path = (sys.argv[1], sys.argv[2]) if len(sys.argv) >= 3 else (os.path.join(default_work(), "index"), os.path.join(default_work(), "docs.jsonl"))
    if os.path.exists(os.path.join(index_dir, "docs.tsv")) and os.path.exists(docs_path):
        wait = "несколько минут" if os.path.getsize(docs_path) > 50 * 2 ** 20 else "меньше минуты"
        print(f"2. Коллекция {docs_path} ({wait}):", flush=True)
        try:
            bad += test_collection(cards, index_dir, docs_path)
        except RuntimeError as e:                       # индекс построен не с теми правилами
            print("  ОШИБКА: " + str(e))
            bad += 1
    else:
        print("2. Индекса или файла документов нет: проверка на коллекции пропущена.")
    print("Ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
