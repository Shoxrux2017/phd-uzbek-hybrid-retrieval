# -*- coding: utf-8 -*-
"""Выгружает леммы набора Б из листа автора в data/setB_gold.csv — без предложений.

Предложения из новостей остаются в local/ (лицензия набора новостей не позволяет их публиковать).
Запускается после итоговой оценки.
"""
import csv
import os

from openpyxl import load_workbook

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ws = load_workbook(os.path.join(HERE, "local", "setB_sheet.xlsx"), read_only=True)["Набор Б"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c else "" for c in rows[0]]
    cols = ["№", "группа", "слово", "лемма", "пометка", "второй вариант"]
    idx = [head.index(c) for c in cols]
    out = os.path.join(HERE, "data", "setB_gold.csv")
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "group", "word", "lemma", "mark", "lemma2"])
        n = 0
        for r in rows[1:]:
            if r[idx[2]] is None:
                continue
            w.writerow([("" if r[i] is None else str(r[i]).strip()) for i in idx])
            n += 1
    print(f"{out}: {n} строк")


if __name__ == "__main__":
    main()
