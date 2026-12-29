# -*- coding: utf-8 -*-
"""Проверка текста, который получает семантическая модель: python test_model_text.py

Сама модель не нужна; проверка занимает одну–две минуты (читается файл коллекции).
Правило записано в semantic.py: слова латиницей подаются как написано; слово с кириллическими буквами заменяется
единой записью программы нормализации (латиница); запрос обрабатывается так же, как документ.

1. Примеры: что получает модель для документа и для запроса.
2. Свойства перевода на примерах: число слов и текст между словами не меняются; повторный перевод ничего не меняет;
   кириллических букв не остаётся; единая запись каждого слова (то, что видит лексический поиск) та же.
3. Правило то же, что проверено в опыте о письменности (exp_script.text_to_latin).
4. Пробная выборка: сколько документов меняется.
5. Коллекция: кириллические части переводятся целиком; сколько латинских частей содержит слова с кириллическими буквами;
   какие буквы чужого алфавита стоят внутри слов (русская х в латинском слове и подобные) и как они переписываются.
6. Тексты опыта: для отрывков и запросов опыта программа поиска даёт модели тот же текст, что давал опыт
   (сверка по отпечаткам текстов в хранилище векторов опыта).
7. Правила программы поиска (word_cards.py) текст для модели не меняют: у каждого документа он тот же, что без правил,
   и для каждого документа в хранилище уже лежит вектор именно этого текста (пересчитывать нужно 0 векторов).
Пункты 4–7 выполняются, если нужные файлы есть на этом компьютере.
"""
import collections
import hashlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

# (текст; что получает модель, если это документ; что получает модель, если это запрос)
EXAMPLES = [
    ("Qishloq maktabi yangi binoga ko‘chdi", None, None),
    ("Oʻzbekiston Respublikasining “Taʼlim toʻgʻrisida”gi Qonuni", None, None),
    ("o'zbek tili va adabiyoti", None, None),
    ("Қишлоғимизда мактаб қурилди", "Qishlogʻimizda maktab qurildi", "Qishlog'imizda maktab qurildi"),
    ("Ўзбекистон Республикаси Конституцияси", "Oʻzbekiston Respublikasi Konstitutsiyasi", "O'zbekiston Respublikasi Konstitutsiyasi"),
    ("маъмурий жавобгарлик тўғрисида", "maʼmuriy javobgarlik toʻgʻrisida", "ma'muriy javobgarlik to'g'risida"),
    ("ТОШКЕНТ шаҳри, 2020 йил 5 январь", "TOSHKENT shahri, 2020 yil 5 yanvar", "TOSHKENT shahri, 2020 yil 5 yanvar"),
    ("йил январь март ойларида жисмоний ва", "yil yanvar mart oylarida jismoniy va", "yil yanvar mart oylarida jismoniy va"),
    ("aхborot хizmati", "axborot xizmati", "axborot xizmati"),            # кириллическая буква х внутри латинских слов
    ("Тоғ-кон саноати: “Олмалиқ КМК” АЖ", "Togʻ-kon sanoati: “Olmaliq KMK” AJ", "Tog'-kon sanoati: “Olmaliq KMK” AJ"),
]


CYR_RE = re.compile("[\u0400-\u04ff]")
LAT_RE = re.compile("[A-Za-z]")
# Буквы, похожие на букву другого алфавита, но с другим звуком: программа переписывает по звуку, а не по виду.
LOOK_CYR = "срувне"          # в латинском слове похожи на c, p, y, b, h, e; переписываются как s, r, u, v, n, e или ye
LOOK_LAT = "cpybh"           # в кириллическом слове похожи на с, р, у, в, н; остаются как есть


def mixed_words(text):
    """Слова, в которых латинские и кириллические буквы стоят вместе."""
    from words import WORD_RE
    if not (CYR_RE.search(text) and LAT_RE.search(text)):
        return []
    return [w for w in WORD_RE.findall(text) if CYR_RE.search(w) and LAT_RE.search(w)]


def cyr_letters(text):
    return sum("\u0400" <= c <= "\u04ff" for c in text)


def properties(texts, cards, signs):
    """Свойства перевода на списке текстов: словарь счётчиков нарушений."""
    import semantic
    from words import WORD_RE, clean, lower_key
    bad = {"число слов": 0, "текст между словами": 0, "повторный перевод": 0, "кириллические буквы": 0, "единая запись": 0}
    words = changed = odd = 0
    for t in texts:
        src = clean(t)
        out = semantic.to_latin(t, cards, signs)
        a, b = WORD_RE.findall(src), WORD_RE.findall(out)
        words += len(a)
        changed += sum(x != y for x, y in zip(a, b))
        one = [len(a) != len(b), WORD_RE.sub("", src) != WORD_RE.sub("", out), semantic.to_latin(out, cards, signs) != out, cyr_letters(out),
               sum(cards.card(lower_key(x))["u"] != cards.card(lower_key(y))["u"] for x, y in zip(a, b)) if len(a) == len(b) else 0]
        for k, v in zip(bad, one):
            bad[k] += v
        odd += any(one)
    return bad, words, changed, odd


def rules_and_model_text(docs, index_dir, cards, plain):
    """Правила поиска и текст для модели. Возвращает: документов; документов, у которых текст с правилами и без них
    разный; слов с кириллическими буквами; из них слов, у которых запись для лексического поиска другая;
    {модель: (векторов в хранилище, документов без готового вектора своего текста)}."""
    import semantic
    from words import WORD_RE, clean, lower_key
    stores = {}
    for key, spec in semantic.MODELS.items():
        folder = semantic.store_dir(index_dir, key)
        if os.path.exists(os.path.join(folder, "settings.json")):
            stores[key] = (spec, semantic.VectorStore(folder), [0])
    n = other = cyr_words = differ = 0
    for d in docs:
        n += 1
        t = semantic.doc_text(d, cards)
        other += t != semantic.doc_text(d, plain)
        for w in WORD_RE.findall(clean((d.get("title") or "") + "\n" + (d.get("text") or ""))):
            if CYR_RE.search(w):
                cyr_words += 1
                c = cards.card(lower_key(w))
                differ += c["u"] != c["u_plain"]
        for spec, store, miss in stores.values():
            miss[0] += not store.has(d["id"], semantic.text_hash(spec["doc_prefix"] + t))
    return n, other, cyr_words, differ, {k: (len(s.where), m[0]) for k, (_, s, m) in stores.items()}


def say_rules(where, result):
    """Печатает итог rules_and_model_text и возвращает число ошибок."""
    import semantic
    n, other, cyr_words, differ, stores = result
    bad = say(other == 0, f"{where}: документов {n}; текст для модели с правилами и без правил одинаков у {n - other}")
    print(f"   слов с кириллическими буквами {cyr_words}; у {differ} из них запись для лексического поиска другая "
          "(список двойных написаний), модель получает прежнюю")
    for key, (have, miss) in stores.items():
        bad += say(miss == 0, f"{semantic.MODELS[key]['name']}: векторов в хранилище {have}; пересчитывать нужно {miss}")
    if not stores:
        print("   векторов рядом с этим индексом нет: сверка с хранилищем пропущена")
    return bad


def say(ok, text):
    print(("   верно: " if ok else "   ОШИБКА: ") + text, flush=True)
    return 0 if ok else 1


def main():
    import semantic
    import exp_script as ex
    from build_index import default_work, read_docs
    from cards import Cards
    from word_cards import WordCards
    from words import clean, lower_key as lower_key_, split_words as split_words_
    cards = WordCards()               # карточки программы поиска: с правилами
    plain = Cards()                   # без списка двойных написаний: так работал опыт о письменности
    work = os.path.dirname(default_work())                                   # …/search-work
    collection = os.path.join(os.path.dirname(work), "collection", "docs.jsonl")
    trial = os.path.join(default_work(), "docs.jsonl")
    exp_dir = os.path.join(work, "exp", "script")
    bad = 0

    print("1. Примеры (документ → что получает модель; запрос → что получает модель):")
    wrong = []
    for src, want_doc, want_query in EXAMPLES:
        got_doc = semantic.doc_text({"title": "", "text": src}, cards)[1:]      # без пустого заголовка и перевода строки
        got_query = semantic.query_text(src, cards)
        if got_doc != (want_doc or src) or got_query != (want_query or src):
            wrong.append(f"{src!r}: документ {got_doc!r}, запрос {got_query!r}")
    bad += say(not wrong, f"примеров {len(EXAMPLES)}; из них латиницей 3: они не меняются" + ("" if not wrong else "; не совпало: " + "; ".join(wrong)))
    title_text = semantic.doc_text({"title": "Янги мактаб", "text": "Қишлоқда мактаб очилди.\nBu yil o‘quvchilar ko'p."}, cards)
    bad += say(title_text == "Yangi maktab\nQishloqda maktab ochildi.\nBu yil o‘quvchilar ko'p.", "заголовок, перевод строки, текст; латинские слова рядом с кириллическими не тронуты")
    print("   пример запроса: «Қишлоғимизда мактаб қурилди» → «" + semantic.query_text("Қишлоғимизда мактаб қурилди", cards) + "»")

    print("2. Свойства перевода (на примерах):")
    for signs, what in ((semantic.DOC_SIGNS, "документ"), (semantic.QUERY_SIGNS, "запрос")):
        b, words, changed, _ = properties([e[0] for e in EXAMPLES], cards, signs)
        bad += say(not any(b.values()), f"{what}: слов {words}, переведено {changed}; нарушений нет"
                   if not any(b.values()) else f"{what}: нарушения {b}")

    print("3. То же правило, что в опыте о письменности:")
    same = all(semantic.to_latin(e[0], cards, semantic.DOC_SIGNS) == ex.text_to_latin(e[0], plain, ex.DOC_SIGNS)
               and semantic.query_text(e[0], cards) == ex.text_to_latin(e[0], plain, ex.QUERY_SIGNS) for e in EXAMPLES)
    bad += say(same, "на примерах текст для модели совпал с текстом, который давал опыт")

    print(f"4. Пробная выборка, файл {trial}:")
    trial_docs = []
    if not os.path.exists(trial):
        print("   файла нет, пункт пропущен")
    else:
        docs = trial_docs = list(read_docs(trial))
        texts = [(d.get("title") or "") + "\n" + (d.get("text") or "") for d in docs]
        moved = [t for t in texts if semantic.to_latin(t, cards, semantic.DOC_SIGNS) != clean(t)]
        b, words, changed, _ = properties(moved, cards, semantic.DOC_SIGNS)
        bad += say(not any(b.values()), f"документов {len(docs)}; меняется {len(moved)} (в них слов {words}, переведено {changed}); "
                   + ("нарушений нет" if not any(b.values()) else f"нарушения {b}"))
        print(f"   остальные {len(docs) - len(moved)} документов модель получает как раньше: их векторы пересчитывать не нужно")

    by_id = {}
    print(f"5. Коллекция, файл {collection}:")
    if not os.path.exists(collection):
        print("   файла нет, пункты 5 и 6 пропущены")
    else:
        n = {"web": 0, "lat": 0}
        moved = {"web": 0, "lat": 0}
        web_texts, lat_words = [], {}
        mixed = {"web": 0, "lat": 0}                                              # сколько смешанных слов
        letters = {"web": collections.Counter(), "lat": collections.Counter()}    # буква чужого алфавита → в скольких словах
        sample = {"web": {}, "lat": {}}                                           # буква → первое встреченное слово
        for d in read_docs(collection):
            by_id[d["id"]] = d
            t = (d.get("title") or "") + "\n" + (d.get("text") or "")
            kind = "web" if d.get("source") == "web" else "lat"
            n[kind] += 1
            for w in mixed_words(clean(t)):
                mixed[kind] += 1
                foreign = {c.lower() for c in w if (CYR_RE.match(c) if kind == "lat" else LAT_RE.match(c))}
                for c in foreign:
                    letters[kind][c] += 1
                    sample[kind].setdefault(c, w)
            out = semantic.doc_text(d, cards)
            if out != clean(t):
                moved[kind] += 1
                if kind == "lat" and len(lat_words) < 5:
                    from words import WORD_RE
                    for x, y in zip(WORD_RE.findall(clean(t)), WORD_RE.findall(out)):
                        if x != y:
                            lat_words.setdefault(x, y)
            if kind == "web":
                web_texts.append(t)
        b, words, changed, odd = properties(web_texts, cards, semantic.DOC_SIGNS)
        same = all(semantic.to_latin(t, cards, semantic.DOC_SIGNS) == ex.text_to_latin(t, plain, ex.DOC_SIGNS) for t in web_texts)
        # редкие знаки (не узбекские буквы) могут остаться непереведёнными или изменить число слов: допускается до 1 части на 1 000
        bad += say(odd <= max(1, n["web"] // 1000), f"кириллических частей (source = web) {n['web']}; меняется {moved['web']}; слов {words}, переведено {changed}; "
                   + ("кириллических букв не осталось, остальные свойства выполнены" if not odd else
                      f"частей с отклонениями {odd} (осталось кириллических букв {b['кириллические буквы']}; изменилось число слов в {b['число слов']})"))
        bad += say(same, "для всех кириллических частей текст совпал с текстом по правилу опыта")
        print(f"   остальных частей {n['lat']}; слова с кириллическими буквами есть в {moved['lat']} из них"
              + (": например " + ", ".join(f"{x} → {y}" for x, y in list(lat_words.items())[:5]) if lat_words else ""))
        for kind, where, what, look in (("lat", "в латинских частях", "кириллические", LOOK_CYR), ("web", "в кириллических частях", "латинские", LOOK_LAT)):
            print(f"   слова, где буквы двух алфавитов стоят вместе, {where}: {mixed[kind]}; {what} буквы в них (буква: в скольких словах, пример → что получает модель):")
            for c, k in letters[kind].most_common(15):
                w = sample[kind][c]
                print(f"      {c}: {k}   {w} → {semantic.to_latin(w, cards, semantic.DOC_SIGNS)}")
            if len(letters[kind]) > 15:
                print(f"      и ещё {len(letters[kind]) - 15} букв, вместе в {sum(k for _, k in letters[kind].most_common()[15:])} словах")
            risky = {c: letters[kind][c] for c in look if letters[kind][c]}
            print(f"      из них буквы, похожие на букву другого алфавита, но с другим звуком ({', '.join(look)}): "
                  + (", ".join(f"{c} {k}" for c, k in risky.items()) if risky else "нет"))

    print(f"6. Тексты опыта, папка {exp_dir}:")
    tag = next((t for t in ("_latin900", "") if os.path.exists(os.path.join(exp_dir, f"queries{t}.tsv"))
                and os.path.exists(os.path.join(exp_dir, f"results{t}.json"))), None)
    if not by_id or tag is None:
        print("   файлов опыта или коллекции нет, пункт пропущен")
    else:
        import json
        with open(os.path.join(exp_dir, f"results{tag}.json"), encoding="utf-8") as f:
            res = json.load(f)
        rows = [line.rstrip("\n").split("\t") for line in open(os.path.join(exp_dir, f"queries{tag}.tsv"), encoding="utf-8")][1:]
        cyr = [r for r in rows if len(r) == 4 and r[2] and r[0] in by_id]
        # латинские части коллекции из уточняющего расчёта (отрывки пробной выборки сюда не входят: это не части коллекции)
        lat = [[i] for i, g in zip(res.get("ids_lat", []), res.get("group_lat", [])) if g == "collection" and i in by_id]
        key = lambda prefix, text: hashlib.sha1((prefix + text).encode("utf-8")).hexdigest()
        q_same = sum(semantic.query_text(r[2], cards) == r[3] for r in cyr)
        bad += say(q_same == len(cyr), f"запросов кириллицей {len(cyr)}: перевод программы поиска совпал с запросом опыта у {q_same}")
        for name, spec in semantic.MODELS.items():
            folder = os.path.join(exp_dir, name)
            if not os.path.exists(os.path.join(folder, "settings.json")):
                print(f"   {spec['name']}: векторов опыта нет, сверка пропущена")
                continue
            have = semantic.VectorStore(folder).where
            d_ok = sum(key(spec["doc_prefix"], semantic.doc_text(by_id[r[0]], cards)) in have for r in cyr)
            q_ok = sum(key(spec["query_prefix"], semantic.query_text(r[2], cards)) in have for r in cyr)
            l_ok = [key(spec["doc_prefix"], semantic.doc_text(by_id[r[0]], cards)) in have for r in lat]
            l_moved = [semantic.doc_text(by_id[r[0]], cards) != clean((by_id[r[0]].get("title") or "") + "\n" + (by_id[r[0]].get("text") or "")) for r in lat]
            bad += say(d_ok == len(cyr) and q_ok == len(cyr), f"{spec['name']}: текст для модели тот же, что в опыте, у {d_ok} кириллических отрывков из {len(cyr)} "
                       f"и у {q_ok} запросов из {len(cyr)}")
            if lat:
                bad += say(all(a or b for a, b in zip(l_ok, l_moved)), f"{spec['name']}: латинских частей опыта {len(lat)}: текст тот же у {sum(l_ok)}; "
                           f"отличается из-за слов с кириллическими буквами у {sum(b and not a for a, b in zip(l_ok, l_moved))}")
    print("7. Правила программы поиска и текст для модели (текст и векторы меняться не должны):")
    try:                                                              # примеры лежат вместе с правилами (test_rules.py)
        from test_rules import MODEL_TEXT_EXAMPLES as twins
    except ImportError:
        twins = ()
    shown = [(t, semantic.query_text(t, cards), " ".join(cards.term(lower_key_(w), "u") for w in split_words_(t))) for t in twins]
    if shown:
        bad += say(all(semantic.query_text(t, cards) == semantic.query_text(t, plain) and a.lower() != b for t, a, b in shown),
                   "пример: " + "; ".join(f"«{t}» → модель получает «{a}», лексический поиск по словоформам «{b}»" for t, a, b in shown))
    else:
        print("   примеров нет: файл test_rules.py не найден")
    if trial_docs:
        bad += say_rules("пробная выборка", rules_and_model_text(trial_docs, os.path.join(default_work(), "index"), cards, plain))
    if by_id:
        bad += say_rules("коллекция", rules_and_model_text(by_id.values(), os.path.join(work, "collection", "index"), cards, plain))
    if not trial_docs and not by_id:
        print("   файлов пробной выборки и коллекции нет: проверено только на примере")
    print("Ошибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
