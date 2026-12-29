# -*- coding: utf-8 -*-
"""Проверка семантического поиска: python test_semantic.py [--model e5|bge|all]

1. Вектор считается так, как задано авторами модели: вектор программы сравнивается с вектором, посчитанным
   напрямую из выхода сети (среднее по токенам у E5, первый токен у BGE-M3), на текстах с латиницей, кириллицей,
   апострофами и на тексте длиннее 512 токенов.
2. Сохранённые векторы документов совпадают с посчитанными заново (случайные документы и документы, в которых
   есть слова с кириллическими буквами: их модель получает в переводе в латиницу, см. semantic.py).
3. Поиск по заголовку: запрос — заголовок документа, документ должен найтись. Это проверка, что поиск работает,
   а не оценка качества: заголовок стоит в начале текста документа. Рядом для сравнения лексический поиск по леммам.
"""
import argparse
import gc
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

SAMPLES = ["Qishloq maktabi yangi binoga ko‘chdi", "Қишлоғимизда мактаб қурилди", "Oʻzbekiston Respublikasining “Taʼlim toʻgʻrisida”gi Qonuni",
           "o'zbek tili va adabiyoti " * 150]


def direct_vectors(model, texts):
    """Вектор напрямую из выхода сети, без библиотеки sentence-transformers."""
    import torch
    module = model.st[0]
    enc = module.tokenizer(texts, padding=True, truncation=True, max_length=512, return_tensors="pt")
    enc = {k: v.to(module.auto_model.device) for k, v in enc.items()}       # на то же устройство, где модель
    with torch.no_grad():
        hidden = module.auto_model(input_ids=enc["input_ids"], attention_mask=enc["attention_mask"]).last_hidden_state
    if model.pooling == "cls":
        v = hidden[:, 0]
    elif model.pooling == "mean":
        mask = enc["attention_mask"].unsqueeze(-1).to(hidden.dtype)
        v = (hidden * mask).sum(1) / mask.sum(1)
    else:
        raise ValueError(f"неизвестный способ получения вектора: {model.pooling}")
    v = torch.nn.functional.normalize(v, dim=1)
    return v.cpu().numpy(), [int(x) for x in enc["attention_mask"].sum(1)]


def main():
    import numpy as np
    from build_index import default_work, read_docs
    import lexical
    import semantic
    from word_cards import WordCards
    ap = argparse.ArgumentParser(description="Проверка семантического поиска")
    ap.add_argument("--model", choices=("e5", "bge", "all"), default="all")
    ap.add_argument("--docs", default=os.path.join(default_work(), "docs.jsonl"))
    ap.add_argument("--index", default=None)
    ap.add_argument("--device", choices=("cpu", "cuda"), default="cpu", help="где считать: процессор или видеокарта NVIDIA")
    args = ap.parse_args()
    index = args.index or os.path.join(os.path.dirname(os.path.abspath(args.docs)), "index")
    docs = list(read_docs(args.docs))
    by_id = {d["id"]: d for d in docs}
    try:
        ix = lexical.Index(index)
        cards = WordCards()
    except RuntimeError as e:                           # индекс построен не с теми правилами
        sys.exit("ОШИБКА: " + str(e))
    rng = random.Random(20261222)
    titled = [d for d in docs if len(lexical.split_words(d.get("title") or "")) >= 3]
    seen, unique = {}, []
    for d in titled:
        seen[d["title"]] = seen.get(d["title"], 0) + 1
    unique = [d for d in titled if seen[d["title"]] == 1]
    queries = rng.sample(unique, min(200, len(unique)))
    lex1 = lex10 = 0
    for d in queries:
        top = [i for i, _ in ix.search("lemma", lexical.query_terms(d["title"], cards, "lemma"), 10)]
        lex1 += top[:1] == [d["id"]]
        lex10 += d["id"] in top
    bad = 0
    for key in (("e5", "bge") if args.model == "all" else (args.model,)):
        spec = semantic.MODELS[key]
        if not os.path.exists(os.path.join(semantic.store_dir(index, key), "settings.json")):
            print(f"\n{spec['repo']}: векторов нет, проверка пропущена (сначала py embed_docs.py --model {key})")
            continue
        model = semantic.Model(key, device=args.device)
        print(f"\n{spec['repo']} (считает {model.device_name()}):", flush=True)
        try:
            sem = semantic.SemanticIndex(index, key, ix.ids, model.settings())
        except RuntimeError as e:
            print("  " + str(e))
            bad += 1
            del model
            gc.collect()
            continue
        texts = [spec["doc_prefix"] + t for t in SAMPLES]
        mine, (ref, lengths) = model.encode(texts), direct_vectors(model, texts)
        cos = (mine * ref).sum(1)
        ok = bool(cos.min() > 0.9999) and max(lengths) == semantic.MAX_TOKENS
        bad += not ok
        print(f"  1. способ «{model.pooling}», вектор из {model.dim} чисел; токенов в текстах проверки: {lengths}; "
              f"наименьшее сходство с прямым расчётом {cos.min():.6f} — {'совпало' if ok else 'НЕ СОВПАЛО'}", flush=True)
        some = rng.sample(docs, min(8, len(docs)))
        moved = [d for d in docs if semantic.doc_text(d, cards) != semantic.clean((d.get("title") or "") + "\n" + (d.get("text") or ""))]
        extra = rng.sample(moved, min(8, len(moved)))
        some = some + [d for d in extra if d not in some]
        again = model.encode_docs([semantic.doc_text(d, cards) for d in some])
        stored = sem.matrix[[ix.ids.index(d["id"]) for d in some]]
        cos2 = (again * stored).sum(1)
        ok = bool(cos2.min() > 0.9999)
        bad += not ok
        print(f"  2. сохранённые векторы и посчитанные заново ({len(some)} документов, из них {len(extra)} со словами в переводе; "
              f"всего таких документов {len(moved)}): наименьшее сходство {cos2.min():.6f} — {'совпало' if ok else 'НЕ СОВПАЛО'}", flush=True)
        top1 = top10 = 0
        for d in queries:
            top = [i for i, _ in sem.search(model.encode_query(d["title"], cards), 10)]
            top1 += top[:1] == [d["id"]]
            top10 += d["id"] in top
        print(f"  3. поиск по заголовку, {len(queries)} запросов: документ на первом месте у {top1}, в первой десятке у {top10} "
              f"(лексический поиск по леммам: {lex1} и {lex10})", flush=True)
        norms = np.linalg.norm(sem.matrix, axis=1)
        ok = bool(abs(norms - 1).max() < 1e-3)
        bad += not ok
        print(f"     длина векторов: от {norms.min():.4f} до {norms.max():.4f}")
        del model, sem
        gc.collect()                 # освободить память до загрузки следующей модели
    print("\nОшибок:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
