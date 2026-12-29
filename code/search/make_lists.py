# -*- coding: utf-8 -*-
"""Собирает фрагменты, которые читают оценщики (протокол v0.2, раздел 13). На экран выводятся только числа.

Для каждого запроса берутся первые места всех вариантов поиска, повторы убираются, порядок случайный. Какой поиск нашёл
фрагмент, на каком месте и с какой оценкой, в файле для оценщиков не записано.

Пробные запросы:
    python make_lists.py --collection --queries ФАЙЛ --k 50 --out ПАПКА
Дочитать недостающее после выбора k1 и b (уже прочитанное не повторяется):
    python make_lists.py --collection --queries ФАЙЛ --k 30 --k1 0.9 --b 0.5 --minus ПАПКА_ПРЕЖНЯЯ --out ПАПКА
Итоговые запросы, только когда настройки зафиксированы (файл {"k1", "b", "model", "alpha", "k"}):
    python make_lists.py --collection --queries ФАЙЛ --final --settings ФАЙЛ --out ПАПКА
Сколько придётся читать при 20, 30, 40 и 50 местах (файлы с текстами не создаются):
    python make_lists.py --collection --queries ФАЙЛ --count

Что читают (план хранится в report.json, функции trial_plan и final_plan):
  пробный запрос (13.2) — первые k мест словоформ, основ, лемм, «как написано», E5 и BGE-M3; первые 10 мест BM25 при
      12 парах k1 и b и гибридов: взвешенная сумма с 19 весами и по местам, с обеими моделями;
  итоговый запрос (13.4) — первые k мест словоформ, основ, лемм, «как написано», трёх контрольных списков, обеих моделей
      и трёх гибридов с главной моделью; первые 10 мест гибридов со второй моделью и объединения по местам с главной;
  запрос с понудительным глаголом (9.6) — ещё первые k мест второго индекса, со снятым залогом (voice.py). Такие запросы
      программа находит сама: у них в двух поисках разные леммы.

Файл запросов: строки JSON с полями id и query; остальные поля программа не читает. Вес α — доля лексического поиска.
В папку --out пишутся:
  fragments.jsonl  для формы оценок: запрос (q), номер по порядку (n), номер фрагмента (id), заголовок и текст;
  runs.json        списки номеров по каждому варианту, для расчёта показателей; ОЦЕНЩИКАМ НЕ ПОКАЗЫВАТЬ;
  report.json      числа, настройки, отпечатки файлов, версии.
Готовый набор программа не перезаписывает: к нему могут относиться уже поставленные оценки.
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

SEED = 20261229
FORMS = ("u", "stem", "lemma")                                  # три формы слова
LEXICAL = FORMS + ("u0",)
MODELS = ("e5", "bge")
K1S, BS = (0.6, 0.9, 1.2, 1.5), (0.3, 0.5, 0.75)                # протокол, 10.2
SHORT = 10                                                      # сколько мест читают у проверочных списков
DEEP = 100                                                      # сколько мест главных списков хранится в runs.json
DEPTHS = (20, 30, 40, 50)


class Stop(Exception):
    """Понятная человеку причина, по которой работа не начата."""


def alphas():
    import fusion
    return fusion.ALPHAS


def trial_plan(k):
    """Пробный запрос: {список: сколько первых мест читать} (13.2)."""
    plan = {name: k for name in LEXICAL + MODELS}
    plan.update({f"bm25|{v}|{k1}|{b}": SHORT for v in FORMS for k1 in K1S for b in BS})
    for m in MODELS:
        plan.update({f"rrf|{m}|{v}": SHORT for v in FORMS})
        plan.update({f"wsum|{m}|{v}|{a:.2f}": SHORT for v in FORMS for a in alphas()})
    return plan


def final_plan(k, model, alpha):
    """Итоговый запрос: главная модель model, вес alpha (13.4)."""
    second = next(m for m in MODELS if m != model)
    plan = {name: k for name in LEXICAL}
    plan.update({f"control|{v}": k for v in FORMS})
    plan.update({model: k, second: k})
    plan.update({f"wsum|{model}|{v}|{alpha:.2f}": k for v in FORMS})
    plan.update({f"wsum|{second}|{v}|{alpha:.2f}": SHORT for v in FORMS})
    plan.update({f"rrf|{model}|{v}": SHORT for v in FORMS})
    return plan


def neighbour(k1):
    """Соседнее k1 для контрольного списка: следующее большее в сетке, а для 1,5 — 1,2 (9.1)."""
    if k1 not in K1S:
        raise Stop(f"k1 = {k1} нет в сетке {K1S}")
    i = K1S.index(k1)
    return K1S[i + 1] if i + 1 < len(K1S) else K1S[i - 1]


def read_queries(path, ids=()):
    """Номера и тексты запросов. Остальные поля (что хочет узнать, критерии, ответ) не берутся: поиску их знать нельзя."""
    out, seen = [], set()
    with open(path, encoding="utf-8-sig") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            q = json.loads(line)
            qid, text = str(q.get("id") or "").strip(), str(q.get("query") or "").strip()
            if not qid or not text:
                raise Stop(f"Строка {n} файла запросов: пусто поле id или query.")
            if qid in seen:
                raise Stop(f"Запрос {qid} записан в файле два раза.")
            seen.add(qid)
            out.append((qid, text))
    if ids:
        lost = [i for i in ids if i not in seen]
        if lost:
            raise Stop(f"В файле нет запросов: {', '.join(lost[:10])}")
        out = [q for q in out if q[0] in set(ids)]
    if not out:
        raise Stop("В файле нет ни одного запроса.")
    return out


def lexical_lists(ix, cards, query, wanted, k1, b, voice=None):
    """Списки лексического поиска из плана: {название: [номера]}."""
    import lexical
    terms = {v: lexical.query_terms(query, cards, v) for v in LEXICAL}
    out = {}
    for name, depth in wanted.items():
        p = name.split("|")
        if name in LEXICAL:
            found = ix.search(name, terms[name], depth, k1, b)
        elif p[0] == "bm25":
            found = ix.search(p[1], terms[p[1]], depth, float(p[2]), float(p[3]))
        elif p[0] == "control":
            found = ix.search(p[1], terms[p[1]], depth, neighbour(k1), b)
        elif p[0] == "voice" and voice is not None:
            found = voice.find(query, depth, k1, b)
        else:
            continue
        out[name] = [d for d, _ in found]
    return out


def model_lists(ix, cards, query, wanted, k1, b, key, sem, vector):
    """Списки, в которых участвует модель key: семантический и гибридные."""
    import fusion
    from search import collect
    res = collect(ix, cards, query, FORMS, k1, b, sem, vector)
    out = {}
    for name, depth in wanted.items():
        p = name.split("|")
        if name == key:
            out[name] = [d for d, _ in res["sem"][:depth]]
        elif p[0] == "rrf" and p[1] == key:
            out[name] = [e["id"] for e in res["rrf"][p[2]][:depth]]
        elif p[0] == "wsum" and p[1] == key:
            out[name] = [e["id"] for e in fusion.weighted(res["lists"][p[2]], res["norm"][p[2]], float(p[3]))[:depth]]
    return out


def to_read(lists, plan):
    """Номера фрагментов, которые читают по этому плану: первые места всех списков без повторов."""
    return {d for name, depth in plan.items() for d in lists.get(name, ())[:depth]}


def encode(key, queries, cards):
    """Векторы запросов и настройки модели. Модель после этого выгружается: две сразу в память не помещаются."""
    import semantic
    model = semantic.Model(key)
    vectors = [model.encode_query(text, cards) for _, text in queries]
    settings = model.settings()
    del model
    gc.collect()
    return vectors, settings


def all_lists(index, queries, plans, k1, b, models=MODELS, encoder=encode, say=print, voice_folder=None):
    """Все списки по всем запросам. plans — планы, для которых они нужны. Возвращает (lists, voice): lists[запрос][список],
    voice — номера запросов с понудительным глаголом."""
    import lexical
    import semantic
    from voice import VoiceCards, VoiceIndex
    from word_cards import WordCards
    deepest = {}
    for plan in plans:
        for name, depth in plan.items():
            stored = depth if name.startswith("bm25") or (depth == SHORT and "|" in name) else max(depth, DEEP)
            deepest[name] = max(deepest.get(name, 0), stored)
    cards, ix = WordCards(), lexical.Index(index)
    other = VoiceCards()
    voiced = {qid for qid, text in queries
              if [other.term(lexical.lower_key(w), "lemma") for w in lexical.split_words(text)] != lexical.query_terms(text, cards, "lemma")}
    voice = None
    if voiced:
        folder = voice_folder or os.path.join(os.path.dirname(os.path.abspath(index)), "index_voice")
        if not os.path.exists(os.path.join(folder, "meta.json")):
            raise Stop(f"Среди запросов есть понудительные глаголы ({len(voiced)}), а второго индекса нет: {folder}. Его строит py voice.py --collection")
        voice = VoiceIndex(folder, other)
        if voice.ids != ix.ids:
            raise Stop("Второй индекс построен по другой коллекции. Постройте его заново: py voice.py --collection")
        depth = max(max(p[name] for name in LEXICAL) for p in plans)
        deepest_voice = {"voice|lemma": max(depth, DEEP)}
    say(f"Запросов {len(queries)}, из них с понудительным глаголом {len(voiced)}. Поиск по словам…")
    lists = {}
    for qid, text in queries:
        lists[qid] = lexical_lists(ix, cards, text, {**deepest, **(deepest_voice if qid in voiced else {})}, k1, b, voice)
    for key in models:
        say(f"Поиск по смыслу и гибриды: {semantic.MODELS[key]['name']}…")
        vectors, settings = encoder(key, queries, cards)
        sem = semantic.SemanticIndex(index, key, ix.ids, settings)
        for (qid, text), vector in zip(queries, vectors):
            lists[qid].update(model_lists(ix, cards, text, deepest, k1, b, key, sem, vector))
        del sem
        gc.collect()
    return lists, sorted(voiced)


def plan_for(plan, qid, voiced, k):
    return {**plan, "voice|lemma": k} if qid in voiced else plan


def texts_of(docs, wanted, sha):
    """Заголовки и тексты нужных фрагментов; заодно проверяется, что файл коллекции тот, по которому построен индекс."""
    got, h = {}, hashlib.sha256()
    with open(docs, "rb") as f:
        for line in f:
            h.update(line)
            if line.strip():
                d = json.loads(line)
                if d["id"] in wanted:
                    got[d["id"]] = (d.get("title") or "", d.get("text") or "")
    if sha and h.hexdigest() != sha:
        raise Stop("Файл коллекции не тот, по которому построен индекс.")
    if len(got) != len(wanted):
        raise Stop(f"В файле коллекции нет {len(wanted) - len(got)} фрагментов из списков.")
    return got


def already_read(folders):
    """Пары (запрос, фрагмент), которые уже есть в прежних наборах."""
    out = set()
    for folder in folders:
        path = os.path.join(folder, "fragments.jsonl") if os.path.isdir(folder) else folder
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    out.add((r["q"], r["id"]))
    return out


def settings_of(path):
    """Зафиксированные настройки для итоговых запросов."""
    with open(path, encoding="utf-8-sig") as f:
        s = json.load(f)
    lost = [x for x in ("k1", "b", "model", "alpha", "k") if x not in s]
    if lost:
        raise Stop("В файле настроек нет: " + ", ".join(lost))
    if s["model"] not in MODELS or round(float(s["alpha"]), 2) not in [round(a, 2) for a in alphas()]:
        raise Stop("В файле настроек model — e5 или bge, alpha — один из 19 весов от 0,05 до 0,95.")
    return float(s["k1"]), float(s["b"]), s["model"], round(float(s["alpha"]), 2), int(s["k"])


def write_set(out, rows, runs, report):
    """Записывает набор. Готовый набор с другим содержанием не трогает."""
    body = {"fragments.jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
            "runs.json": json.dumps(runs, ensure_ascii=False)}
    os.makedirs(out, exist_ok=True)
    for name, text in body.items():
        path = os.path.join(out, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                if f.read() != text:
                    raise Stop(f"В папке {out} уже есть другой набор. К нему могут относиться оценки, поэтому он не изменён. Укажите новую папку.")
    for name, text in body.items():
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    report["fragments_sha256"] = hashlib.sha256(body["fragments.jsonl"].encode("utf-8")).hexdigest()
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)


def spread(numbers):
    return f"{sum(numbers) / len(numbers):.0f} (от {min(numbers)} до {max(numbers)})"


def count(index, queries, k1, b, encoder=encode, say=print):
    """Сколько разных фрагментов на запрос при разной глубине: {глубина: {состав: [числа по запросам]}}."""
    plans = {k: {"пробный": trial_plan(k), "итоговый, главная E5": final_plan(k, "e5", 0.5),
                 "итоговый, главная BGE-M3": final_plan(k, "bge", 0.5)} for k in DEPTHS}
    lists, voiced = all_lists(index, queries, [p for x in plans.values() for p in x.values()], k1, b, encoder=encoder, say=say)
    return {k: {name: [len(to_read(lists[q], plan_for(p, q, voiced, k))) for q, _ in queries] for name, p in x.items()} for k, x in plans.items()}


def make(index, docs, queries, plan, k, k1, b, out, final=False, minus=(), models=MODELS, encoder=encode, say=print, extra=None):
    """Строит списки, собирает фрагменты и пишет набор в папку out. Возвращает report."""
    t0 = time.time()
    with open(os.path.join(index, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    read_before = already_read(minus)
    lists, voiced = all_lists(index, queries, [plan], k1, b, models, encoder, say)
    need, repeated = {}, 0
    for qid, _ in queries:
        ids = to_read(lists[qid], plan_for(plan, qid, voiced, k))
        new = sorted(d for d in ids if (qid, d) not in read_before)
        repeated += len(ids) - len(new)
        random.Random(f"{SEED}|{qid}").shuffle(new)
        need[qid] = new
    say("Читаю тексты…")
    texts = texts_of(docs, {d for ids in need.values() for d in ids}, meta.get("docs_sha256"))
    rows = [{"q": qid, "n": n, "id": d, "title": texts[d][0], "text": texts[d][1]} for qid, ids in need.items() for n, d in enumerate(ids, 1)]
    sizes = [len(x) for x in need.values()]
    report = {"stage": "итоговые" if final else "пробные", "queries": len(queries), "k": k, "k1": k1, "b": b, **(extra or {}),
              "alpha_means": "доля лексического поиска", "plan": plan, "models": list(models), "fragments": len(rows),
              "different_fragments": len(texts), "per_query": {q: len(x) for q, x in need.items()}, "read_before": repeated,
              "voice_queries": voiced, "no_words_found": sum(not lists[q]["u"] for q, _ in queries), "seed": SEED,
              "docs_sha256": meta.get("docs_sha256"), "index_built": meta.get("built"), "rules": meta.get("rules"),
              "queries_sha256": hashlib.sha256(json.dumps(queries, ensure_ascii=False).encode("utf-8")).hexdigest(),
              "made": time.strftime("%Y-%m-%d %H:%M:%S"), "python": platform.python_version(), "platform": platform.platform()}
    runs = {"k": k, "k1": k1, "b": b, "docs_sha256": meta.get("docs_sha256"), "alpha_means": "доля лексического поиска", "runs": lists}
    write_set(out, rows, runs, report)
    say(f"Фрагментов для чтения: {len(rows)}, на запрос {spread(sizes)}." + (f" Уже прочитано раньше и не повторяется: {repeated}." if minus else ""))
    if report["no_words_found"]:
        say(f"Запросов, слов которых нет ни в одном фрагменте: {report['no_words_found']}. Для них есть только поиск по смыслу.")
    say(f"Готово за {time.time() - t0:.0f} с. Папка: {out}")
    return report


def main():
    from screen import resolve_paths
    ap = argparse.ArgumentParser(description="Фрагменты для оценщиков")
    ap.add_argument("--queries", required=True, help="файл запросов JSONL (id, query)")
    ap.add_argument("--ids", default="", help="только эти запросы: номера через запятую или файл, по номеру в строке")
    ap.add_argument("--out", default=None, help="папка набора")
    ap.add_argument("--k", type=int, default=None, help="сколько первых мест главных списков читать")
    ap.add_argument("--k1", type=float, default=1.2)
    ap.add_argument("--b", type=float, default=0.75)
    ap.add_argument("--minus", action="append", default=[], help="прежний набор: его фрагменты не повторять (можно несколько раз)")
    ap.add_argument("--count", action="store_true", help="только посчитать объём чтения при 20, 30, 40 и 50 местах")
    ap.add_argument("--final", action="store_true", help="итоговые запросы")
    ap.add_argument("--settings", default=None, help="зафиксированные настройки для итоговых запросов")
    ap.add_argument("--collection", action="store_true")
    ap.add_argument("--docs", default=None)
    ap.add_argument("--index", default=None)
    args = ap.parse_args()
    try:
        docs, index = resolve_paths(args.docs, args.index, args.collection)
        name = os.path.basename(args.queries).lower()
        if any(x in name for x in ("test", "itog", "final")) and not args.final:
            raise Stop("Это итоговые запросы. До фиксации настроек по ним ничего не запускается (протокол, 7.3).")
        if args.final and not args.settings:
            raise Stop("Для итоговых запросов нужны зафиксированные настройки: --settings ФАЙЛ (протокол, 24.1).")
        if args.final and args.count:
            raise Stop("Объём чтения считается на пробных запросах.")
        ids = args.ids
        if os.path.isfile(ids):
            with open(ids, encoding="utf-8-sig") as f:
                ids = f.read().replace("\n", ",")
        queries = read_queries(args.queries, [x.strip() for x in ids.split(",") if x.strip()])
        if args.count:
            table = count(index, queries, args.k1, args.b)
            names = list(next(iter(table.values())))
            print("\nРазных фрагментов на запрос, среднее (от и до):\nпервых мест | " + " | ".join(names))
            for k, x in table.items():
                print(f"{k:11} | " + " | ".join(spread(x[n]) for n in names))
            return 0
        if not args.out:
            raise Stop("Укажите папку набора: --out ПАПКА")
        if args.final:
            k1, b, model, alpha, k = settings_of(args.settings)
            plan, extra = final_plan(k, model, alpha), {"model": model, "alpha": alpha}
        else:
            if not args.k or not SHORT <= args.k <= DEEP:
                raise Stop(f"Укажите, сколько первых мест читать: --k от {SHORT} до {DEEP}")
            k1, b, k, plan, extra = args.k1, args.b, args.k, trial_plan(args.k), None
        neighbour(k1)
        make(index, docs, queries, plan, k, k1, b, args.out, args.final, args.minus, extra=extra)
        print("Тексты и списки не открывайте, пока не закончены оценки.")
        return 0
    except (Stop, OSError, RuntimeError, json.JSONDecodeError) as e:
        print("Не сделано:", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
