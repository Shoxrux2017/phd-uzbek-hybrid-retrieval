# -*- coding: utf-8 -*-
"""Случайная выборка слов из текстов автора для разработки и для набора Б.

Читает три источника из папки с данными (по умолчанию D:\\PhD\\data, то есть ../../../data):
    legal/documents/train-00000-of-00001.parquet   — Uzbek Legal Corpus (Lex.uz, латиница)
    wikipedia/uzwiki-latest-pages-articles.xml.bz2 — узбекская Википедия
    news/Uzbek_News_Dataset.zip                    — Uzbek News Dataset

и пишет в папку local/ (в git она не попадает):
    sources_profile.json — сведения об источниках: количества, письменность, знаки апострофа, ошибки;
    dev_sample.csv       — 300 слов с предложениями для разработки алгоритма;
    setB_sheet.xlsx      — 250 слов с предложениями для набора Б; ответы вписывает автор;
    setB_key.csv         — те же 250 слов с источником (служебный файл, без ответов).

Как выбираются слова. Документы каждого источника берутся с вероятностью, пропорциональной
длине текста, из каждого взятого документа — одно случайное слово вместе с предложением.
Так каждое слово в текстах имеет примерно равный шанс попасть в выборку. Каждое слово берётся
один раз. Слова, которые есть в материалах разработки (data/dev_vocab_hashes.txt), не берутся.
Сначала набирается выборка для разработки, затем набор Б; они не пересекаются.
Текстов на узбекской кириллице в этих источниках очень мало (15 документов на 15.12.2026), поэтому
для кириллицы из одного документа берётся несколько слов (не больше CYR_MAX_PER_DOC).
Зерно случайных чисел задано в SEED, поэтому повторный запуск даёт те же слова.

Запуск:
    pip install pyarrow openpyxl
    python draw_samples.py
Пробный запуск на части данных (результаты в local_test/, для набора Б не годятся):
    python draw_samples.py --limit 3000

Слова набора Б на экран не выводятся.
"""
import argparse
import bz2
import csv
import hashlib
import heapq
import io
import json
import os
import platform
import random
import re
import sys
import time
import zipfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from udlib import APOSTROPHES, norm_key, word_hash  # noqa: E402

for _stream in (sys.stdout, sys.stderr):   # консоль Windows может не знать некоторых знаков
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

SEED = 20261215
QUOTA_DEV = {"legal_lat": 75, "wiki_lat": 75, "news_lat": 75, "cyr": 75}
QUOTA_B = {"cyr": 100, "legal_lat": 50, "wiki_lat": 50, "news_lat": 50}
GROUP_TITLES = {"cyr": "кириллица", "legal_lat": "законы", "wiki_lat": "Википедия", "news_lat": "новости"}
RESERVOIR = 1500       # сколько документов держим на группу
MAX_DOC_CHARS = 30000  # из очень длинного документа берём случайный кусок такой длины

L = r"[^\W\d_]"
AP = re.escape(APOSTROPHES)
# Слово: буквы; апостроф внутри слова (ta’lim, o‘zbek) или после o/g в конце (tog‘); дефис между частями.
PART = rf"{L}(?:{L}|[{AP}](?={L})|(?<=[oOgG])[{AP}])*"
WORD_RE = re.compile(rf"{PART}(?:-{PART})*")
LAT_RE = re.compile(rf"^[A-Za-z\u00C0-\u024F{AP}\-]+$")
CYR_RE = re.compile(rf"^[\u0400-\u04FF{AP}\-]+$")
UZ_CYR_LETTERS = set("ўқғҳЎҚҒҲ")
NOT_UZ_CYR_LETTERS = set("әңөұүһіӣӯҷӘҢӨҰҮҺІӢӮҶ")   # казахские, киргизские, таджикские буквы
CYR_MAX_PER_DOC = 30   # документов на кириллице мало, поэтому из одного берётся несколько слов
ROMAN_RE = re.compile(r"^[IVXLCDM]+$")
SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")
MARKUP_RE = re.compile(r"[{}\[\]|<>=_\\]|https?:|www\.")


def int_seed(*parts):
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16], 16)


def token_script(tok):
    if LAT_RE.match(tok):
        return "lat"
    if CYR_RE.match(tok):
        return "cyr"
    return "mixed"


def doc_script(text):
    """Письменность документа и причина, если он не берётся.

    lat — латиница; uzcyr — узбекская кириллица; other — прочее. Причины для other:
    few_letters (почти нет букв), mixed (латиница и кириллица вперемешку),
    cyr_no_uz_letters (кириллица без букв ў, қ, ғ, ҳ: скорее всего, не узбекский текст).
    """
    head = text[:6000]
    lat = sum("a" <= ch.lower() <= "z" for ch in head)
    cyr = sum("\u0400" <= ch <= "\u04FF" for ch in head)
    if lat + cyr < 50:
        return "other", "few_letters"
    if cyr / (lat + cyr) > 0.6:
        if any(ch in UZ_CYR_LETTERS for ch in text[:20000]):
            return "uzcyr", ""
        return "other", "cyr_no_uz_letters"
    if lat / (lat + cyr) > 0.8:
        return "lat", ""
    return "other", "mixed"


# ---------- чтение источников ----------

def iter_legal(root, limit, prof):
    path = os.path.join(root, "legal", "documents", "train-00000-of-00001.parquet")
    col, idcol = "full_text", "doc_id"
    if not os.path.exists(path):
        path = os.path.join(root, "legal", "articles", "train-00000-of-00001.parquet")
        col, idcol = "article_text", "id"
    prof["file"] = path
    if not os.path.exists(path):
        prof["error"] = "файл не найден"
        return
    try:
        import pyarrow.parquet as pq
    except ImportError:
        prof["error"] = "не установлен pyarrow: pip install pyarrow"
        return
    prof["bytes"] = os.path.getsize(path)
    pf = pq.ParquetFile(path)
    prof["columns"] = pf.schema_arrow.names
    if col not in prof["columns"]:
        prof["error"] = f"нет столбца {col}"
        return
    cols = [c for c in (idcol, col) if c in prof["columns"]]
    n = 0
    for batch in pf.iter_batches(batch_size=200, columns=cols):
        d = batch.to_pydict()
        ids = d.get(idcol) or [None] * len(d[col])
        for i, text in zip(ids, d[col]):
            if text:
                yield f"legal:{i}", text
                n += 1
                if limit and n >= limit:
                    return


def clean_wiki(t):
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", " ", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", " ", t, flags=re.S)
    for _ in range(8):
        t2 = re.sub(r"\{\{[^{}]*\}\}", " ", t)
        if t2 == t:
            break
        t = t2
    t = re.sub(r"\{\|.*?\|\}", " ", t, flags=re.S)
    t = re.sub(r"\[\[(?:Fayl|File|Rasm|Image|Turkum|Category|Media)\s*:[^\[\]]*(?:\[\[[^\[\]]*\]\][^\[\]]*)*\]\]", " ", t, flags=re.I)
    t = re.sub(r"\[\[[a-z\-]{2,12}:[^\[\]]*\]\]", " ", t)
    t = re.sub(r"\[\[[^\[\]|]*\|([^\[\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\[\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", t)
    t = re.sub(r"\[?https?://\S+\]?", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"'{2,}", "", t)
    lines = []
    for line in t.split("\n"):
        line = line.strip()
        if not line or line.startswith(("=", "{", "|", "!", "}")):
            continue
        line = re.sub(r"^[*#:;]+\s*", "", line)
        if line:
            lines.append(re.sub(r"[ \t\u00a0]+", " ", line))
    return "\n".join(lines)


def iter_wiki(root, limit, prof):
    path = os.path.join(root, "wikipedia", "uzwiki-latest-pages-articles.xml.bz2")
    prof["file"] = path
    if not os.path.exists(path):
        prof["error"] = "файл не найден"
        return
    prof["bytes"] = os.path.getsize(path)
    n = 0
    with bz2.open(path, "rb") as f:
        title, ns, redirect, text, root = None, None, False, None, None
        for event, el in ET.iterparse(f, events=("start", "end")):
            if event == "start":
                if root is None:
                    root = el
                continue
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "title":
                title = el.text
            elif tag == "ns":
                ns = el.text
            elif tag == "redirect":
                redirect = True
            elif tag == "text":
                text = el.text
            elif tag == "page":
                if ns == "0" and not redirect and text:
                    yield f"wiki:{title}", text   # разметка снимается позже, только у взятых страниц
                    n += 1
                title, ns, redirect, text = None, None, False, None
                root.clear()
                if limit and n >= limit:
                    return


def decode_bytes(b):
    t = b.decode("utf-8", errors="replace")
    if t.count("\ufffd") > max(3, len(t) // 100):
        try:
            return b.decode("cp1251")
        except UnicodeDecodeError:
            pass
    return t


def best_text_field(rows):
    """Имя поля с самыми длинными строками (для csv и json с неизвестным устройством)."""
    score = {}
    for r in rows[:200]:
        for k, v in r.items():
            if isinstance(v, str):
                score[k] = score.get(k, 0) + len(v)
    return max(score, key=score.get) if score else None


def iter_news(root, limit, prof):
    path = os.path.join(root, "news", "Uzbek_News_Dataset.zip")
    prof["file"] = path
    if not os.path.exists(path):
        prof["error"] = "файл не найден"
        return
    prof["bytes"] = os.path.getsize(path)
    ext_count, top_dirs, n = {}, {}, 0
    prof["extensions"], prof["top_folders"] = ext_count, top_dirs
    csv.field_size_limit(1 << 30)
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            ext = os.path.splitext(name)[1].lower()
            ext_count[ext] = ext_count.get(ext, 0) + 1
            parts = name.split("/")
            top = "/".join(parts[:-1][:2]) or "."
            top_dirs[top] = top_dirs.get(top, 0) + 1
            try:
                if ext == ".txt":
                    yield f"news:{name}", decode_bytes(zf.read(info))
                    n += 1
                elif ext == ".csv":
                    # читаем построчно: файл может быть очень большим
                    with zf.open(info) as fb:
                        reader = csv.DictReader(io.TextIOWrapper(fb, encoding="utf-8", errors="replace", newline=""))
                        buf, field, i = [], None, -1
                        for i, r in enumerate(reader):
                            if field is None:
                                buf.append((i, r))
                                if len(buf) < 200:
                                    continue
                                field = best_text_field([x for _, x in buf])
                                pending, buf = buf, []
                            else:
                                pending = [(i, r)]
                            for j, rr in pending:
                                if field and rr.get(field):
                                    yield f"news:{name}#{j}", rr[field]
                                    n += 1
                                    if limit and n >= limit:
                                        return
                        if field is None and buf:
                            field = best_text_field([x for _, x in buf])
                            for j, rr in buf:
                                if field and rr.get(field):
                                    yield f"news:{name}#{j}", rr[field]
                                    n += 1
                                    if limit and n >= limit:
                                        return
                        prof.setdefault("csv_text_field", {})[name] = field
                elif ext in (".json", ".jsonl"):
                    raw = decode_bytes(zf.read(info))
                    rows = [json.loads(x) for x in raw.splitlines() if x.strip()] if ext == ".jsonl" else json.loads(raw)
                    if isinstance(rows, dict):
                        rows = next((v for v in rows.values() if isinstance(v, list)), [])
                    rows = [r for r in rows if isinstance(r, dict)]
                    field = best_text_field(rows)
                    prof.setdefault("json_text_field", {})[name] = field
                    for i, r in enumerate(rows):
                        if field and r.get(field):
                            yield f"news:{name}#{i}", r[field]
                            n += 1
                            if limit and n >= limit:
                                return
            except Exception as e:  # один испорченный файл не должен останавливать работу
                prof.setdefault("read_errors", []).append(f"{name}: {type(e).__name__}")
                if len(prof["read_errors"]) > 50:
                    prof["error"] = "слишком много ошибок чтения"
                    return
            if limit and n >= limit:
                return


# ---------- выборка ----------

class Reservoir:
    """Взвешенная выборка без возвращения (Efraimidis, Spirakis): ключ = u ** (1 / вес)."""

    def __init__(self, k):
        self.k, self.heap, self.n, self.weight = k, [], 0, 0

    def offer(self, u, weight, ref, text):
        self.n += 1
        self.weight += weight
        key = u ** (1.0 / weight)
        if len(self.heap) < self.k:
            heapq.heappush(self.heap, (key, self.n, ref, text))
        elif key > self.heap[0][0]:
            heapq.heapreplace(self.heap, (key, self.n, ref, text))

    def ordered(self):
        return sorted(self.heap, reverse=True)


def clip(text, rng):
    if len(text) <= MAX_DOC_CHARS:
        return text
    start = int(rng.random() * (len(text) - MAX_DOC_CHARS))
    return text[start:start + MAX_DOC_CHARS]


def eligible_tokens(text, want):
    """Список (предложение, начало, конец) для слов нужной письменности."""
    out = []
    for sent in SENT_SPLIT.split(text):
        if not sent:
            continue
        sent = sent.strip()
        if not (20 <= len(sent) <= 400) or MARKUP_RE.search(sent):
            continue
        toks = list(WORD_RE.finditer(sent))
        if not (4 <= len(toks) <= 60):
            continue
        if want == "cyr" and (not any(ch in UZ_CYR_LETTERS for ch in sent) or any(ch in NOT_UZ_CYR_LETTERS for ch in sent)):
            continue   # без ў, қ, ғ, ҳ предложение может быть русским; с ә, ұ, ң и т. п. оно казахское или таджикское
        for m in toks:
            w = m.group()
            if sum(ch.isalpha() for ch in w) < 2 or ROMAN_RE.match(w):
                continue
            if token_script(w) == want:
                out.append((sent, m.start(), m.end()))
    return out


def draw(res_by_group, exclude_hashes, prof):
    """Идёт по документам каждой группы в случайном порядке и берёт слова.

    Латиница: одно слово из документа. Кириллица: документов мало, поэтому документы обходятся
    по кругу и из каждого берётся по одному новому слову за круг, не больше CYR_MAX_PER_DOC.
    """
    taken = set()
    samples = {"dev": [], "B": []}

    def accept(group, want, target, ref, sent, a, b, got, stat):
        word = sent[a:b]
        h = word_hash(word)
        if h in exclude_hashes:
            stat["skipped_known_word"] += 1
            return False
        if h in taken:
            stat["skipped_repeat"] += 1
            return False
        taken.add(h)
        got[target] += 1
        samples[target].append({"group": group, "source": ref.split(":", 1)[0], "script": want, "word": word,
                                "sentence": sent[:a] + "⟦" + word + "⟧" + sent[b:], "doc": ref})
        return True

    for group in ("legal_lat", "wiki_lat", "news_lat", "cyr"):
        want = "cyr" if group == "cyr" else "lat"
        need = [("dev", QUOTA_DEV[group]), ("B", QUOTA_B[group])]
        got = {"dev": 0, "B": 0}
        stat = {"docs_tried": 0, "skipped_known_word": 0, "skipped_repeat": 0, "docs_without_words": 0}

        def target_now():
            return next((name for name, q in need if got[name] < q), None)

        if group != "cyr":
            for key, _, ref, text in res_by_group[group].ordered():
                target = target_now()
                if target is None:
                    break
                stat["docs_tried"] += 1
                if ref.startswith("wiki:"):
                    text = clean_wiki(text)
                cands = eligible_tokens(text, want)
                if not cands:
                    stat["docs_without_words"] += 1
                    continue
                rng = random.Random(int_seed(SEED, "token", ref))
                sent, a, b = cands[int(rng.random() * len(cands))]
                accept(group, want, target, ref, sent, a, b, got, stat)
        else:
            docs = []
            for key, _, ref, text in res_by_group[group].ordered():
                stat["docs_tried"] += 1
                if ref.startswith("wiki:"):
                    text = clean_wiki(text)
                cands = eligible_tokens(text, want)
                if not cands:
                    stat["docs_without_words"] += 1
                    continue
                rng = random.Random(int_seed(SEED, "token", ref))
                first = int(rng.random() * len(cands))
                keys = [rng.random() for _ in cands]
                order = [first] + [i for i in sorted(range(len(cands)), key=keys.__getitem__) if i != first]
                docs.append({"ref": ref, "cands": cands, "order": order, "pos": 0, "n": 0})
            progress = True
            while progress and target_now() is not None:
                progress = False
                for d in docs:
                    target = target_now()
                    if target is None:
                        break
                    while d["pos"] < len(d["order"]) and d["n"] < CYR_MAX_PER_DOC:
                        sent, a, b = d["cands"][d["order"][d["pos"]]]
                        d["pos"] += 1
                        if accept(group, want, target, d["ref"], sent, a, b, got, stat):
                            d["n"] += 1
                            progress = True
                            break
            stat["words_per_doc"] = {d["ref"]: d["n"] for d in docs}
        stat.update({"dev": got["dev"], "B": got["B"], "dev_quota": QUOTA_DEV[group], "B_quota": QUOTA_B[group]})
        prof["draw"][group] = stat
    return samples


def apostrophe_profile(res_by_group):
    """Какие знаки стоят на месте апострофа внутри слов (по документам, попавшим в выборку документов)."""
    out = {}
    pat = re.compile(rf"(?<={L})[{AP}]")
    for group, res in res_by_group.items():
        cnt = {}
        for _, _, ref, text in res.heap[:1500]:
            for ch in pat.findall(text[:20000]):
                k = f"U+{ord(ch):04X}"
                cnt[k] = cnt.get(k, 0) + 1
        out[group] = dict(sorted(cnt.items(), key=lambda kv: -kv[1]))
    return out


# ---------- запись ----------

def write_csv(path, rows, fields):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def write_sheet(path, rows):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font
        from openpyxl.worksheet.datavalidation import DataValidation
    except ImportError:
        alt = os.path.splitext(path)[0] + ".csv"
        with open(alt, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["№", "слово", "предложение", "лемма", "пометка", "второй вариант", "комментарий", "группа"])
            for r in rows:
                w.writerow([r["id"], r["word"], r["sentence"], "", "", "", "", GROUP_TITLES[r["group"]]])
        return alt, "не установлен openpyxl (pip install openpyxl): лист записан как CSV"
    wb = Workbook()
    ws = wb.active
    ws.title = "Набор Б"
    ws.append(["№", "слово", "предложение", "лемма", "пометка", "второй вариант", "комментарий", "группа"])
    for r in rows:
        sent = r["sentence"] if not r["sentence"].startswith(("=", "+", "-", "@")) else " " + r["sentence"]
        ws.append([r["id"], r["word"], sent, None, None, None, None, GROUP_TITLES[r["group"]]])
    for c in ws[1]:
        c.font = Font(bold=True)
    for col, width in zip("ABCDEFGH", (6, 24, 90, 22, 16, 18, 30, 12)):
        ws.column_dimensions[col].width = width
    for row in ws.iter_rows(min_row=2, min_col=3, max_col=3):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    if rows:
        dv = DataValidation(type="list", formula1='"не узбекское,опечатка,не слово"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"E2:E{len(rows) + 1}")
    info = wb.create_sheet("Инструкция")
    for line in (
        "Набор Б: одна строка — одно слово в его предложении. Слово в предложении выделено скобками ⟦ ⟧.",
        "Столбец «лемма»: словарная форма слова в этом предложении, латиницей, даже если слово на кириллице.",
        "Столбец «пометка»: только если лемму дать нельзя (не узбекское, опечатка, не слово).",
        "Столбец «второй вариант»: если даже по предложению подходят две леммы.",
        "Правила и примеры: файл ANNOTATION_GUIDE.md в этой же папке репозитория.",
        "Программами для лемм и подсказками ИИ при разметке пользоваться нельзя.",
        "Столбцы «№», «слово», «предложение», «группа» не менять и строки не удалять.",
    ):
        info.append([line])
    info.column_dimensions["A"].width = 120
    wb.save(path)
    return path, None


def main():
    ap = argparse.ArgumentParser(description="Случайная выборка слов для разработки и набора Б")
    ap.add_argument("--data", default=os.path.normpath(os.path.join(HERE, "..", "..", "..", "data")),
                    help="папка с данными (в ней legal/, wikipedia/, news/)")
    ap.add_argument("--out", default=None, help="куда писать результаты (по умолчанию local/)")
    ap.add_argument("--limit", type=int, default=0, help="пробный запуск: не больше стольких документов из источника")
    ap.add_argument("--exclude", default=os.path.join(HERE, "data", "dev_vocab_hashes.txt"),
                    help="файл с отпечатками уже известных слов")
    args = ap.parse_args()
    out = args.out or os.path.join(HERE, "local_test" if args.limit else "local")
    os.makedirs(out, exist_ok=True)
    t0 = time.time()

    hpath = args.exclude
    if not os.path.exists(hpath):
        sys.exit("Нет файла data/dev_vocab_hashes.txt: сначала выполните git pull")
    exclude = {x.strip() for x in open(hpath, encoding="utf-8") if x.strip() and not x.startswith("#")}

    prof = {"seed": SEED, "python": platform.python_version(), "platform": platform.platform(), "data": args.data,
            "limit": args.limit, "sources": {}, "draw": {}, "known_words_excluded": len(exclude)}
    res = {g: Reservoir(RESERVOIR) for g in ("legal_lat", "wiki_lat", "news_lat", "cyr")}
    rng = random.Random(int_seed(SEED, "reservoir"))
    for name, it in (("legal", iter_legal), ("wiki", iter_wiki), ("news", iter_news)):
        sp = prof["sources"][name] = {"docs": 0, "chars": 0, "script": {"lat": 0, "uzcyr": 0, "other": 0}}
        ts = time.time()
        print(f"[{name}] читаю...", flush=True)
        try:
            for ref, text in it(args.data, args.limit, sp):
                sp["docs"] += 1
                sp["chars"] += len(text)
                u = rng.random() or 1e-12
                sc, why = doc_script(text)
                sp["script"][sc] += 1
                if why:   # почему документ не взят и несколько примеров (только названия, без текста)
                    sp.setdefault("other_reasons", {})
                    sp["other_reasons"][why] = sp["other_reasons"].get(why, 0) + 1
                    ex = sp.setdefault("other_examples", {}).setdefault(why, [])
                    if len(ex) < 12:
                        ex.append(f"{ref} ({len(text)} зн.)")
                if name == "news":   # письменность по папкам архива
                    parts = ref.split(":", 1)[1].split("/")
                    folder = parts[1] if len(parts) > 2 else parts[0]
                    fs = sp.setdefault("folders", {}).setdefault(folder, {"lat": 0, "uzcyr": 0, "other": 0})
                    fs[sc] += 1
                if sc == "lat":
                    res[f"{name}_lat"].offer(u, len(text), ref, clip(text, rng))
                elif sc == "uzcyr":
                    res["cyr"].offer(u, len(text), ref, clip(text, rng))
                    sp["cyr_chars"] = sp.get("cyr_chars", 0) + len(text)
                if sp["docs"] % 20000 == 0:
                    print(f"[{name}] документов: {sp['docs']}, прошло {time.time() - ts:.0f} с", flush=True)
        except Exception as e:
            sp["error"] = f"{type(e).__name__}: {e}"
        sp["seconds"] = round(time.time() - ts, 1)
        print(f"[{name}] документов: {sp['docs']}, латиница {sp['script']['lat']}, узбекская кириллица {sp['script']['uzcyr']}, "
              f"прочее {sp['script']['other']}" + (f" | ОШИБКА: {sp['error']}" if sp.get("error") else ""), flush=True)

    prof["reservoirs"] = {g: {"docs_offered": r.n, "docs_kept": len(r.heap)} for g, r in res.items()}
    prof["apostrophes_inside_words"] = apostrophe_profile(res)
    samples = draw(res, exclude, prof)

    for i, r in enumerate(samples["dev"], 1):
        r["id"] = f"D{i:03d}"
    for i, r in enumerate(samples["B"], 1):
        r["id"] = f"B{i:03d}"
    write_csv(os.path.join(out, "dev_sample.csv"), samples["dev"], ["id", "group", "source", "script", "word", "sentence", "doc"])
    write_csv(os.path.join(out, "setB_key.csv"), samples["B"], ["id", "group", "source", "script", "word", "sentence", "doc"])
    sheet_path = os.path.join(out, "setB_sheet.xlsx")
    if os.path.exists(sheet_path):   # прежний лист не теряем: в нём могут быть ответы
        backup = os.path.join(out, "setB_sheet.before-" + time.strftime("%Y%m%d-%H%M%S") + ".xlsx")
        os.replace(sheet_path, backup)
        prof["previous_sheet_saved_as"] = os.path.basename(backup)
        print("Прежний лист сохранён как", backup)
    try:
        sheet, warn = write_sheet(sheet_path, samples["B"])
    except Exception as e:   # сведения об источниках должны сохраниться даже при ошибке записи листа
        sheet, warn = "НЕ ЗАПИСАН", f"лист не записан: {type(e).__name__}: {e}"
    if warn:
        prof["sheet_warning"] = warn
    prof["setB_words_sha256"] = hashlib.sha256("\n".join(r["id"] + "\t" + r["word"] for r in samples["B"]).encode("utf-8")).hexdigest()
    prof["setB_latin_words_sha256"] = hashlib.sha256("\n".join(r["id"] + "\t" + r["word"] for r in samples["B"] if r["group"] != "cyr").encode("utf-8")).hexdigest()
    prof["counts"] = {"dev": len(samples["dev"]), "B": len(samples["B"])}
    prof["seconds_total"] = round(time.time() - t0, 1)
    with open(os.path.join(out, "sources_profile.json"), "w", encoding="utf-8") as f:
        json.dump(prof, f, ensure_ascii=False, indent=1)

    print("\nГотово за", prof["seconds_total"], "с. Папка:", out)
    for g, st in prof["draw"].items():
        flag = "" if st["dev"] == st["dev_quota"] and st["B"] == st["B_quota"] else "  <-- НЕ ХВАТИЛО СЛОВ"
        print(f"  {GROUP_TITLES[g]:10s} разработка {st['dev']}/{st['dev_quota']}, набор Б {st['B']}/{st['B_quota']}{flag}")
    print("Лист для разметки:", sheet)
    if warn:
        print("Внимание:", warn)
    if args.limit:
        print("Это пробный запуск (--limit). Для настоящей выборки запустите без --limit.")


if __name__ == "__main__":
    main()
