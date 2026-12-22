# -*- coding: utf-8 -*-
"""Карточка слова (формула (2.1) текста 2.1) из зафиксированной программы нормализации.

Программа нормализации (code/uzbek-word-normalization/normalize.py) зафиксирована 21.12.2026 и здесь не меняется.
Как она вызывается для поиска (решения автора 21.12.2026):
  - на вход подаётся слово строчными буквами (запись u0), одинаково для документов и запросов;
  - понудительный залог оставляется: VOICE_MODE = "keep".
Перед работой проверяется, что программа, словарь и справочники частот те же, что в FREEZE.md.

Поля карточки: u0 — слово строчными буквами с одним знаком апострофа; script — письменность;
u — единая запись; stem — основа; lemma — лемма; known — подтверждено словарём (1) или предположение (0);
pos — часть речи выбранного разбора; alts — другие возможные леммы.
"""
import hashlib
import os
import sys

from words import lower_key

HERE = os.path.dirname(os.path.abspath(__file__))
NORM_DIR = os.path.normpath(os.path.join(HERE, "..", "uzbek-word-normalization"))
VOICE_MODE = "keep"
FIELDS = ("u0", "script", "u", "stem", "lemma", "known", "pos", "alts")
SCRIPTS = {"латиница": "lat", "кириллица": "cyr", "смешанная": "mixed", "другое": "other"}

# Контрольные суммы из FREEZE.md (21.12.2026). Считаются по тексту файла с концами строк \n,
# чтобы копия с концами строк Windows не считалась другой.
FROZEN = {
    "normalize.py": "fb473acbda448ce6d334a35bdbe3d7bb01da463bb110cbc65f0bcf8400e77da9",
    "udlib.py": "ef344f651426ab8f72251a8244583b20e5bc17aa1094521971ef02e8c5583e76",
    "data/lexicon.tsv": "263461e36e3b3c0aac3a946eeffe99f7e33a95df73ec5c580b401f0a03b76c86",
    "data/lemma_counts.tsv": "305be6a0b3e9f963a4e1a860de753e98584fe6bd30f468203d8438a5390e98ac",
    "data/form_lemma.tsv": "c15eac82d6ec8ea5265149d7ab0948ddcfa19621b03924e67a195144d1c55536",
}


def frozen_problems(folder=NORM_DIR):
    """Список расхождений с зафиксированной программой; пустой список — всё совпало."""
    problems = []
    for name, want in FROZEN.items():
        path = os.path.join(folder, *name.split("/"))
        if not os.path.exists(path):
            problems.append(f"нет файла {path}")
            continue
        with open(path, "rb") as f:
            got = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
        if got != want:
            problems.append(f"файл {path} отличается от зафиксированного")
    return problems


class Cards:
    """Карточки слов с запоминанием: каждое слово разбирается один раз."""

    def __init__(self, folder=NORM_DIR, check=True):
        if check:
            problems = frozen_problems(folder)
            if problems:
                raise RuntimeError("Программа нормализации не в зафиксированном виде:\n  " + "\n  ".join(problems))
        if folder not in sys.path:
            sys.path.insert(0, folder)
        import normalize
        normalize.VOICE_MODE = VOICE_MODE
        self._normalize = normalize.normalize
        self._memo = {}

    def card(self, u0):
        """Карточка слова, записанного строчными буквами с одним знаком апострофа (words.lower_key)."""
        c = self._memo.get(u0)
        if c is None:
            r = self._normalize(u0)
            c = {"u0": u0, "script": SCRIPTS.get(r["script"], "other"), "u": lower_key(r["latin"]),
                 "stem": lower_key(r["stem"]), "lemma": lower_key(r["lemma"]), "known": int(bool(r["known"])),
                 "pos": r.get("analysis", ""), "alts": "|".join(lower_key(a) for a in r.get("alternatives", []))}
            self._memo[u0] = c
        return c

    def term(self, u0, variant):
        """Термин слова в варианте поиска: u0, u, stem или lemma."""
        return u0 if variant == "u0" else self.card(u0)[variant]


if __name__ == "__main__":
    from words import split_words
    cards = Cards()
    for text in sys.argv[1:] or ["Қишлоғимизда мактаб қурилди", "olma Shoxruxning o‘qitdi"]:
        for w in split_words(text):
            print(cards.card(lower_key(w)))
