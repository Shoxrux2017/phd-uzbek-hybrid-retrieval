# -*- coding: utf-8 -*-
"""Объединение лексического и семантического списков: взвешенная сумма оценок (главное) и по местам, RRF (проверочное).

Правила взяты из протокола эксперимента, research/BENCHMARK_QRELS_PROTOCOL_v0.2.md, раздел 12.

Взвешенная сумма (12.1–12.4), функции candidates, normalize, weighted:
  1) кандидаты — первые DEPTH = 100 документов каждого списка; у каждого кандидата берутся обе оценки, даже если он есть
     только в одном списке;
  2) оценка переводится в диапазон от 0 до 1: (оценка − нижняя граница) / (наибольшая оценка по запросу − нижняя граница);
     нижняя граница 0 для BM25 и −1 для близости векторов; если знаменатель равен нулю, все оценки этого списка равны 0;
  3) итоговая оценка = α · лексическая + (1 − α) · семантическая. Вес α — доля лексического поиска, как в формуле (1.5)
     главы I (решение автора 29.12.2026; в протоколе 0.2 в разделе 12.3 буквой α была обозначена доля семантического);
  4) порядок: по убыванию оценки, при равенстве по id (побайтово);
  5) α один для трёх форм слова, выбирается из 19 значений от 0,05 до 0,95 (ALPHAS) на пробных запросах; 0 и 1 считаются
     для справки. До выбора программа берёт ALPHA = 0,5: это не результат, а середина.

Объединение по местам (12.5), функция rrf:
  1) из каждого списка берутся первые DEPTH = 100 документов;
  2) документ на месте r получает от списка 1 / (ETA + r), ETA = 60; места считаются с единицы;
  3) документ, которого в первых 100 одного списка нет, получает от этого списка 0
     (место 101 не придумывается и глубже список не просматривается);
  4) оценка документа равна сумме по спискам; порядок: по убыванию оценки, при равенстве по id (побайтово).
Оценки RRF складываются как обыкновенные дроби, поэтому равенство двух оценок определяется точно, без округления.

В этом файле нет ни numpy, ни моделей: на вход идут готовые списки номеров документов и их оценки.
"""
from fractions import Fraction

ETA = 60        # протокол, 12.5
DEPTH = 100     # k_cand, протокол, 12.1
LOWEST = {"lex": 0.0, "sem": -1.0}                  # нижняя граница оценки: BM25 и близость векторов (протокол, 12.2)
ALPHAS = tuple(i / 20 for i in range(1, 20))        # 0,05; 0,10; …; 0,95 (протокол, 12.4)
ALPHA = 0.5                                         # до выбора на пробных запросах


def candidates(lists, depth=DEPTH):
    """Документы, которые есть среди первых depth хотя бы одного списка; в порядке id."""
    return sorted({d for ids in lists.values() for d in list(ids)[:depth]}, key=lambda d: d.encode("utf-8"))


def normalize(scores, highest, lowest):
    """Оценки в диапазоне от 0 до 1. scores: {id: оценка}; highest — наибольшая оценка по запросу среди всех документов."""
    span = highest - lowest
    if span <= 0:
        return dict.fromkeys(scores, 0.0)
    return {d: (s - lowest) / span for d, s in scores.items()}


def weighted(lists, norm, alpha, depth=DEPTH):
    """Взвешенная сумма оценок: α · лексическая + (1 − α) · семантическая.

    lists: {"lex": [id, ...], "sem": [id, ...]}, документы по убыванию оценки;
    norm:  {"lex": {id: оценка от 0 до 1}, "sem": {…}} — для каждого кандидата обе оценки (normalize).
    Возвращает список словарей по убыванию итоговой оценки: id; score; lex и sem — оценки от 0 до 1; places, как у rrf.
    """
    if not 0 <= alpha <= 1:
        raise ValueError("вес α — число от 0 до 1")
    places = {name: {d: r for r, d in enumerate(list(ids)[:depth], 1)} for name, ids in lists.items()}
    out = []
    for d in candidates(lists, depth):                              # порядок id; сортировка ниже его при равенстве сохраняет
        if d not in norm["lex"] or d not in norm["sem"]:
            raise ValueError(f"у документа {d} нет одной из двух оценок")
        x, y = norm["lex"][d], norm["sem"][d]
        out.append({"id": d, "score": alpha * x + (1 - alpha) * y, "lex": x, "sem": y,
                    "places": {name: places[name].get(d) for name in lists}})
    out.sort(key=lambda e: -e["score"])
    return out


def rrf(lists, eta=ETA, depth=DEPTH):
    """Объединить списки по местам.

    lists: словарь {название списка: [id, id, ...]}, документы в каждом списке по убыванию его оценки.
    Возвращает список словарей по убыванию оценки RRF:
      id      номер документа;
      score   оценка RRF (число);
      exact   та же оценка как дробь;
      places  {название списка: место документа в нём или None, если его нет в первых depth}.
    """
    if eta < 0 or depth < 1:
        raise ValueError("нужно eta >= 0 и depth >= 1")
    exact, places = {}, {}
    for name, ids in lists.items():
        top = list(ids)[:depth]
        if len(set(top)) != len(top):
            raise ValueError(f"в списке «{name}» документ встречается дважды")
        for place, doc_id in enumerate(top, 1):
            exact[doc_id] = exact.get(doc_id, 0) + Fraction(1, eta + place)
            places.setdefault(doc_id, {})[name] = place
    order = sorted(exact, key=lambda d: (-exact[d], d.encode("utf-8")))
    return [{"id": d, "score": float(exact[d]), "exact": exact[d],
             "places": {name: places[d].get(name) for name in lists}} for d in order]
