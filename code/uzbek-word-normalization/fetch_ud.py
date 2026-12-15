# -*- coding: utf-8 -*-
"""Скачивает два узбекских набора Universal Dependencies и делит их на открытую и закрытую части.

UD_Uzbek-UT     — леммы предварительно проставлены программой UzMorphAnalyser и исправлены людьми
                  (Akhundjanova, Talamo, 2025). Весь набор открыт для разработки; в главное
                  сравнение не входит.
UD_Uzbek-UzUDT  — леммы размечены вручную (Matlatipov, Aripov, 2026). 45 предложений открыты,
                  чтобы понять правила записи лемм; остальные складываются в файл
                  uzudt_closed.conllu, который не читается до заморозки алгоритма.

Какие 45 предложений открыты. В статье о UzUDT описано деление 451 / 45 / 188 (train / dev / test),
но в выпуске UD есть только файлы train и test. Поэтому открытая часть — это 45 предложений
из train, выбранных случайно с зерном OPEN_SEED до того, как данные были просмотрены.
Номера выбранных предложений записаны в ud_versions.json и при повторном запуске берутся оттуда.
Если в выпуске появится файл dev, скрипт остановится: правило нужно будет пересмотреть явно.

Тексты UD распространяются по лицензии CC BY-SA 4.0 и в этот репозиторий не копируются:
они скачиваются в папку ud_data/, которая исключена из git. Номера версий (коммиты) и
контрольные суммы записываются в ud_versions.json.

Запуск:  python fetch_ud.py
Нужен установленный git. Скрипт печатает только количества, слова закрытой части не выводит.
"""
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # чтобы udlib находился при любом способе запуска

from udlib import read_conllu, sha256_file, is_word  # noqa: E402

DATA = os.path.join(HERE, "ud_data")
VERSIONS = os.path.join(HERE, "ud_versions.json")
REPOS = {
    "UD_Uzbek-UT": "https://github.com/UniversalDependencies/UD_Uzbek-UT",
    "UD_Uzbek-UzUDT": "https://github.com/UniversalDependencies/UD_Uzbek-UzUDT",
}
BRANCH = "master"      # ветка выпусков UD
OPEN_N = 45            # сколько предложений UzUDT открыто для разработки
OPEN_SEED = 20261215   # зерно выбора этих предложений


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def fetch(name, url, pinned):
    dst = os.path.join(DATA, name)
    if not os.path.isdir(os.path.join(dst, ".git")):
        git("clone", "--depth", "1", "--branch", BRANCH, url, dst)
    head = git("rev-parse", "HEAD", cwd=dst)
    if pinned and head != pinned:
        git("fetch", "--depth", "1", "origin", pinned, cwd=dst)
        git("checkout", "--detach", pinned, cwd=dst)
        head = git("rev-parse", "HEAD", cwd=dst)
    return dst, head


def blocks(path):
    """Предложения файла CoNLL-U как куски текста, без разбора содержимого."""
    with open(path, encoding="utf-8") as f:
        txt = f.read().replace("\r\n", "\n")
    return [b.strip("\n") for b in txt.split("\n\n") if b.strip()]


def write_blocks(bl, path):
    with open(path, "w", encoding="utf-8", newline="\n") as out:
        for b in bl:
            out.write(b + "\n\n")


def count(path):
    sents = read_conllu(path)
    toks = sum(len(s["tokens"]) for s in sents)
    words = sum(is_word(t) for s in sents for t in s["tokens"])
    return {"sentences": len(sents), "tokens": toks, "words": words}


def main():
    os.makedirs(DATA, exist_ok=True)
    old = json.load(open(VERSIONS, encoding="utf-8")) if os.path.exists(VERSIONS) else {}
    info = {"branch": BRANCH, "repos": {}, "uzudt_open": {}, "files": {}}
    paths = {}
    for name, url in REPOS.items():
        pinned = old.get("repos", {}).get(name, {}).get("commit")
        dst, head = fetch(name, url, pinned)
        conllu = sorted(f for f in os.listdir(dst) if f.endswith(".conllu"))
        info["repos"][name] = {"url": url, "commit": head, "conllu": conllu}
        paths[name] = {f: os.path.join(dst, f) for f in conllu}

    ut = [b for f, p in sorted(paths["UD_Uzbek-UT"].items()) for b in blocks(p)]
    uz = paths["UD_Uzbek-UzUDT"]
    if any("-dev" in f for f in uz):
        sys.exit("В выпуске UzUDT появился файл dev: правило выбора открытой части нужно пересмотреть.")
    train = [b for f, p in sorted(uz.items()) if "-train" in f for b in blocks(p)]
    test = [b for f, p in sorted(uz.items()) if "-test" in f for b in blocks(p)]
    if not ut or not train or not test:
        sys.exit("Не найдены ожидаемые файлы .conllu: " + json.dumps(info["repos"], ensure_ascii=False))

    idx = old.get("uzudt_open", {}).get("train_sentence_indices")
    if idx is None:
        idx = sorted(random.Random(OPEN_SEED).sample(range(len(train)), OPEN_N))
    info["uzudt_open"] = {"rule": f"{OPEN_N} случайных предложений из train, зерно {OPEN_SEED}; номера с нуля",
                          "train_sentences": len(train), "test_sentences": len(test),
                          "train_sentence_indices": idx}
    chosen = set(idx)
    out = {
        "ut_all.conllu": ut,                                                   # открыт: разработка
        "uzudt_open_dev.conllu": [train[i] for i in idx],                      # открыт: правила записи лемм
        "uzudt_closed.conllu": [b for i, b in enumerate(train) if i not in chosen] + test,  # ЗАКРЫТ до заморозки
    }
    for fname, bl in out.items():
        dst = os.path.join(DATA, fname)
        write_blocks(bl, dst)
        info["files"][fname] = {"sha256": sha256_file(dst), **count(dst)}

    for fname, rec in info["files"].items():
        if old.get("files", {}).get(fname, {}).get("sha256") not in (None, rec["sha256"]):
            sys.exit(f"Контрольная сумма {fname} не совпала с записанной в ud_versions.json")
    json.dump(info, open(VERSIONS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for name, rec in info["repos"].items():
        print(name, rec["commit"], rec["conllu"])
    print("UzUDT: train", len(train), "предложений, test", len(test), "предложений; открыто", len(idx))
    for fname, rec in info["files"].items():
        print(f"{fname:24s} предложений {rec['sentences']:5d}  токенов {rec['tokens']:6d}  слов {rec['words']:6d}  sha256 {rec['sha256'][:16]}…")


if __name__ == "__main__":
    main()
