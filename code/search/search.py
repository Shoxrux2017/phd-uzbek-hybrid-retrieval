# -*- coding: utf-8 -*-
"""Лексический поиск по готовому индексу: четыре варианта рядом.

Запуск:   python search.py "qishloq maktabi"          один запрос
          python search.py                             запросы по одному, пустая строка — выход
Параметры: --k 10 (сколько документов показать), --k1 1.2, --b 0.75, --variant u0|u|stem|lemma (один вариант),
           --sem e5|bge (добавить семантический поиск этой моделью; сначала embed_docs.py),
           --index ПАПКА (по умолчанию search-work/trial/index).
Для каждого варианта показаны термины запроса (в скобках — в скольких документах есть термин) и первые документы:
место, оценка по формуле (2.10), номер, заголовок и вклад каждого слова запроса в оценку.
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


def words_in(query):
    from words import split_words
    return bool(split_words(query))


def num(x):
    return f"{x:.2f}".replace(".", ",")


def show_semantic(ix, sem, model, query, k):
    print(f"\n== семантический поиск ({model.spec['name']}), близость от -1 до 1")
    for place, (doc_id, score) in enumerate(sem.search(model.encode_query(query), k), 1):
        i = ix.ids.index(doc_id)
        print(f"{place:3}. {num(score):>7}  {doc_id:<28} {ix.titles[i][:60]}")


def show(ix, cards, query, variants, k, k1, b):
    import lexical
    from words import split_words
    if not split_words(query):
        print("В запросе нет слов.")
        return
    for v in variants:
        terms = lexical.query_terms(query, cards, v)
        print(f"\n== {lexical.VARIANT_TITLES[v]}: " + ", ".join(f"{t} ({ix.df(v, t)})" for t in terms))
        found = ix.search(v, terms, k, k1, b)
        if not found:
            print("   ничего не найдено")
        for place, (doc_id, score) in enumerate(found, 1):
            title = ix.titles[ix.ids.index(doc_id)][:60]
            parts = "; ".join(f"{t} {num(c)}" for t, _, _, f, c in ix.explain(v, terms, doc_id, k1, b) if f)
            print(f"{place:3}. {num(score):>7}  {doc_id:<28} {title}\n              вклад: {parts}")


def main():
    ap = argparse.ArgumentParser(description="Лексический поиск: четыре варианта рядом")
    ap.add_argument("query", nargs="*", help="запрос; без него программа спрашивает запросы по одному")
    ap.add_argument("--index", default=None)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--k1", type=float, default=None)
    ap.add_argument("--b", type=float, default=None)
    ap.add_argument("--variant", choices=("u0", "u", "stem", "lemma"), default=None)
    ap.add_argument("--sem", choices=("e5", "bge"), default=None, help="добавить семантический поиск этой моделью")
    args = ap.parse_args()
    try:
        import numpy  # noqa: F401
    except ImportError:
        sys.exit("Не установлена библиотека numpy. Команда: py -m pip install numpy")
    import lexical
    from build_index import default_work
    from cards import Cards
    index = args.index or os.path.join(default_work(), "index")
    if not os.path.exists(os.path.join(index, "docs.tsv")):
        sys.exit(f"Нет индекса в папке {index}. Сначала: py build_index.py")
    try:
        cards = Cards()
    except RuntimeError as e:
        sys.exit(str(e))
    ix = lexical.Index(index)
    k1 = lexical.K1 if args.k1 is None else args.k1
    b = lexical.B if args.b is None else args.b
    variants = (args.variant,) if args.variant else lexical.VARIANTS
    sem = model = None
    if args.sem:
        try:
            import semantic
            print(f"Загружаю модель {semantic.MODELS[args.sem]['name']} (около минуты, дольше при нехватке памяти)…", flush=True)
            model = semantic.Model(args.sem)
            sem = semantic.SemanticIndex(index, args.sem, ix.ids)
        except ImportError:
            sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
        except (FileNotFoundError, KeyError, RuntimeError) as e:
            sys.exit(str(e))
    print(f"Документов: {ix.n_docs}; средняя длина {ix.avgdl:.0f} слов; k1 = {num(k1)}, b = {num(b)}")
    if args.query:
        show(ix, cards, " ".join(args.query), variants, args.k, k1, b)
        if sem is not None:
            show_semantic(ix, sem, model, " ".join(args.query), args.k)
        return 0
    while True:
        try:
            query = input("\nЗапрос (пустая строка — выход): ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not query:
            break
        show(ix, cards, query, variants, args.k, k1, b)
        if sem is not None and words_in(query):
            show_semantic(ix, sem, model, query, args.k)
    return 0


if __name__ == "__main__":
    sys.exit(main())
