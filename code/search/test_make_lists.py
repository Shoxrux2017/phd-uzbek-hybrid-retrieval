# -*- coding: utf-8 -*-
"""Проверка программы списков для оценщиков (make_lists.py): python test_make_lists.py [--collection | --docs ФАЙЛ --index ПАПКА]
Модели не загружаются: запросом служит заголовок документа, вектором запроса — сохранённый вектор этого документа.
Запросы эксперимента не читаются.

1. Состав: какие списки и на какую глубину читают на пробном и на итоговом запросе (протокол v0.2, 13.2 и 13.4).
2. Все списки пробного и итогового запроса пересчитаны другим способом (numpy, без fusion.py и search.py) и совпали.
3. Набор: в нём ровно первые места этих списков, без повторов; тексты те же, что в коллекции.
4. Что скрыто от оценщика (13.5): в файле только запрос, номер, заголовок и текст; порядок случайный и не зависит от места;
   в окно не печатаются ни запросы, ни номера фрагментов.
5. Дочитывание: прежние фрагменты не повторяются, вместе с прежними получается полный набор.
6. Отказы: итоговые запросы без настроек; чужой файл коллекции; готовый набор не перезаписывается; ошибки в файле запросов.
7. Объём чтения (--count) равен числу фрагментов в наборе.
"""
import argparse
import contextlib
import gc
import io
import json
import os
import random
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_lists as M  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

SEED = 20261229


def check(name, ok, details=""):
    print(f"   {'верно' if ok else 'ОШИБКА'}: {name}" + (f" ({details})" if details and not ok else ""), flush=True)
    return 0 if ok else 1


def stops(call):
    try:
        call()
    except M.Stop:
        return True
    return False


def top(scores, k, positive=False):
    at = np.flatnonzero(scores > 0) if positive else np.arange(len(scores))
    return at[np.lexsort((at, -scores[at]))][:k]


def other_way(ix, cards, voice, text, near, plan, k1, b):
    """Те же списки, посчитанные заново по протоколу: BM25 и близость — массивы, объединения — на numpy.
    near: {модель: близость запроса ко всем документам}."""
    import lexical
    terms = {v: [cards.card(lexical.lower_key(w))[v] if v != "u0" else lexical.lower_key(w) for w in lexical.split_words(text)] for v in M.LEXICAL}
    lex = {v: ix.scores(v, terms[v], k1, b) for v in M.LEXICAL}
    out = {}
    for name in plan:
        p = name.split("|")
        if name in M.LEXICAL:
            at = top(lex[name], 100, True)
        elif p[0] == "bm25":
            at = top(ix.scores(p[1], terms[p[1]], float(p[2]), float(p[3])), 100, True)
        elif p[0] == "control":
            at = top(ix.scores(p[1], terms[p[1]], {0.6: 0.9, 0.9: 1.2, 1.2: 1.5, 1.5: 1.2}[k1], b), 100, True)
        elif p[0] == "voice":
            words = [voice.cards.card(lexical.lower_key(w))["lemma"] for w in lexical.split_words(text)]
            at = top(voice.scores("lemma", words, k1, b), 100, True)
        else:
            key, v = (name, None) if name in M.MODELS else (p[1], p[2])
            sem = near[key].astype(np.float64)
            first = top(sem, 100)
            if v is None:
                at = first
            else:
                words = top(lex[v], 100, True)
                both = np.union1d(words, first)                       # номера идут в порядке id
                if p[0] == "rrf":
                    s = np.zeros(ix.n_docs, dtype=object)             # целые числа: 1/(60 + r) = (общее кратное)/(60 + r)
                    whole = int(np.lcm.reduce(np.arange(61, 161, dtype=object)))
                    for lst in (words, first):
                        for r, d in enumerate(lst, 1):
                            s[d] += whole // (60 + r)
                    at = np.array(sorted(both, key=lambda d: (-s[d], d)), dtype=int)
                else:
                    a = float(p[3])
                    high = lex[v].max()
                    x = lex[v][both] / high if high > 0 else np.zeros(len(both))
                    y = (sem[both] + 1) / (sem.max() + 1)
                    s = a * x + (1 - a) * y
                    at = both[np.lexsort((both, -s))]
        out[name] = [ix.ids[i] for i in at]
    return out


def test_plans():
    print("1. Состав чтения:")
    t, f = M.trial_plan(50), M.final_plan(30, "bge", 0.3)
    kinds = lambda plan: {(n.split("|")[0], d): sum(1 for m, e in plan.items() if (m.split("|")[0], e) == (n.split("|")[0], d)) for n, d in plan.items()}
    bad = check("пробный: шесть главных списков до места 50; до места 10 — BM25 при 12 парах (36), суммы с 19 весами (114), по местам (6)",
                kinds(t) == {("u", 50): 1, ("stem", 50): 1, ("lemma", 50): 1, ("u0", 50): 1, ("e5", 50): 1, ("bge", 50): 1,
                             ("bm25", 10): 36, ("wsum", 10): 114, ("rrf", 10): 6}, str(kinds(t)))
    bad += check("итоговый: до места k — четыре лексических, три контрольных, две модели, три гибрида; до места 10 — три гибрида второй модели и три по местам",
                 kinds(f) == {("u", 30): 1, ("stem", 30): 1, ("lemma", 30): 1, ("u0", 30): 1, ("control", 30): 3, ("bge", 30): 1, ("e5", 30): 1,
                              ("wsum", 30): 3, ("wsum", 10): 3, ("rrf", 10): 3} and all("bge" in n for n, d in f.items() if n[:3] == "rrf" or (n[:4] == "wsum" and d == 30)), str(kinds(f)))
    return bad + check("контрольное k1: 0,6 → 0,9; 0,9 → 1,2; 1,2 → 1,5; 1,5 → 1,2", [M.neighbour(x) for x in M.K1S] == [0.9, 1.2, 1.5, 1.2])


def read_set(folder):
    with open(os.path.join(folder, "fragments.jsonl"), encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    with open(os.path.join(folder, "runs.json"), encoding="utf-8") as f:
        runs = json.load(f)["runs"]
    by = {}
    for r in rows:
        by.setdefault(r["q"], []).append(r)
    return rows, runs, by


def main():
    import lexical
    import semantic
    from screen import resolve_paths
    from voice import VoiceIndex
    from word_cards import WordCards
    ap = argparse.ArgumentParser(description="Проверка списков для оценщиков")
    ap.add_argument("--collection", action="store_true")
    ap.add_argument("--docs", default=None)
    ap.add_argument("--index", default=None)
    args = ap.parse_args()
    try:
        docs, index = resolve_paths(args.docs, args.index, args.collection)
        cards, ix = WordCards(), lexical.Index(index)
    except (FileNotFoundError, RuntimeError) as e:
        print("ОШИБКА:", e)
        return 1
    bad = test_plans()
    voice_folder = os.path.join(os.path.dirname(os.path.abspath(index)), "index_voice")
    if any(not os.path.exists(os.path.join(semantic.store_dir(index, m), "settings.json")) for m in M.MODELS) or not os.path.exists(os.path.join(voice_folder, "meta.json")):
        print("2–7. Рядом с индексом нет векторов обеих моделей или второго индекса: проверка на списках пропущена.")
        print("Ошибок:", bad)
        return 1 if bad else 0
    voice = VoiceIndex(voice_folder)
    rnd = random.Random(SEED)
    picked = [i for i in rnd.sample(range(ix.n_docs), 200) if len(lexical.split_words(ix.titles[i])) >= 2][:10]
    queries = [(f"t{n:02}", ix.titles[i]) for n, i in enumerate(picked, 1)]
    queries += [("t11", "xat yozdirish"), ("t12", "qwrtpsd zxcvbnm")]      # понудительный глагол; слов нет в коллекции
    rows_of = picked + rnd.sample(range(ix.n_docs), 2)
    vectors, near = {}, {}
    for m in M.MODELS:                                          # матрицы векторов по одной: обе сразу занимают много памяти
        sem = semantic.SemanticIndex(index, m, ix.ids)
        vectors[m] = {q: sem.matrix[i].copy() for (q, _), i in zip(queries, rows_of)}
        near[m] = {q: sem.scores(v) for q, v in vectors[m].items()}
        del sem
        gc.collect()

    def encoder(key, qs, _):
        return [vectors[key][q] for q, _ in qs], None

    screen = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        folder = lambda name: os.path.join(tmp, name)

        def make(name, plan, k, k1=1.2, b=0.75, **more):
            with contextlib.redirect_stdout(screen):
                return M.make(index, docs, queries, plan, k, k1, b, folder(name), encoder=encoder, **more)

        report = make("a", M.trial_plan(20), 20)
        make("final", M.final_plan(30, "bge", 0.3), 30, 0.9, 0.5, final=True)
        print("2. Списки, посчитанные другим способом:", flush=True)
        for name, plan, k, k1, b in (("a", M.trial_plan(20), 20, 1.2, 0.75), ("final", M.final_plan(30, "bge", 0.3), 30, 0.9, 0.5)):
            rows, runs, by = read_set(folder(name))
            good = total = exact = 0
            for qid, text in queries:
                whole = {**plan, "voice|lemma": k} if qid in report["voice_queries"] else plan
                want = other_way(ix, cards, voice, text, {m: near[m][qid] for m in M.MODELS}, whole, k1, b)
                for n, depth in whole.items():
                    total += 1
                    good += runs[qid].get(n) == want[n][:len(runs[qid].get(n, ()))] and len(runs[qid][n]) >= min(depth, len(want[n]))
                exact += {r["id"] for r in by.get(qid, [])} == {d for n, depth in whole.items() for d in want[n][:depth]} and set(runs[qid]) == set(whole)
            bad += check(f"{'пробные' if name == 'a' else 'итоговые'} запросы: списков верно {good} из {total}", good == total)
            bad += check(f"   в наборе ровно первые места этих списков: запросов {exact} из {len(queries)}", exact == len(queries))
        print("3. Набор:")
        rows, runs, by = read_set(folder("a"))
        bad += check("фрагменты одного запроса не повторяются, номера идут подряд с 1",
                     all(len({r["id"] for r in x}) == len(x) and [r["n"] for r in x] == list(range(1, len(x) + 1)) for x in by.values()))
        wanted = {r["id"] for r in rows}
        real = {}
        with open(docs, encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                if d["id"] in wanted:
                    real[d["id"]] = (d.get("title") or "", d.get("text") or "")
        bad += check(f"заголовки и тексты те же, что в коллекции ({len(real)} фрагментов)", all((r["title"], r["text"]) == real[r["id"]] for r in rows))
        lemmas = lambda c, text: [c.card(lexical.lower_key(w))["lemma"] for w in lexical.split_words(text)]
        voiced = [q for q, text in queries if lemmas(cards, text) != lemmas(voice.cards, text)]
        bad += check(f"запросы с понудительным глаголом найдены ({len(voiced)}), второй индекс прочитан только для них",
                     report["voice_queries"] == voiced and "t11" in voiced and "t12" not in voiced and [q for q, _ in queries if "voice|lemma" in runs[q]] == voiced,
                     str(report["voice_queries"]))
        bad += check("запрос, слов которого нет в коллекции: фрагменты только от поиска по смыслу", runs["t12"]["u"] == [] and len(by["t12"]) > 0)
        print("4. Что скрыто от оценщика:")
        bad += check("в файле только q, n, id, title, text", all(set(r) == {"q", "n", "id", "title", "text"} for r in rows))
        places = [next(r["n"] for r in by[q] if r["id"] == runs[q]["lemma"][0]) / len(by[q]) for q in by if runs[q]["lemma"]]
        bad += check("первый по леммам фрагмент стоит в разных местах списка", max(places) - min(places) > 0.4 and 0.2 < sum(places) / len(places) < 0.8,
                     str([round(x, 2) for x in places]))
        with open(os.path.join(folder("a"), "fragments.jsonl"), "rb") as f:
            before = f.read()
        orders = [[r["id"] for r in x] for x in by.values()]
        bad += check("порядок не по номерам фрагментов", all(x != sorted(x) and x != sorted(x, reverse=True) for x in orders))
        again = make("a2", M.trial_plan(20), 20)
        with open(os.path.join(folder("a2"), "fragments.jsonl"), "rb") as f:
            bad += check("повторный запуск даёт тот же набор", f.read() == before and again["fragments_sha256"] == report["fragments_sha256"])
        said = screen.getvalue()
        bad += check("в окно не попали ни запросы, ни номера фрагментов", bool(said) and not any(t in said for _, t in queries) and not any(d in said for d in wanted))
        print("5. Дочитывание:")
        make("less", M.trial_plan(10), 10)
        part = make("rest", M.trial_plan(20), 20, minus=[folder("less")])
        pairs = lambda name: {(r["q"], r["id"]) for r in read_set(folder(name))[0]}
        less, rest = pairs("less"), pairs("rest")
        bad += check(f"новых {len(rest)}, прежних {len(less)}, повторов нет, вместе — весь набор", not less & rest and less | rest == pairs("a") and part["read_before"] == len(less))
        print("6. Отказы:")
        bad += check("готовый набор не перезаписывается", stops(lambda: make("a", M.trial_plan(30), 30)))
        with open(os.path.join(folder("a"), "fragments.jsonl"), "rb") as f:
            bad += check("   и остаётся прежним", f.read() == before)
        other = folder("docs.jsonl")
        with open(other, "w", encoding="utf-8") as f:
            f.write('{"id": "x", "title": "", "text": "matn"}\n')
        bad += check("чужой файл коллекции", stops(lambda: M.texts_of(other, {"x"}, "0" * 64)))
        for title, body in (("пустой запрос", '{"id": "a", "query": " "}\n'), ("номер повторён", '{"id": "a", "query": "x"}\n{"id": "a", "query": "y"}\n')):
            with open(folder("q.jsonl"), "w", encoding="utf-8") as f:
                f.write(body)
            bad += check(f"файл запросов: {title}", stops(lambda: M.read_queries(folder("q.jsonl"))))
        with open(folder("test_x.jsonl"), "w", encoding="utf-8") as f:
            f.write('{"id": "a", "query": "x", "need": "СЕКРЕТ", "answer": "СЕКРЕТ"}\n')
        bad += check("из файла запросов берутся только номер и запрос", M.read_queries(folder("test_x.jsonl")) == [("a", "x")])
        argv, codes = sys.argv, []
        for extra in (["--k", "20", "--out", folder("z")], ["--final", "--out", folder("z")], ["--final", "--count"]):
            sys.argv = ["make_lists.py", "--queries", folder("test_x.jsonl"), "--docs", docs, "--index", index] + extra
            with contextlib.redirect_stdout(io.StringIO()):
                codes.append(M.main())
        sys.argv = argv
        bad += check("итоговые запросы без зафиксированных настроек не запускаются", codes == [1, 1, 1] and not os.path.exists(folder("z")), str(codes))
        print("7. Объём чтения:")
        with contextlib.redirect_stdout(screen):
            table = M.count(index, queries, 1.2, 0.75, encoder=encoder)
        bad += check("при 20 местах столько же, сколько в наборе", table[20]["пробный"] == [report["per_query"][q] for q, _ in queries])
        grow = all(table[a]["пробный"][i] <= table[c]["пробный"][i] for a, c in ((20, 30), (30, 40), (40, 50)) for i in range(len(queries)))
        bad += check("чем глубже, тем не меньше", grow)
    print("Ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
