# -*- coding: utf-8 -*-
"""Проверка двух объединений списков: взвешенная сумма оценок и по местам (RRF): python test_fusion.py [папка индекса]
Без параметра берётся индекс пробной выборки (search-work/trial/index), если он есть. Модель не загружается.

1. Примеры, посчитанные вручную: RRF и взвешенная сумма.
2. Правила протокола (12.1–12.5): равные оценки идут в порядке id (побайтово); документ дальше 100-го места одного
   списка в этом списке не участвует; RRF: документ из одного списка получает одно слагаемое; сумма: у каждого
   кандидата обе оценки, при α = 1 порядок лексический, при α = 0 семантический, множитель (k₁+1) ничего не меняет.
3. Случайные списки: порядок и оценки программы сравниваются с расчётом, сделанным другим способом (сумма — в точных
   дробях, при всех 19 весах, а также 0 и 1).
4. Если есть индекс и сохранённые векторы: настоящие списки. Запросом служит заголовок документа, вектором
   запроса — сохранённый вектор этого документа (поэтому модель не нужна). Проверяется, что объединённые списки
   собраны из первых 100 мест лексического и семантического списков и что места и оценки в них верны.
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


def test_example_sum():
    """Лексический поиск: A 12, B 9, C 3. Семантический: C 0,80; A 0,62; D 0,44; у B близость 0,08, у D слов запроса нет.
    Лексические оценки от 0 до 1: 12/12 = 1; 9/12 = 0,75; 3/12 = 0,25; D 0.
    Семантические: (0,80+1)/(0,80+1) = 1; A 1,62/1,80 = 0,9; D 1,44/1,80 = 0,8; B 1,08/1,80 = 0,6."""
    lists = {"lex": ["A", "B", "C"], "sem": ["C", "A", "D"]}
    norm = {"lex": fusion.normalize({"A": 12, "B": 9, "C": 3, "D": 0}, 12, fusion.LOWEST["lex"]),
            "sem": fusion.normalize({"A": 0.62, "B": 0.08, "C": 0.80, "D": 0.44}, 0.80, fusion.LOWEST["sem"])}
    near = lambda got, want: all(abs(got[d] - want[d]) < 1e-12 for d in want)
    bad = check("оценки от 0 до 1: лексические 1; 0,75; 0,25; 0, семантические 0,9; 0,6; 1; 0,8",
                near(norm["lex"], {"A": 1, "B": .75, "C": .25, "D": 0}) and near(norm["sem"], {"A": .9, "B": .6, "C": 1, "D": .8}), str(norm))
    # α = 0,3 (доля лексического): A 0,3·1 + 0,7·0,9 = 0,93; C 0,3·0,25 + 0,7·1 = 0,775; B 0,225 + 0,42 = 0,645; D 0 + 0,56
    got = fusion.weighted(lists, norm, 0.3)
    bad += check("α = 0,3: порядок A, C, B, D; оценки 0,93; 0,775; 0,645; 0,56", [e["id"] for e in got] == ["A", "C", "B", "D"]
                 and all(abs(e["score"] - w) < 1e-12 for e, w in zip(got, (.93, .775, .645, .56))), str([(e["id"], e["score"]) for e in got]))
    # α = 0,8: A 0,98; B 0,6 + 0,12 = 0,72; C 0,2 + 0,2 = 0,4; D 0,16
    got = fusion.weighted(lists, norm, 0.8)
    bad += check("α = 0,8: больше веса словам, B поднимается выше C", [e["id"] for e in got] == ["A", "B", "C", "D"]
                 and all(abs(e["score"] - w) < 1e-12 for e, w in zip(got, (.98, .72, .4, .16))), str([(e["id"], e["score"]) for e in got]))
    return bad + check("места в исходных списках", {e["id"]: (e["places"]["lex"], e["places"]["sem"]) for e in got}
                       == {"A": (1, 2), "B": (2, None), "C": (3, 1), "D": (None, 3)})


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


def test_rules_sum():
    bad = check("19 весов: 0,05; 0,10; …; 0,95", list(fusion.ALPHAS) == [round(0.05 * i, 2) for i in range(1, 20)] and fusion.ALPHA in fusion.ALPHAS)
    one = {d: 0.5 for d in ("news-9", "news-10", "Wiki-1", "wiki-1", "ўз-1", "10", "9")}
    lists = {"lex": ["wiki-1", "news-9", "9", "ўз-1"], "sem": ["news-10", "Wiki-1", "10"]}
    got = [e["id"] for e in fusion.weighted(lists, {"lex": one, "sem": one}, 0.35)]
    bad += check("равные оценки: порядок по id, побайтовый", got == ["10", "9", "Wiki-1", "news-10", "news-9", "wiki-1", "ўз-1"], str(got))
    lex = [f"L{i:03}" for i in range(1, 151)]
    sem = [f"S{i:03}" for i in range(1, 151)]
    lex[100], sem[4] = "X", "X"                                          # место 101 в лексическом, 5 в семантическом
    every = dict.fromkeys(lex + sem, 0.5)
    got = {e["id"]: e for e in fusion.weighted({"lex": lex, "sem": sem}, {"lex": every, "sem": every}, 0.5)}
    bad += check("кандидаты — первые 100 мест каждого списка, места дальше не учитываются",
                 len(got) == 200 and "L102" not in got and "S101" not in got and "S100" in got and got["X"]["places"] == {"lex": None, "sem": 5})
    bad += check("слов запроса нет ни в одном документе: лексические оценки 0, деления на ноль нет",
                 fusion.normalize({"A": 0.0, "B": 0.0}, 0.0, fusion.LOWEST["lex"]) == {"A": 0.0, "B": 0.0}
                 and fusion.normalize({"A": -1.0}, -1.0, fusion.LOWEST["sem"]) == {"A": 0.0})
    for name, call in (("вес больше 1", lambda: fusion.weighted(lists, {"lex": one, "sem": one}, 1.2)),
                       ("у кандидата нет одной из оценок", lambda: fusion.weighted(lists, {"lex": {}, "sem": one}, 0.5))):
        try:
            call()
            bad += check(f"{name} — ошибка", False)
        except ValueError:
            bad += check(f"{name} — ошибка", True)
    return bad


def direct_sum(lists, scores, highest, alpha, depth=100):
    """Взвешенная сумма другим способом: в точных дробях по формуле протокола, без функций fusion.py."""
    a, low = Fraction(alpha), {"lex": 0, "sem": -1}
    total = {}
    for d in set(lists["lex"][:depth]) | set(lists["sem"][:depth]):
        part = {n: (Fraction(scores[n][d]) - low[n]) / (Fraction(highest[n]) - low[n]) if highest[n] != low[n] else Fraction(0) for n in low}
        total[d] = a * part["lex"] + (1 - a) * part["sem"]
    order = sorted(total, key=lambda d: d.encode("utf-8"))
    order.sort(key=lambda d: total[d], reverse=True)
    return order, total


def same_sum(got, order, total, eps=1e-12):
    """Те же документы с теми же оценками и в том же порядке. Если две точные оценки ближе eps, их порядок решает
    округление; такая пара считается верной и при обратном порядке."""
    ids = [e["id"] for e in got]
    if sorted(ids) != sorted(order) or any(abs(e["score"] - float(total[e["id"]])) > eps for e in got):
        return False
    return ids == order or all(total[x] >= total[y] - Fraction(eps) for x, y in zip(ids, ids[1:]))


def test_random_sum(n=200):
    rnd = random.Random(SEED + 1)
    pool = [f"{s}-{i}" for s in ("legal", "news", "wiki", "ўзбек") for i in range(1, 121)]
    good = total = ends = steady = 0
    for _ in range(n):
        lex_s = {d: (round(rnd.uniform(0.5, 30), rnd.choice([0, 1, 9])) if rnd.random() < rnd.choice([0.02, 0.4, 0.9]) else 0.0) for d in pool}
        if rnd.random() < 0.05:
            lex_s = dict.fromkeys(pool, 0.0)                              # слов запроса нет нигде
        sem_s = {d: round(rnd.uniform(-0.2, 0.95), rnd.choice([2, 9])) for d in pool}
        by_id = sorted(pool, key=lambda d: d.encode("utf-8"))
        lists = {"lex": sorted((d for d in by_id if lex_s[d] > 0), key=lambda d: -lex_s[d]), "sem": sorted(by_id, key=lambda d: -sem_s[d])}
        scores, highest = {"lex": lex_s, "sem": sem_s}, {"lex": max(lex_s.values()), "sem": max(sem_s.values())}
        chosen = fusion.candidates(lists)
        norm = {k: fusion.normalize({d: scores[k][d] for d in chosen}, highest[k], fusion.LOWEST[k]) for k in scores}
        for alpha in (0, *fusion.ALPHAS, 1):
            got = fusion.weighted(lists, norm, alpha)
            good += same_sum(got, *direct_sum(lists, scores, highest, alpha))
            total += 1
        for alpha, k in ((0, "sem"), (1, "lex")):                         # края: порядок одного из двух поисков
            top = [e["id"] for e in fusion.weighted(lists, norm, alpha)][:min(100, len(lists[k]))]
            ends += top == lists[k][:100]
        more = {"lex": fusion.normalize({d: 2.2 * lex_s[d] for d in chosen}, 2.2 * highest["lex"], 0.0), "sem": norm["sem"]}
        steady += all(abs(x["score"] - y["score"]) < 1e-12 for x, y in zip(fusion.weighted(lists, norm, .4), fusion.weighted(lists, more, .4)))
    bad = check(f"взвешенная сумма: совпало {good} из {total} ({n} пар списков, веса 0; 0,05; …; 1)", good == total)
    bad += check(f"α = 1 даёт порядок лексического списка, α = 0 семантического: {ends} из {2 * n}", ends == 2 * n)
    return bad + check(f"множитель (k₁+1) в BM25 не меняет итоговую оценку: {steady} из {n}", steady == n)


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
    return check(f"объединение по местам: совпало {same} из {n} (равные оценки были в {ties})", same == n)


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
        good = lists = good_sum = sums = 0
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
                # взвешенная сумма: оценки всех документов считаются здесь заново, наибольшая берётся по всей коллекции
                scores = {"lex": ix.scores(v, res["terms"][v]), "sem": sem.matrix @ sem.matrix[i]}
                highest = {k: float(s.max()) for k, s in scores.items()}
                need = set(lex_ids) | set(sem_ids)
                scores = {k: {d: float(s[row[d]]) for d in need} for k, s in scores.items()}
                for alpha in (0, 0.05, 0.3, fusion.ALPHA, 0.95, 1):
                    got = res["wsum"][v] if alpha == fusion.ALPHA else fusion.weighted(res["lists"][v], res["norm"][v], alpha)
                    ok = same_sum(got, *direct_sum({"lex": lex_ids, "sem": sem_ids}, scores, highest, alpha))
                    ok = ok and all(0 <= e["lex"] <= 1 and 0 <= e["sem"] <= 1 + 1e-6 for e in got)
                    ok = ok and [e["places"] for e in sorted(got, key=lambda e: e["id"])] == [e["places"] for e in sorted(fused, key=lambda e: e["id"])]
                    good_sum += ok
                    sums += 1
        bad += check(f"{semantic.MODELS[key]['name']}: запросов {len(picked)}, списков по местам {lists}, верных {good}", good == lists and lists > 0)
        bad += check(f"{semantic.MODELS[key]['name']}: списков по взвешенной сумме {sums} (6 весов), верных {good_sum}", good_sum == sums and sums > 0)
        done += 1
    if not done:
        print("   сохранённых векторов нет: проверка пропущена (сначала embed_docs.py)")
    return bad


def main():
    print(f"1. Примеры вручную. По местам (из каждого списка первые {fusion.DEPTH}, η = {fusion.ETA}):")
    bad = test_example()
    print("   Взвешенная сумма оценок (α — доля лексического поиска):")
    bad += test_example_sum()
    print("2. Правила протокола. По местам:")
    bad += test_rules()
    print("   Взвешенная сумма:")
    bad += test_rules_sum()
    print("3. Случайные списки, сравнение с расчётом другим способом:", flush=True)
    bad += test_random()
    bad += test_random_sum()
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
