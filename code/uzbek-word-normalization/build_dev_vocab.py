# -*- coding: utf-8 -*-
"""Собирает отпечатки слов, которые были в материалах разработки, в data/dev_vocab_hashes.txt.

Материалы разработки: 225 слов первой проверки (../uzbek-morphology-check/testset.csv),
весь набор UT и открытые 45 предложений UzUDT (ud_data/, см. fetch_ud.py).
Сами слова в файл не пишутся: только первые 16 знаков SHA-256 от слова, приведённого к одному
регистру, одному знаку апострофа и латинице. По этому файлу draw_samples.py не берёт уже известные
слова в набор Б, а итоговая оценка отбирает «новые» слова закрытой части UzUDT.

Запуск:  python build_dev_vocab.py   (после python fetch_ud.py)
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import read_conllu, is_word, clean_form, word_hash  # noqa: E402


def main():
    words, parts = set(), {}
    with open(os.path.join(HERE, "..", "uzbek-morphology-check", "testset.csv"), encoding="utf-8") as f:
        w = {r["word"] for r in csv.DictReader(f)}
    parts["testset.csv (225 слов)"] = len(w)
    words |= w
    for fname in ("ut_all.conllu", "uzudt_open_dev.conllu"):
        sents = read_conllu(os.path.join(HERE, "ud_data", fname))
        w = {clean_form(t["form"]) for s in sents for t in s["tokens"] if is_word(t)}
        w |= {clean_form(t["lemma"]) for s in sents for t in s["tokens"] if is_word(t)}
        parts[fname + " (формы и леммы)"] = len(w)
        words |= w
    hashes = sorted({word_hash(x) for x in words if x})
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    with open(os.path.join(HERE, "data", "dev_vocab_hashes.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Отпечатки слов из материалов разработки (см. build_dev_vocab.py). Слова не хранятся.\n")
        f.write("\n".join(hashes) + "\n")
    for k, v in parts.items():
        print(f"{k}: {v}")
    print("разных слов всего:", len(hashes))


if __name__ == "__main__":
    main()
