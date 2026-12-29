# -*- coding: utf-8 -*-
"""Итоговая проверка программы поиска: все проверки подряд одной командой.

Запуск:   python check_all.py                    пробная выборка, обе модели
          python check_all.py --collection       вся коллекция: collection/docs.jsonl и search-work/collection/index
          python check_all.py --docs ФАЙЛ --index ПАПКА
Параметр: --sem all|e5|bge|none — какие семантические модели проверять (по умолчанию обе; none — без моделей).

Проверки запускаются по одной, каждая отдельной программой, поэтому модели не лежат в памяти одновременно:
  правило слов (test_words.py); правила программы поиска (test_rules.py); лексический поиск (test_lexical.py);
  текст для модели (test_model_text.py);
  объединение списков (test_fusion.py); второй индекс и списки для оценщиков, если второй индекс
  построен (test_voice.py, test_make_lists.py);
  семантический поиск каждой моделью (test_semantic.py);
  экран поиска без модели и с каждой моделью (test_screen.py).
Что проверяет каждая, написано в начале её файла. Проверки программ опытов (test_exp_*.py) сюда не входят.

Вывод каждой проверки печатается сразу. В конце — таблица: проверка, итог, время. Итог «НЕ ВСЁ» значит, что
проверка сама пропустила часть работы (например, нет векторов модели); такой запуск полным не считается. Полная запись и сводка
(версии программ, отпечаток файла документов, время) сохраняются в папке checks рядом с папкой индекса:
check_ДАТА_ВРЕМЯ.log и check_ДАТА_ВРЕМЯ.json. Запросы эксперимента не используются: запросы проверок
составляются из самих текстов и заголовков.

Перед запуском на всей коллекции закройте экран поиска (Ctrl+C в его окне) и лишние программы: нужна память.
"""
import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

MODELS = ("e5", "bge")
LOW_MEMORY_GB = 3.0                     # меньше этого — предупреждение перед проверками с моделью
WORD = {"верно": "верно", "ошибка": "ОШИБКА", "не всё": "НЕ ВСЁ"}
ERRORS_RE = re.compile(r"[Оо]шибок:\s*(\d+)")
SKIP_RE = re.compile(r"пропущен|пропуск")


def how_long(seconds):
    return f"{seconds:.0f} с" if seconds < 90 else f"{seconds / 60:.1f} мин".replace(".", ",")


def steps(docs, index, models):
    """Список проверок: (название, файл, параметры)."""
    out = [("Правило слов", "test_words.py", []),
           ("Правила программы поиска", "test_rules.py", [index]),
           ("Лексический поиск", "test_lexical.py", [index, docs]),
           ("Текст для модели", "test_model_text.py", []),
           ("Объединение списков", "test_fusion.py", [index])]
    voice = os.path.join(os.path.dirname(os.path.abspath(index)), "index_voice")
    if os.path.exists(os.path.join(voice, "meta.json")):        # второй индекс, для запросов-примеров (voice.py)
        out.append(("Второй индекс, залог снят", "test_voice.py", ["--index", index, "--voice", voice]))
        out.append(("Списки для оценщиков", "test_make_lists.py", ["--docs", docs, "--index", index]))
    out += [(f"Семантический поиск, {m}", "test_semantic.py", ["--model", m, "--docs", docs, "--index", index]) for m in models]
    out += [("Экран поиска, без модели", "test_screen.py", ["--docs", docs, "--index", index])]
    out += [(f"Экран поиска, {m}", "test_screen.py", ["--docs", docs, "--index", index, "--sem", m]) for m in models]
    return out


def is_skip(line, models, names):
    """Проверка сама сообщила, что часть работы пропущена (например, нет векторов модели)?

    Не считаются: сравнение с необязательной библиотекой bm25s; модель, которую не просили проверять;
    векторы, если проверка запущена без моделей.
    """
    if not SKIP_RE.search(line) or "bm25s" in line:
        return False
    named = [k for k in names if names[k] in line]
    if named:
        return any(k in models for k in named)
    if "вектор" in line:
        return bool(models)
    return True


def run_step(name, script, args, log, models, names):
    """Запускает одну проверку, печатает её вывод сразу.

    Возвращает (число ошибок или None, код выхода, секунды, строки о пропущенных частях проверки).
    """
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    t0 = time.time()
    last, skips = None, []
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, script)] + args, cwd=HERE, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").rstrip("\r\n").split("\r")[-1]      # у полосы загрузки берётся последнее состояние
        log.write(line + "\n")
        log.flush()
        print("   " + line, flush=True)
        found = ERRORS_RE.findall(line)
        if found:
            last = int(found[-1])
        if is_skip(line, models, names):
            skips.append(line.strip())
    code = proc.wait()
    return last, code, time.time() - t0, skips


def versions():
    from importlib import metadata
    out = {"python": platform.python_version()}
    for lib in ("numpy", "torch", "transformers", "sentence-transformers"):
        try:
            out[lib] = metadata.version(lib)
        except metadata.PackageNotFoundError:
            out[lib] = None
    return out


def git_state():
    """Версия кода: номер коммита и есть ли в папке code/search изменения, которых нет в коммите."""
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, capture_output=True, text=True, timeout=20)
        changed = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=HERE, capture_output=True, text=True, timeout=20)
        if commit.returncode == 0:
            return {"commit": commit.stdout.strip(), "changed_files": [x[3:] for x in changed.stdout.splitlines() if x.strip()]}
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def main():
    ap = argparse.ArgumentParser(description="Итоговая проверка программы поиска")
    ap.add_argument("--docs", default=None)
    ap.add_argument("--index", default=None)
    ap.add_argument("--collection", action="store_true", help="вся коллекция")
    ap.add_argument("--sem", choices=("all", "e5", "bge", "none"), default="all", help="какие модели проверять")
    args = ap.parse_args()
    import screen
    import semantic
    try:
        docs, index = screen.resolve_paths(args.docs, args.index, args.collection)
    except FileNotFoundError as e:
        sys.exit(str(e))
    models = {"all": MODELS, "none": ()}.get(args.sem, (args.sem,))
    with open(os.path.join(index, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    plan = steps(docs, index, models)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(os.path.dirname(os.path.abspath(index)), "checks")
    os.makedirs(folder, exist_ok=True)
    log_path = os.path.join(folder, f"check_{stamp}.log")
    free = semantic.free_memory_gb()
    print(f"Итоговая проверка программы поиска: {len(plan)} проверок")
    print(f"Документы: {docs} ({meta.get('docs')} документов)\nИндекс: {index}")
    if free is not None:
        print(f"Свободной памяти: {free:.1f} ГБ".replace(".", ","))
        if models and free < LOW_MEMORY_GB:
            print("   Памяти мало: проверки с моделью пойдут медленно. Закройте экран поиска (Ctrl+C в его окне) и лишние программы.")
    names = {k: semantic.MODELS[k]["name"] for k in MODELS}
    results, started = [], time.time()
    with open(log_path, "w", encoding="utf-8", newline="\n") as log:
        for n, (name, script, extra) in enumerate(plan, 1):
            head = f"[{n}/{len(plan)}] {name}: python {script} " + " ".join(extra)
            print("\n" + head, flush=True)
            log.write("\n" + head + "\n")
            errors, code, seconds, skips = run_step(name, script, extra, log, models, names)
            state = "ошибка" if code != 0 or errors != 0 else "не всё" if skips else "верно"
            results.append({"name": name, "command": [script] + extra, "errors": errors, "exit_code": code,
                            "seconds": round(seconds, 1), "skipped": skips, "state": state, "ok": state == "верно"})
            print(f"   → {WORD[state]}, {how_long(seconds)}", flush=True)
        failed = [r for r in results if r["state"] == "ошибка"]
        partial = [r for r in results if r["state"] == "не всё"]
        lines = [f"Итог проверки, {time.strftime('%d.%m.%Y %H:%M')}: документов {meta.get('docs')}"]
        width = max(len(r["name"]) for r in results)
        for r in results:
            note = ""
            if r["state"] == "ошибка":
                note = f" (ошибок: {r['errors']})" if r["errors"] else " (проверка не дошла до конца)"
            lines.append(f"   {WORD[r['state']]:<7} {r['name']:<{width}}  {how_long(r['seconds'])}{note}")
            lines += [f"           пропущено: {x}" for x in r["skipped"]] if r["state"] == "не всё" else []
        lines.append(f"Проверок: {len(results)}, с ошибками: {len(failed)}, выполнено не полностью: {len(partial)}. "
                     f"Всего {how_long(time.time() - started)}.")
        log.write("\n" + "\n".join(lines) + "\n")
    summary = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "computer": platform.node(), "system": platform.platform(),
               "versions": versions(), "code": git_state(), "docs_file": docs, "docs": meta.get("docs"),
               "docs_sha256": meta.get("docs_sha256"), "index": index, "models": list(models),
               "free_memory_gb_at_start": None if free is None else round(free, 1),
               "checks": results, "failed": len(failed), "partial": len(partial),
               "seconds": round(time.time() - started, 1)}
    json_path = os.path.join(folder, f"check_{stamp}.json")
    with open(json_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print("\n" + "\n".join(lines))
    print(f"Запись: {log_path}\nСводка: {json_path}")
    return 1 if failed or partial else 0


if __name__ == "__main__":
    sys.exit(main())
