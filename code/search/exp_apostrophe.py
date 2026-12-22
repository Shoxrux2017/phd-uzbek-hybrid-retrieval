# -*- coding: utf-8 -*-
"""Опыт: какой знак апострофа подавать семантической модели.

Запуск:   python exp_apostrophe.py                 обе модели, 300 отрывков, по оценке 35–50 минут
          python exp_apostrophe.py --models e5     одна модель
Расчёт можно прервать (Ctrl+C) и запустить снова: готовые векторы не пересчитываются.

Что делается (план принят автором 22.12.2026):
  1. Из пробной выборки берутся отрывки: по --per-source (100) документов из законов, новостей и Википедии,
     зерно 20261222. Отрывок — заголовок и первые 120 слов текста, как часть коллекции; берутся документы от 50 слов.
  2. К каждому отрывку составляется запрос: шесть слов подряд из текста отрывка, среди которых есть слово с апострофом.
  3. Отрывок записывается в четырёх видах, запрос в пяти:
        asis      как написано;
        ascii     прямой знак с клавиатуры ' (U+0027): o'zbek, ma'lum;
        official  ʻ (U+02BB) после o, g и ʼ (U+02BC) в остальных местах, как в законах: oʻzbek, maʼlum;
        typo      ‘ (U+2018) после o, g и ’ (U+2019) в остальных местах, как в новостях: o‘zbek, ma’lum;
        none      без апострофов (только запрос): ozbek, malum.
     Меняются только апострофы внутри слов по правилу words.py; кавычки и всё остальное остаётся.
  4. Для каждой модели и каждой пары «вид отрывка, вид запроса» считается место своего отрывка среди всех отрывков
     (равная близость — в порядке номеров) и близость к нему.

Как сравниваются два правила (записано до запуска):
  «как написано» — отрывки asis, запрос набран одним из трёх знаков (ascii, official, typo); берётся среднее по трём;
  «единый знак s» — и отрывки, и запрос переписаны знаком s (ascii, official или typo).
  Мера — доля запросов, у которых свой отрывок на первом месте. Разницу и её 95 % интервал (10 000 повторных выборок
  запросов) считает чат о поиске по файлу results.json. Единый знак вводится, если с ним доля выше и интервал разницы
  не включает ноль хотя бы у одной модели, а у другой не хуже; при равных результатах берётся ascii.

Что сохраняется в search-work/exp/apostrophe:
  REPORT.md     таблицы долей;  results.json  место и близость по каждому запросу, без текстов;
  queries.tsv   сами запросы (остаются на этом компьютере);  <модель>/  векторы.
"""
import argparse
import gc
import hashlib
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

from words import APOSTROPHES, WORD_RE, clean  # noqa: E402

SEED = 20261222
PASSAGE_WORDS = 120          # слов в отрывке: как в части коллекции
MIN_DOC_WORDS = 50           # документы короче в коллекцию не берутся
QUERY_WORDS = 6
SOURCES = ("legal", "news", "wiki")
FORMS = {"asis": None, "ascii": ("'", "'"), "official": ("\u02bb", "\u02bc"), "typo": ("\u2018", "\u2019"), "none": ("", "")}
FORM_TITLES = {"asis": "как написано", "ascii": "клавиатура '", "official": "как в законах ʻ ʼ", "typo": "как в новостях ‘ ’",
               "none": "без знака"}
DOC_FORMS = ("asis", "ascii", "official", "typo")
QUERY_FORMS = ("asis", "ascii", "official", "typo", "none")
_AP = set(APOSTROPHES)


def to_form(text, form):
    """Текст с апострофами в заданном виде. Меняются только апострофы внутри слов (правило words.py)."""
    text = clean(text)
    if FORMS[form] is None:
        return text
    after_og, other = FORMS[form]

    def fix(m):
        w = m.group(0)
        return "".join((after_og if i and w[i - 1] in "oOgG" else other) if c in _AP else c for i, c in enumerate(w))
    return WORD_RE.sub(fix, text)


def has_apostrophe(word):
    return any(c in _AP for c in word)


def make_passage(doc):
    """(текст отрывка, его слова) или None, если документ не подходит."""
    text = clean(doc.get("text") or "")
    found = list(WORD_RE.finditer(text))
    if len(found) < MIN_DOC_WORDS:
        return None
    found = found[:PASSAGE_WORDS]
    words = [m.group(0) for m in found]
    if not any(has_apostrophe(w) for w in words):
        return None
    return text[:found[-1].end()], words


def make_query(doc_id, words):
    """Шесть слов подряд из отрывка, среди которых есть слово с апострофом; выбор зависит только от зерна и номера."""
    starts = [a for a in range(len(words) - QUERY_WORDS + 1) if any(has_apostrophe(w) for w in words[a:a + QUERY_WORDS])]
    a = random.Random(f"{SEED}:{doc_id}").choice(starts)
    return " ".join(words[a:a + QUERY_WORDS])


def select(docs, per_source):
    """Отрывки и запросы: список словарей id, source, title, passage, query — в порядке номеров."""
    pool = {s: [] for s in SOURCES}
    for d in docs:
        if d.get("source") in pool:
            made = make_passage(d)
            if made:
                pool[d["source"]].append((d["id"], clean(d.get("title") or ""), made[0], made[1]))
    items, counts = [], {}
    for s in SOURCES:
        ready = sorted(pool[s], key=lambda x: x[0].encode("utf-8"))
        take = random.Random(f"{SEED}:{s}").sample(ready, min(per_source, len(ready)))
        counts[s] = (len(take), len(ready))
        items += [{"id": i, "source": s, "title": t, "passage": p, "query": make_query(i, w)} for i, t, p, w in take]
    items.sort(key=lambda x: x["id"].encode("utf-8"))
    return items, counts


def passage_text(item, form):
    """Текст, который получает модель: заголовок, перевод строки, отрывок (как в semantic.doc_text)."""
    return to_form(item["title"] + "\n" + item["passage"], form)


def key_of(prefix, text):
    return hashlib.sha1((prefix + text).encode("utf-8")).hexdigest()


def embed(model, store, prefix, texts, batch, label, progress):
    """Векторы текстов в том же порядке; одинаковые тексты считаются один раз, готовые берутся из хранилища."""
    import numpy as np
    keys = [key_of(prefix, t) for t in texts]
    todo = {}
    for k, t in zip(keys, texts):
        if not store.has(k, k):
            todo.setdefault(k, t)
    info = {"texts": len(texts), "computed": len(todo), "seconds": 0.0, "tokens": 0}
    if todo:
        ks = list(todo)
        tok = model.st[0].tokenizer
        counts = [len(x) for x in tok([prefix + todo[k] for k in ks], truncation=True, max_length=model.st.max_seq_length)["input_ids"]]
        order = sorted(range(len(ks)), key=lambda i: -counts[i])
        total, done, t0, shown = sum(counts), 0, time.time(), time.time()
        for a in range(0, len(order), 32):
            group = order[a:a + 32]
            vec = model.encode([prefix + todo[ks[i]] for i in group], batch)
            store.add([ks[i] for i in group], [ks[i] for i in group], vec)
            done += sum(counts[i] for i in group)
            if time.time() - shown >= 15:
                shown = time.time()
                progress(f"      {label}: {min(a + 32, len(order))} из {len(order)}; осталось около {(shown - t0) / done * (total - done) / 60:.1f} мин")
        info.update(seconds=round(time.time() - t0, 1), tokens=total, longest=max(counts))
    return np.asarray(store.matrix(keys)), info


def ranks(q_vec, d_vec):
    """Для каждого запроса: место своего отрывка (равная близость — в порядке номеров) и близость к нему."""
    import numpy as np
    s = q_vec @ d_vec.T
    own = np.diagonal(s)
    n = np.arange(len(own))
    higher = (s > own[:, None]).sum(axis=1)
    ties_before = ((s == own[:, None]) & (n[None, :] < n[:, None])).sum(axis=1)       # отрывки идут в порядке номеров
    return (1 + higher + ties_before).astype(int), own.astype(float)


def table(res, value, digits=0):
    head = "| Отрывки \\ запрос | " + " | ".join(FORM_TITLES[q] for q in QUERY_FORMS) + " |"
    rows = [head, "|---|" + "---|" * len(QUERY_FORMS)]
    for d in DOC_FORMS:
        rows.append(f"| {FORM_TITLES[d]} | " + " | ".join(f"{value(res[d][q]):.{digits}f}".replace(".", ",") for q in QUERY_FORMS) + " |")
    return "\n".join(rows)


def main():
    from build_index import default_work, file_sha256, read_docs
    ap = argparse.ArgumentParser(description="Опыт: знак апострофа для семантической модели")
    ap.add_argument("--models", default="e5,bge")
    ap.add_argument("--docs", default=os.path.join(default_work(), "docs.jsonl"))
    ap.add_argument("--per-source", type=int, default=100)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--out", default=None, help="папка результатов; по умолчанию search-work/exp/apostrophe")
    args = ap.parse_args()
    try:
        import numpy as np
        import torch
    except ImportError:
        sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
    import semantic
    if not os.path.exists(args.docs):
        sys.exit(f"Нет файла документов {args.docs}. Сначала: py make_trial_sample.py")
    out_dir = args.out or os.path.join(os.path.dirname(default_work()), "exp", "apostrophe")
    os.makedirs(out_dir, exist_ok=True)
    keys = [k.strip() for k in args.models.split(",") if k.strip()]
    if any(k not in semantic.MODELS for k in keys):
        sys.exit("--models: e5, bge или e5,bge")

    items, counts = select(read_docs(args.docs), args.per_source)
    n = len(items)
    print(f"Отрывков: {n} — " + ", ".join(f"{s} {counts[s][0]} из {counts[s][1]} подходящих" for s in SOURCES))
    docs = {f: [passage_text(x, f) for x in items] for f in DOC_FORMS}
    queries = {f: [to_form(x["query"], f) for x in items] for f in QUERY_FORMS}
    same_len = all(len(docs[f][i]) == len(docs["asis"][i]) for f in DOC_FORMS for i in range(n))
    legal = [i for i, x in enumerate(items) if x["source"] == "legal"]
    legal_same = sum(docs["official"][i] == docs["asis"][i] for i in legal)
    changed = {f: sum(docs[f][i] != docs["asis"][i] for i in range(n)) for f in DOC_FORMS[1:]}
    print("Проверка записи: меняются только знаки апострофа — " + ("да" if same_len else "НЕТ, сообщите об этом"))
    print(f"   отрывки законов в виде «{FORM_TITLES['official']}» совпали с написанным: {legal_same} из {len(legal)}")
    print("   отрывков, изменившихся при переписывании: " + ", ".join(f"{FORM_TITLES[f]} {changed[f]}" for f in DOC_FORMS[1:]))
    with open(os.path.join(out_dir, "queries.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("id\tsource\tquery\n" + "".join(f"{x['id']}\t{x['source']}\t{x['query']}\n" for x in items))

    report = {"seed": SEED, "passage_words": PASSAGE_WORDS, "query_words": QUERY_WORDS, "min_doc_words": MIN_DOC_WORDS,
              "docs_sha256": file_sha256(args.docs), "n": n, "selected": {s: counts[s][0] for s in SOURCES},
              "eligible": {s: counts[s][1] for s in SOURCES}, "doc_forms": list(DOC_FORMS), "query_forms": list(QUERY_FORMS),
              "ids": [x["id"] for x in items], "sources": [x["source"] for x in items], "checks": {"same_length": same_len,
              "legal_official_equals_asis": legal_same, "legal": len(legal), "changed": changed}, "models": {},
              "torch": torch.__version__, "python": platform.python_version(), "processor": platform.processor()}
    md = ["# Опыт: знак апострофа для семантической модели", "",
          f"Отрывков {n} (" + ", ".join(f"{s} {counts[s][0]}" for s in SOURCES) + f"); отрывок — заголовок и первые {PASSAGE_WORDS} слов; "
          f"запрос — {QUERY_WORDS} слов подряд из отрывка со словом с апострофом; зерно {SEED}.",
          "Строка таблицы — в каком виде записаны отрывки, столбец — в каком виде набран запрос.", ""]

    for key in keys:
        spec = semantic.MODELS[key]
        free = semantic.free_memory_gb()
        print(f"\n{spec['repo']}: свободной памяти " + (f"{free:.1f} ГБ" if free is not None else "неизвестно")
              + (" — мало, закройте браузер и другие программы" if free is not None and free < 3.5 else ""), flush=True)
        try:
            model = semantic.Model(key)
        except FileNotFoundError as e:
            sys.exit(str(e))
        settings = dict(model.settings(), text_rule="опыт с апострофами: текст в хранилище найден по отпечатку")
        try:
            store = semantic.VectorStore(os.path.join(out_dir, key), settings)
        except RuntimeError as e:
            sys.exit(str(e))
        t0, d_vec, q_vec, tokens, seconds, longest = time.time(), {}, {}, 0, 0.0, 0
        for f in DOC_FORMS:
            print(f"   отрывки, {FORM_TITLES[f]}…", flush=True)
            d_vec[f], info = embed(model, store, spec["doc_prefix"], docs[f], args.batch, FORM_TITLES[f], lambda s: print(s, flush=True))
            tokens, seconds, longest = tokens + info["tokens"], seconds + info["seconds"], max(longest, info.get("longest", 0))
            print(f"      посчитано {info['computed']} из {info['texts']}" + (f" за {info['seconds'] / 60:.1f} мин" if info["computed"] else " (остальные уже были)"), flush=True)
        for f in QUERY_FORMS:
            q_vec[f], info = embed(model, store, spec["query_prefix"], queries[f], args.batch, "запросы", lambda s: print(s, flush=True))
        res = {}
        for d in DOC_FORMS:
            res[d] = {}
            for q in QUERY_FORMS:
                r, own = ranks(q_vec[q], d_vec[d])
                res[d][q] = {"rank": r.tolist(), "sim": [round(float(x), 6) for x in own]}
        identical = float(np.abs(d_vec["official"][legal] - d_vec["asis"][legal]).max()) if legal else 0.0
        report["models"][key] = {"model": spec["repo"], "revision": spec["revision"], "pooling": model.pooling, "results": res,
                                 "tokens_computed": tokens, "seconds": round(seconds, 1), "longest_tokens": longest,
                                 "legal_vectors_max_difference": identical, "threads": torch.get_num_threads(), "batch": args.batch}
        top1 = table(res, lambda c: 100 * sum(x == 1 for x in c["rank"]) / n)
        top10 = table(res, lambda c: 100 * sum(x <= 10 for x in c["rank"]) / n)
        sim = table(res, lambda c: sum(c["sim"]) / n, 3)
        print(f"\n   {spec['name']}: свой отрывок на первом месте, % запросов (строка — отрывки, столбец — запрос)")
        print("   " + top1.replace("\n", "\n   "))
        print(f"   расчёт занял {(time.time() - t0) / 60:.1f} мин" + (f"; {tokens / seconds:.0f} токенов в секунду" if seconds else "")
              + f"; самый длинный текст {longest} токенов из {semantic.MAX_TOKENS}" * bool(longest))
        md += [f"## {spec['name']}", "", "Свой отрывок на первом месте, % запросов:", "", top1, "",
               "Свой отрывок в первой десятке, % запросов:", "", top10, "", "Средняя близость запроса к своему отрывку:", "", sim, ""]
        del model
        gc.collect()
        report["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(report, f, ensure_ascii=False)
        with open(os.path.join(out_dir, "REPORT.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(md) + "\n")
    print(f"\nГотово. Отчёт: {os.path.join(out_dir, 'REPORT.md')}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nОстановлено. Готовые векторы сохранены; запустите ещё раз, чтобы продолжить.")
        sys.exit(130)
