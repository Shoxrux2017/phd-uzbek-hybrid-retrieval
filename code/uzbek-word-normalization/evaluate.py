# -*- coding: utf-8 -*-
"""Итоговая оценка по EVAL_PROTOCOL.md. Запускается ОДИН раз, после заморозки (freeze.py).

Наборы: A — закрытая часть UzUDT (главное сравнение); A-test — её часть из файла test UzUDT (главное
сравнение с GibridStemUz: его веса обучены на UzUDT-train); Б — слова из текстов автора с его леммами;
UT — справочно. Программы: алгоритм normalize.py, UzMorphAnalyser, UzbekLemma, GibridStemUz,
усечение до 5 букв, слово без обработки.

Запуск:
    python evaluate.py              # итоговый запуск; требует FREEZE.md и совпадения контрольных сумм
    python evaluate.py --dry-run    # проверка самого скрипта на ОТКРЫТЫХ данных (закрытые не читает)
Результаты: results/results.json, results/tables.md, results/errors_*.csv
"""
import argparse
import collections
import csv
import datetime
import itertools
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import read_conllu, norm_key, is_word, clean_form, word_hash, sha256_file  # noqa: E402
import tools  # noqa: E402
import normalize  # noqa: E402

STYLE = ("'", "'")   # знак апострофа для открытых программ (лучший на открытых данных, см. FREEZE.md)


def wilson(k, n, z=1.959964):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def mcnemar_exact(b, c):
    """Точный двусторонний критерий Мак-Немара: b — прав только первый, c — прав только второй."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def systems(cyr_prepare=None):
    """Название → функция «слово → ответ». Открытые программы получают слово с выбранным апострофом,
    а слово на кириллице — после UzTransliterator (cyr_prepare)."""
    def prep(w):
        if cyr_prepare is not None and any("Ѐ" <= ch <= "ӿ" for ch in w):
            w = cyr_prepare(w)
        return tools.restyle(w, STYLE)
    return collections.OrderedDict([
        ("алгоритм", lambda w: normalize.normalize(w)["lemma"]),
        ("UzMorphAnalyser", lambda w: tools.uzmorph_lemma(prep(w))),
        ("UzbekLemma", lambda w: tools.uzbeklemma(prep(w))),
        ("GibridStemUz", lambda w: tools.gibridstemuz(prep(w))),
        ("усечение до 5 букв", lambda w: tools.trunc5(prep(w))),
        ("без обработки", lambda w: w),
    ])


def run_systems(items, sysfns):
    """items: список (слово, лемма, второй вариант). Возвращает ответы и признаки «верно» по системам."""
    forms = sorted({it[0] for it in items} | {it[1] for it in items})
    ans = {name: {f: fn(f) for f in forms} for name, fn in sysfns.items()}
    ok = {name: [tools.is_correct(ans[name][f], g, g2) for f, g, g2 in items] for name in sysfns}
    return ans, ok


def summarize(items, ans, ok, label):
    n = len(items)
    out = {"набор": label, "пар": n, "системы": {}}
    for name in ok:
        k = sum(ok[name])
        lo, hi = wilson(k, n)
        # показатели для поиска
        infl = [(f, g) for f, g, _ in items if norm_key(f) != norm_key(g)]
        merged = sum(norm_key(ans[name][f]) == norm_key(ans[name][g]) for f, g in infl)
        lemmas = sorted({g for _, g, _ in items})
        kept = sum(tools.is_correct(ans[name][g], g) for g in lemmas)
        groups = collections.defaultdict(set)
        for f, g, _ in items:
            groups[norm_key(g)].add(norm_key(ans[name][f]))
        confl = sum(1 for a, b in itertools.combinations(groups, 2) if groups[a] & groups[b]) if len(groups) <= 4000 else None
        out["системы"][name] = {
            "верно": k, "доля": k / n if n else None, "ди95": [lo, hi],
            "форма сведена к своей лемме": [merged, len(infl)],
            "словарная форма не испорчена": [kept, len(lemmas)],
            "ошибочные склейки": confl,
        }
    alg = ok.get("алгоритм")
    if alg:
        for name in ok:
            if name == "алгоритм":
                continue
            b = sum(a and not o for a, o in zip(alg, ok[name]))
            c = sum(o and not a for a, o in zip(alg, ok[name]))
            out["системы"][name]["сравнение с алгоритмом"] = {"прав только алгоритм": b, "права только программа": c, "p": mcnemar_exact(b, c)}
    return out


def unique_items(tokens):
    seen, out = set(), []
    for f, g, g2 in tokens:
        k = (norm_key(f), norm_key(g))
        if k not in seen:
            seen.add(k)
            out.append((f, g, g2))
    return out


def ud_tokens(path):
    return sent_tokens(read_conllu(path))


def sent_tokens(sents):
    return [(clean_form(t["form"]), clean_form(t["lemma"]), None) for s in sents for t in s["tokens"] if is_word(t)]


def uzudt_test_ids():
    """Номера (sent_id) предложений файла test UzUDT; читаются только строки «# sent_id»."""
    p = os.path.join(HERE, "ud_data", "UD_Uzbek-UzUDT", "uz_uzudt-ud-test.conllu")
    return {l.split("=", 1)[1].strip() for l in open(p, encoding="utf-8") if l.startswith("# sent_id")}


def token_summary(rows, label):
    """rows: список (слово, эталон, {система: ответ}); доля верных по словам подряд и Мак-Немар с алгоритмом."""
    n = len(rows)
    names = list(rows[0][2]) if rows else []
    ok = {name: [tools.is_correct(a[name], g) for _, g, a in rows] for name in names}
    out = {"набор": label, "пар": n, "системы": {}}
    for name in names:
        k = sum(ok[name])
        out["системы"][name] = {"верно": k, "доля": k / n if n else None, "ди95": list(wilson(k, n))}
        if name != "алгоритм" and "алгоритм" in ok:
            b = sum(a and not o for a, o in zip(ok["алгоритм"], ok[name]))
            c = sum(o and not a for a, o in zip(ok["алгоритм"], ok[name]))
            out["системы"][name]["сравнение с алгоритмом"] = {"прав только алгоритм": b, "права только программа": c, "p": mcnemar_exact(b, c)}
    return out


def verdict(main, main_test):
    """Вывод по правилу EVAL_PROTOCOL.md (разделы 6 и 11)."""
    def one(row, name):
        c = row["системы"][name]["сравнение с алгоритмом"]
        if c["p"] < 0.05:
            return "алгоритм точнее" if c["прав только алгоритм"] > c["права только программа"] else name + " точнее"
        return "разница не установлена"
    res = {"UzMorphAnalyser (набор A, новые слова)": one(main, "UzMorphAnalyser"),
           "UzbekLemma (набор A, новые слова)": one(main, "UzbekLemma"),
           "GibridStemUz (A-test, новые слова)": one(main_test, "GibridStemUz")}
    res["итог"] = ("Алгоритм точнее всех трёх открытых программ." if all(v == "алгоритм точнее" for v in res.values())
                   else "Алгоритм точнее не всех открытых программ: см. строки выше.")
    return res


def known_hashes():
    h = set()
    for name in ("dev_vocab_hashes.txt", "seen_closed_hashes.txt"):      # материалы разработки и слова, увиденные до заморозки
        h |= {x.strip() for x in open(os.path.join(HERE, "data", name), encoding="utf-8") if x.strip() and not x.startswith("#")}
    dev = os.path.join(HERE, "local", "dev_sample.csv")
    if os.path.exists(dev):
        h |= {word_hash(r["word"]) for r in csv.DictReader(open(dev, encoding="utf-8-sig"))}
    return h


def read_set_b(path):
    """Лист набора Б: (слово, лемма, второй вариант, группа); строки с пометкой и пустые считаются отдельно."""
    from openpyxl import load_workbook
    ws = load_workbook(path, read_only=True)["Набор Б"]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c else "" for c in rows[0]]
    col = {name: head.index(name) for name in ("слово", "лемма", "пометка", "второй вариант", "группа")}
    items, skipped = [], collections.Counter()
    for r in rows[1:]:
        cell = lambda name: (str(r[col[name]]).strip() if r[col[name]] is not None else "")
        if not cell("слово"):
            continue
        if cell("пометка"):
            skipped[cell("пометка")] += 1
        elif not cell("лемма"):
            skipped["лемма не заполнена"] += 1
        else:
            items.append((cell("слово"), cell("лемма"), cell("второй вариант") or None, cell("группа")))
    return items, dict(skipped)


def table(summaries):
    lines = []
    for s in summaries:
        lines += ["", f"### {s['набор']} (пар: {s['пар']})", "",
                  "| Программа | Верно | Доля | 95 % интервал | Форма сведена к лемме | Словарная форма цела | Склейки | p (Мак-Немар) |",
                  "|---|---|---|---|---|---|---|---|"]
        for name, r in s["системы"].items():
            pct = lambda a, b: f"{a / b:.1%}" if b else "—"
            cmp_ = r.get("сравнение с алгоритмом")
            merged, kept, confl = r.get("форма сведена к своей лемме"), r.get("словарная форма не испорчена"), r.get("ошибочные склейки")
            lines.append(f"| {name} | {r['верно']} | {r['доля']:.1%} | {r['ди95'][0]:.1%}–{r['ди95'][1]:.1%} | "
                         f"{pct(*merged) if merged else '—'} | {pct(*kept) if kept else '—'} | "
                         f"{confl if confl is not None else '—'} | "
                         f"{'' if not cmp_ else ('%.4f' % cmp_['p']) + ' (' + str(cmp_['прав только алгоритм']) + ' : ' + str(cmp_['права только программа']) + ')'} |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="проверка скрипта на открытых данных; закрытые не читаются")
    args = ap.parse_args()
    out_dir = os.path.join(HERE, "results_dry" if args.dry_run else "results")
    os.makedirs(out_dir, exist_ok=True)
    known = known_hashes()
    summaries, extra = [], {}

    if args.dry_run:
        a_path, b_path = os.path.join(HERE, "ud_data", "uzudt_open_dev.conllu"), None
    else:
        import freeze
        problems = freeze.verify()
        if problems:
            sys.exit("Оценка не запущена. " + " ".join(problems))
        if os.path.exists(os.path.join(out_dir, "results.json")):
            sys.exit("Итоговая оценка уже выполнялась (results/results.json существует). Повторный запуск не предусмотрен.")
        a_path, b_path = os.path.join(HERE, "ud_data", "uzudt_closed.conllu"), os.path.join(HERE, "local", "setB_sheet.xlsx")

    sysfns = systems()
    # ---- набор A ----
    sents = read_conllu(a_path)
    if args.dry_run:
        test_sents = sents                                   # проверка скрипта: открытый файл вместо обеих частей
    else:
        tid = uzudt_test_ids()
        test_sents = [x for x in sents if x["id"] in tid]
        if len(test_sents) != 201:
            sys.exit(f"Не удалось выделить часть test: найдено {len(test_sents)} предложений вместо 201.")
    toks = sent_tokens(sents)
    uniq = unique_items(toks)
    new = [it for it in uniq if word_hash(it[0]) not in known] if not args.dry_run else uniq
    new_test = [it for it in unique_items(sent_tokens(test_sents)) if word_hash(it[0]) not in known] if not args.dry_run else uniq
    rows_a = []
    for items, label in ((new, "A, новые слова, разные пары (ГЛАВНАЯ ЦИФРА; для GibridStemUz только справочно)" if not args.dry_run else "проверка скрипта: открытая часть UzUDT"),
                         (new_test, "A-test, новые слова, разные пары (ГЛАВНОЕ СРАВНЕНИЕ С GibridStemUz)"),
                         (uniq, "A, все разные пары"), (toks, "A, все слова подряд")):
        ans, ok = run_systems(items, sysfns)
        rows_a.append(summarize(items, ans, ok, label))
        summaries.append(rows_a[-1])
        if items is new:
            with open(os.path.join(out_dir, "errors_A_new.csv"), "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["слово", "эталон", "алгоритм", "известное", "варианты", "UzMorphAnalyser", "UzbekLemma", "GibridStemUz", "часть test", "алгоритм верен"])
                test_keys = {(norm_key(f_), norm_key(g_)) for f_, g_, _ in new_test}
                for (form, gold, _), good in zip(items, ok["алгоритм"]):
                    n = normalize.normalize(form)
                    w.writerow([form, gold, n["lemma"], int(n["known"]), " ".join(n["alternatives"]), ans["UzMorphAnalyser"][form],
                                ans["UzbekLemma"][form], ans["GibridStemUz"][form], int((norm_key(form), norm_key(gold)) in test_keys), int(good)])
            alts = [normalize.normalize(f) for f, _, _ in items]
            extra["A: эталон среди вариантов алгоритма"] = [sum(tools.is_correct(n["lemma"], g) or any(tools.is_correct(a, g) for a in n["alternatives"]) for n, (_, g, _) in zip(alts, items)), len(items)]
            extra["A: слов нет в словаре алгоритма"] = [sum(not n["known"] for n in alts), len(items)]
    if not args.dry_run:
        extra["вывод"] = verdict(rows_a[0], rows_a[1])
    # дополнительно: GibridStemUz с учётом предложения (так он задуман), A-test, слова подряд; в вывод не входит
    ctx = []
    for x in test_sents:
        forms = [tools.restyle(clean_form(t["form"]), STYLE) for t in x["tokens"]]
        lem = tools.gibridstemuz_sentence(forms)
        for t, l in zip(x["tokens"], lem):
            if is_word(t):
                f_ = clean_form(t["form"])
                ctx.append((f_, clean_form(t["lemma"]), {"алгоритм": normalize.normalize(f_)["lemma"],
                                                         "GibridStemUz (слово)": tools.gibridstemuz(tools.restyle(f_, STYLE)),
                                                         "GibridStemUz (с предложением)": l}))
    summaries.append(token_summary(ctx, "A-test, все слова подряд: GibridStemUz с учётом предложения (дополнительно, в вывод не входит)"))

    # ---- UT, справочно ----
    ut = unique_items(ud_tokens(os.path.join(HERE, "ud_data", "ut_all.conllu")))
    ans, ok = run_systems(ut, sysfns)
    summaries.append(summarize(ut, ans, ok, "UT, все разные пары (справочно: леммы UT предварительно ставил UzMorphAnalyser)"))

    # ---- набор Б ----
    if b_path:
        with tools.contextlib.redirect_stdout(tools.io.StringIO()):
            from UzTransliterator import UzTransliterator as _T
        tr = _T.UzTransliterator() if hasattr(_T, "UzTransliterator") else _T()
        cyr2lat = lambda w: tr.transliterate(w, from_="cyr", to="lat")
        items4, skipped = read_set_b(b_path)
        extra["Б: строк не вошло в подсчёт"] = skipped
        sys_b = systems(cyr_prepare=cyr2lat)
        sys_raw = systems()
        for label, sel in (("Б, все слова", lambda g: True), ("Б, кириллица", lambda g: g == "кириллица"), ("Б, латиница", lambda g: g != "кириллица")):
            items = [(f, g, g2) for f, g, g2, grp in items4 if sel(grp)]
            ans, ok = run_systems(items, sys_b)
            summaries.append(summarize(items, ans, ok, label))
            if label == "Б, все слова":
                with open(os.path.join(out_dir, "errors_B.csv"), "w", encoding="utf-8-sig", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["слово", "группа", "эталон", "второй вариант", "алгоритм", "единая запись", "известное", "UzMorphAnalyser", "UzbekLemma", "GibridStemUz", "алгоритм верен"])
                    for (form, gold, g2, grp), good in zip(items4, ok["алгоритм"]):
                        n = normalize.normalize(form)
                        w.writerow([form, grp, gold, g2 or "", n["lemma"], n["latin"], int(n["known"]), ans["UzMorphAnalyser"][form], ans["UzbekLemma"][form], ans["GibridStemUz"][form], int(good)])
        cyr_items = [(f, g, g2) for f, g, g2, grp in items4 if grp == "кириллица"]
        ans, ok = run_systems(cyr_items, sys_raw)
        summaries.append(summarize(cyr_items, ans, ok, "Б, кириллица, открытые программы получают слово как есть"))

    result = {"когда": datetime.datetime.now().isoformat(timespec="seconds"), "dry_run": args.dry_run, "наборы": summaries, "дополнительно": extra}
    json.dump(result, open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    md = table(summaries) + "\n\n" + "\n".join(f"- {k}: {v}" for k, v in extra.items() if k != "вывод") + "\n"
    if "вывод" in extra:
        md += "\n### Вывод по правилу протокола\n\n" + "\n".join(f"- {k}: {v}" for k, v in extra["вывод"].items()) + "\n"
    open(os.path.join(out_dir, "tables.md"), "w", encoding="utf-8").write(md)
    print(md)


if __name__ == "__main__":
    main()
