# -*- coding: utf-8 -*-
"""Скачивает словари токенов двух семантических моделей (сами модели не скачиваются).

Модели: multilingual-e5-large (intfloat) и bge-m3 (BAAI), обе с сайта huggingface.co, лицензия MIT.
Словарь токенов — файл tokenizer.json, около 17 МБ: по нему модель режет текст на кусочки (токены).
Он нужен, чтобы посчитать, сколько токенов занимает узбекский текст, не запуская саму модель (2 ГБ).
Вместе с ним берутся три маленьких файла настроек, где записана наибольшая длина текста.

Файлы пишутся в папку search-work/models/<модель> рядом с папкой data (в git она не попадает).
Рядом сохраняется source.json: откуда и когда скачано, номер версии модели (commit) и отпечатки файлов.

Запуск:   python fetch_tokenizers.py
Ничего не устанавливает; нужен только доступ в интернет.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

MODELS = (("multilingual-e5-large", "intfloat/multilingual-e5-large"), ("bge-m3", "BAAI/bge-m3"))
FILES = ("tokenizer.json", "tokenizer_config.json", "sentence_bert_config.json", "config.json")
REQUIRED = ("tokenizer.json",)
BASE = "https://huggingface.co"


def models_dir():
    from build_index import default_work
    return os.path.join(os.path.dirname(default_work()), "models")


def get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "phd-uzbek-hybrid-retrieval/fetch_tokenizers"})
    return urllib.request.urlopen(req, timeout=timeout)


def download(url, path):
    """Скачивает файл во временный файл и переименовывает; возвращает (размер, sha256)."""
    h, size, tmp = hashlib.sha256(), 0, path + ".part"
    with get(url) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            h.update(chunk)
            size += len(chunk)
            if size % (4 << 20) < (1 << 20) and size > (4 << 20):
                print(f"      {size / 1e6:.0f} МБ", flush=True)
    os.replace(tmp, path)
    return size, h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Словари токенов семантических моделей")
    ap.add_argument("--out", default=None, help="куда писать; по умолчанию search-work/models рядом с data")
    ap.add_argument("--base", default=BASE, help="адрес сайта моделей")
    args = ap.parse_args()
    out = args.out or models_dir()
    failed = False
    for name, repo in MODELS:
        folder = os.path.join(out, name)
        os.makedirs(folder, exist_ok=True)
        print(f"{repo}:", flush=True)
        revision = "main"
        try:
            with get(f"{args.base}/api/models/{repo}") as r:
                revision = json.load(r).get("sha") or "main"
        except (urllib.error.URLError, OSError, ValueError) as e:
            print(f"   номер версии узнать не удалось ({e}); беру последнюю")
        info = {"repo": repo, "revision": revision, "site": args.base, "downloaded": time.strftime("%Y-%m-%d %H:%M:%S"), "files": {}}
        for fname in FILES:
            try:
                size, sha = download(f"{args.base}/{repo}/resolve/{revision}/{fname}", os.path.join(folder, fname))
            except urllib.error.HTTPError as e:
                if e.code == 404 and fname not in REQUIRED:
                    print(f"   {fname}: такого файла у модели нет, пропускаю")
                    continue
                print(f"   {fname}: НЕ СКАЧАН, ответ сайта {e.code}")
                failed = failed or fname in REQUIRED
                continue
            except (urllib.error.URLError, OSError) as e:
                print(f"   {fname}: НЕ СКАЧАН ({e})")
                failed = failed or fname in REQUIRED
                continue
            info["files"][fname] = {"bytes": size, "sha256": sha}
            print(f"   {fname}: {size / 1e6:.2f} МБ" if size > 1e5 else f"   {fname}: {size} байт")
        try:
            with open(os.path.join(folder, "tokenizer.json"), encoding="utf-8") as f:
                json.load(f)
        except (OSError, ValueError):
            print("   tokenizer.json не читается: файл скачан не полностью")
            failed = True
        with open(os.path.join(folder, "source.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(info, f, ensure_ascii=False, indent=1)
        print(f"   версия модели: {revision}")
    print(("Не всё скачано. Пришлите этот вывод в чат." if failed else "Готово.") + f" Папка: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
