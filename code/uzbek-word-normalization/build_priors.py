# -*- coding: utf-8 -*-
"""Считает по открытым данным UD два справочника для алгоритма:

data/lemma_counts.tsv — как часто слово встречалось как лемма (отдельно для глаголов и для остальных);
data/form_lemma.tsv   — для слов, встреченных в открытых данных, их самая частая лемма.

Открытые данные: весь набор UT и открытые 45 предложений UzUDT (см. fetch_ud.py). Закрытая часть UzUDT
не читается. Файлы получены из данных UD (CC BY-SA 4.0).

Запуск:  python build_priors.py
Для проверки при разработке справочники можно собрать без одного из наборов:
         python build_priors.py --without uzudt --out <папка>
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import read_conllu, is_word, clean_form, norm_key  # noqa: E402

SETS = {"ut": "ut_all.conllu", "uzudt": "uzudt_open_dev.conllu"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--without", choices=sorted(SETS), default=None)
    ap.add_argument("--out", default=os.path.join(HERE, "data"))
    args = ap.parse_args()
    lemma_cnt, form_cnt = collections.Counter(), collections.defaultdict(collections.Counter)
    raw_cnt = collections.Counter()
    for name, fname in SETS.items():
        if name == args.without:
            continue
        for s in read_conllu(os.path.join(HERE, "ud_data", fname)):
            for t in s["tokens"]:
                if not is_word(t):
                    continue
                cls = "V" if t["upos"] in ("VERB", "AUX") else "N"
                lemma = norm_key(clean_form(t["lemma"]))
                form = norm_key(clean_form(t["form"]))
                lemma_cnt[(lemma, cls)] += 1
                form_cnt[form][(lemma, cls)] += 10 if name == "uzudt" else 1   # правила записи берутся из UzUDT
                raw_cnt[(form, lemma, cls)] += 1
    os.makedirs(args.out, exist_ok=True)
    note = "# Получено из открытой части UD_Uzbek-UT и UD_Uzbek-UzUDT (CC BY-SA 4.0), см. build_priors.py.\n"
    with open(os.path.join(args.out, "lemma_counts.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# лемма, класс (V глагол, N остальное), сколько раз встретилась\n" + note)
        for (w, c), n in sorted(lemma_cnt.items(), key=lambda kv: (-kv[1], kv[0])):
            f.write(f"{w}\t{c}\t{n}\n")
    n_forms = 0
    with open(os.path.join(args.out, "form_lemma.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# слово, самая частая лемма, класс, сколько раз с этой леммой, сколько раз всего\n" + note)
        for form in sorted(form_cnt):
            (lemma, c), n = form_cnt[form].most_common(1)[0]
            total = sum(form_cnt[form].values())
            if n / total >= 0.6:      # в файл пишется настоящее число встреч, без веса
                f.write(f"{form}\t{lemma}\t{c}\t{raw_cnt[(form, lemma, c)]}\t{sum(v for (fm, _, _), v in raw_cnt.items() if fm == form)}\n")
                n_forms += 1
    print("лемм:", len(lemma_cnt), "| слов с запомненной леммой:", n_forms, "| без набора:", args.without)


if __name__ == "__main__":
    main()
