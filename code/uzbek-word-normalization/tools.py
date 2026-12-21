# -*- coding: utf-8 -*-
"""Открытые программы, с которыми сравнивается алгоритм, и подготовка входа для них.

Каждая программа получает одно слово без предложения (EVAL_PROTOCOL.md, раздел 3).
Знак апострофа для каждой программы выбирается на открытых данных и записывается в FREEZE.md.
"""
import contextlib
import io
import os
import re
import sys

from udlib import APOSTROPHES, norm_key

_AP = "[" + re.escape(APOSTROPHES) + "]"

# Способы записать апостроф: (знак после o/g, знак в остальных местах — «tutuq belgisi»)
APOSTROPHE_STYLES = {
    "как есть": None,
    "U+0027": ("'", "'"),
    "U+2018/U+2019": ("‘", "’"),
    "U+02BB/U+02BC": ("ʻ", "ʼ"),
    "U+0060": ("`", "`"),
}


def restyle(word, style):
    """Заменяет все знаки апострофа на выбранные: один после o/g, другой в остальных местах."""
    if style is None:
        return word
    turned, tutuq = style
    word = re.sub("(?<=[oOgG])" + _AP, turned, word)
    return re.sub(_AP, lambda m: m.group() if m.group() == turned else tutuq, word) if turned != tutuq else re.sub(_AP, turned, word)


with contextlib.redirect_stdout(io.StringIO()):
    from UzMorphAnalyser import UzMorphAnalyser as _UMA
    import UzbekLemma as _UZL
_uma = _UMA()


def _safe(fn, w):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            r = fn(w)
        return r if isinstance(r, str) else str(r)
    except Exception as e:  # ошибка программы считается неверным ответом
        return "ОШИБКА:" + type(e).__name__


def uzmorph_lemma(w):
    return _safe(_uma.lemmatize, w)


def uzmorph_stem(w):
    return _safe(_uma.stem, w)


def uzbeklemma(w):
    return _safe(_UZL.lemmatize, w)


# ---- GibridStemUz (И. И. Бакаев, v1.1.0, MIT): скачивается fetch_gibridstemuz.py в ext/gibridstemuz/ ----
GSU_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ext", "gibridstemuz")
_gsu = None


def _gsu_load():
    """Загрузка как в README: gsu.load() — словарь D, веса, обученные на UzUDT-train, и статистика PAV из pav/."""
    global _gsu
    if _gsu is None:
        if not os.path.isdir(os.path.join(GSU_DIR, "gsu")):
            raise RuntimeError("Нет ext/gibridstemuz: запустите python fetch_gibridstemuz.py")
        if GSU_DIR not in sys.path:
            sys.path.append(GSU_DIR)                       # в конец: модули этой папки ничего не заслоняют
        import gsu
        _gsu = gsu.load()
    return _gsu


def gibridstemuz(w):
    """Лемма по правилам UD (ud_lemma) для одного слова без предложения (EVAL_PROTOCOL.md, раздел 3)."""
    g = _gsu_load()
    return _safe(lambda x: g.analyse_tokens([x])[0]["ud_lemma"], w)


def gibridstemuz_sentence(words):
    """Дополнительно: леммы слов предложения с учётом соседних слов (так программа задумана автором)."""
    g = _gsu_load()
    try:
        return [t["ud_lemma"] for t in g.analyse_tokens(list(words))]
    except Exception as e:
        return ["ОШИБКА:" + type(e).__name__] * len(words)


def trunc5(w):
    return norm_key(w)[:5]


def identity(w):
    return w


def is_correct(answer, gold, gold2=None):
    """Верно, если ответ совпал с эталоном без учёта регистра и апострофа; «-moq» в конце ответа допускается."""
    a = norm_key(answer)
    for g in (gold, gold2):
        if not g:
            continue
        g = norm_key(g)
        if a == g or (a.endswith("moq") and a[:-3] == g):
            return True
    return False
