# -*- coding: utf-8 -*-
"""Где правило слов (words.py) оставляет текст «как есть»: подсчёт таких мест. Ничего не меняет.

Запуск:   python measure_word_rule.py --collection             вся коллекция (несколько минут)
          python measure_word_rule.py                          пробная выборка
          python measure_word_rule.py --docs ФАЙЛ --index ПАПКА --out ПАПКА
Нужны файл документов и готовый индекс (из него берётся cards.tsv: слова, частоты, отметка словаря).

Для каждого случая считается, сколько раз он встретился, в скольких документах (частях) и из каких источников.
Примеры — отдельные слова, не длиннее 46 знаков; предложений и номеров документов в отчёте нет.
Отчёт: word_rule/report.json рядом с папкой индекса и таблица в окне.
Запросы эксперимента не читаются и не нужны.
"""
import argparse
import collections
import itertools
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from words import APOSTROPHES, WORD_RE, clean, lower_key  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

Counter = collections.Counter
# окончания, которые бывают написаны отдельно от слова: после кавычки, скобки, знака процента или дефиса
ENDINGS = set("gi ga ka qa ni ning da dan dagi gacha i si im ini iga ining ida idan sini siga sining sida sidan imiz "
              "lar lari larga larni larning larda lardan lardagi lariga larini larining larida laridan dek day dir cha "
              "ги га ка қа ни нинг да дан даги гача и си ини ига ининг ида идан сини сига сининг сида сидан "
              "лар лари ларга ларни ларнинг ларда лардан лардаги ларига ларини ларининг ларида ларидан дек дай дир ча".split())
PARTICLES = set("da ku chi mi ya yu u да ку чи ми я ю у".split())          # -да после дефиса считается частицей
AFTER_NUMBER = set("ta та ga га da да ni ни ning нинг dan дан dagi даги chi чи inchi инчи nchi нчи ka ка gacha гача".split())
QUOTES = "”»\"“″„‟" + APOSTROPHES
HYPHENS = ("-", "–", "—", "‑", "‐", "−")
NAMES = {
    "quote_end": "окончание после кавычки: «Daryo»ning",
    "paren_end": "окончание после скобки: (shahar)lar",
    "in_paren": "окончание в скобке: vakil(lar)",
    "percent_end": "окончание после % или °: 70%dan",
    "hyphen_end": "окончание после дефиса: xodim-lar",
    "particle": "частица после дефиса: bo‘lsa-da",
    "broken_hyphen": "слово разорвано дефисом: tad-qiqot",
    "broken_space": "слово разорвано пробелом: birg a",
    "glued_words": "два слова склеены: ayrim|hollarda",
    "word_number": "слово и число склеены: yil1",
    "number_word": "число и слово склеены: 52sonlar",
    "number_end": "число и окончание вместе: 15ta",
    "mix_long": "длинная смесь букв и цифр",
    "codes": "коды из букв и цифр: I42, m2, A4",
    "superscript": "знаки ² ³ ½ в слове: km²",
    "damaged": "испорченная буква: x�dim",
    "quote_apostrophe": "слово в апострофах-кавычках: ‘Daryo’",
    "no_apostrophe": "пропущен апостроф: ozbek",
    "no_cyr_letter": "русская буква вместо узбекской: узбек",
    "new_latin": "буквы обновлённой латиницы: ö ğ ş ç",
    "long": "длиннее 30 знаков",
}
ALL_AP = re.compile(f"[{re.escape(APOSTROPHES)}]")
RUNS = re.compile(r"\d+|[^\W\d_]+")
SPACE = re.compile(r"\s")
DAMAGED = re.compile(r"[^\W\d_]*\ufffd[^\W\d_]*|[^\W\d_]+\?[^\W\d_]+")
CYR = {"у": "ў", "к": "қ", "г": "ғ", "х": "ҳ"}
NEW = {"ö": "o'", "ğ": "g'", "ş": "sh", "ç": "ch", "ñ": "ng"}


def read_cards(index, min_count):
    """Слова индекса: частота всех слов и опорные слова (есть в словаре, встретились не меньше min_count раз, без цифр)."""
    count, in_dict, support = {}, set(), {}
    with open(os.path.join(index, "cards.tsv"), encoding="utf-8") as f:
        head = next(f).rstrip("\n").split("\t")
        k, c, v = head.index("u0"), head.index("count"), head.index("known")
        for line in f:
            p = line.rstrip("\n").split("\t")
            w, n = p[k], int(p[c])
            count[w] = n
            if p[v] == "1":
                in_dict.add(w)
                if n >= min_count and len(w) >= 3 and not any(ch.isdigit() for ch in w):
                    support[w] = n
    return count, in_dict, support


def number_kind(word):
    """Вид слова, в котором есть и цифры, и буквы."""
    runs = RUNS.findall(ALL_AP.sub("", word))
    kinds = "".join("1" if r[0].isdigit() else "a" for r in runs)
    longest = max((len(r) for r in runs if not r[0].isdigit()), default=0)
    if any(ch.isnumeric() and not ch.isdecimal() for ch in word):
        return "superscript"
    if kinds == "1a" and lower_key(runs[1]) in AFTER_NUMBER:
        return "number_end"
    if longest <= 2:
        return "codes"
    return {"a1": "word_number", "1a": "number_word"}.get(kinds, "mix_long")


class Tally:
    def __init__(self):
        self.n, self.docs = Counter(), Counter()
        self.source, self.words = collections.defaultdict(Counter), collections.defaultdict(Counter)
        self.seen = set()

    def add(self, kind, example, source):
        self.n[kind] += 1
        self.source[kind][source] += 1
        self.words[kind][example[:46]] += 1
        self.seen.add(kind)

    def end_doc(self):
        self.docs.update(self.seen)
        self.seen = set()


def scan(path, support, in_dict, say=print):
    """Один проход по документам: всё, что видно только в тексте (что стоит между словами)."""
    t, gaps, gap_words, words, docs = Tally(), Counter(), collections.defaultdict(Counter), 0, 0
    lone, lone_after = Counter(), Counter()                     # отдельные «окончания»: в скольких документах; из них — только из-за знака
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            src, docs = d.get("source") or "", docs + 1
            alone, after = set(), set()
            for field in ("title", "text"):
                text, prev = clean(d.get(field) or ""), None
                for m in WORD_RE.finditer(text):
                    w = m.group(0)
                    key = lower_key(w)
                    words += 1
                    gap = text[prev.end():m.start()] if prev is not None else None
                    tail = None
                    if gap and not SPACE.search(gap):
                        a = prev.group(0)
                        gaps[gap] += 1
                        near = a[-14:] + gap + w[:14]
                        gap_words[gap][near] += 1
                        ending = key in ENDINGS
                        if ending and gap[-1] in QUOTES:
                            tail = "quote_end"
                        elif ending and gap[-1] == ")":
                            tail = "paren_end"
                        elif ending and gap == "(":
                            tail = "in_paren"
                        elif ending and gap[-1] in "%°‰":
                            tail = "percent_end"
                        elif gap in HYPHENS and (a[-1].isalpha() or a[-1] in APOSTROPHES) and w[0].isalpha():
                            ka = lower_key(a)
                            if key in PARTICLES:
                                tail = "particle"
                            elif ending:
                                tail = "hyphen_end"
                            elif ka + key in support and not (ka in in_dict and key in in_dict) and not ka.startswith(key) and not key.startswith(ka):
                                tail = "broken_hyphen"
                        if tail:
                            t.add(tail, near, src)
                    elif gap == " ":
                        ka = lower_key(prev.group(0))
                        if ka not in in_dict and key not in in_dict and ka + key in support:
                            t.add("broken_space", f"{prev.group(0)} {w}", src)
                    if key in ENDINGS:
                        (after if tail else alone).add(key)
                    if w[-1] in APOSTROPHES and m.start() and text[m.start() - 1] in APOSTROPHES:
                        t.add("quote_apostrophe", text[m.start() - 1:m.end()], src)
                    if any(ch.isnumeric() for ch in w) and any(ch.isalpha() for ch in w):
                        t.add(number_kind(w), w, src)
                    if len(w) > 30:
                        t.add("long", w, src)
                    prev = m
                for m in DAMAGED.finditer(text):
                    t.add("damaged", m.group(0), src)
            lone.update(alone | after)
            lone_after.update(after - alone)
            t.end_doc()
            if docs % 10000 == 0:
                say(f"   прочитано документов: {docs}", flush=True)
    return t, gaps, gap_words, words, docs, lone, lone_after


def variants(word, table, most=4):
    """Записи слова, в которых часть букв заменена по таблице (не больше most мест)."""
    at = [i for i, ch in enumerate(word) if ch in table][:most]
    for r in range(1, len(at) + 1):
        for chosen in itertools.combinations(at, r):
            yield "".join(table[ch] if i in chosen else ch for i, ch in enumerate(word))


def by_vocabulary(count, in_dict, support):
    """То, что видно по списку слов: слово не из словаря, а рядом есть частое словарное."""
    out = {k: Counter() for k in ("glued_words", "no_apostrophe", "no_cyr_letter", "new_latin")}
    for w, n in count.items():
        if w in in_dict or len(w) < 4 or any(ch.isdigit() for ch in w):
            continue
        for kind, table in (("no_apostrophe", {"o": "o'", "g": "g'"}), ("no_cyr_letter", CYR), ("new_latin", NEW)):
            if any(ch in table for ch in w) and (kind != "no_apostrophe" or "'" not in w):
                hit = next((v for v in variants(w, table) if support.get(v, 0) >= max(20, 5 * n)), None)
                if hit:
                    out[kind][f"{w} → {hit}"] += n
                    break
        else:
            if len(w) >= 10:
                cut = next((i for i in range(4, len(w) - 3) if w[:i] in support and w[i:] in support and w[i:] not in ENDINGS), None)
                if cut:
                    out["glued_words"][f"{w[:cut]}|{w[cut:]}"] += n
    return out


def main():
    ap = argparse.ArgumentParser(description="Подсчёт мест, где правило слов оставляет текст «как есть»")
    ap.add_argument("--docs", default=None)
    ap.add_argument("--index", default=None)
    ap.add_argument("--collection", action="store_true", help="вся коллекция: collection/docs.jsonl и search-work/collection/index")
    ap.add_argument("--out", default=None, help="папка отчёта (по умолчанию word_rule рядом с папкой индекса)")
    ap.add_argument("--min-count", type=int, default=10, help="сколько раз должно встретиться опорное слово (по умолчанию 10)")
    args = ap.parse_args()
    from screen import resolve_paths
    try:
        docs_path, index = resolve_paths(args.docs, args.index, args.collection)
    except FileNotFoundError as e:
        sys.exit(str(e))
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(index)), "word_rule")
    t0 = time.time()
    print("Читаю слова индекса…", flush=True)
    count, in_dict, support = read_cards(index, args.min_count)
    print(f"Разных слов {len(count)}, опорных {len(support)}. Читаю тексты…", flush=True)
    t, gaps, gap_words, words, docs, lone, lone_after = scan(docs_path, support, in_dict)
    if words != sum(count.values()):
        sys.exit(f"Слов в файле {words}, а в индексе {sum(count.values())}: индекс построен по другому файлу или правилу слов.")
    print("Сравниваю слова между собой…", flush=True)
    for kind, x in by_vocabulary(count, in_dict, support).items():
        t.n[kind] = sum(x.values())
        t.words[kind] = x
    report = {"docs": docs, "words": words, "different_words": len(count), "support_words": len(support), "min_count": args.min_count,
              "seconds": round(time.time() - t0, 1), "cases": {}, "gaps": [], "endings": {}}
    print(f"\nДокументов {docs}, слов {words}. Случай: сколько раз (на 10 000 слов), в скольких документах, примеры")
    for kind, name in sorted(NAMES.items(), key=lambda z: -t.n[z[0]]):
        x = t.words[kind]
        report["cases"][kind] = {"name": name, "count": t.n[kind], "docs": t.docs.get(kind), "sources": dict(t.source[kind]),
                                 "different": len(x), "examples": x.most_common(60)}
        print(f"{t.n[kind]:8} ({1e4 * t.n[kind] / max(1, words):5.1f}) {t.docs.get(kind, '-'):>6}  {name}. "
              + "; ".join(f"{w} ×{n}" for w, n in x.most_common(4)))
    report["gaps"] = [{"gap": g, "count": n, "examples": gap_words[g].most_common(4)} for g, n in gaps.most_common(150)]
    report["endings"] = {w: {"docs": n, "only_after_sign": lone_after[w]} for w, n in lone.most_common(40)}
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "report.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"\nГотово за {time.time() - t0:.0f} с. Отчёт: {path}")


if __name__ == "__main__":
    main()
