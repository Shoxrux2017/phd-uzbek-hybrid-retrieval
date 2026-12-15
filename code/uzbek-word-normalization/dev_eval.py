# -*- coding: utf-8 -*-
"""Наборы для разработки (открытые материалы) и подсчёт точности на них.

Закрытую часть UzUDT и лист набора Б этот файл не читает: для них есть evaluate.py,
который запускается один раз после заморозки.
"""
import collections
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import read_conllu, norm_key, is_word, clean_form  # noqa: E402
from tools import is_correct  # noqa: E402


def ud_pairs(fname):
    """Слова набора UD: список (форма, лемма, часть речи) по одному на токен."""
    out = []
    for s in read_conllu(os.path.join(HERE, "ud_data", fname)):
        for t in s["tokens"]:
            if is_word(t):
                out.append((clean_form(t["form"]), clean_form(t["lemma"]), t["upos"]))
    return out


def load_dev():
    sets = collections.OrderedDict()
    sets["UzUDT-45"] = ud_pairs("uzudt_open_dev.conllu")
    sets["UT"] = ud_pairs("ut_all.conllu")
    with open(os.path.join(HERE, "..", "uzbek-morphology-check", "testset.csv"), encoding="utf-8") as f:
        sets["225 слов"] = [(r["word"], r["lemma"], r["category"]) for r in csv.DictReader(f)]
    return sets


def unique_pairs(tokens):
    seen, out = set(), []
    for form, lemma, tag in tokens:
        k = (norm_key(form), norm_key(lemma))
        if k not in seen:
            seen.add(k)
            out.append((form, lemma, tag))
    return out


def accuracy(fn, pairs):
    """Доля верных ответов и список ошибок (форма, эталон, ответ, метка)."""
    cache, errors, ok = {}, [], 0
    for form, lemma, tag in pairs:
        if form not in cache:
            cache[form] = fn(form)
        if is_correct(cache[form], lemma):
            ok += 1
        else:
            errors.append((form, lemma, cache[form], tag))
    return ok / max(1, len(pairs)), errors
