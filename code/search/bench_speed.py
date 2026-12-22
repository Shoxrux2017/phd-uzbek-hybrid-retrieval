# -*- coding: utf-8 -*-
"""Замер скорости семантической модели на этом компьютере: на процессоре (число потоков, размер порции)
или на видеокарте NVIDIA (размер порции).

Запуск:   python bench_speed.py                    модель multilingual-e5-large, около 8 минут
          python bench_speed.py --model bge        модель bge-m3
          python bench_speed.py --threads 4,8,16   свой список чисел потоков
          python bench_speed.py --device cuda      замер на видеокарте: размеры порции 4, 8, 16, 32, 64
Тексты корпуса не нужны: модель читает встроенные узбекские предложения, и в каждом тексте ровно --tokens токенов
(по умолчанию 320: примерно столько ожидается в одной части коллекции). Поэтому замер можно запустить на любом
компьютере, где скачана модель (fetch_models.py), и сравнить компьютеры между собой.

Что печатается:
  1) скорость (токенов в секунду) для каждого числа потоков; число потоков по умолчанию измеряется дважды,
     в начале и в конце: если два результата расходятся, компьютер грелся или был занят, и замер нужно повторить;
  2) для лучшего числа потоков — скорость при разном размере порции (сколько текстов модель читает за раз);
  3) совпадают ли векторы при разных настройках, и контрольные числа: на другом компьютере и на видеокарте они
     должны быть теми же (в пределах последних знаков);
  4) оценка времени расчёта векторов всей коллекции.
На время замера закройте браузер и другие большие программы и не работайте на компьютере.
Отчёт сохраняется в search-work/bench/.
"""
import argparse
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

SENTENCES = [
    "Oʻzbekiston Respublikasi Markaziy Osiyoda joylashgan.",
    "Toshkent shahri mamlakatning poytaxti hisoblanadi.",
    "Qishloq maktabi yangi binoga koʻchdi.",
    "Axborot texnologiyalari taʼlim sohasida keng qoʻllanilmoqda.",
    "Kutubxonada yangi kitoblar koʻrgazmasi ochildi.",
    "Bahorda dalalarda ekish ishlari boshlanadi.",
    "Talabalar imtihonlarga tayyorgarlik koʻrmoqda.",
    "Shifokorlar aholini tibbiy koʻrikdan oʻtkazdi.",
    "Yangi yoʻl qurilishi kelasi yil yakunlanadi.",
    "Sport musobaqasida yoshlar faol ishtirok etdi.",
    "Suv resurslaridan tejamkorlik bilan foydalanish zarur.",
    "Olimlar tilshunoslik boʻyicha yangi tadqiqot oʻtkazdi.",
]
COLLECTION_TOKENS = 31_100_000      # верхняя оценка для коллекции из 100 000 частей до 120 слов (ход работы, 22.12.2026)
NOISE = 0.05                        # разницу меньше 5 % считаем неразличимой


def make_texts(n):
    """n разных текстов, каждый заведомо длиннее предела модели: лишнее модель отрежет сама."""
    out = []
    for i in range(n):
        k = i % len(SENTENCES)
        out.append(f"{i + 1}-matn. " + " ".join((SENTENCES[k:] + SENTENCES[:k]) * 12))
    return out


def cpu_name():
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or "неизвестно"


def measure(model, texts, tokens, batch, threads, min_seconds):
    """Скорость при заданных настройках: (токенов в секунду, секунд, векторы первого прохода)."""
    import torch
    torch.set_num_threads(threads)
    model.encode_docs(texts[:batch], batch)                      # разогрев, в замер не входит
    spent, passes, first = 0.0, 0, None
    while spent < min_seconds:
        t0 = time.perf_counter()
        v = model.encode_docs(texts, batch)
        spent += time.perf_counter() - t0
        passes += 1
        first = v if first is None else first
    return passes * len(texts) * tokens / spent, spent, first


def num(x, digits=0):
    return f"{x:.{digits}f}".replace(".", ",")


def main():
    ap = argparse.ArgumentParser(description="Замер скорости семантической модели")
    ap.add_argument("--model", choices=("e5", "bge"), default="e5")
    ap.add_argument("--threads", default=None, help="числа потоков через запятую, например 2,4,8")
    ap.add_argument("--batches", default=None, help="размеры порции через запятую; по умолчанию 1,8,16 на процессоре и 4,8,16,32,64 на видеокарте")
    ap.add_argument("--device", choices=("cpu", "cuda"), default="cpu", help="где считать: процессор или видеокарта NVIDIA")
    ap.add_argument("--batch", type=int, default=4, help="размер порции в первой части замера")
    ap.add_argument("--tokens", type=int, default=320, help="сколько токенов в каждом тексте")
    ap.add_argument("--texts", type=int, default=16, help="сколько текстов в одном проходе")
    ap.add_argument("--seconds", type=float, default=20, help="один замер длится не меньше этого времени")
    args = ap.parse_args()
    try:
        import numpy as np
        import torch
    except ImportError:
        sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
    import semantic
    from build_index import default_work
    if not 16 <= args.tokens <= semantic.MAX_TOKENS:
        sys.exit(f"--tokens должно быть от 16 до {semantic.MAX_TOKENS}")
    if args.texts < 8:
        sys.exit("--texts должно быть не меньше 8")
    spec = semantic.MODELS[args.model]
    default, logical = torch.get_num_threads(), os.cpu_count() or 1
    if args.threads:
        others = sorted({int(x) for x in args.threads.split(",") if x.strip()} - {default})
    else:
        others = sorted(n for n in ({2, 4, 6, 8, logical} | ({default // 2} if default > 12 else set())) - {default} if n <= logical)
    free = semantic.free_memory_gb()
    gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    print(f"Процессор: {cpu_name()}; логических ядер {logical}; потоков по умолчанию {default}")
    print("Свободной памяти: " + (f"{num(free, 1)} ГБ" if free is not None else "неизвестно")
          + (" — мало, закройте браузер и другие программы" if free is not None and free < 3.5 else ""))
    on_gpu = args.device == "cuda"
    print(f"PyTorch {torch.__version__}; видеокарта для расчётов: "
          + ((gpu + (" (замер идёт на ней)" if on_gpu else " (этот замер идёт на процессоре)")) if gpu else "не найдена"))
    print(f"Загружаю модель {spec['name']}…", flush=True)
    try:
        model = semantic.Model(args.model, device=args.device)
    except (FileNotFoundError, RuntimeError) as e:
        sys.exit(str(e))
    sizes = sorted({int(x) for x in (args.batches or ("4,8,16,32,64" if on_gpu else "1,8,16")).split(",") if x.strip()})
    if on_gpu:
        args.texts = max(args.texts, 2 * max(sizes))          # чтобы большая порция была заполнена целиком
    model.st.max_seq_length = args.tokens
    texts = make_texts(args.texts)
    enc = model.st[0].tokenizer([spec["doc_prefix"] + t for t in texts], truncation=True, max_length=args.tokens)
    if any(len(x) != args.tokens for x in enc["input_ids"]):
        sys.exit("Ошибка замера: тексты короче заданного числа токенов.")
    print(f"Текстов в проходе {args.texts}, в каждом {args.tokens} токенов; один замер не короче {num(args.seconds)} с.\n")

    rows, ref, worst = [], None, 1.0

    def run(threads, batch, note=""):
        """Один замер; None, если не хватило памяти видеокарты."""
        nonlocal ref, worst
        if on_gpu:
            torch.cuda.reset_peak_memory_stats()
        try:
            speed, spent, v = measure(model, texts, args.tokens, batch, threads, args.seconds)
        except RuntimeError as e:
            if "out of memory" not in str(e).lower():
                raise
            if on_gpu:
                torch.cuda.empty_cache()
            print(f"   порция {batch:>2}: не хватило памяти", flush=True)
            return None
        if ref is None:
            ref = v
        same = float((v[:len(ref)] * ref).sum(axis=1).min())
        worst = min(worst, same)
        row = {"threads": threads, "batch": batch, "tokens_per_second": round(speed, 1), "seconds": round(spent, 1), "min_similarity": same}
        if on_gpu:
            row["gpu_memory_gb"] = round(torch.cuda.max_memory_allocated() / 2 ** 30, 2)
            print(f"   порция {batch:>2}: {num(speed):>6} токенов в секунду; памяти видеокарты занято до {num(row['gpu_memory_gb'], 1)} ГБ{note}", flush=True)
        else:
            print(f"   потоков {threads:>2}, порция {batch:>2}: {num(speed):>5} токенов в секунду{note}", flush=True)
        rows.append(row)
        return speed

    if on_gpu:
        print("1. Размер порции (расчёт на видеокарте):")
        base = sizes[0]
        first = run(default, base, "   (первый замер)")
        if first is None:
            sys.exit("Модель не помещается в память видеокарты даже с самой малой порцией.")
        by_batch = {base: first}
        for b in sizes[1:]:
            got = run(default, b)
            if got is None:
                break                                  # ещё большие порции тем более не поместятся
            by_batch[b] = got
        last = run(default, base, "   (повтор первого)") or first
        by_batch[base] = (first + last) / 2
        drift = abs(first - last) / max(first, last)
        best, start_speed = default, by_batch[base]
        best_batch = max(by_batch, key=lambda b: (by_batch[b], -b))
        top = by_batch[best_batch]
    else:
        print("1. Число потоков:")
        base = args.batch
        first = run(default, args.batch, "   (по умолчанию)")
        speeds = {default: first}
        for n in others:
            speeds[n] = run(n, args.batch)
        last = run(default, args.batch, "   (по умолчанию, повтор)")
        speeds[default] = (first + last) / 2
        drift = abs(first - last) / max(first, last)
        best = max(speeds, key=lambda n: (speeds[n], -n))
        if speeds[best] < speeds[default] * (1 + NOISE):
            best = default

        print(f"\n2. Размер порции при {best} потоках:")
        by_batch = {args.batch: speeds[best]}
        for b in sorted(set(sizes) - {args.batch}):
            by_batch[b] = run(best, b)
        best_batch = max(by_batch, key=lambda b: (by_batch[b], -b))
        if by_batch[best_batch] < by_batch[args.batch] * (1 + NOISE):
            best_batch = args.batch
        top, start_speed = by_batch[best_batch], speeds[default]

    print(f"\n{2 if on_gpu else 3}. Векторы:")
    print(f"   наименьшее сходство с первым замером: {worst:.6f} — " + ("векторы от настроек не зависят" if worst > 0.99999 else "ВЕКТОРЫ РАЗЛИЧАЮТСЯ, сообщите об этом"))
    control = [float(ref[a] @ ref[b]) for a, b in ((0, 1), (0, 2), (1, 2), (3, 7))]
    print("   контрольные числа: " + " ".join(f"{c:.6f}" for c in control))

    print(f"\n{3 if on_gpu else 4}. Итог:")
    what = f"с порцией {base}" if on_gpu else f"при {default} потоках"
    if drift > 2 * NOISE:
        print(f"   ВНИМАНИЕ: два замера {what} расходятся на {num(100 * drift)} % ({num(first)} и {num(last)}). "
              "Компьютер грелся или был занят: закройте программы и повторите замер.")
    else:
        print(f"   два замера {what}: {num(first)} и {num(last)} токенов в секунду (расхождение {num(100 * drift)} %)")
    if on_gpu:
        print(f"   лучше всего порция {best_batch}: {num(top)} токенов в секунду")
        print(f"   команда расчёта векторов: добавить параметры --device cuda --batch {best_batch}")
    elif best == default and best_batch == args.batch:
        print(f"   менять настройки незачем: {default} потоков и порция {args.batch} не хуже остальных (разница меньше {num(100 * NOISE)} %)")
    else:
        print(f"   лучше всего: потоков {best}, порция {best_batch} — {num(top)} токенов в секунду; "
              f"это на {num(100 * (top / start_speed - 1))} % быстрее, чем сейчас (потоков {default}, порция {args.batch}: {num(start_speed)})")
    hours = COLLECTION_TOKENS / top / 3600
    print(f"   вся коллекция ({num(COLLECTION_TOKENS / 1e6, 1)} млн токенов, верхняя оценка) на этом компьютере: около {num(hours, 0 if hours >= 10 else 1)} ч на одну модель")
    print("   замер короткий: при многочасовом расчёте компьютер из-за нагрева может работать медленнее")

    out_dir = os.path.join(os.path.dirname(default_work()), "bench")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"speed_{args.model}_{args.device}_{time.strftime('%Y%m%d_%H%M%S')}.json")
    report = {"model": spec["repo"], "revision": spec["revision"], "tokens": args.tokens, "texts": args.texts, "min_seconds": args.seconds,
              "computer": platform.node(), "processor": cpu_name(), "logical_cores": logical, "default_threads": default,
              "free_memory_gb": None if free is None else round(free, 2), "gpu": gpu, "device": model.device, "torch": torch.__version__,
              "python": platform.python_version(), "platform": platform.platform(), "finished": time.strftime("%Y-%m-%d %H:%M:%S"),
              "rows": rows, "best": {"threads": best, "batch": best_batch, "tokens_per_second": round(top, 1)},
              "drift": round(drift, 4), "control": [round(c, 6) for c in control], "hours_per_model": round(hours, 1)}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"\nОтчёт: {path}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nОстановлено.")
        sys.exit(130)
