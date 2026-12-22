# -*- coding: utf-8 -*-
"""Пробная выборка документов для отладки поиска и проверка правила слов на настоящих текстах.

Берёт случайные документы из трёх источников (законы, Википедия, новости), поровну из каждого,
и пишет в папку search-work/trial рядом с папкой data (в git она не попадает):
    docs.jsonl  — документы в формате версии 0.1 (claude/zadanie-korpus-i-poisk.md, «Формат документов»);
    report.md   — как правило слов (words.py) работает на этих текстах: апострофы, кавычки, дефисы, числа.

Исходные файлы только читаются. Чтение источников и очистка разметки Википедии берутся из
code/corpus-build/find_duplicates.py (чат о корпусе), чтобы номера документов и тексты были те же.
Это временная выборка для отладки, а не коллекция: коллекцию готовит чат о корпусе.

Запуск:          python make_trial_sample.py            (около 5 минут: читаются все три источника)
Быстрая проба:   python make_trial_sample.py --limit 3000
Нужен пакет pyarrow (он уже ставился для draw_samples.py).
"""
import argparse
import collections
import json
import os
import random
import re
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from words import APOSTROPHES, WORD_RE, clean, lower_key  # noqa: E402

for _s in (sys.stdout, sys.stderr):   # консоль Windows может не знать некоторых знаков
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

SEED = 20261222
SOURCES = ("legal", "wiki", "news")
TITLES = {"legal": "Законы", "wiki": "Википедия", "news": "Новости"}
SPARE = 60            # запас: часть страниц Википедии после снятия разметки оказывается пустой
LETTER = r"[^\W\d_]"
PARTICLES = {"ku", "da", "chi", "u", "yu", "a", "ya", "mi", "e"}
AP = set(APOSTROPHES)
OTHER_MARKS = "\u02bf\u02be\uff07\u2035\u055a"     # похожи на апостроф, но в список из 12 знаков не входят


def load_readers():
    folder = os.path.join(HERE, "..", "corpus-build")
    if not os.path.exists(os.path.join(folder, "find_duplicates.py")):
        sys.exit("Не найден файл code/corpus-build/find_duplicates.py (его пишет чат о корпусе). Без него источники не прочитать.")
    sys.path.insert(0, folder)
    import find_duplicates
    return find_duplicates


def reservoir(items, k, rng, label):
    """Равновероятная выборка k элементов из потока неизвестной длины."""
    keep, n, t0 = [], 0, time.time()
    for item in items:
        n += 1
        if len(keep) < k:
            keep.append(item)
        else:
            j = rng.randrange(n)
            if j < k:
                keep[j] = item
        if n % 50000 == 0:
            print(f"  {label}: прочитано {n:,}".replace(",", " "), flush=True)
    print(f"  {label}: всего {n:,} документов, {time.time() - t0:.0f} с".replace(",", " "), flush=True)
    return keep, n


def name(ch):
    return f"U+{ord(ch):04X}"


def context(text, a, b, width=18):
    return text[max(0, a - width):b + width].replace("\n", " ")


class Stats:
    def __init__(self):
        self.c = collections.Counter()
        self.ap = collections.defaultdict(collections.Counter)      # источник → знак апострофа → сколько
        self.kept_final = collections.Counter()                     # слова с апострофом в конце
        self.dropped_final = collections.Counter()                  # слова, после которых апостроф отброшен
        self.second = collections.Counter()                         # что стоит после дефиса между буквами
        self.after_quote = collections.Counter()                    # буквы сразу после закрывающей кавычки
        self.ex = collections.defaultdict(list)
        self.per = {s: collections.Counter() for s in SOURCES}
        self.lengths = {s: [] for s in SOURCES}
        self.vocab = set()

    def example(self, kind, text, limit=12):
        if len(self.ex[kind]) < limit and text not in self.ex[kind]:
            self.ex[kind].append(text)

    def add(self, source, text):
        t = clean(text)
        per, n = self.per[source], 0
        for m in WORD_RE.finditer(t):
            w, a, b = m.group(), m.start(), m.end()
            n += 1
            before = t[a - 1] if a else ""
            after = t[b] if b < len(t) else ""
            for ch in w:
                if ch in AP:
                    self.ap[source][ch] += 1
            if any(ch in AP for ch in w):
                per["apostrophe"] += 1
            if before in AP:
                self.c["lead"] += 1
                self.example("lead", context(t, a - 1, b))
            if w[-1] in AP:
                self.kept_final[lower_key(w)] += 1
                if before in AP or after in AP:
                    self.c["suspicious"] += 1
                    self.example("suspicious", context(t, a - 1, b + 1))
            elif after in AP:
                self.c["trail"] += 1
                self.dropped_final[lower_key(w)] += 1
                self.example("trail", context(t, a, b + 1))
            digits = sum(ch.isdigit() for ch in w)
            if digits == len(w):
                per["number"] += 1
            elif digits:
                per["mixed_digit"] += 1
                self.example("mixed_digit", w, 20)
            cyr = any("\u0400" <= ch <= "\u04ff" for ch in w)
            lat = any("a" <= ch <= "z" or "A" <= ch <= "Z" or "\u00c0" <= ch <= "\u024f" for ch in w)
            if cyr:
                per["cyr"] += 1
            if cyr and lat:
                self.c["mixed_script"] += 1
                self.example("mixed_script", w, 20)
            if len(w) > 30:
                self.c["long"] += 1
                self.example("long", w[:60], 8)
            self.vocab.add(lower_key(w))
        per["words"] += n
        per["docs"] += 1
        self.lengths[source].append(n)
        for m in re.finditer(rf"(?<={LETTER})[-\u2010\u2011]({LETTER}+)", t):
            self.c["hyphen_letters"] += 1
            self.second[m.group(1).casefold()] += 1
        self.c["hyphen_digit_letter"] += len(re.findall(rf"(?<=\d)[-\u2010\u2011\u2013](?={LETTER})", t))
        self.c["hyphen_letter_digit"] += len(re.findall(rf"(?<={LETTER})[-\u2010\u2011\u2013](?=\d)", t))
        self.c["hyphen_digits"] += len(re.findall(r"(?<=\d)[-\u2010\u2011\u2013](?=\d)", t))
        for m in re.finditer(rf"[»”\"›]({LETTER}{{1,7}})(?!{LETTER})", t):
            self.c["after_quote"] += 1
            self.after_quote[m.group(1).casefold()] += 1
        for m in re.finditer(rf"{LETTER}[\u0300-\u036f]", t):
            self.c["combining"] += 1
            self.example("combining", context(t, m.start(), m.end(), 10) + f" ({name(m.group()[-1])})")
        for ch in OTHER_MARKS:
            k = t.count(ch)
            if k:
                self.c["other_mark " + name(ch)] += k


def top(counter, k=15):
    return ", ".join(f"{w} ({n})" for w, n in counter.most_common(k)) or "нет"


def write_report(path, st, counts, args, seconds):
    total = sum(p["words"] for p in st.per.values())
    pct = lambda x, base=None: f"{100 * x / (base or total or 1):.2f} %"
    L = ["# Пробная выборка и проверка правила слов", "",
         f"Составлено {time.strftime('%d.%m.%Y %H:%M')} программой `code/search/make_trial_sample.py`, зерно {args.seed}"
         + (f", проба с ограничением {args.limit} документов на источник" if args.limit else "") + f". Время: {seconds:.0f} с.", "",
         "## Выборка", "",
         "| Источник | Всего документов | Взято | Слов | Слов в документе (медиана) | Слов с апострофом | Чисел | Слов кириллицей |",
         "|---|---|---|---|---|---|---|---|"]
    for s in SOURCES:
        p = st.per[s]
        med = statistics.median(st.lengths[s]) if st.lengths[s] else 0
        L.append(f"| {TITLES[s]} | {counts[s]} | {p['docs']} | {p['words']} | {med:.0f} | {pct(p['apostrophe'], p['words'])} | "
                 f"{pct(p['number'], p['words'])} | {pct(p['cyr'], p['words'])} |")
    L += ["", f"Всего слов: {total}; разных слов (строчными, один знак апострофа): {len(st.vocab)}.", "",
          "## Знаки апострофа внутри слов", ""]
    for s in SOURCES:
        L.append(f"- {TITLES[s]}: " + (", ".join(f"{name(ch)} {ch} — {n}" for ch, n in st.ap[s].most_common()) or "нет"))
    other = {k: v for k, v in st.c.items() if k.startswith("other_mark")}
    L += ["- Похожие знаки не из списка: " + (", ".join(f"{k[11:]} — {v}" for k, v in other.items()) or "нет"), "",
          "## Правило 3: апостроф на краю слова", "",
          f"- Апостроф перед словом (отброшен): {st.c['lead']} ({pct(st.c['lead'])} слов). Примеры: " + " | ".join(st.ex["lead"]),
          f"- Апостроф после слова не на o, g (отброшен): {st.c['trail']} ({pct(st.c['trail'])}). Частые слова: {top(st.dropped_final)}. Примеры: " + " | ".join(st.ex["trail"]),
          f"- Слов с апострофом в конце после o, g (оставлен): {sum(st.kept_final.values())} ({pct(sum(st.kept_final.values()))}), разных {len(st.kept_final)}. Частые: {top(st.kept_final, 25)}",
          f"- Из них подозрительных (рядом ещё один знак апострофа, возможно, это кавычка): {st.c['suspicious']}. Примеры: " + " | ".join(st.ex["suspicious"]), "",
          "## Правило 4: дефис", "",
          f"- Между буквами: {st.c['hyphen_letters']} ({pct(st.c['hyphen_letters'])} слов). Что стоит после дефиса: {top(st.second, 30)}",
          f"- Из них частица после дефиса ({', '.join(sorted(PARTICLES))}): {sum(n for w, n in st.second.items() if w in PARTICLES)}",
          f"- Число-слово (2020-yil): {st.c['hyphen_digit_letter']}; слово-число (COVID-19): {st.c['hyphen_letter_digit']}; число-число (8-10): {st.c['hyphen_digits']}", "",
          "## Остальное", "",
          f"- Буквы сразу после закрывающей кавычки («Bunyodkor»ning): {st.c['after_quote']}. Частые: {top(st.after_quote, 12)}",
          f"- Слова из букв и цифр вместе: {sum(p['mixed_digit'] for p in st.per.values())}. Примеры: " + ", ".join(st.ex["mixed_digit"]),
          f"- Слова, где латиница и кириллица вместе: {st.c['mixed_script']}. Примеры: " + ", ".join(st.ex["mixed_script"]),
          f"- Буква с отдельным надстрочным знаком (слово разрезается): {st.c['combining']}. Примеры: " + " | ".join(st.ex["combining"]),
          f"- Слова длиннее 30 знаков: {st.c['long']}. Примеры: " + ", ".join(st.ex["long"]), ""]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L))
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="Пробная выборка документов и проверка правила слов")
    default = os.path.normpath(os.path.join(HERE, "..", "..", "..", "data"))
    if not os.path.isdir(default) and os.path.isdir(r"D:\PhD\data"):
        default = r"D:\PhD\data"
    ap.add_argument("--data", default=default, help="папка с данными (в ней legal, wikipedia, news)")
    ap.add_argument("--out", default=None, help="куда писать; по умолчанию search-work/trial рядом с data")
    ap.add_argument("--n", type=int, default=1000, help="сколько документов взять всего")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--limit", type=int, default=0, help="проба: читать не больше стольких документов из источника")
    args = ap.parse_args()
    fd = load_readers()
    for s in SOURCES:
        p = os.path.join(args.data, *fd.NEEDED[s])
        if not os.path.exists(p):
            sys.exit(f"Нет файла {p}. Папку с данными можно указать так: --data D:\\PhD\\data")
    out = args.out or os.path.join(os.path.dirname(os.path.normpath(args.data)), "search-work", "trial" + ("-proba" if args.limit else ""))
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    per_source = {s: args.n // 3 + (i < args.n % 3) for i, s in enumerate(SOURCES)}
    real_clean = fd.clean_wiki
    docs, counts = [], {}
    print("Читаю источники (исходные файлы не меняются):", flush=True)
    for s in SOURCES:
        rng = random.Random(f"{args.seed}-{s}")
        fd.clean_wiki = lambda t: t          # разметку Википедии снимаем только у взятых страниц: так в несколько раз быстрее
        try:
            keep, counts[s] = reservoir(fd.ITER[s](args.data, args.limit), per_source[s] + SPARE, rng, TITLES[s])
        finally:
            fd.clean_wiki = real_clean
        rng.shuffle(keep)
        taken = 0
        for doc_id, domain, title, text in keep:
            if taken == per_source[s]:
                break
            if s == "wiki":
                text = real_clean(text)
            title, text = (title or "").strip(), (text or "").strip()
            script = fd.script_of(title + "\n" + text)
            if script == "none" or not WORD_RE.search(text):
                continue                         # пустой документ: нет ни одного слова
            docs.append({"id": doc_id, "source": s, "domain": domain or "", "script": script, "title": title,
                         "text": text, "parent": "", "part": 0})
            taken += 1
    docs.sort(key=lambda d: (SOURCES.index(d["source"]), d["id"]))
    st = Stats()
    with open(os.path.join(out, "docs.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
            st.add(d["source"], d["title"] + "\n" + d["text"])
    text = write_report(os.path.join(out, "report.md"), st, counts, args, time.time() - t0)
    print()
    print(text)
    print(f"\nГотово: {len(docs)} документов. Файлы: {os.path.join(out, 'docs.jsonl')} и report.md")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nОстановлено. Исходные тексты не изменены; можно запустить ещё раз.")
        sys.exit(130)
