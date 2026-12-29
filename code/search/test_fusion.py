# -*- coding: utf-8 -*-
"""Проверка объединения списков по местам (RRF): python test_fusion.py [папка индекса]
Без параметра берётся индекс пробной выборки (search-work/trial/index), если он есть. Модель не загружается.

1. Пример, посчитанный вручную: два списка по три документа.
2. Правила протокола (12.3, 12.5): равные оценки идут в порядке id (побайтово); документ дальше 100-го места
   одного списка ничего от этого списка не получает; документ из одного списка получает одно слагаемое.
3. Случайные списки: порядок и оценки программы сравниваются с расчётом, сделанным другим способом.
4. Если есть индекс и сохранённые векторы: настоящие списки. Запросом служит заголовок документа, вектором
   запроса — сохранённый вектор этого документа (поэтому модель не нужна). Проверяется, что объединённый список
   собран из первых 100 мест лексического и семантического списков и что места и оценки в нём верны.
"""
import os
import random
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fusion  # noqa: E402

SEED = 20261222


def check(name, ok, details=""):
    print(f"   {'верно' if ok else 'ОШИБКА'}: {name}" + (f" ({details})" if details and not ok else ""))
    return 0 if ok else 1


def test_example():
    """lex: A, B, C; sem: C, A, D. A = 1/61 + 1/62, C = 1/63 + 1/61, B = 1/62, D = 1/63."""
    got = fusion.rrf({"lex": ["A", "B", "C"], "sem": ["C", "A", "D"]})
    want = [("A", Fraction(1, 61) + Fraction(1, 62), 1, 2), ("C", Fraction(1, 63) + Fraction(1, 61), 3, 1),
            ("B", Fraction(1, 62), 2, None), ("D", Fraction(1, 63), None, 3)]
    bad = check("порядок A, C, B, D", [e["id"] for e in got] == [w[0] for w in want], str([e["id"] for e in got]))
    bad += check("оценки 0,0325; 0,0323; 0,0161; 0,0159",
                 [f"{e['score']:.4f}" for e in got] == ["0.0325", "0.0323", "0.0161", "0.0159"]
                 and all(e["exact"] == w[1] for e, w in zip(got, want)), str([e["score"] for e in got]))
    bad += check("места в исходных списках", all((e["places"]["lex"], e["places"]["sem"]) == (w[2], w[3]) for e, w in zip(got, want)))
    return bad


def test_rules():
    bad = 0
    # равные оценки: A на местах 1 и 2, B на местах 2 и 1
    got = fusion.rrf({"lex": ["B", "A"], "sem": ["A", "B"]})
    bad += check("равные оценки: порядок по id", got[0]["exact"] == got[1]["exact"] and [e["id"] for e in got] == ["A", "B"])
    # четыре пары с равными оценками: в одном списке пара стоит как (a, b), в другом как (b, a)
    lex = ["news-9", "news-10", "wiki-1", "Wiki-1", "ўз-1", "яя-1", "9", "10"]
    sem = ["news-10", "news-9", "Wiki-1", "wiki-1", "яя-1", "ўз-1", "10", "9"]
    got = [e["id"] for e in fusion.rrf({"lex": lex, "sem": sem})]
    want = ["news-10", "news-9", "Wiki-1", "wiki-1", "яя-1", "ўз-1", "10", "9"]
    want = [x for pair in zip(want[::2], want[1::2]) for x in sorted(pair, key=lambda d: d.encode("utf-8"))]
    bad += check("равные оценки: порядок побайтовый (news-10 раньше news-9, Wiki-1 раньше wiki-1, 10 раньше 9)",
                 got == want and got[:4] == ["news-10", "news-9", "Wiki-1", "wiki-1"] and got[6:] == ["10", "9"], str(got))
    # глубина: документ X на месте 101 лексического списка и на месте 5 семантического
    lex = [f"L{i:03}" for i in range(1, 101)] + ["X"] + [f"L{i:03}" for i in range(102, 151)]
    sem = [f"S{i:03}" for i in range(1, 5)] + ["X"] + [f"S{i:03}" for i in range(6, 151)]
    got = {e["id"]: e for e in fusion.rrf({"lex": lex, "sem": sem})}
    bad += check("место 101 не учитывается", got["X"]["exact"] == Fraction(1, 65) and got["X"]["places"] == {"lex": None, "sem": 5})
    bad += check("в объединении только первые 100 мест каждого списка", len(got) == 200 and "L102" not in got and "S101" not in got and "S100" in got)
    # один список пуст: порядок второго сохраняется
    got = fusion.rrf({"lex": [], "sem": sem})
    bad += check("пустой лексический список: остаётся порядок семантического", [e["id"] for e in got] == sem[:100])
    bad += check("оба списка пусты: пустой ответ", fusion.rrf({"lex": [], "sem": []}) == [])
    try:
        fusion.rrf({"lex": ["A", "A"], "sem": []})
        bad += check("повтор документа в списке — ошибка", False)
    except ValueError:
        bad += check("повтор документа в списке — ошибка", True)
    return bad


def direct(lex, sem, eta=60, depth=100):
    """Тот же расчёт другим способом: для каждого документа место ищется в списке, сортировка в два прохода."""
    lex, sem = lex[:depth], sem[:depth]
    score = {}
    for d in set(lex) | set(sem):
        s = Fraction(0)
        if d in lex:
            s += Fraction(1, eta + lex.index(d) + 1)
        if d in sem:
            s += Fraction(1, eta + sem.index(d) + 1)
        score[d] = s
    order = sorted(score, key=lambda d: d.encode("utf-8"))          # сначала по id,
    order.sort(key=lambda d: score[d], reverse=True)                # затем устойчиво по оценке
    return order, score


def test_random(n=500):
    rnd = random.Random(SEED)
    pool = [f"{s}-{i}" for s in ("legal", "news", "wiki", "ўзбек") for i in range(1, 121)]
    same = ties = 0
    for _ in range(n):
        lex = rnd.sample(pool, rnd.choice([0, 1, 7, 50, 100, 100, 130]))
        sem = rnd.sample(pool, rnd.choice([0, 3, 100, 100, 100, 150]))
        got = fusion.rrf({"lex": lex, "sem": sem})
        order, score = direct(lex, sem)
        ok = [e["id"] for e in got] == order and all(e["exact"] == score[e["id"]] for e in got)
        ok = ok and all(a["score"] >= b["score"] for a, b in zip(got, got[1:]))
        ok = ok and sum(e["exact"] for e in got) == sum(Fraction(1, 60 + r) for x in (lex, sem) for r in range(1, min(len(x), 100) + 1))
        same += ok
        ties += len({e["exact"] for e in got}) < len(got)
    return check(f"случайные списки: совпало {same} из {n} (равные оценки были в {ties})", same == n)


def test_index(index_dir, n=100):
    import numpy as np  # noqa: F401
    import lexical
    import search
    import semantic
    from word_cards import WordCards
    from words import split_words
    try:
        cards, ix, bad, done = WordCards(), lexical.Index(index_dir), 0, 0
    except RuntimeError as e:                           # индекс построен не с теми правилами
        print("   ОШИБКА: " + str(e))
        return 1
    row = {d: i for i, d in enumerate(ix.ids)}
    for key in semantic.MODELS:
        if not os.path.isdir(semantic.store_dir(index_dir, key)):
            continue
        try:
            sem = semantic.SemanticIndex(index_dir, key, ix.ids)
        except (FileNotFoundError, KeyError, RuntimeError) as e:
            print(f"   {semantic.MODELS[key]['name']}: векторы не готовы ({e}), пропуск")
            continue
        rnd = random.Random(SEED)
        picked = [i for i in rnd.sample(range(ix.n_docs), min(ix.n_docs, 3 * n)) if split_words(ix.titles[i])][:n]
        good = lists = 0
        for i in picked:
            res = search.collect(ix, cards, ix.titles[i], lexical.VARIANTS, lexical.K1, lexical.B, sem, sem.matrix[i])
            sem_ids = [d for d, _ in res["sem"]][:fusion.DEPTH]
            for v in lexical.VARIANTS:
                lex_ids = [d for d, _ in res["lex"][v]][:fusion.DEPTH]
                fused = res["rrf"][v]
                order, score = direct(lex_ids, sem_ids)
                ok = [e["id"] for e in fused] == order and all(e["exact"] == score[e["id"]] for e in fused)
                ok = ok and {e["id"] for e in fused} == set(lex_ids) | set(sem_ids)
                ok = ok and all(e["places"]["lex"] == (lex_ids.index(e["id"]) + 1 if e["id"] in lex_ids else None)
                                and e["places"]["sem"] == (sem_ids.index(e["id"]) + 1 if e["id"] in sem_ids else None) for e in fused)
                ok = ok and len(sem_ids) == min(fusion.DEPTH, ix.n_docs) and all(d in row for d in lex_ids)
                good += ok
                lists += 1
        bad += check(f"{semantic.MODELS[key]['name']}: запросов {len(picked)}, объединённых списков {lists}, верных {good}", good == lists and lists > 0)
        done += 1
    if not done:
        print("   сохранённых векторов нет: проверка пропущена (сначала embed_docs.py)")
    return bad


def main():
    print(f"1. Пример вручную (из каждого списка первые {fusion.DEPTH}, η = {fusion.ETA}):")
    bad = test_example()
    print("2. Правила протокола:")
    bad += test_rules()
    print("3. Сравнение с расчётом другим способом:")
    bad += test_random()
    from build_index import default_work
    index_dir = sys.argv[1] if len(sys.argv) >= 2 else os.path.join(default_work(), "index")
    if os.path.exists(os.path.join(index_dir, "docs.tsv")):
        print(f"4. Настоящие списки, индекс {index_dir}:", flush=True)
        try:
            bad += test_index(index_dir)
        except ImportError as e:
            print(f"   пропущено: не установлена библиотека ({e})")
        except RuntimeError as e:
            print(f"   ОШИБКА: {e}")
            bad += 1
    else:
        print("4. Индекса нет: проверка на настоящих списках пропущена.")
    print("Ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
