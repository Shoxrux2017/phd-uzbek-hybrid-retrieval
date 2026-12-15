# -*- coding: utf-8 -*-
"""Чтение файлов CoNLL-U (Universal Dependencies) и общие мелочи для сравнения слов.

Используется в fetch_ud.py, при разработке и при итоговой оценке.
"""
import hashlib
import re
import unicodedata

# Все знаки, которые в узбекских текстах встречаются на месте апострофа.
APOSTROPHES = "‘’ʻʼ'`´ʹˈ′‛ʽ"


_CYR_WORD = re.compile("^[\u0400-\u04FF" + re.escape(APOSTROPHES) + "\\-]+$")


def norm_key(s):
    """Форма слова для сравнения: без различия регистра и вида апострофа."""
    s = unicodedata.normalize("NFC", s)
    for a in APOSTROPHES:
        s = s.replace(a, "'")
    return s.casefold().strip()


CYR2LAT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y",
           "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
           "ф": "f", "х": "x", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ь": "", "ы": "i", "э": "e", "ю": "yu",
           "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h"}
VOWELS_CYR = set("аеёиоуэюяў")


def cyr2lat_simple(w):
    """Грубый перевод кириллицы в латиницу. Нужен только чтобы узнать уже известные слова;
    в результаты не попадает (приведением письменности занимается сам алгоритм)."""
    out, prev = [], ""
    for ch in norm_key(w):
        if ch == "е":
            out.append("ye" if prev == "" or prev in VOWELS_CYR or prev in "ъь" else "e")
        elif ch == "ъ" and prev == "ў":
            pass   # мўъжиза -> mo'jiza: знак после ў не пишется
        elif ch == "ц":
            out.append("ts" if prev in VOWELS_CYR else "s")
        else:
            out.append(CYR2LAT.get(ch, ch))
        prev = ch
    return "".join(out)


def word_hash(w):
    """Отпечаток слова без различия регистра, вида апострофа и письменности."""
    k = cyr2lat_simple(w) if _CYR_WORD.match(w) else norm_key(w)
    return hashlib.sha256(k.encode("utf-8")).hexdigest()[:16]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_conllu(path):
    """Возвращает список предложений; предложение = dict(id, text, tokens).

    token = dict(form, lemma, upos, feats). Составные токены (ID вида 3-4) и пустые
    узлы (ID вида 3.1) пропускаются: учитываются только синтаксические слова.
    """
    sents, cur, meta = [], [], {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                if cur:
                    sents.append({"id": meta.get("sent_id", ""), "text": meta.get("text", ""), "tokens": cur})
                cur, meta = [], {}
                continue
            if line.startswith("#"):
                if "=" in line:
                    k, v = line[1:].split("=", 1)
                    meta[k.strip()] = v.strip()
                continue
            cols = line.split("\t")
            if len(cols) < 6 or "-" in cols[0] or "." in cols[0]:
                continue
            cur.append({"form": cols[1], "lemma": cols[2], "upos": cols[3], "feats": cols[5]})
    if cur:
        sents.append({"id": meta.get("sent_id", ""), "text": meta.get("text", ""), "tokens": cur})
    return sents


def is_word(tok):
    """Слово для оценки: не знак препинания, не символ и содержит хотя бы одну букву."""
    return tok["upos"] not in ("PUNCT", "SYM") and any(ch.isalpha() for ch in tok["form"])


def clean_form(s):
    """Форма или лемма без знаков подчёркивания по краям (в UzUDT встречается артефакт вида «qo'ngan_»)."""
    return s.strip("_")
