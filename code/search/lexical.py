# -*- coding: utf-8 -*-
"""Лексический поиск по формуле (2.10) текста 2.1.

Оценка документа d по запросу q в варианте поиска φ:

    BM25(q, d) = Σ_j IDF(t_j) · f(t_j, d) · (k1 + 1) / ( f(t_j, d) + k1 · (1 − b + b · |d| / avgdl) ),
    IDF(t)     = ln( 1 + (N − n(t) + 0,5) / (n(t) + 0,5) ),

где t_j — термин j-го слова запроса; f — сколько раз термин встретился в документе; n — в скольких документах он есть;
N — число документов; |d| — число слов документа; avgdl — средняя длина документа. Сумма идёт по всем словам запроса:
слово, написанное в запросе дважды, учитывается дважды.

Варианты (поле карточки, которое служит термином):
    u0     — слово строчными буквами с одним знаком апострофа, без перевода письменности (дополнительный вариант);
    u      — единая запись (поиск по словоформам);
    stem   — основа;
    lemma  — лемма.
Карточку слова даёт word_cards.WordCards: зафиксированная программа нормализации и правила программы поиска.
Индекс помнит, с какими правилами он построен (meta.json, поле rules); с индексом, построенным иначе, Index не работает.
Одно слово даёт один термин, стоп-слова не удаляются, поэтому N, |d| и avgdl у всех вариантов одни и те же.
Документы с равной оценкой идут в порядке номеров (id), сравнение побайтовое (протокол v0.2, 12.3).
Документ без единого слова запроса в список не попадает.
"""
import collections
import json
import math
import os

import numpy as np

from words import split_words, lower_key

VARIANTS = ("u0", "u", "stem", "lemma")
VARIANT_TITLES = {"u0": "как написано (без перевода письменности)", "u": "словоформы (единая запись)",
                  "stem": "основы", "lemma": "леммы"}
K1, B = 1.2, 0.75            # значения для отладки; для эксперимента подбираются на пробных запросах (протокол, 10.2)


def doc_words(doc):
    """Слова документа в записи u0. Текст для всех вариантов один: заголовок, перевод строки, текст."""
    return [lower_key(w) for w in split_words((doc.get("title") or "") + "\n" + (doc.get("text") or ""))]


def build(docs, cards, out_dir, progress=None, variants=VARIANTS):
    """Строит индексы вариантов variants (обычно все четыре) по документам (dict с полями id, title, text, …) в папке out_dir."""
    os.makedirs(out_dir, exist_ok=True)
    ids, meta, lengths = [], [], []
    vocab, counts = {}, []                       # слово u0 → номер; сколько раз слово встретилось в коллекции
    doc_parts, term_parts, tf_parts = [], [], []
    for i, d in enumerate(docs):
        c = collections.Counter(doc_words(d))
        t = np.empty(len(c), np.int32)
        for j, w in enumerate(c):
            k = vocab.get(w)
            if k is None:
                k = vocab[w] = len(vocab)
                counts.append(0)
            t[j] = k
        f = np.fromiter(c.values(), np.int32, len(c))
        for k, n in zip(t.tolist(), f.tolist()):
            counts[k] += n
        ids.append(d["id"])
        meta.append((d.get("source", ""), (d.get("title") or "").replace("\t", " ").replace("\n", " ")))
        lengths.append(int(f.sum()))
        doc_parts.append(np.full(len(c), i, np.int32))
        term_parts.append(t)
        tf_parts.append(f)
        if progress and (i + 1) % 10000 == 0:
            progress(f"прочитано документов: {i + 1}")
    n_docs = len(ids)
    if len(set(ids)) != n_docs:
        raise ValueError("номера документов (id) повторяются")
    order = sorted(range(n_docs), key=lambda i: ids[i].encode("utf-8"))      # порядок номеров, побайтовый
    rank = np.empty(n_docs, np.int64)
    rank[order] = np.arange(n_docs)
    doc_idx = rank[np.concatenate(doc_parts)] if doc_parts else np.zeros(0, np.int64)
    term0 = np.concatenate(term_parts) if term_parts else np.zeros(0, np.int32)
    tf0 = np.concatenate(tf_parts).astype(np.int64) if tf_parts else np.zeros(0, np.int64)
    words0 = list(vocab)                          # слова u0 в порядке первого появления
    if progress:
        progress(f"разных слов: {len(words0)}; строю карточки")
    with open(os.path.join(out_dir, "cards.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("u0\tcount\tscript\tu\tstem\tlemma\tknown\tpos\talts\n")
        for j, (w, n) in enumerate(zip(words0, counts), 1):
            c = cards.card(w)
            f.write(f"{w}\t{n}\t{c['script']}\t{c['u']}\t{c['stem']}\t{c['lemma']}\t{c['known']}\t{c['pos']}\t{c['alts']}\n")
            if progress and j % 50000 == 0:              # этот шаг долгий: без строк хода программа выглядит зависшей
                progress(f"готово карточек: {j} из {len(words0)}")
    with open(os.path.join(out_dir, "docs.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("id\twords\tsource\ttitle\n")
        for i in order:
            f.write(f"{ids[i]}\t{lengths[i]}\t{meta[i][0]}\t{meta[i][1]}\n")
    sizes = {}
    for v in variants:
        strings = words0 if v == "u0" else [cards.card(w)[v] for w in words0]
        terms = sorted(set(strings), key=lambda s: s.encode("utf-8"))
        number = {s: k for k, s in enumerate(terms)}
        to_term = np.fromiter((number[s] for s in strings), np.int64, len(strings))
        key = to_term[term0] * n_docs + doc_idx                 # (термин, документ) одним числом
        o = np.argsort(key, kind="stable")
        key, tf = key[o], tf0[o]
        first = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]) if len(key) else np.zeros(0, np.int64)
        tf = np.add.reduceat(tf, first) if len(first) else tf      # слова с одним термином в одном документе складываются
        key = key[first]
        indptr = np.searchsorted(key // n_docs, np.arange(len(terms) + 1)).astype(np.int64)
        np.savez(os.path.join(out_dir, f"lex_{v}.npz"), indptr=indptr, docs=(key % n_docs).astype(np.int32), tf=tf.astype(np.int32))
        with open(os.path.join(out_dir, f"vocab_{v}.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(terms) + ("\n" if terms else ""))
        sizes[v] = {"terms": len(terms), "postings": int(len(key))}
        if progress:
            progress(f"индекс «{VARIANT_TITLES[v]}»: терминов {len(terms)}")
    info = {"docs": n_docs, "words": int(sum(lengths)), "avgdl": (sum(lengths) / n_docs) if n_docs else 0.0, "variants": sizes,
            "rules": getattr(cards, "stamp", None)}             # контрольные суммы файлов правил (word_cards.STAMP)
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    return info


class Index:
    """Четыре индекса одной коллекции, загруженные в память."""

    def __init__(self, folder, check_rules=True, stamp=None):
        """check_rules: отказаться от индекса, построенного не с теми правилами, с которыми обрабатывается запрос.
        stamp: отметка о правилах, которую индекс должен иметь (по умолчанию word_cards.STAMP; у voice.VoiceIndex своя)."""
        self.folder = folder
        meta_path = os.path.join(folder, "meta.json")
        self.meta = {}
        if os.path.exists(meta_path):
            with open(meta_path, encoding="utf-8") as f:
                self.meta = json.load(f)
        if check_rules:
            from word_cards import index_problem
            problem = index_problem(self.meta, folder, stamp)
            if problem:
                raise RuntimeError(problem)
        self.ids, self.sources, self.titles, lengths = [], [], [], []
        with open(os.path.join(folder, "docs.tsv"), encoding="utf-8") as f:
            next(f)
            for line in f:
                i, n, s, t = line.rstrip("\n").split("\t", 3)
                self.ids.append(i)
                lengths.append(int(n))
                self.sources.append(s)
                self.titles.append(t)
        self.len = np.array(lengths, np.float64)
        self.n_docs = len(self.ids)
        self.row = {d: i for i, d in enumerate(self.ids)}          # id → номер документа в индексе
        self.avgdl = float(self.len.mean()) if self.n_docs else 0.0
        self.lex = {}
        for v in self.meta.get("variants") or VARIANTS:
            z = np.load(os.path.join(folder, f"lex_{v}.npz"))
            with open(os.path.join(folder, f"vocab_{v}.txt"), encoding="utf-8") as f:
                terms = f.read().split("\n")[:-1]
            self.lex[v] = ({s: k for k, s in enumerate(terms)}, z["indptr"], z["docs"], z["tf"])

    def df(self, variant, term):
        """В скольких документах есть термин."""
        number, indptr, _, _ = self.lex[variant]
        k = number.get(term)
        return 0 if k is None else int(indptr[k + 1] - indptr[k])

    def idf(self, variant, term):
        n = self.df(variant, term)
        return math.log(1 + (self.n_docs - n + 0.5) / (n + 0.5))

    def _parts(self, variant, terms, k1, b):
        """Для каждого слова запроса: (термин, IDF, номера документов, вклад в оценку каждого из них)."""
        number, indptr, docs, tf = self.lex[variant]
        norm = k1 * (1 - b + b * self.len / self.avgdl) if self.n_docs else self.len
        out = []
        for t in terms:
            k = number.get(t)
            if k is None:
                out.append((t, self.idf(variant, t), np.zeros(0, np.int32), np.zeros(0)))
                continue
            d = docs[indptr[k]:indptr[k + 1]]
            f = tf[indptr[k]:indptr[k + 1]].astype(np.float64)
            out.append((t, self.idf(variant, t), d, self.idf(variant, t) * f * (k1 + 1) / (f + norm[d])))
        return out

    def scores(self, variant, terms, k1=K1, b=B):
        """Оценки всех документов (массив длины N) по списку терминов запроса."""
        s = np.zeros(self.n_docs)
        for _, _, d, part in self._parts(variant, terms, k1, b):
            s[d] += part
        return s

    def search(self, variant, terms, k=10, k1=K1, b=B):
        """Первые k документов: список (id, оценка). Равные оценки — в порядке id."""
        return self.best(self.scores(variant, terms, k1, b), k)

    def best(self, s, k):
        """Первые k документов по готовым оценкам всех документов (scores)."""
        found = np.flatnonzero(s > 0)
        found = found[np.lexsort((found, -s[found]))][:k]       # документы хранятся в порядке id
        return [(self.ids[i], float(s[i])) for i in found]

    def explain(self, variant, terms, doc_id, k1=K1, b=B):
        """Вклад каждого слова запроса в оценку документа: список (термин, n, IDF, f, вклад)."""
        i = self.ids.index(doc_id)
        out = []
        for t, idf, d, part in self._parts(variant, terms, k1, b):
            pos = np.searchsorted(d, i)
            hit = pos < len(d) and d[pos] == i
            number, indptr, docs, tf = self.lex[variant]
            f = int(tf[indptr[number[t]] + pos]) if hit else 0
            out.append((t, self.df(variant, t), idf, f, float(part[pos]) if hit else 0.0))
        return out


def query_terms(query, cards, variant):
    """Термины запроса в выбранном варианте: то же правило слов и та же нормализация, что у документов.
    cards — word_cards.WordCards: с карточками без правил (cards.Cards) термины запроса не совпали бы с терминами индекса."""
    from word_cards import STAMP
    if getattr(cards, "stamp", None) != STAMP:
        raise RuntimeError("Слова запроса нужно обрабатывать теми же правилами, что слова документов в индексе: возьмите карточки "
                           "из word_cards.WordCards (from word_cards import WordCards; cards = WordCards()), а не из cards.Cards.")
    return [cards.term(lower_key(w), variant) for w in split_words(query)]
