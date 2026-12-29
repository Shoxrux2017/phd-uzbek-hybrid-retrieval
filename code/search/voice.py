# -*- coding: utf-8 -*-
"""Второй индекс для сравнения: поиск по леммам, в которых снят понудительный залог (протокол v0.2, 9.6).

Запуск:   python voice.py --collection     вся коллекция → search-work/collection/index_voice
          python voice.py                  пробная выборка → search-work/trial/index_voice
          python voice.py --docs ФАЙЛ --out ПАПКА

В основном поиске понудительный залог остаётся в лемме: yozdirdi («заставил написать») → yozdir, а yozdi («написал») → yoz.
Здесь он снимается: у обоих слов лемма yoz. Отдельным вариантом сравнения это не служит: по протоколу так смотрят
только несколько запросов-примеров, в которых есть такой глагол. Основной индекс и программа нормализации не меняются.

Что именно меняется (VoiceCards): берётся готовая карточка слова (word_cards.WordCards), и если слово — глагол, а в его
лемме есть понудительный залог, он снимается теми же функциями зафиксированной программы нормализации. Все остальные
поля карточки и все остальные слова прежние, поэтому два поиска отличаются только залогом. Просто включить в программе
режим VOICE_MODE = "strip" нельзя: тогда по-другому разбираются и некоторые существительные, а не только глаголы.

Перепутать два индекса нельзя: в сведениях об индексе (meta.json, поле rules) записано, что залог снят; lexical.Index
такой индекс не принимает, а VoiceIndex не принимает основной.

    from voice import VoiceIndex
    ix = VoiceIndex(папка)
    ix.find("запрос", k=50)            # [(id, оценка), ...] по леммам со снятым залогом
"""
import argparse
import collections
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lexical  # noqa: E402
from word_cards import STAMP, WordCards  # noqa: E402

VOICE_STAMP = {**STAMP, "voice": "понудительный залог в лемме снят"}


class VoiceCards(WordCards):
    """Карточки основного поиска, у глаголов в лемме снят понудительный залог. Остальные поля те же."""

    stamp = VOICE_STAMP

    def __init__(self, check=True):
        super().__init__(check)
        import normalize
        import search_rules
        self._program, self._own_meaning, self._done = normalize, search_rules.VERB, {}

    def without_voice(self, lemma):
        """yozdir → yoz, o'qit → o'qi; лемма без понудительного залога возвращается без изменений."""
        n = self._program
        usual, n.VOICE_MODE = n.VOICE_MODE, "strip"            # только на время двух вызовов ниже; разбор слов идёт в обычном режиме
        try:
            base = n._causative_base(lemma)
            if not base:
                return lemma
            short = n._reduce_voice(base)
        finally:
            n.VOICE_MODE = usual
        for begin, (own, other) in self._own_meaning.items():   # исключения принятых правил действуют и здесь
            if short == other and base.startswith(begin):
                return own
        return short

    def card(self, u0):
        c = self._done.get(u0)
        if c is None:
            c = super().card(u0)
            if c["pos"] == "V":
                lemma = self.without_voice(c["lemma"])
                if lemma != c["lemma"]:
                    c = {**c, "lemma": lemma}
            self._done[u0] = c
        return c

    def term(self, u0, variant):
        return u0 if variant == "u0" else self.card(u0)[variant]


class VoiceIndex(lexical.Index):
    """Индекс по леммам со снятым залогом вместе со своими карточками: запрос обрабатывается так же, как документы."""

    def __init__(self, folder, cards=None):
        super().__init__(folder, stamp=VOICE_STAMP)
        self.cards = cards or VoiceCards()

    def terms(self, query):
        return [self.cards.term(lexical.lower_key(w), "lemma") for w in lexical.split_words(query)]

    def find(self, query, k=10, k1=lexical.K1, b=lexical.B):
        return self.search("lemma", self.terms(query), k, k1, b)


def changed_words(folder, main=None):
    """Слова индекса, у которых лемма изменилась: {слово: (частота, прежняя лемма, лемма без залога)}."""
    main, out = main or WordCards(), {}
    with open(os.path.join(folder, "cards.tsv"), encoding="utf-8") as f:
        head = next(f).rstrip("\n").split("\t")
        w, n, lemma = head.index("u0"), head.index("count"), head.index("lemma")
        for line in f:
            p = line.rstrip("\n").split("\t")
            usual = main.card(p[w])["lemma"]
            if usual != p[lemma]:
                out[p[w]] = (int(p[n]), usual, p[lemma])
    return out


def paths(docs=None, out=None, collection=False):
    from build_index import default_work
    work = os.path.dirname(default_work())                      # …/search-work
    if collection:
        docs = docs or os.path.join(os.path.dirname(work), "collection", "docs.jsonl")
        out = out or os.path.join(work, "collection", "index_voice")
    docs = docs or os.path.join(default_work(), "docs.jsonl")
    return docs, out or os.path.join(os.path.dirname(os.path.abspath(docs)), "index_voice")


def main():
    ap = argparse.ArgumentParser(description="Индекс по леммам со снятым понудительным залогом (для запросов-примеров)")
    ap.add_argument("--docs", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--collection", action="store_true")
    args = ap.parse_args()
    from build_index import file_sha256, read_docs
    docs, out = paths(args.docs, args.out, args.collection)
    if not os.path.exists(docs):
        sys.exit(f"Нет файла {docs}")
    old = os.path.join(out, "meta.json")
    if os.path.exists(old):                                     # не записать по ошибке поверх основного индекса
        with open(old, encoding="utf-8") as f:
            if json.load(f).get("rules") != VOICE_STAMP:
                sys.exit(f"В папке {out} лежит другой индекс. Укажите другую папку: --out ПАПКА")
    try:
        cards = VoiceCards()
    except RuntimeError as e:
        sys.exit(str(e))
    t0 = time.time()
    print(f"Документы: {docs}\nОсновной индекс не меняется; новый индекс: {out}", flush=True)
    info = lexical.build(read_docs(docs), cards, out, lambda s: print("  " + s, flush=True), variants=("lemma",))
    words = changed_words(out)
    pairs = collections.Counter()
    for n, a, b in words.values():
        pairs[a, b] += n
    info.update({"built": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0, 1), "docs_file": os.path.abspath(docs),
                 "docs_sha256": file_sha256(docs), "what": "поиск по леммам, понудительный залог снят (протокол v0.2, 9.6); для запросов-примеров",
                 "changed": {"words": len(words), "occurrences": sum(pairs.values()), "pairs": len(pairs)}})
    with open(old, "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    print(f"Готово за {info['seconds']} с: документов {info['docs']}, слов {info['words']}, терминов {info['variants']['lemma']['terms']}.")
    print(f"Лемма изменилась у {len(words)} разных слов, это {sum(pairs.values())} вхождений ({100 * sum(pairs.values()) / max(1, info['words']):.2f} %). "
          "Чаще всего: " + "; ".join(f"{a} → {b} ({n})" for (a, b), n in pairs.most_common(8)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
