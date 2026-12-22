# -*- coding: utf-8 -*-
"""Проверка программы опыта с апострофами: python test_exp_apostrophe.py [файл docs.jsonl]
Модель не загружается.

1. Замена знаков на примерах: меняются только апострофы внутри слов, кавычки и остальной текст остаются.
2. Свойства замены: длина текста не меняется; повторная замена ничего не меняет; слова для лексического
   поиска (words.split_words и lower_key) остаются теми же.
3. Если есть файл документов: отбор отрывков и запросов повторяется точно; в каждом запросе шесть слов из своего
   отрывка и есть слово с апострофом.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import exp_apostrophe as ex  # noqa: E402
from words import lower_key, split_words  # noqa: E402

EXAMPLES = [  # написано, клавиатура, как в законах, как в новостях, без знака
    ("oʻzbek tili", "o'zbek tili", "oʻzbek tili", "o‘zbek tili", "ozbek tili"),
    ("ma'lum qilindi", "ma'lum qilindi", "maʼlum qilindi", "ma’lum qilindi", "malum qilindi"),
    ("O‘zbekiston Respublikasi", "O'zbekiston Respublikasi", "Oʻzbekiston Respublikasi", "O‘zbekiston Respublikasi", "Ozbekiston Respublikasi"),
    ("to`g`ri yo`l", "to'g'ri yo'l", "toʻgʻri yoʻl", "to‘g‘ri yo‘l", "togri yol"),
    ("baland togʻ, taʼlim", "baland tog', ta'lim", "baland togʻ, taʼlim", "baland tog‘, ta’lim", "baland tog, talim"),
    ("‘Xalq soʻzi’ gazetasi", "‘Xalq so'zi’ gazetasi", "‘Xalq soʻzi’ gazetasi", "‘Xalq so‘zi’ gazetasi", "‘Xalq sozi’ gazetasi"),
    ("Ўзбекистон: 2020-yil, 5-modda.", "Ўзбекистон: 2020-yil, 5-modda.", "Ўзбекистон: 2020-yil, 5-modda.", "Ўзбекистон: 2020-yil, 5-modda.", "Ўзбекистон: 2020-yil, 5-modda."),
    ("Sarlavha\nmaʼno va sanʼat", "Sarlavha\nma'no va san'at", "Sarlavha\nmaʼno va sanʼat", "Sarlavha\nma’no va san’at", "Sarlavha\nmano va sanat"),
]
ORDER = ("asis", "ascii", "official", "typo", "none")


def check(name, ok, details=""):
    print(f"   {'верно' if ok else 'ОШИБКА'}: {name}" + (f" ({details})" if details and not ok else ""))
    return 0 if ok else 1


def test_examples():
    wrong = [(e[0], f, ex.to_form(e[0], f)) for e in EXAMPLES for f, want in zip(ORDER, e) if ex.to_form(e[0], f) != want]
    return check(f"примеры: {len(EXAMPLES)} текстов в пяти видах", not wrong, str(wrong[:2]))


def test_properties(texts):
    bad = 0
    signs = ("ascii", "official", "typo")
    bad += check("длина текста не меняется", all(len(ex.to_form(t, f)) == len(ex.to_form(t, "asis")) for t in texts for f in signs))
    bad += check("повторная замена ничего не меняет", all(ex.to_form(ex.to_form(t, f), f) == ex.to_form(t, f) for t in texts for f in ORDER))
    bad += check("замена через другой вид даёт то же", all(ex.to_form(ex.to_form(t, g), f) == ex.to_form(t, f) for t in texts for f in signs for g in signs))
    keys = lambda t: [lower_key(w) for w in split_words(t)]
    bad += check("слова для лексического поиска те же", all(keys(ex.to_form(t, f)) == keys(t) for t in texts for f in signs))
    outside = lambda t: ex.WORD_RE.sub("", t)
    bad += check("текст между словами не меняется", all(outside(ex.to_form(t, f)) == outside(ex.clean(t)) for t in texts for f in ORDER))
    return bad


def test_selection(path):
    from build_index import read_docs
    docs = list(read_docs(path))
    a, counts = ex.select(docs, 100)
    b, _ = ex.select(list(reversed(docs)), 100)
    bad = check(f"отбор повторяется точно: отрывков {len(a)} ({', '.join(f'{s} {counts[s][0]} из {counts[s][1]}' for s in ex.SOURCES)})",
                [(x["id"], x["query"]) for x in a] == [(x["id"], x["query"]) for x in b] and len({x["id"] for x in a}) == len(a))
    ok_q = all(len(split_words(x["query"])) == ex.QUERY_WORDS and any(ex.has_apostrophe(w) for w in split_words(x["query"]))
               and " ".join(split_words(x["query"])) in " ".join(split_words(x["passage"])) for x in a)
    bad += check("в каждом запросе шесть слов подряд из своего отрывка, есть слово с апострофом", ok_q)
    bad += check(f"в отрывке не больше {ex.PASSAGE_WORDS} слов",
                 all(len(split_words(x["passage"])) <= ex.PASSAGE_WORDS for x in a))
    bad += test_properties([ex.passage_text(x, "asis") for x in a] + [x["query"] for x in a])
    return bad


def main():
    print("1. Замена знаков на примерах:")
    bad = test_examples()
    print("2. Свойства замены (на примерах):")
    bad += test_properties([e[0] for e in EXAMPLES])
    from build_index import default_work
    path = sys.argv[1] if len(sys.argv) >= 2 else os.path.join(default_work(), "docs.jsonl")
    if os.path.exists(path):
        print(f"3. Отбор отрывков и запросов, файл {path}:")
        bad += test_selection(path)
    else:
        print("3. Файла документов нет: проверка отбора пропущена.")
    print("Ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
