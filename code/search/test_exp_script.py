# -*- coding: utf-8 -*-
"""Проверка программы опыта с письменностью: python test_exp_script.py [файл коллекции docs.jsonl]
Модель не загружается. Нужна зафиксированная программа нормализации (как для лексического поиска).

1. Перевод в латиницу на примерах: для отрывков (знаки ʻ и ʼ) и для запросов (знак ').
2. Свойства перевода: кириллических букв не остаётся; текст между словами и число слов не меняются; повторный
   перевод ничего не меняет; единая запись каждого слова (лексический поиск) остаётся той же; латинский текст не меняется.
3. Если есть файл коллекции: отбор кириллических отрывков и запросов повторяется точно; от каждого документа одна
   часть; в запросе шесть слов подряд из своей части, не меньше пяти из них кириллические; свойства перевода на них.
   Для уточняющего расчёта: отбор латинских частей коллекции повторяется точно, доли источников 2 : 1 : 1.
4. Подсчёт мест своего отрывка на маленьком примере, посчитанном вручную.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import exp_script as ex  # noqa: E402
from cards import Cards  # noqa: E402
from words import WORD_RE, clean, lower_key, split_words  # noqa: E402

EXAMPLES = [  # кириллица, отрывок в переводе, запрос в переводе
    ("Ўзбекистон Республикаси", "Oʻzbekiston Respublikasi", "O'zbekiston Respublikasi"),
    ("қишлоқ хўжалиги", "qishloq xoʻjaligi", "qishloq xo'jaligi"),
    ("АҚШ президенти", "AQSH prezidenti", "AQSH prezidenti"),
    ("Тошкент шаҳрида 2020 йил 5 майда", "Toshkent shahrida 2020 yil 5 mayda", "Toshkent shahrida 2020 yil 5 mayda"),
    ("мўъжиза маълум бўлди", "moʻjiza maʼlum boʻldi", "mo'jiza ma'lum bo'ldi"),
    ("Ғалаба куни, Европа!", "Gʻalaba kuni, Yevropa!", "G'alaba kuni, Yevropa!"),
    ("«Халқ сўзи» газетаси: конституция, цирк.", "«Xalq soʻzi» gazetasi: konstitutsiya, sirk.", "«Xalq so'zi» gazetasi: konstitutsiya, sirk."),
    ("Ёшлар ва чўл\nЯнги йўл", "Yoshlar va choʻl\nYangi yoʻl", "Yoshlar va cho'l\nYangi yo'l"),
    ("aхborot хizmati", "axborot xizmati", "axborot xizmati"),                     # кириллическая х внутри латинского слова
    ("o‘zbek tili va ma’naviyat", "o‘zbek tili va ma’naviyat", "o‘zbek tili va ma’naviyat"),   # латиница не меняется
]


def check(name, ok, details=""):
    print(f"   {'верно' if ok else 'ОШИБКА'}: {name}" + (f" ({details})" if details and not ok else ""))
    return 0 if ok else 1


def test_examples(cards):
    wrong = []
    for src, doc, query in EXAMPLES:
        got = (ex.text_to_latin(src, cards, ex.DOC_SIGNS), ex.text_to_latin(src, cards, ex.QUERY_SIGNS))
        if got != (doc, query):
            wrong.append((src, got))
    return check(f"примеры: {len(EXAMPLES)} текстов для отрывка и для запроса", not wrong, str(wrong[:2]))


def test_properties(cards, texts):
    bad, left, words = 0, 0, 0
    same_words = same_between = twice = same_u = True
    for t in texts:
        for signs in (ex.DOC_SIGNS, ex.QUERY_SIGNS):
            u = ex.text_to_latin(t, cards, signs)
            a, b = WORD_RE.findall(clean(t)), WORD_RE.findall(u)
            same_words &= len(a) == len(b)
            same_between &= WORD_RE.sub("", clean(t)) == WORD_RE.sub("", u)
            twice &= ex.text_to_latin(u, cards, signs) == u
            same_u &= [cards.card(lower_key(w))["u"] for w in split_words(t)] == [cards.card(lower_key(w))["u"] for w in split_words(u)]
            if signs == ex.DOC_SIGNS:
                left += sum(ex.is_cyr(c) for c in u)
                words += len(a)
    # буквы не из узбекского алфавита (в иностранных именах) программа нормализации не переводит: допускаем до 1 на 1 000 слов
    bad += check(f"кириллических букв после перевода осталось {left} на {words} слов", left <= words / 1000, "больше 1 на 1 000 слов")
    bad += check("число слов не меняется", same_words)
    bad += check("текст между словами не меняется", same_between)
    bad += check("повторный перевод ничего не меняет", twice)
    bad += check("единая запись каждого слова та же", same_u)
    return bad


def test_selection(cards, path):
    from build_index import read_docs
    docs = [d for d in read_docs(path) if d.get("source") == "web"]          # остальные части программа опыта пропускает
    a, eligible = ex.select_cyr(docs, 300)
    b, _ = ex.select_cyr(list(reversed(docs)), 300)
    bad = check(f"отбор повторяется точно: отрывков {len(a)} из {eligible} подходящих документов",
                [(x["id"], x["query"]) for x in a] == [(x["id"], x["query"]) for x in b] and len(a) > 0)
    parent = {d["id"]: d.get("parent") or d["id"] for d in docs}
    bad += check(f"от каждого документа одна часть (частей источника web в файле {len(docs)})",
                 len({parent[x["id"]] for x in a}) == len(a) and all(x["id"] in parent for x in a))
    ok = all(len(split_words(x["query"])) == ex.QUERY_WORDS and sum(ex.cyr_word(w) for w in split_words(x["query"])) >= ex.MIN_CYR_WORDS
             and " ".join(split_words(x["query"])) in " ".join(split_words(x["passage"])) for x in a)
    bad += check("в каждом запросе шесть слов подряд из своей части, не меньше пяти кириллических", ok)
    bad += test_properties(cards, [x["title"] + "\n" + x["passage"] for x in a] + [x["query"] for x in a])
    return bad


def test_latin_parts(path, trial_path, n=900):
    """Латинские части коллекции для уточняющего расчёта (--latin-parts)."""
    import exp_apostrophe as apo
    from build_index import read_docs
    skip = {x["id"] for x in apo.select(read_docs(trial_path), 100)[0]}
    a, ready = ex.select_lat_parts(lambda: read_docs(path), n, skip)
    b, _ = ex.select_lat_parts(lambda: read_docs(path), n, skip)
    count = {s: sum(x["source"] == s for x in a) for s in ready}
    want = {"news": n // 2, "wiki": n // 4, "legal": n - n // 2 - n // 4}
    bad = check(f"отбор повторяется точно: частей {len(a)} ({', '.join(f'{s} {count[s]} из {ready[s]} документов' for s in ready)})",
                [(x["id"], x["query"]) for x in a] == [(x["id"], x["query"]) for x in b] and len(a) > 0)
    bad += check("новости, Википедия и законы как 2 : 1 : 1 (или все подходящие документы источника)",
                 all(count[s] == min(want[s], ready[s]) for s in ready))
    parent = {}
    for d in read_docs(path):
        if d.get("source") in ready:
            parent[d["id"]] = d.get("parent") or d["id"]
    bad += check("от каждого документа одна часть; документы латинских отрывков опыта с апострофами не взяты",
                 len({parent[x["id"]] for x in a}) == len(a) and not any(parent[x["id"]] in skip or x["id"] in skip for x in a))
    ok = all(len(split_words(x["query"])) == ex.QUERY_WORDS and sum(ex.lat_word(w) for w in split_words(x["query"])) >= ex.MIN_CYR_WORDS
             and " ".join(split_words(x["query"])) in " ".join(split_words(x["passage"])) for x in a)
    bad += check("в каждом запросе шесть слов подряд из своей части, не меньше пяти латинских", ok)
    return bad


def test_ranks():
    """Места на маленьком примере: четыре отрывка, три запроса; равная близость — в порядке номеров."""
    import numpy as np
    pool = np.array([[1, 0], [0, 1], [1, 0], [0.6, 0.8]], np.float32)
    q = np.array([[1, 0], [0, 1], [0.6, 0.8]], np.float32)
    r, own, top = ex.ranks(q, pool, np.array([2, 1, 0]))
    return check("места 2, 1, 3; на первом месте отрывки 0, 1, 3", r.tolist() == [2, 1, 3] and top.tolist() == [0, 1, 3]
                 and [round(float(x), 2) for x in own] == [1.0, 1.0, 0.6], f"{r.tolist()} {top.tolist()}")


def main():
    cards = Cards()
    print("1. Перевод в латиницу на примерах:")
    bad = test_examples(cards)
    print("2. Свойства перевода (на примерах):")
    bad += test_properties(cards, [e[0] for e in EXAMPLES])
    from build_index import default_work
    path = sys.argv[1] if len(sys.argv) >= 2 else os.path.join(os.path.dirname(os.path.dirname(default_work())), "collection", "docs.jsonl")
    if os.path.exists(path):
        print(f"3. Отбор кириллических отрывков, файл {path}:", flush=True)
        bad += test_selection(cards, path)
        trial = os.path.join(default_work(), "docs.jsonl")
        if os.path.exists(trial):
            print("   латинские части коллекции для уточняющего расчёта (около минуты):", flush=True)
            bad += test_latin_parts(path, trial)
    else:
        print("3. Файла коллекции нет: проверка отбора пропущена.")
    print("4. Подсчёт мест на маленьком примере:")
    try:
        bad += test_ranks()
    except ImportError:
        print("   пропущено: не установлена библиотека numpy")
    print("Ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
