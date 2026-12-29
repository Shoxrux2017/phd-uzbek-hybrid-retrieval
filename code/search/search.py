# -*- coding: utf-8 -*-
"""Поиск по готовому индексу: лексические варианты рядом, семантический список и их объединение.

Запуск:   python search.py "qishloq maktabi"          один запрос
          python search.py                             запросы по одному, пустая строка — выход
Параметры: --k 10 (сколько документов показать), --k1 1.2, --b 0.75, --variant u0|u|stem|lemma (один вариант),
           --sem e5|bge (добавить семантический поиск этой моделью и объединение; сначала embed_docs.py),
           --index ПАПКА (по умолчанию search-work/trial/index).
Для каждого варианта показаны термины запроса (в скобках — в скольких документах есть термин) и первые документы:
место, оценка по формуле (2.10), номер, заголовок и вклад каждого слова запроса в оценку.
С параметром --sem после лексических списков идут семантический список и два объединения (fusion.py), для каждого
лексического варианта свои: взвешенная сумма оценок (главное; вес α — доля лексического поиска, параметр --alpha)
и по местам, RRF (проверочное). Показаны места документа в обоих исходных списках, у суммы ещё обе оценки от 0 до 1.
Семантическая модель получает запрос латиницей и со знаками апострофа ‘ и ’ (semantic.query_text); если это
не то же, что введено, вид запроса показан в выводе.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass


def num(x):
    return f"{x:.2f}".replace(".", ",")


def num4(x):
    return f"{x:.4f}".replace(".", ",")


def collect(ix, cards, query, variants, k1, b, sem=None, query_vector=None, depth=None, alpha=None):
    """Все списки по одному запросу. Каждый список: [(id, оценка), ...], не длиннее depth (по умолчанию 100).

    Возвращает словарь: terms[вариант] — термины запроса; lex[вариант] — лексический список;
    sem — семантический список или None. Если семантический список есть, то ещё:
    wsum[вариант] — взвешенная сумма оценок с весом alpha (fusion.weighted; по умолчанию fusion.ALPHA);
    rrf[вариант] — объединение по местам (fusion.rrf); lists[вариант] и norm[вариант] — списки номеров и оценки от 0 до 1:
    по ним та же сумма с другим весом считается без нового поиска: fusion.weighted(lists[v], norm[v], alpha).
    """
    import fusion
    import lexical
    depth = depth or fusion.DEPTH
    alpha = fusion.ALPHA if alpha is None else alpha
    out = {"terms": {}, "lex": {}, "sem": None, "wsum": {}, "rrf": {}, "lists": {}, "norm": {}}
    lex_all = {}
    for v in variants:
        out["terms"][v] = lexical.query_terms(query, cards, v)
        lex_all[v] = ix.scores(v, out["terms"][v], k1, b)
        out["lex"][v] = ix.best(lex_all[v], depth)
    if sem is not None:
        sem_all = sem.scores(query_vector)
        out["sem"] = sem.best(sem_all, depth)
        for v in variants:
            lists = {"lex": [d for d, _ in out["lex"][v]], "sem": [d for d, _ in out["sem"]]}
            both = {"lex": lex_all[v], "sem": sem_all}
            chosen = fusion.candidates(lists)
            out["lists"][v] = lists
            out["norm"][v] = {name: fusion.normalize({d: float(s[ix.row[d]]) for d in chosen}, float(s.max()), fusion.LOWEST[name])
                              for name, s in both.items()}
            out["wsum"][v] = fusion.weighted(lists, out["norm"][v], alpha)
            out["rrf"][v] = fusion.rrf(lists)
    return out


def show(ix, cards, query, variants, k, k1, b, sem=None, model=None, alpha=None):
    import fusion
    import lexical
    from words import split_words
    if not split_words(query):
        print("В запросе нет слов.")
        return
    vector = model.encode_query(query, cards) if sem is not None else None
    alpha = fusion.ALPHA if alpha is None else alpha
    res = collect(ix, cards, query, variants, k1, b, sem, vector, max(k, fusion.DEPTH), alpha)
    row = ix.row
    for v in variants:
        terms = res["terms"][v]
        print(f"\n== {lexical.VARIANT_TITLES[v]}: " + ", ".join(f"{t} ({ix.df(v, t)})" for t in terms))
        if not res["lex"][v]:
            print("   ничего не найдено")
        for place, (doc_id, score) in enumerate(res["lex"][v][:k], 1):
            parts = "; ".join(f"{t} {num(c)}" for t, _, _, f, c in ix.explain(v, terms, doc_id, k1, b) if f)
            print(f"{place:3}. {num(score):>7}  {doc_id:<28} {ix.titles[row[doc_id]][:60]}\n              вклад: {parts}")
    if sem is None:
        return
    name = model.spec["name"]
    print(f"\n== семантический поиск ({name}), близость от -1 до 1")
    import semantic
    from words import clean
    seen = semantic.query_text(query, cards)
    if seen != clean(query):
        print(f"   модель получила запрос в таком виде: {seen}")
    for place, (doc_id, score) in enumerate(res["sem"][:k], 1):
        print(f"{place:3}. {num(score):>7}  {doc_id:<28} {ix.titles[row[doc_id]][:60]}")
    for v in variants:
        both = sum(1 for e in res["rrf"][v] if e["places"]["lex"] and e["places"]["sem"])
        for title, fused in ((f"взвешенная сумма оценок, α = {num(alpha)} (доля лексического поиска)", res["wsum"][v]),
                             ("объединение по местам (RRF)", res["rrf"][v])):
            print(f"\n== {title}: {lexical.VARIANT_TITLES[v]} + {name}")
            print(f"   первые {fusion.DEPTH} мест каждого списка: в лексическом {min(len(res['lex'][v]), fusion.DEPTH)} документов, "
                  f"в семантическом {min(len(res['sem']), fusion.DEPTH)}; разных документов {len(fused)}, из них в обоих списках {both}")
            for place, e in enumerate(fused[:k], 1):
                lex_place, sem_place = (e["places"][key] or f"нет (среди первых {fusion.DEPTH})" for key in ("lex", "sem"))
                print(f"{place:3}. {num4(e['score']):>7}  {e['id']:<28} {ix.titles[row[e['id']]][:60]}")
                if "lex" in e:
                    print(f"              оценки от 0 до 1: лексическая {num4(e['lex'])}, семантическая {num4(e['sem'])}")
                print(f"              места: в лексическом списке {lex_place}, в семантическом {sem_place}")


def main():
    ap = argparse.ArgumentParser(description="Поиск: лексические варианты, семантический список и их объединение")
    ap.add_argument("query", nargs="*", help="запрос; без него программа спрашивает запросы по одному")
    ap.add_argument("--index", default=None)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--k1", type=float, default=None)
    ap.add_argument("--b", type=float, default=None)
    ap.add_argument("--alpha", type=float, default=None, help="вес α взвешенной суммы: доля лексического поиска, от 0 до 1 (по умолчанию 0,5)")
    ap.add_argument("--variant", choices=("u0", "u", "stem", "lemma"), default=None)
    ap.add_argument("--sem", choices=("e5", "bge"), default=None, help="добавить семантический поиск этой моделью и объединение списков")
    args = ap.parse_args()
    if args.alpha is not None and not 0 <= args.alpha <= 1:
        sys.exit("Вес --alpha — число от 0 до 1, например 0.3")
    try:
        import numpy  # noqa: F401
    except ImportError:
        sys.exit("Не установлена библиотека numpy. Команда: py -m pip install numpy")
    import lexical
    from build_index import default_work
    from word_cards import WordCards
    index = args.index or os.path.join(default_work(), "index")
    if not os.path.exists(os.path.join(index, "docs.tsv")):
        sys.exit(f"Нет индекса в папке {index}. Сначала: py build_index.py")
    try:
        cards = WordCards()
        ix = lexical.Index(index)
    except RuntimeError as e:
        sys.exit(str(e))
    k1 = lexical.K1 if args.k1 is None else args.k1
    b = lexical.B if args.b is None else args.b
    variants = (args.variant,) if args.variant else lexical.VARIANTS
    sem = model = None
    if args.sem:
        try:
            import semantic
            print(f"Загружаю модель {semantic.MODELS[args.sem]['name']} (около минуты, дольше при нехватке памяти)…", flush=True)
            model = semantic.Model(args.sem)
            sem = semantic.SemanticIndex(index, args.sem, ix.ids, model.settings())
        except ImportError:
            sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
        except (FileNotFoundError, KeyError, RuntimeError) as e:
            sys.exit(str(e))
    print(f"Документов: {ix.n_docs}; средняя длина {ix.avgdl:.0f} слов; k1 = {num(k1)}, b = {num(b)}")
    if args.query:
        show(ix, cards, " ".join(args.query), variants, args.k, k1, b, sem, model, args.alpha)
        return 0
    while True:
        try:
            query = input("\nЗапрос (пустая строка — выход): ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not query:
            break
        show(ix, cards, query, variants, args.k, k1, b, sem, model, args.alpha)
    return 0


if __name__ == "__main__":
    sys.exit(main())
