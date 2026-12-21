# -*- coding: utf-8 -*-
"""Скачивает GibridStemUz (И. И. Бакаев, MIT) в папку ext/gibridstemuz/ на закреплённом коммите.

Папка outputs/ его репозитория НЕ скачивается: там правильные леммы файла test набора UzUDT,
а он входит в нашу закрытую часть (набор A). Скачивание идёт без содержимого файлов
(--filter=blob:none) и с исключением outputs/ (sparse-checkout), поэтому эти файлы не попадают на диск.

Запуск:  python fetch_gibridstemuz.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://github.com/IlkhomBakayev/gibridstemuz.git"
COMMIT = "23da0abbd39fb40a5bd5b0dd043ba4d3eb01fdfc"      # v1.1.0, 12.12.2026
DEST = os.path.join(HERE, "ext", "gibridstemuz")


def git(*args, cwd=None):
    subprocess.run(["git", *args], cwd=cwd, check=True)


def main():
    if os.path.isdir(os.path.join(DEST, ".git")):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=DEST, capture_output=True, text=True).stdout.strip()
        if head == COMMIT and not os.path.exists(os.path.join(DEST, "outputs")):
            print("GibridStemUz уже на месте:", COMMIT[:7])
            return
        sys.exit("В ext/gibridstemuz/ другая версия или есть папка outputs/. Удалите папку и запустите снова.")
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    git("clone", "--no-checkout", "--filter=blob:none", URL, DEST)
    git("sparse-checkout", "init", "--no-cone", cwd=DEST)
    with open(os.path.join(DEST, ".git", "info", "sparse-checkout"), "w", encoding="utf-8") as f:
        f.write("/*\n!/outputs/\n")
    git("checkout", COMMIT, cwd=DEST)
    if os.path.exists(os.path.join(DEST, "outputs")):
        sys.exit("Папка outputs/ всё-таки появилась: остановлено.")
    print("GibridStemUz скачан:", COMMIT[:7], "(без папки outputs/)")


if __name__ == "__main__":
    main()
