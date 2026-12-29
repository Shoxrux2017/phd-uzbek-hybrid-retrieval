# -*- coding: utf-8 -*-
"""Считает векторы документов семантической моделью и кладёт их в папку индекса (sem_e5, sem_bge).

Запуск:   python embed_docs.py                 обе модели по очереди, пробная выборка
          python embed_docs.py --model e5      только multilingual-e5-large
          python embed_docs.py --docs ФАЙЛ --index ПАПКА
          python embed_docs.py --device cuda --batch 32     расчёт на видеокарте NVIDIA (нужна сборка PyTorch для неё)
Расчёт можно прервать (Ctrl+C) и запустить снова: готовые векторы не пересчитываются.
Пока идёт расчёт, программа не даёт Windows уйти в сон по времени простоя (крышку ноутбука не закрывать).
Сначала должны быть построены индексы (build_index.py) и скачаны модели (fetch_models.py).
Какой текст получает модель, записано в semantic.py: слова латиницей как написано, слова с кириллическими буквами
в переводе в латиницу. Если векторы в папке посчитаны по прежнему правилу, пересчитываются только изменившиеся документы.
На время расчёта лучше закрыть браузер и другие большие программы: модель занимает около 3 ГБ памяти.
"""
import argparse
import gc
import json
import os
import platform
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass


def main():
    from build_index import default_work, read_docs, file_sha256
    ap = argparse.ArgumentParser(description="Векторы документов для семантического поиска")
    ap.add_argument("--model", choices=("e5", "bge", "all"), default="all")
    ap.add_argument("--docs", default=os.path.join(default_work(), "docs.jsonl"))
    ap.add_argument("--index", default=None, help="папка индекса; по умолчанию index рядом с файлом документов")
    ap.add_argument("--batch", type=int, default=8, help="сколько текстов модель читает за один раз")
    ap.add_argument("--device", choices=("cpu", "cuda"), default="cpu", help="где считать: процессор (cpu) или видеокарта NVIDIA (cuda)")
    args = ap.parse_args()
    try:
        import torch
        import sentence_transformers
        import transformers
    except ImportError:
        sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
    import semantic
    from word_cards import WordCards
    try:
        cards = WordCards()
    except RuntimeError as e:
        sys.exit(str(e))
    index = args.index or os.path.join(os.path.dirname(os.path.abspath(args.docs)), "index")
    meta_path = os.path.join(index, "meta.json")
    if not os.path.exists(meta_path):
        sys.exit(f"Нет индекса в папке {index}. Сначала: py build_index.py")
    with open(meta_path, encoding="utf-8") as f:
        docs_sha = json.load(f).get("docs_sha256")
    if docs_sha != file_sha256(args.docs):
        sys.exit("Файл документов изменился после построения индекса. Сначала: py build_index.py")
    keys = ("e5", "bge") if args.model == "all" else (args.model,)
    if semantic.keep_awake():
        print("Пока идёт расчёт, компьютер не уйдёт в сон сам. Крышку не закрывайте, зарядку не отключайте.", flush=True)
    for key in keys:
        spec = semantic.MODELS[key]
        free = semantic.free_memory_gb()
        print(f"\n{spec['repo']}: свободной памяти " + (f"{free:.1f} ГБ" if free is not None else "неизвестно")
              + (" — мало, закройте браузер и другие программы" if free is not None and free < 3.5 else ""), flush=True)
        t0 = time.time()
        try:
            model = semantic.Model(key, device=args.device)
        except (FileNotFoundError, RuntimeError) as e:
            sys.exit(str(e))
        print(f"  модель загружена за {time.time() - t0:.0f} с; вектор из {model.dim} чисел; способ: {model.pooling}; "
              f"предел {semantic.MAX_TOKENS} токенов; считает {model.device_name()}"
              + (f", потоков {torch.get_num_threads()}" if model.device == "cpu" else f", порция {args.batch}"), flush=True)
        try:
            info = semantic.embed_collection(model, read_docs(args.docs), index, cards, lambda s: print(s, flush=True), args.batch)
        except RuntimeError as e:
            if "out of memory" in str(e).lower():
                sys.exit(f"Не хватило памяти ({model.device_name()}). Готовые векторы сохранены. Запустите снова с меньшей порцией, например --batch {max(1, args.batch // 2)}")
            sys.exit(str(e))
        info.update(model=model.settings(), docs_sha256=docs_sha, finished=time.strftime("%Y-%m-%d %H:%M:%S"), batch=args.batch,
                    device=model.device, device_name=model.device_name(), computer=platform.node(),
                    threads=torch.get_num_threads(), torch=torch.__version__, transformers=transformers.__version__,
                    sentence_transformers=sentence_transformers.__version__, python=platform.python_version(),
                    platform=platform.platform(), processor=platform.processor())
        if info["computed"]:
            speed = info["tokens"] / max(info["seconds"], 1e-9)
            info["tokens_per_second"] = round(speed, 1)
            print(f"  готово: {info['computed']} векторов за {info['seconds'] / 60:.1f} мин; {speed:.0f} токенов в секунду, "
                  f"{info['seconds'] / info['computed']:.2f} с на документ", flush=True)
            if info["computed"] >= 200:
                print(f"  оценка: при такой скорости 30 млн токенов (примерно вся коллекция из 100 000 частей) заняли бы {30e6 / speed / 3600:.0f} ч", flush=True)
            log = os.path.join(semantic.store_dir(index, key), "runs.json")       # сведения о каждом расчёте: время, скорость, версии
            runs = json.load(open(log, encoding="utf-8")) if os.path.exists(log) else []
            with open(log, "w", encoding="utf-8", newline="\n") as f:
                json.dump(runs + [info], f, ensure_ascii=False, indent=1)
        del model
        gc.collect()
    print(f"\nВекторы лежат в {index}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nОстановлено. Готовые векторы сохранены; запустите ещё раз, чтобы продолжить.")
        sys.exit(130)
