# -*- coding: utf-8 -*-
"""Заморозка перед итоговой оценкой: записывает контрольные суммы в FREEZE.md и проверяет их.

    python freeze.py            # создать FREEZE.md (один раз, когда алгоритм готов и лист набора Б заполнен)
    python freeze.py --check    # проверить, что с момента заморозки ничего не изменилось

Содержимое закрытых файлов (uzudt_closed.conllu, local/setB_sheet.xlsx) при этом не читается и не
выводится: считается только контрольная сумма SHA-256.
"""
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import sha256_file  # noqa: E402

FILES = ["normalize.py", "data/lexicon.tsv", "data/lemma_counts.tsv", "data/form_lemma.tsv", "udlib.py", "tools.py", "evaluate.py",
         "build_lexicon.py", "build_priors.py", "EVAL_PROTOCOL.md", "ANNOTATION_GUIDE.md",
         "data/dev_vocab_hashes.txt", "data/seen_closed_hashes.txt", "fetch_gibridstemuz.py",
         "ext/gibridstemuz/gsu/analyzer.py", "ext/gibridstemuz/gsu/api.py", "ext/gibridstemuz/gsu/lexicon.py",
         "ext/gibridstemuz/lexicon/morphodb_lexicon.json", "ext/gibridstemuz/models/weights_uzudt.json", "ext/gibridstemuz/pav/pav_stats.json",
         "ud_data/uzudt_closed.conllu", "local/setB_sheet.xlsx"]
FREEZE = os.path.join(HERE, "FREEZE.md")


def current():
    out = {}
    for f in FILES:
        p = os.path.join(HERE, f)
        out[f] = sha256_file(p) if os.path.exists(p) else None
    return out


def verify():
    """Список расхождений с FREEZE.md; пустой список — всё совпало."""
    if not os.path.exists(FREEZE):
        return ["Нет файла FREEZE.md: сначала выполните python freeze.py."]
    m = re.search(r"```json\n(.*?)\n```", open(FREEZE, encoding="utf-8").read(), flags=re.S)
    if not m:
        return ["В FREEZE.md не найден блок с контрольными суммами."]
    saved = json.loads(m.group(1))["sha256"]
    now = current()
    return [f"Файл {f} изменился после заморозки или отсутствует." for f in FILES if saved.get(f) != now.get(f)]


def main():
    if "--check" in sys.argv:
        problems = verify()
        print("Всё совпадает с FREEZE.md." if not problems else "\n".join(problems))
        sys.exit(1 if problems else 0)
    if os.path.exists(FREEZE):
        sys.exit("FREEZE.md уже существует. Заморозка делается один раз.")
    sums = current()
    missing = [f for f, h in sums.items() if h is None]
    if missing:
        sys.exit("Нет файлов: " + ", ".join(missing))
    note = sys.argv[1] if len(sys.argv) > 1 else ""
    body = {"когда": datetime.datetime.now().isoformat(timespec="seconds"), "sha256": sums}
    with open(FREEZE, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Заморозка перед итоговой оценкой\n\n")
        f.write("С этого момента алгоритм, словарь, протокол и ответы набора Б не меняются. Итоговая оценка "
                "(`evaluate.py`) запускается один раз и перед запуском сверяет эти контрольные суммы.\n\n")
        if note:
            f.write(note + "\n\n")
        f.write("```json\n" + json.dumps(body, ensure_ascii=False, indent=1) + "\n```\n")
    print("FREEZE.md записан.")


if __name__ == "__main__":
    main()
