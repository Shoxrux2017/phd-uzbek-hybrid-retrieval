# -*- coding: utf-8 -*-
"""Собирает словарь алгоритма data/lexicon.tsv.

Источник: списки слов пакета UzbekLemma 1.2 (папка suzlar; https://github.com/ddasturbek/UzbekLemma,
лицензия MIT). Из них берутся словарные формы и часть речи; глаголы хранятся основой без -moq.
К ним добавляется data/lexicon_extra.tsv — слова, которых в источнике нет (добавлены при разработке
по открытым материалам).

Запуск:  pip install UzbekLemma==1.2 && python build_lexicon.py
"""
import collections
import contextlib
import io
import os
import pathlib
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import norm_key  # noqa: E402

POS_BY_FILE = {
    "mustaqil__ot": "N", "mustaqil__fel": "V", "mustaqil__sifat": "A", "mustaqil__ravish": "ADV",
    "mustaqil__son": "NUM", "oraliq__modal": "F", "oraliq__taqlid": "F", "oraliq__undov": "F",
    "yordamchi__boglovchi": "F", "yordamchi__komakchi": "F", "yordamchi__yuklama": "F",
}
# mustaqil__olmosh (местоимения) не берётся: там записаны и падежные формы; местоимения заданы в normalize.py


def clean(w):
    w = norm_key(w)
    return w if w and all(ch.isalpha() or ch in "'-" for ch in w) else None


def main():
    with contextlib.redirect_stdout(io.StringIO()):
        import UzbekLemma
    root = pathlib.Path(UzbekLemma.__file__).parent / "suzlar"
    lex = collections.defaultdict(set)
    for stem, pos in POS_BY_FILE.items():
        for line in (root / (stem + ".txt")).read_text(encoding="utf-8", errors="replace").splitlines():
            parts = [p for p in line.strip().split("\\")]
            if not parts or not parts[0].strip():
                continue
            if pos == "V":
                if parts[-1].strip() != "moq":
                    continue
                segs = [p.strip() for p in parts[:-1]]
                for i in range(1, len(segs) + 1):       # abadiylash, abadiylashtir, abadiylashtiril
                    w = clean("".join(segs[:i]))
                    if w:
                        lex[w].add("V")
            else:
                base = clean(parts[0])
                if base:
                    lex[base].add(pos)
                full = clean("".join(parts))
                if full and pos in ("ADV", "F"):         # aksar и aksari, agar и agarda — оба слова
                    lex[full].add(pos)
    extra = os.path.join(HERE, "data", "lexicon_extra.tsv")
    n_extra = 0
    if os.path.exists(extra):
        for line in open(extra, encoding="utf-8"):
            if line.strip() and not line.startswith("#"):
                w, pos = line.rstrip("\n").split("\t")[:2]
                for p in pos.split(","):
                    lex[norm_key(w)].add(p)
                n_extra += 1
    out = os.path.join(HERE, "data", "lexicon.tsv")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Словарь алгоритма нормализации. Собран скриптом build_lexicon.py.\n")
        f.write("# Основа: списки слов пакета UzbekLemma 1.2 (c) авторы UzbekLemma, лицензия MIT,\n")
        f.write("# https://github.com/ddasturbek/UzbekLemma ; дополнения: data/lexicon_extra.tsv.\n")
        f.write("# Формат: слово <TAB> части речи (N сущ., V глагол-основа, A прил., ADV нареч., NUM числ., F служебное).\n")
        for w in sorted(lex):
            f.write(w + "\t" + ",".join(sorted(lex[w])) + "\n")
    cnt = collections.Counter(p for v in lex.values() for p in v)
    print("слов в словаре:", len(lex), dict(cnt), "| добавлено из lexicon_extra.tsv:", n_extra)


if __name__ == "__main__":
    main()
