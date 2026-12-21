# -*- coding: utf-8 -*-
"""Помощник для автора после смены правила 21.12.2026 (ANNOTATION_GUIDE.md, версия 1.1).

Показывает строки листа набора Б, где ВАША лемма оканчивается так же, как глагол с понудительным залогом:
-t, -tir, -dir, -ir, -ar, -iz, -kaz, -giz, -sat (oʻqit, keltir, qoldir, chiqar, oʻtkaz, koʻrsat ...).

Скрипт ничего не меняет в файле и ничего не подсказывает: ответов программы он не знает и не показывает.
Он смотрит только на окончание леммы, которую написали вы. Существительные и прилагательные вроде
davlat, shahar он пропускает; лишние строки (имена, существительные) возможны. Решаете вы, по правилу из
ANNOTATION_GUIDE.md: уберите аффикс и спросите себя, тот ли это глагол, только «сам», а не «заставить»
или «дать». Тот же (oʻqitmoq — oʻqimoq) — исправьте лемму на короткую (oʻqi). Другой смысл или короткого
глагола нет (oʻtir, kuzat, yarat, chaqir, oʻrgat) — оставьте как есть.

Запуск:  python find_causatives.py
Вывод виден только на вашем экране. В чат его вставлять не нужно.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

LONG = ("tir", "dir", "giz", "g'iz", "kiz", "qiz", "kaz", "qaz", "g'az", "sat")
VOWELS = "aeiou"


def lexicon():
    """Из словаря: слова без пометы «глагол» (davlat, shahar) и глаголы."""
    nonverbs, verbs = set(), set()
    path = os.path.join(HERE, "data", "lexicon.tsv")
    if not os.path.exists(path):
        return nonverbs, verbs
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#") and "\t" in line:
                w, pos = line.rstrip("\n").split("\t")[:2]
                (verbs if "V" in pos.split(",") else nonverbs).add(w)
    return nonverbs, verbs


def key(s):
    s = s.strip().lower()
    for a in "\u2018\u2019\u02bb\u02bc`\u00b4":
        s = s.replace(a, "'")
    return s


def short_forms(lem):
    """Что останется от леммы, если убрать возможный понудительный аффикс (пусто — на такой глагол не похоже)."""
    out = []
    for suf in LONG:
        if lem.endswith(suf) and len(lem) > len(suf) + 1:
            out.append(lem[:-len(suf)])
    if len(lem) >= 4:
        before = lem[:-1]
        if lem.endswith("t") and (before[-1] in VOWELS or before.endswith("o'") or (before[-1] in "ry" and len(before) >= 5)):
            out.append(before)
        for suf in ("ir", "ar", "iz"):
            if lem.endswith(suf) and lem[-3] not in VOWELS and lem[-3] != "'":
                out.append(lem[:-2])
    return out


def main():
    try:
        from openpyxl import load_workbook
    except ImportError:
        sys.exit("Нужен пакет openpyxl: pip install openpyxl")
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "local", "setB_sheet.xlsx")
    if not os.path.exists(path):
        sys.exit("Не найден файл " + path)
    nonverbs, verbs = lexicon()
    ws = load_workbook(path, read_only=True)["Набор Б"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c else "" for c in rows[0]]
    c_id, c_word, c_lemma = head.index("№"), head.index("слово"), head.index("лемма")
    found = 0
    print("Строки, которые стоит посмотреть (№ | слово | ваша лемма):")
    for r in rows[1:]:
        if r[c_lemma] is None or not str(r[c_lemma]).strip():
            continue
        lem = key(str(r[c_lemma]))
        shorts = short_forms(lem)
        if not shorts or (lem in nonverbs and not any(b in verbs for b in shorts)):
            continue                                        # не похоже на такой глагол или это имя вроде davlat
        found += 1
        print(f"  {r[c_id]} | {r[c_word]} | {r[c_lemma]}")
    print(f"Всего строк: {found}. Имена и существительные среди них просто пропустите.")
    print("Где это тот же глагол, только «заставить» или «дать», исправьте лемму в листе на короткую и сохраните файл.")


if __name__ == "__main__":
    main()
