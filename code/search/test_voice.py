# -*- coding: utf-8 -*-
"""Проверка второго индекса, со снятым понудительным залогом (voice.py): python test_voice.py [--collection | --index ПАПКА --voice ПАПКА]
Модель не загружается; запросы эксперимента не читаются.

1. Примеры: yozdirdi и yozdi получают одну лемму yoz; слова без понудительного залога не меняются.
2. Маленький пример поиска: обычный поиск по «yozdi» находит один документ, поиск со снятым залогом — два.
3. Все слова индекса: у карточки меняется только лемма и только у глаголов; снят именно понудительный залог;
   новая лемма та же, что у простого глагола;
   основные карточки после работы второго поиска прежние.
4. Перепутать индексы нельзя: каждый из двух поисков отказывается от чужого индекса и чужих карточек.
5. Индекс: документы, их длины и средняя длина те же, что в основном; списки документов и частоты терминов пересчитаны
   другим способом — по основному индексу «как написано» и списку слов.
"""
import argparse
import os
import random
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

SEED = 20261229
PAIRS = [("yozdirdi", "yozdir", "yoz"), ("yozdirilgan", "yozdir", "yoz"), ("o'qitgan", "o'qit", "o'qi"), ("qoldirdi", "qoldir", "qol"),
         ("tushirildi", "tushir", "tush"), ("ishlatadi", "ishlat", "ishla"), ("ёздирди", "yozdir", "yoz")]
SAME = [("yozdi", "yoz"), ("yozildi", "yoz"), ("o'qidi", "o'qi"), ("kuzatdi", "kuzat"), ("o'tirdi", "o'tir"), ("yaratdi", "yarat"),
        ("maktabda", "maktab"), ("qishloqning", "qishloq")]
OTHER_VOICE = re.compile(r"(il|in|ish|l|n|sh)*")              # страдательный, возвратный и взаимный залог
FIELDS = ("u0", "script", "u", "u_plain", "stem", "known", "pos", "alts")


def check(name, ok, details=""):
    print(f"   {'верно' if ok else 'ОШИБКА'}: {name}" + (f" ({details})" if details and not ok else ""), flush=True)
    return 0 if ok else 1


def refuses(call):
    try:
        call()
    except RuntimeError:
        return True
    return False


def test_examples(main, voice):
    print("1. Примеры (слово: лемма обычная → со снятым залогом):")
    wrong = [w for w, a, b in PAIRS if (main.card(w)["lemma"], voice.card(w)["lemma"]) != (a, b)]
    bad = check("; ".join(f"{w}: {a} → {b}" for w, a, b in PAIRS), not wrong, str(wrong))
    wrong = [w for w, a in SAME if not main.card(w)["lemma"] == voice.card(w)["lemma"] == a]
    return bad + check("не меняются: " + ", ".join(f"{w} ({a})" for w, a in SAME), not wrong, str(wrong))


def test_small(main, voice, folder):
    import lexical
    from voice import VoiceIndex
    print("2. Маленький пример поиска:")
    docs = [{"id": "D1", "title": "", "text": "Direktor xat yozdirdi."}, {"id": "D2", "title": "", "text": "Direktor xat yozdi."},
            {"id": "D3", "title": "", "text": "Direktor maktabga keldi."}]
    a, b = os.path.join(folder, "main"), os.path.join(folder, "voice")
    lexical.build(docs, main, a)
    lexical.build(docs, voice, b, variants=("lemma",))
    usual = [d for d, _ in lexical.Index(a).search("lemma", lexical.query_terms("yozdi", main, "lemma"))]
    ix = VoiceIndex(b, voice)
    both = [d for d, _ in ix.find("yozdi")]
    bad = check("запрос «yozdi»: обычный поиск находит D2, со снятым залогом D1 и D2", usual == ["D2"] and both == ["D1", "D2"], f"{usual} {both}")
    return bad + check("запрос «yozdirdi» со снятым залогом даёт тот же список, что «yozdi»", ix.find("yozdirdi") == ix.find("yozdi"))


def test_words(main, voice, index, voice_folder):
    from voice import changed_words
    print("3. Все слова индекса:", flush=True)
    words, other, not_verb, moved = 0, 0, 0, 0
    with open(os.path.join(index, "cards.tsv"), encoding="utf-8") as f:
        head = next(f).rstrip("\n").split("\t")
        at = {n: head.index(n) for n in ("u0", "u", "stem", "lemma", "known", "pos")}
        for line in f:
            p = line.rstrip("\n").split("\t")
            w = p[at["u0"]]
            v = voice.card(w)                                   # сначала второй поиск, потом основной: он не должен измениться
            m = main.card(w)
            words += 1
            other += any(m[x] != v[x] for x in FIELDS)
            not_verb += m["lemma"] != v["lemma"] and m["pos"] != "V"
            moved += any(str(m[n]) != p[i] for n, i in at.items())
    bad = check(f"слов {words}: кроме леммы, ничего не изменилось", other == 0, f"изменилось {other}")
    bad += check("лемма изменилась только у глаголов", not_verb == 0, f"не глаголов {not_verb}")
    bad += check("основные карточки те же, что записаны в основном индексе", moved == 0, f"другие у {moved} слов")
    changed = changed_words(voice_folder, main)
    simple = sorted({b for _, _, b in changed.values()})
    wrong = [b for b in simple if main.card(b + "di")["lemma"] != b]
    print(f"   лемма изменилась у {len(changed)} слов ({sum(n for n, _, _ in changed.values())} вхождений), простых глаголов {len(simple)}")
    # снято именно понудительное: отброшенный конец не состоит из одних только других залогов (-il, -in, -ish)
    extra = sorted({(a, b) for _, a, b in changed.values() if not a.startswith(b[:-1]) or OTHER_VOICE.fullmatch(a[len(b):])})
    bad += check("снят понудительный залог, а не другой", not extra, str(extra[:8]))
    total = sum(n for n, _, _ in changed.values())
    odd = sum(n for n, _, b in changed.values() if b in set(wrong))
    if wrong:                                                   # редкий глагол, чья форма на -di разбирается иначе
        print(f"   к сведению: у {len(wrong)} простых глаголов форма на -di имеет другую лемму, {odd} вхождений: " + ", ".join(wrong[:12]))
    bad += check("новая лемма та же, что у простого глагола (yozdirdi как yozdi), не меньше чем у 995 вхождений из 1000",
                 bool(changed) and odd * 200 <= total, f"не та у {odd} из {total}")
    return bad, changed


def test_mixing(main, voice, index, voice_folder):
    import lexical
    from voice import VoiceIndex
    print("4. Перепутать индексы нельзя:")
    bad = check("обычный поиск не принимает второй индекс", refuses(lambda: lexical.Index(voice_folder)))
    bad += check("второй поиск не принимает основной индекс", refuses(lambda: VoiceIndex(index, voice)))
    return bad + check("обычный поиск не принимает карточки второго", refuses(lambda: lexical.query_terms("yozdi", voice, "lemma")))


def test_index(main, voice, index, voice_folder, changed):
    import numpy as np
    import lexical
    from voice import VoiceIndex
    print("5. Индекс:", flush=True)
    a, b = lexical.Index(index), VoiceIndex(voice_folder, voice)
    bad = check(f"документов {b.n_docs}, их номера, длины и средняя длина те же", a.ids == b.ids and np.array_equal(a.len, b.len) and a.avgdl == b.avgdl)
    by_lemma = {}
    with open(os.path.join(index, "cards.tsv"), encoding="utf-8") as f:
        next(f)
        for line in f:
            w = line.split("\t", 1)[0]
            by_lemma.setdefault(voice.card(w)["lemma"], []).append(w)
    bad += check(f"терминов {len(by_lemma)}: те же, что в индексе", set(by_lemma) == set(b.lex["lemma"][0]))
    rnd = random.Random(SEED)
    targets = sorted({x for _, _, x in changed.values()})
    sample = targets + rnd.sample(sorted(set(by_lemma) - set(targets)), min(300, len(by_lemma) - len(targets)))
    number, ptr, docs, tf = a.lex["u0"]
    vnumber, vptr, vdocs, vtf = b.lex["lemma"]
    good = 0
    for t in sample:
        want = np.zeros(a.n_docs, np.int64)
        for w in by_lemma[t]:
            k = number[w]
            want[docs[ptr[k]:ptr[k + 1]]] += tf[ptr[k]:ptr[k + 1]]
        k = vnumber[t]
        d = np.flatnonzero(want)
        good += np.array_equal(d, vdocs[vptr[k]:vptr[k + 1]]) and np.array_equal(want[d], vtf[vptr[k]:vptr[k + 1]])
    bad += check(f"документы и частоты терминов: верно {good} из {len(sample)} (все {len(targets)} изменившихся и другие случайные)", good == len(sample))
    # запрос без понудительного глагола и без слов с той же леммой даёт в двух поисках одни и те же оценки
    keep = [t for t in sample[len(targets):] if main.card(t)["lemma"] == t == voice.card(t)["lemma"] and t in a.lex["lemma"][0]]
    same = sum(a.search("lemma", [t], 50) == b.search("lemma", [t], 50) for t in keep)
    return bad + check(f"запросы без такого глагола: списки двух поисков совпали у {same} из {len(keep)}", same == len(keep) and same > 0)


def main():
    from build_index import default_work
    from voice import VoiceCards, paths
    from word_cards import WordCards
    ap = argparse.ArgumentParser(description="Проверка второго индекса (понудительный залог снят)")
    ap.add_argument("--collection", action="store_true")
    ap.add_argument("--index", default=None, help="папка основного индекса")
    ap.add_argument("--voice", default=None, help="папка второго индекса")
    args = ap.parse_args()
    voice_folder = args.voice or paths(collection=args.collection)[1]
    work = os.path.join(os.path.dirname(default_work()), "collection") if args.collection else default_work()
    index = args.index or os.path.join(work, "index")
    try:
        usual, voice = WordCards(), VoiceCards()
    except RuntimeError as e:
        print("ОШИБКА: " + str(e))
        return 1
    bad = test_examples(usual, voice)
    with tempfile.TemporaryDirectory() as folder:
        bad += test_small(usual, voice, folder)
    if not os.path.exists(os.path.join(voice_folder, "meta.json")):
        print(f"3–5. Второго индекса нет ({voice_folder}): проверка на нём пропущена. Его строит voice.py.")
    else:
        more, changed = test_words(usual, voice, index, voice_folder)
        bad += more + test_mixing(usual, voice, index, voice_folder) + test_index(usual, voice, index, voice_folder, changed)
    print("Ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
