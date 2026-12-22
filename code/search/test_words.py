# -*- coding: utf-8 -*-
"""Проверка правила слов: python test_words.py (ничего не ставит и не скачивает)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from words import split_words, lower_key, APOSTROPHES  # noqa: E402

CASES = [
    ("maktab 2020 A4", ["maktab", "2020", "A4"]),                       # правило 1
    ("o‘zbek oʻzbek o'zbek o`zbek", ["o‘zbek", "oʻzbek", "o'zbek", "o`zbek"]),   # правило 2: внутри слова
    ("ta’lim maʼlum", ["ta’lim", "maʼlum"]),
    ("tog‘ bogʻ, obro‘.", ["tog‘", "bogʻ", "obro‘"]),                   # правило 2: после o, g в конце
    ("‘Paxtakor’ 'salom'", ["Paxtakor", "salom"]),                      # правило 3
    ("ota-ona 2020-yil 5-modda", ["ota", "ona", "2020", "yil", "5", "modda"]),   # правило 4
    ("2020–2021 so‘z — so‘z", ["2020", "2021", "so‘z", "so‘z"]),
    ("10,5 Mail.ru a_b", ["10", "5", "Mail", "ru", "a", "b"]),
    ("yang\u00adrab bosh\u200bqa", ["yangrab", "boshqa"]),              # правило 5
    ("Қишлоғимизда мактаб", ["Қишлоғимизда", "мактаб"]),
    ("«Bunyodkor»ning", ["Bunyodkor", "ning"]),
    ("", []),
]
KEYS = [("Қишлоғимизда", "қишлоғимизда"), ("O‘ZBEK", "o'zbek"), ("Oʻzbek", "o'zbek"), ("o`zbek", "o'zbek"),
        ("Ta’lim", "ta'lim"), ("Tog‘", "tog'")]


def main():
    bad = 0
    for text, want in CASES:
        got = split_words(text)
        if got != want:
            bad += 1
            print("ОШИБКА:", repr(text), "→", got, "нужно", want)
    for word, want in KEYS:
        if lower_key(word) != want:
            bad += 1
            print("ОШИБКА:", word, "→", lower_key(word), "нужно", want)
    if len(APOSTROPHES) != 12:
        bad += 1
        print("ОШИБКА: знаков апострофа должно быть 12")
    norm = os.path.join(HERE, "..", "uzbek-word-normalization")
    if os.path.exists(os.path.join(norm, "udlib.py")):                  # список знаков и запись u0 те же, что в программе нормализации
        sys.path.insert(0, norm)
        import udlib
        if set(udlib.APOSTROPHES) != set(APOSTROPHES):
            bad += 1
            print("ОШИБКА: список знаков апострофа отличается от udlib.py")
        for text, _ in CASES:
            for w in split_words(text):
                if lower_key(w) != udlib.norm_key(w):
                    bad += 1
                    print("ОШИБКА: lower_key и udlib.norm_key расходятся на", w)
    print("Проверок:", len(CASES) + len(KEYS) + 1, "| ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
