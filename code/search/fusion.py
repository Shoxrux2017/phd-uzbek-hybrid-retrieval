# -*- coding: utf-8 -*-
"""Объединение списков документов по местам (RRF, reciprocal rank fusion).

Правило взято из протокола эксперимента, research/BENCHMARK_QRELS_PROTOCOL_v0.1.md, разделы 12.1, 12.3 и 12.5:
  1) из каждого списка берутся первые DEPTH = 100 документов;
  2) документ на месте r получает от списка 1 / (ETA + r), ETA = 60; места считаются с единицы;
  3) документ, которого в первых 100 одного списка нет, получает от этого списка 0
     (место 101 не придумывается и глубже список не просматривается);
  4) оценка документа равна сумме по спискам; порядок: по убыванию оценки, при равенстве по id (побайтово).
Оценки складываются как обыкновенные дроби, поэтому равенство двух оценок определяется точно, без округления.

В этом файле нет ни numpy, ни моделей: на вход идут готовые списки номеров документов.
По протоколу RRF служит вспомогательным объединением; основное (взвешенная сумма оценок) здесь ещё не сделано.
"""
from fractions import Fraction

ETA = 60        # протокол, 12.5
DEPTH = 100     # k_cand, протокол, 12.1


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
