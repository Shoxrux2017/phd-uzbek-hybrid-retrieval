# -*- coding: utf-8 -*-
"""Скачивает две семантические модели (около 4,5 ГБ) в папку search-work/models рядом с папкой data.

Модели и точные версии записаны в semantic.py: multilingual-e5-large и bge-m3, лицензия MIT.
Берутся только файлы, нужные для расчёта векторов (веса, настройки, словарь токенов).
Если скачивание прервалось, запустите программу ещё раз: она продолжит.

Запуск:   python fetch_models.py
Нужна библиотека sentence-transformers (вместе с ней ставится huggingface_hub):  py -m pip install sentence-transformers
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FILES = ["config.json", "modules.json", "config_sentence_transformers.json", "sentence_bert_config.json",
         "1_Pooling/config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "sentencepiece.bpe.model"]
# Файл весов у каждой модели свой (semantic.MODELS[...]["weights"]): у E5 model.safetensors, у BGE-M3 pytorch_model.bin.


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
    import semantic
    out, failed = semantic.models_dir(), False
    for key, spec in semantic.MODELS.items():
        folder = os.path.join(out, spec["name"])
        print(f"{spec['repo']} (версия {spec['revision'][:7]}) → {folder}", flush=True)
        t0 = time.time()
        try:
            snapshot_download(repo_id=spec["repo"], revision=spec["revision"], allow_patterns=FILES + [spec["weights"]], local_dir=folder)
        except Exception as e:                       # сеть, место на диске и т. п.: показать причину и идти дальше
            print(f"   НЕ СКАЧАНО: {type(e).__name__}: {e}")
            failed = True
            continue
        weights = os.path.join(folder, spec["weights"])
        if not os.path.exists(weights) or os.path.getsize(weights) < 2 * 10 ** 9:
            print(f"   файл {spec['weights']} не скачан целиком")
            failed = True
            continue
        info = {"repo": spec["repo"], "revision": spec["revision"], "downloaded": time.strftime("%Y-%m-%d %H:%M:%S"), "files": {}}
        for name in FILES + [spec["weights"]]:
            p = os.path.join(folder, *name.split("/"))
            if os.path.exists(p):
                info["files"][name] = {"bytes": os.path.getsize(p), "sha256": sha256(p)}
        with open(os.path.join(folder, "source.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(info, f, ensure_ascii=False, indent=1)
        print(f"   готово за {(time.time() - t0) / 60:.1f} мин; {spec['weights']} {os.path.getsize(weights) / 1e9:.2f} ГБ, "
              f"sha256 {info['files'][spec['weights']]['sha256'][:16]}…; файлов {len(info['files'])}", flush=True)
    print("Не всё скачано. Запустите ещё раз; если не поможет, пришлите этот вывод в чат." if failed else f"Готово. Папка: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
