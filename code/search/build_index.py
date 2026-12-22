# -*- coding: utf-8 -*-
"""Строит индексы лексического поиска по файлу документов.

Запуск:   python build_index.py                       (пробная выборка: search-work/trial/docs.jsonl)
          python build_index.py --docs ФАЙЛ --out ПАПКА
Документы — файл JSONL в формате версии 0.1 (claude/zadanie-korpus-i-poisk.md): в строке поля id, title, text и другие.
В папку индекса пишутся: четыре индекса (lex_*.npz, vocab_*.txt), карточки всех слов (cards.tsv),
список документов (docs.tsv) и сведения о сборке (meta.json). Исходный файл только читается.
Нужна библиотека numpy.
"""
import argparse
import hashlib
import json
import os
import platform
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def default_work():
    data = os.path.normpath(os.path.join(HERE, "..", "..", "..", "data"))
    if not os.path.isdir(data) and os.path.isdir(r"D:\PhD\data"):
        data = r"D:\PhD\data"
    return os.path.join(os.path.dirname(data), "search-work", "trial")


def read_docs(path):
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                d = json.loads(line)
                if not d.get("id"):
                    raise ValueError(f"строка {n}: у документа нет id")
                yield d


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Индексы лексического поиска")
    ap.add_argument("--docs", default=os.path.join(default_work(), "docs.jsonl"), help="файл документов JSONL")
    ap.add_argument("--out", default=None, help="папка индекса; по умолчанию index рядом с файлом документов")
    args = ap.parse_args()
    try:
        import numpy
    except ImportError:
        sys.exit("Не установлена библиотека numpy. Команда: py -m pip install numpy")
    import lexical
    from cards import Cards, FROZEN, VOICE_MODE
    if not os.path.exists(args.docs):
        sys.exit(f"Нет файла {args.docs}")
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(args.docs)), "index")
    try:
        cards = Cards()
    except RuntimeError as e:
        sys.exit(str(e))
    t0 = time.time()
    print(f"Документы: {args.docs}", flush=True)
    info = lexical.build(read_docs(args.docs), cards, out, lambda s: print("  " + s, flush=True))
    info.update({"built": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": round(time.time() - t0, 1),
                 "docs_file": os.path.abspath(args.docs), "docs_sha256": file_sha256(args.docs),
                 "normalization": {"voice_mode": VOICE_MODE, "input": "слово строчными буквами (u0)", "frozen_sha256": FROZEN},
                 "word_rule": "code/search/words.py, правило от 22.12.2026",
                 "python": platform.python_version(), "numpy": numpy.__version__, "platform": platform.platform()})
    with open(os.path.join(out, "meta.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, ensure_ascii=False, indent=1)
    v = info["variants"]
    print(f"Готово за {info['seconds']} с: документов {info['docs']}, слов {info['words']}, средняя длина {info['avgdl']:.0f} слов.")
    print("Разных терминов: " + "; ".join(f"{lexical.VARIANT_TITLES[k]} — {v[k]['terms']}" for k in lexical.VARIANTS))
    print(f"Индекс: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
