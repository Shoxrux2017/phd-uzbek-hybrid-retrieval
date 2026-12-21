# -*- coding: utf-8 -*-
"""Повторная проверка спорных слов набора Б (после итоговой оценки; дополнительная цифра).

Главные цифры (REPORT.md) остаются как есть. Здесь автор ещё раз смотрит слова, где его лемма не совпала
хотя бы с одной программой. Названия программ ему не показываются: только слово, предложение, его лемма
и другие ответы в алфавитном порядке. Ответы программ взяты из results/errors_B.csv (итоговый запуск)
и больше не пересчитываются; меняется только эталон.

    python recheck_setB.py make     # создать local/setB_recheck.xlsx (предложения есть только в local/)
    python recheck_setB.py score    # после заполнения: results/recheck_B.md и results/recheck_B.json
"""
import collections
import csv
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import norm_key  # noqa: E402

PROGRAMS = ("алгоритм", "UzMorphAnalyser", "UzbekLemma", "GibridStemUz")
SHEET = os.path.join(HERE, "local", "setB_sheet.xlsx")
RECHECK = os.path.join(HERE, "local", "setB_recheck.xlsx")
ANSWERS = os.path.join(HERE, "results", "errors_B.csv")

RULES = [
    "Повторная проверка спорных слов набора Б",
    "",
    "Здесь 145 слов, где ваша лемма не совпала хотя бы с одной из четырёх программ. Какая программа что ответила, не показано.",
    "Варианты в столбце «Другие ответы» стоят по алфавиту. Среди них могут быть и верные, и совсем неверные.",
    "",
    "Как заполнять:",
    "1. Прочитайте слово в предложении и свою лемму.",
    "2. Если ваша лемма верна по правилам (ANNOTATION_GUIDE.md; для залога — правило ниже), ничего не пишите.",
    "3. Если вы ошиблись, напишите верную лемму в столбец «Новая лемма». Можно взять вариант из «Других ответов» или написать свой.",
    "4. Если по предложению подходят две леммы, вторую напишите в «Второй вариант».",
    "5. Если слово всё-таки нельзя размечать, напишите в «Новая лемма»: не узбекское, опечатка или не слово.",
    "",
    "Правило для глаголов (решение автора 21.12.2026: для поиска понудительный залог ОСТАВЛЯЕМ, как в правиле 1.0):",
    "Кусочек -t, -tir, -dir, -ir, -ar, -iz, -kaz, -giz, -sat («заставить / дать сделать») оставляем: keltirdi → keltir, chiqardi → chiqar, oʻqitdi → oʻqit, koʻrsatdi → koʻrsat.",
    "Кусочек -il, -in, -l, -n («быть сделанным»: yozildi, qilindi) снимаем: yozildi → yoz, oʻqitildi → oʻqit, koʻrsatilmagan → koʻrsat.",
    "Глаголы от существительного (-la, -lan, -lash, -lashtir) остаются целиком: gʻazablandi → gʻazablan, birlashdi → birlash.",
    "",
    "Это дополнительная проверка: главные цифры отчёта не меняются. Новые цифры будут показаны рядом, отдельной строкой.",
]


def disp(s):
    """Запись для показа: o‘ g‘ и ’ в остальных местах; ответ на -moq показывается без -moq."""
    k = norm_key(s)
    if k.endswith("moq") and len(k) > 4:
        k = k[:-3]
    out = []
    for i, ch in enumerate(k):
        if ch == "'":
            out.append("‘" if i > 0 and k[i - 1] in "og" else "’")
        else:
            out.append(ch)
    return "".join(out)


def same(a, g):
    a, g = norm_key(a or ""), norm_key(g or "")
    return bool(g) and (a == g or (a.endswith("moq") and a[:-3] == g))


def load_rows():
    """Строки листа автора, вошедшие в подсчёт, вместе с ответами программ из итогового запуска."""
    from openpyxl import load_workbook
    ws = load_workbook(SHEET, read_only=True)["Набор Б"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c else "" for c in rows[0]]
    col = {n: head.index(n) for n in ("№", "слово", "предложение", "лемма", "пометка", "второй вариант", "группа")}
    sheet = []
    for r in rows[1:]:
        cell = lambda n: (str(r[col[n]]).strip() if r[col[n]] is not None else "")
        if not cell("слово") or cell("пометка") or not cell("лемма"):
            continue
        sheet.append({n: cell(n) for n in col})
    answers = list(csv.DictReader(open(ANSWERS, encoding="utf-8-sig")))
    if len(answers) != len(sheet) or any(a["слово"] != s["слово"] for a, s in zip(answers, sheet)):
        sys.exit("Лист и ответы итогового запуска не совпадают по словам: остановлено.")
    for s, a in zip(sheet, answers):
        s["ответы"] = {p: a[p] for p in PROGRAMS}
    return sheet


def make():
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    if os.path.exists(RECHECK):
        sys.exit("local/setB_recheck.xlsx уже есть: не перезаписываю.")
    rows = load_rows()
    todo = [s for s in rows if any(not same(s["ответы"][p], s["лемма"]) for p in PROGRAMS)]
    wb = Workbook()
    info = wb.active
    info.title = "Как заполнять"
    for line in RULES:
        info.append([line])
    info["A1"].font = Font(bold=True, size=13)
    info.column_dimensions["A"].width = 130
    ws = wb.create_sheet("Проверка")
    ws.append(["№", "группа", "слово", "предложение", "ваша лемма", "другие ответы", "новая лемма", "второй вариант", "комментарий"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for s in todo:
        mine = norm_key(s["лемма"])
        others = sorted({disp(a) for a in s["ответы"].values() if not a.startswith("ОШИБКА") and not same(a, s["лемма"]) and norm_key(disp(a)) != mine})
        ws.append([s["№"], s["группа"], s["слово"], s["предложение"], s["лемма"], ", ".join(others), None, None, None])
    widths = {"A": 7, "B": 11, "C": 20, "D": 80, "E": 16, "F": 34, "G": 16, "H": 16, "I": 24}
    for k, w in widths.items():
        ws.column_dimensions[k].width = w
    fill = PatternFill("solid", fgColor="F9DCA4")
    for row in ws.iter_rows(min_row=2):
        row[3].alignment = Alignment(wrap_text=True, vertical="top")
        for c in row[6:8]:
            c.fill = fill
    ws.freeze_panes = "A2"
    wb.save(RECHECK)
    print(f"local/setB_recheck.xlsx: {len(todo)} слов из {len(rows)}")


def wilson(k, n, z=1.959964):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def score():
    from openpyxl import load_workbook
    rows = load_rows()
    ws = load_workbook(RECHECK, read_only=True)["Проверка"]
    rr = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c else "" for c in rr[0]]
    col = {n: head.index(n) for n in ("№", "новая лемма", "второй вариант")}
    new = {}
    for r in rr[1:]:
        if r[col["№"]] is None:
            continue
        nl = str(r[col["новая лемма"]]).strip() if r[col["новая лемма"]] is not None else ""
        v2 = str(r[col["второй вариант"]]).strip() if r[col["второй вариант"]] is not None else ""
        if nl or v2:
            new[str(r[col["№"]]).strip()] = (nl, v2)
    marks = {"не узбекское", "опечатка", "не слово"}
    items, changed, dropped = [], 0, 0
    import normalize
    normalize.VOICE_MODE = "keep"                           # режим для поиска (решение автора 21.12.2026)
    for s in rows:
        s["ответы"]["алгоритм (залог оставлять)"] = normalize.normalize(s["слово"])["lemma"]
    normalize.VOICE_MODE = "strip"
    for s in rows:
        g, g2 = s["лемма"], s["второй вариант"] or None
        if s["№"] in new:
            nl, v2 = new[s["№"]]
            if nl.lower() in marks:
                dropped += 1
                continue
            if nl and norm_key(nl) != norm_key(g):
                g, changed = nl, changed + 1
            if v2:
                g2 = v2
        items.append((s, g, g2))
    out = {"слов": len(items), "изменено лемм": changed, "исключено пометкой": dropped, "группы": {}}
    md = ["# Набор Б после повторной проверки (дополнительно; главные цифры — в REPORT.md)", "",
          f"Изменено лемм: {changed}; исключено пометкой: {dropped}; слов в подсчёте: {len(items)}. "
          "Ответы программ — из итогового запуска (results/errors_B.csv), не пересчитывались. "
          "«Алгоритм (залог оставлять)» — та же замороженная программа в режиме для поиска; p в таблице — в сравнении с «алгоритмом» итогового запуска.", ""]
    for label, sel in (("все", lambda grp: True), ("кириллица", lambda grp: grp == "кириллица"), ("латиница", lambda grp: grp != "кириллица")):
        part = [(s, g, g2) for s, g, g2 in items if sel(s["группа"])]
        n = len(part)
        names = ("алгоритм", "алгоритм (залог оставлять)") + PROGRAMS[1:]
        ok = {p: [same(s["ответы"][p], g) or same(s["ответы"][p], g2) for s, g, g2 in part] for p in names}
        res = {}
        md += [f"## Набор Б, {label} ({n} слов)", "", "| Программа | Верно | Доля | 95 % интервал | p (Мак-Немар с алгоритмом) |", "|---|---|---|---|---|"]
        for p in names:
            k = sum(ok[p])
            lo, hi = wilson(k, n)
            pv = ""
            if p != "алгоритм":
                b = sum(a and not o for a, o in zip(ok["алгоритм"], ok[p]))
                c = sum(o and not a for a, o in zip(ok["алгоритм"], ok[p]))
                pv = f"{mcnemar(b, c):.4f} ({b} : {c})"
            res[p] = {"верно": k, "доля": k / n, "ди95": [lo, hi], "p": pv}
            md.append(f"| {p} | {k} | {k / n:.1%} | {lo:.1%}–{hi:.1%} | {pv} |")
        md.append("")
        out["группы"][label] = res
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    json.dump(out, open(os.path.join(HERE, "results", "recheck_B.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(HERE, "results", "recheck_B.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    {"make": make, "score": score}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
