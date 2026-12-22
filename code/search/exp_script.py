# -*- coding: utf-8 -*-
"""Опыт: кириллические части подавать семантической модели как написано или в переводе в латиницу.

Запуск:   python exp_script.py                 обе модели, по оценке 20–25 минут
          python exp_script.py --models e5     одна модель
Расчёт можно прервать (Ctrl+C) и запустить снова: готовые векторы не пересчитываются.

Что делается (план принят автором 22.12.2026):
  1. Из принятой коллекции берётся --n (300) кириллических частей (source = web), не больше одной части от документа,
     зерно 20261222. Отрывок — часть коллекции как есть: заголовок и текст.
  2. К каждому отрывку составляется запрос: шесть слов подряд из текста части, не меньше пяти из них кириллические.
  3. Отрывки и запросы записываются в двух письменностях: кириллица как написано; латиница — слово за словом,
     единой записью зафиксированной программы нормализации (та же, что в лексическом поиске), заглавные буквы
     сохраняются. Апострофы в переведённых отрывках — ʻ (U+02BB) после o, g и ʼ (U+02BC) в остальных местах, как в
     законах; в запросах латиницей — прямой знак с клавиатуры ' (U+0027). Слова, написанные латиницей, не меняются.
  4. Рядом кладутся 300 латинских отрывков из опыта с апострофами (exp_apostrophe.py) как соседи: в коллекции латинских
     частей большинство. Их векторы берутся готовыми, если тот опыт уже считался на этом компьютере.
  5. Для каждой модели считается место своего отрывка среди всех 600 (равная близость — в порядке номеров):
        кириллический отрывок — при запросе кириллицей и латиницей, отрывки как написано и в переводе;
        латинский отрывок — при обоих видах кириллических соседей (запрос набран знаком ').

Как сравниваются два правила (записано до запуска). Главный случай — запрос латиницей.
  «как написано»   кириллические отрывки кириллицей, запрос латиницей;
  «всё латиницей»  кириллические отрывки в переводе, запрос латиницей.
  Мера — доля запросов, у которых свой отрывок на первом месте. Разницу и её 95 % интервал (10 000 повторных выборок
  запросов) считает чат о поиске по файлу results.json. Перевод вводится, если с ним доля выше и интервал разницы не
  включает ноль хотя бы у одной модели, у другой не хуже, и латинские отрывки находятся не реже. Иначе кириллица
  остаётся как написано. Запросы кириллицей показываются дополнительно и в правило не входят.

Уточняющий расчёт (решение автора 22.12.2026, 18:57, после первого результата): python exp_script.py --latin-parts 900
  В первом расчёте кириллических и латинских отрывков поровну, а в коллекции их 20 % и 80 %. К соседям добавляются
  900 латинских частей коллекции (новости, Википедия и законы как 2 : 1 : 1, по одной части от документа, не из тех
  документов, что уже дали латинские отрывки); к каждой составляется запрос из шести её слов (знак '). Правило то же;
  «латинские отрывки находятся не реже» проверяется по всем 1 200 латинским запросам. Рядом показывается итог по
  всем 1 500 запросам вместе. Готовые векторы первого расчёта используются снова; результаты пишутся в файлы
  с окончанием _latin900.

Что сохраняется в search-work/exp/script:
  REPORT.md     таблицы долей и три примера запросов;  results.json  место и близость по каждому запросу, без текстов;
  queries.tsv   сами запросы (остаются на этом компьютере);  <модель>/  векторы.
"""
import argparse
import gc
import json
import os
import platform
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

import exp_apostrophe as apo  # noqa: E402
from words import WORD_RE, clean, lower_key  # noqa: E402

SEED = apo.SEED
QUERY_WORDS = 6
MIN_CYR_WORDS = 5            # столько слов запроса должны быть кириллическими
DOC_SIGNS = "official"       # апострофы в переведённых отрывках: ʻ и ʼ, как в законах
QUERY_SIGNS = "ascii"        # апострофы в запросах латиницей: знак с клавиатуры
DOC_FORMS = ("asis", "latin")
DOC_TITLES = {"asis": "как написано", "latin": "в переводе"}
QUERY_TITLES = {"cyr": "кириллицей", "lat": "латиницей"}


def is_cyr(ch):
    return "\u0400" <= ch <= "\u04ff"


def has_cyr(word):
    return any(is_cyr(c) for c in word)


def cyr_word(word):
    """Кириллическое слово: есть кириллические буквы, нет латинских букв и цифр."""
    return has_cyr(word) and not any(c.isdigit() or ("a" <= c.lower() <= "z") for c in word)


def restore_case(source, result):
    if len(source) > 1 and source.isupper():
        return result.upper()
    if source[:1].isupper():
        return result[:1].upper() + result[1:]
    return result


def text_to_latin(text, cards, signs):
    """Текст, в котором слова с кириллическими буквами заменены единой записью (латиница); остальное не меняется.
    signs — в каком виде писать апострофы в переведённых словах: один из видов exp_apostrophe.FORMS."""
    after_og, other = apo.FORMS[signs]

    def fix(m):
        w = m.group(0)
        if not has_cyr(w):
            return w
        u = cards.card(lower_key(w))["u"]
        if not u:
            return w
        u = restore_case(w, u)
        return "".join((after_og if i and u[i - 1] in "oOgG" else other) if c == "'" else c for i, c in enumerate(u))
    return WORD_RE.sub(fix, clean(text))


def select_cyr(docs, n):
    """Кириллические отрывки и запросы: (список словарей id, source, title, passage, query; число подходящих документов)."""
    ready = {}
    for d in docs:
        if d.get("source") != "web":
            continue
        text = clean(d.get("text") or "")
        words = [m.group(0) for m in WORD_RE.finditer(text)]
        starts = [a for a in range(len(words) - QUERY_WORDS + 1) if sum(cyr_word(w) for w in words[a:a + QUERY_WORDS]) >= MIN_CYR_WORDS]
        if starts:
            ready.setdefault(d.get("parent") or d["id"], []).append((d["id"], clean(d.get("title") or ""), text, words, starts))
    parents = sorted(ready, key=lambda p: p.encode("utf-8"))
    items = []
    for p in random.Random(f"{SEED}:web").sample(parents, min(n, len(parents))):
        parts = sorted(ready[p], key=lambda x: x[0].encode("utf-8"))
        i, title, text, words, starts = random.Random(f"{SEED}:{p}").choice(parts)          # одна часть от документа
        a = random.Random(f"{SEED}:{i}").choice(starts)
        items.append({"id": i, "source": "web", "title": title, "passage": text, "query": " ".join(words[a:a + QUERY_WORDS])})
    items.sort(key=lambda x: x["id"].encode("utf-8"))
    return items, len(parents)


def lat_word(word):
    """Латинское слово: есть буквы, нет кириллических букв и цифр."""
    return any(c.isalpha() for c in word) and not has_cyr(word) and not any(c.isdigit() for c in word)


def _starts(text, test):
    words = [m.group(0) for m in WORD_RE.finditer(text)]
    return words, [a for a in range(len(words) - QUERY_WORDS + 1) if sum(test(w) for w in words[a:a + QUERY_WORDS]) >= MIN_CYR_WORDS]


def select_lat_parts(read, n, skip):
    """Латинские части коллекции и запросы к ним: новости, Википедия и законы как 2 : 1 : 1, одна часть от документа.
    read — функция, которая заново читает коллекцию (файл читается дважды, чтобы не держать все тексты в памяти);
    skip — номера документов, которые брать нельзя. Возвращает (список словарей, сколько подходящих документов по источникам)."""
    quota = {"news": n // 2, "wiki": n // 4, "legal": n - n // 2 - n // 4}
    ready = {s: {} for s in quota}
    for d in read():
        s = d.get("source")
        parent = d.get("parent") or d["id"]
        if s in ready and parent not in skip and d["id"] not in skip and _starts(clean(d.get("text") or ""), lat_word)[1]:
            ready[s].setdefault(parent, []).append(d["id"])
    chosen = {}
    for s, k in quota.items():
        parents = sorted(ready[s], key=lambda p: p.encode("utf-8"))
        for p in random.Random(f"{SEED}:lat:{s}").sample(parents, min(k, len(parents))):
            chosen[random.Random(f"{SEED}:{p}").choice(sorted(ready[s][p], key=lambda i: i.encode("utf-8")))] = s
    items = []
    for d in read():
        if d["id"] in chosen:
            text = clean(d.get("text") or "")
            words, starts = _starts(text, lat_word)
            a = random.Random(f"{SEED}:{d['id']}").choice(starts)
            items.append({"id": d["id"], "source": chosen[d["id"]], "title": clean(d.get("title") or ""), "passage": text,
                          "query": " ".join(words[a:a + QUERY_WORDS])})
    items.sort(key=lambda x: x["id"].encode("utf-8"))
    return items, {s: len(ready[s]) for s in quota}


def borrow(store, other_dir, keys):
    """Берёт готовые векторы из хранилища другого опыта, если модель и настройки те же. Возвращает, сколько взято."""
    import semantic
    if not os.path.exists(os.path.join(other_dir, "settings.json")):
        return 0
    other = semantic.VectorStore(other_dir)
    same = ("model", "revision", "max_tokens", "query_prefix", "doc_prefix", "pooling", "normalized", "dim")
    if any(other.settings.get(k) != store.settings.get(k) for k in same):
        return 0
    need = [k for k in dict.fromkeys(keys) if not store.has(k, k) and other.has(k, k)]
    for a in range(0, len(need), 320):
        chunk = need[a:a + 320]
        store.add(chunk, chunk, other.matrix(chunk))
    return len(need)


def ranks(q_vec, pool, own):
    """Место своего отрывка (own — его номер в pool) и близость к нему; равная близость — в порядке номеров.
    Третий массив — номер отрывка, оказавшегося на первом месте."""
    import numpy as np
    s = q_vec @ pool.T
    mine = s[np.arange(len(own)), own]
    n = np.arange(pool.shape[0])
    higher = (s > mine[:, None]).sum(axis=1)
    ties_before = ((s == mine[:, None]) & (n[None, :] < own[:, None])).sum(axis=1)
    top = np.lexsort((np.broadcast_to(n, s.shape), -s), axis=1)[:, 0]
    return (1 + higher + ties_before).astype(int), mine.astype(float), top.astype(int)


def pct(values):
    return f"{100 * sum(values) / len(values):.0f}"


def main():
    from build_index import default_work, file_sha256, read_docs
    work = os.path.dirname(default_work())                     # …/search-work
    ap = argparse.ArgumentParser(description="Опыт: кириллица как написано или в переводе в латиницу")
    ap.add_argument("--models", default="e5,bge")
    ap.add_argument("--collection", default=os.path.join(os.path.dirname(work), "collection", "docs.jsonl"))
    ap.add_argument("--latin-docs", default=os.path.join(default_work(), "docs.jsonl"), help="пробная выборка: из неё латинские отрывки-соседи")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--latin-parts", type=int, default=0, help="уточняющий расчёт: столько латинских частей коллекции добавить к соседям (900)")
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--out", default=None, help="папка результатов; по умолчанию search-work/exp/script")
    ap.add_argument("--apostrophe-out", default=os.path.join(work, "exp", "apostrophe"), help="папка опыта с апострофами: оттуда берутся готовые векторы")
    args = ap.parse_args()
    try:
        import numpy as np
        import torch
    except ImportError:
        sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
    import semantic
    from cards import Cards
    for path, what in ((args.collection, "коллекции"), (args.latin_docs, "пробной выборки")):
        if not os.path.exists(path):
            sys.exit(f"Нет файла {what}: {path}")
    keys = [k.strip() for k in args.models.split(",") if k.strip()]
    if any(k not in semantic.MODELS for k in keys):
        sys.exit("--models: e5, bge или e5,bge")
    try:
        cards = Cards()
    except RuntimeError as e:
        sys.exit(str(e))
    out_dir = args.out or os.path.join(work, "exp", "script")
    os.makedirs(out_dir, exist_ok=True)

    print("Читаю коллекцию…", flush=True)
    cyr, eligible = select_cyr(read_docs(args.collection), args.n)
    lat, _ = apo.select(read_docs(args.latin_docs), 100)
    n_trial = len(lat)
    extra, extra_ready = [], {}
    if args.latin_parts:
        extra, extra_ready = select_lat_parts(lambda: read_docs(args.collection), args.latin_parts, {x["id"] for x in lat})
    lat = lat + extra
    group = ["trial"] * n_trial + ["collection"] * len(extra)
    tag = f"_latin{args.latin_parts}" if args.latin_parts else ""
    n_c, n_l = len(cyr), len(lat)
    if not n_c or not n_trial:
        sys.exit("Не нашлось кириллических частей (source = web) или латинских отрывков.")
    print(f"Кириллических отрывков: {n_c} из {eligible} подходящих документов; латинских отрывков-соседей: {n_l}"
          + (f" ({n_trial} из опыта с апострофами и {len(extra)} частей коллекции: "
             + ", ".join(f"{s} {sum(x['source'] == s for x in extra)} из {extra_ready[s]} подходящих документов" for s in extra_ready) + ")" if extra else ""))

    text = {"asis": [apo.passage_text(x, "asis") for x in cyr],
            "latin": [text_to_latin(x["title"] + "\n" + x["passage"], cards, DOC_SIGNS) for x in cyr]}
    query = {"cyr": [clean(x["query"]) for x in cyr], "lat": [text_to_latin(x["query"], cards, QUERY_SIGNS) for x in cyr]}
    lat_text = [apo.passage_text(x, "asis") for x in lat]
    lat_query = [apo.to_form(x["query"], QUERY_SIGNS) for x in lat]
    left = sum(is_cyr(c) for t in text["latin"] for c in t)
    words_all = sum(len(WORD_RE.findall(t)) for t in text["asis"])
    words_changed = sum(a != b for t, u in zip(text["asis"], text["latin"]) for a, b in zip(WORD_RE.findall(t), WORD_RE.findall(u)))
    same_count = all(len(WORD_RE.findall(t)) == len(WORD_RE.findall(u)) for t, u in zip(text["asis"], text["latin"]))
    examples = [f"{query['cyr'][i]}  →  {query['lat'][i]}" for i in range(min(3, n_c))]
    print(f"Проверка перевода: слов в отрывках {words_all}, переведено {words_changed}; кириллических букв после перевода осталось {left}"
          + ("" if same_count else "; ЧИСЛО СЛОВ ИЗМЕНИЛОСЬ, сообщите об этом"))
    print("Примеры запросов (кириллицей → латиницей):")
    for e in examples:
        print("   " + e)
    with open(os.path.join(out_dir, f"queries{tag}.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("id\tsource\tquery_cyr\tquery_lat\n" + "".join(f"{x['id']}\tweb\t{a}\t{b}\n" for x, a, b in zip(cyr, query["cyr"], query["lat"])))
        f.write("".join(f"{x['id']}\t{x['source']}\t\t{q}\n" for x, q in zip(lat, lat_query)))

    # общий список отрывков в порядке номеров: по нему считаются места
    pool_ids = sorted([x["id"] for x in cyr] + [x["id"] for x in lat], key=lambda i: i.encode("utf-8"))
    where = {i: k for k, i in enumerate(pool_ids)}
    own_c = np.array([where[x["id"]] for x in cyr])
    own_l = np.array([where[x["id"]] for x in lat])
    is_lat = np.zeros(len(pool_ids), bool)
    is_lat[own_l] = True

    report = {"seed": SEED, "query_words": QUERY_WORDS, "min_cyr_words": MIN_CYR_WORDS, "doc_signs": DOC_SIGNS, "query_signs": QUERY_SIGNS,
              "collection_sha256": file_sha256(args.collection), "latin_docs_sha256": file_sha256(args.latin_docs),
              "n_cyr": n_c, "n_lat": n_l, "eligible_documents": eligible, "ids_cyr": [x["id"] for x in cyr], "ids_lat": [x["id"] for x in lat],
              "sources_lat": [x["source"] for x in lat], "group_lat": group, "latin_parts": len(extra),
              "latin_parts_eligible_documents": extra_ready, "checks": {"cyrillic_letters_left": left, "words": words_all,
              "words_changed": words_changed, "same_word_count": same_count}, "models": {},
              "torch": torch.__version__, "python": platform.python_version(), "processor": platform.processor()}
    md = ["# Опыт: кириллица как написано или в переводе в латиницу", "",
          f"Кириллических отрывков {n_c} (части коллекции с сайтов, по одной от документа), латинских отрывков-соседей {n_l}"
          + (f" ({n_trial} из опыта с апострофами и {len(extra)} частей коллекции)" if extra else "") + "; "
          f"запрос — {QUERY_WORDS} слов подряд из своего отрывка; зерно {SEED}.",
          f"Проверка перевода: слов {words_all}, переведено {words_changed}, кириллических букв после перевода осталось {left}.", "",
          "Примеры запросов (кириллицей → латиницей):", ""] + [f"- {e}" for e in examples] + [""]

    for key in keys:
        spec = semantic.MODELS[key]
        free = semantic.free_memory_gb()
        print(f"\n{spec['repo']}: свободной памяти " + (f"{free:.1f} ГБ" if free is not None else "неизвестно")
              + (" — мало, закройте браузер и другие программы" if free is not None and free < 3.5 else ""), flush=True)
        try:
            model = semantic.Model(key)
        except FileNotFoundError as e:
            sys.exit(str(e))
        settings = dict(model.settings(), text_rule="опыт с письменностью: текст в хранилище найден по отпечатку")
        try:
            store = semantic.VectorStore(os.path.join(out_dir, key), settings)
        except RuntimeError as e:
            sys.exit(str(e))
        say = lambda s: print(s, flush=True)                                             # noqa: E731
        dp, qp = spec["doc_prefix"], spec["query_prefix"]
        taken = borrow(store, os.path.join(args.apostrophe_out, key),
                       [apo.key_of(dp, t) for t in lat_text] + [apo.key_of(qp, t) for t in lat_query])
        print(f"   готовых векторов из опыта с апострофами взято: {taken}", flush=True)
        tok = model.st[0].tokenizer
        count = lambda texts: [len(x) for x in tok([dp + t for t in texts], truncation=True, max_length=semantic.MAX_TOKENS)["input_ids"]]  # noqa: E731
        tokens = {f: count(text[f]) for f in DOC_FORMS}
        t0, vec, seconds, computed = time.time(), {}, 0.0, 0
        for f in DOC_FORMS:
            print(f"   кириллические отрывки, {DOC_TITLES[f]}…", flush=True)
            vec[f], info = apo.embed(model, store, dp, text[f], args.batch, DOC_TITLES[f], say)
            seconds, computed = seconds + info["seconds"], computed + info["tokens"]
            print(f"      посчитано {info['computed']} из {info['texts']}" + (f" за {info['seconds'] / 60:.1f} мин" if info["computed"] else " (остальные уже были)"), flush=True)
        print("   латинские отрывки…", flush=True)
        lat_vec, info = apo.embed(model, store, dp, lat_text, args.batch, "латинские отрывки", say)
        seconds, computed = seconds + info["seconds"], computed + info["tokens"]
        print(f"   латинские отрывки: посчитано {info['computed']} из {info['texts']}" + (f" за {info['seconds'] / 60:.1f} мин" if info["computed"] else " (остальные уже были)"), flush=True)
        q = {s: apo.embed(model, store, qp, query[s], args.batch, "запросы", say)[0] for s in ("cyr", "lat")}
        lat_q = apo.embed(model, store, qp, lat_query, args.batch, "запросы", say)[0]

        res = {"cyr": {}, "lat": {}}
        for f in DOC_FORMS:
            pool = np.zeros((len(pool_ids), vec[f].shape[1]), np.float32)
            pool[own_c], pool[own_l] = vec[f], lat_vec
            res["cyr"][f] = {}
            for s in ("cyr", "lat"):
                r, own, top = ranks(q[s], pool, own_c)
                res["cyr"][f][s] = {"rank": r.tolist(), "sim": [round(float(x), 6) for x in own], "top_is_latin": is_lat[top].astype(int).tolist()}
            r, own, top = ranks(lat_q, pool, own_l)
            res["lat"][f] = {"rank": r.tolist(), "sim": [round(float(x), 6) for x in own], "top_is_cyr": (~is_lat[top]).astype(int).tolist()}
        report["models"][key] = {"model": spec["repo"], "revision": spec["revision"], "pooling": model.pooling, "results": res,
                                 "tokens_mean": {f: round(sum(tokens[f]) / n_c, 1) for f in DOC_FORMS},
                                 "tokens_longest": {f: max(tokens[f]) for f in DOC_FORMS}, "tokens_computed": computed,
                                 "seconds": round(seconds, 1), "borrowed": taken, "threads": torch.get_num_threads(), "batch": args.batch}
        first = lambda c: [x == 1 for x in c["rank"]]                                    # noqa: E731
        t1 = ["| Кириллические отрывки \\ запрос | " + " | ".join(QUERY_TITLES[s] for s in ("cyr", "lat")) + " |", "|---|---|---|"]
        t1 += [f"| {DOC_TITLES[f]} | " + " | ".join(pct(first(res["cyr"][f][s])) for s in ("cyr", "lat")) + " |" for f in DOC_FORMS]
        in_group = lambda f, g: [x for x, y in zip(first(res["lat"][f]), group) if y == g]      # noqa: E731
        if extra:
            t2 = ["| Кириллические соседи | все латинские запросы | отрывки опыта с апострофами | части коллекции |", "|---|---|---|---|"]
            t2 += [f"| {DOC_TITLES[f]} | {pct(first(res['lat'][f]))} | {pct(in_group(f, 'trial'))} | {pct(in_group(f, 'collection'))} |" for f in DOC_FORMS]
        else:
            t2 = ["| Кириллические соседи | латинский отрывок на первом месте, % |", "|---|---|"]
            t2 += [f"| {DOC_TITLES[f]} | {pct(first(res['lat'][f]))} |" for f in DOC_FORMS]
        pull = pct(res["cyr"]["asis"]["lat"]["top_is_latin"])
        print(f"\n   {spec['name']}: кириллический отрывок на первом месте, % запросов (строка — отрывки, столбец — запрос)")
        print("   " + "\n   ".join(t1))
        print(f"   отрывки как написано, запрос латиницей: на первом месте оказался латинский сосед у {pull} % запросов")
        print("   латинский отрывок на первом месте, % запросов (запрос латиницей):")
        print("   " + "\n   ".join(t2))
        print(f"   токенов в кириллическом отрывке в среднем: как написано {sum(tokens['asis']) / n_c:.0f}, в переводе {sum(tokens['latin']) / n_c:.0f}; "
              f"самый длинный {max(tokens['asis'])} из {semantic.MAX_TOKENS}")
        print(f"   расчёт занял {(time.time() - t0) / 60:.1f} мин" + (f"; {computed / seconds:.0f} токенов в секунду" if seconds else ""))
        md += [f"## {spec['name']}", "", "Кириллический отрывок на первом месте, % запросов (строка — в каком виде отрывки, столбец — чем набран запрос):", ""] + t1
        md += ["", f"Отрывки как написано, запрос латиницей: на первом месте оказался латинский сосед у {pull} % запросов.", "",
               "Латинские отрывки при запросе латиницей:", ""] + t2
        md += ["", f"Токенов в кириллическом отрывке в среднем: как написано {sum(tokens['asis']) / n_c:.0f}, в переводе {sum(tokens['latin']) / n_c:.0f}.", ""]
        del model
        gc.collect()
        report["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(out_dir, f"results{tag}.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(report, f, ensure_ascii=False)
        with open(os.path.join(out_dir, f"REPORT{tag}.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(md) + "\n")
    print(f"\nГотово. Отчёт: {os.path.join(out_dir, f'REPORT{tag}.md')}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nОстановлено. Готовые векторы сохранены; запустите ещё раз, чтобы продолжить.")
        sys.exit(130)
