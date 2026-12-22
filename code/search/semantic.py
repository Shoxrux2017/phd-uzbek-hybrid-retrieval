# -*- coding: utf-8 -*-
"""Семантический поиск готовой моделью: векторы документов, вектор запроса, точный поиск ближайших.

Две модели для сравнения (одна выбирается в пробном эксперименте):
    e5   — intfloat/multilingual-e5-large: перед запросом метка «query: », перед документом «passage: »;
    bge  — BAAI/bge-m3 (плотные векторы): без меток.
Обе читают не больше MAX_TOKENS токенов (у E5 это предел модели; BGE-M3 ограничена так же, чтобы условия были равны).
Способ получения вектора из токенов (среднее по токенам у E5, первый токен у BGE-M3) берётся из файлов самой модели.
Векторы приводятся к длине 1, близость — скалярное произведение (косинус). Поиск точный: запрос сравнивается
с каждым документом. Документы с равной близостью идут в порядке номеров (id), как в лексическом поиске.

Текст документа для модели: заголовок, перевод строки, текст — как написано (форма NFC, без невидимых знаков);
регистр, апострофы и письменность не меняются. Это рабочее решение первой версии: какой текст подавать модели,
проверяется отдельно.

Векторы хранятся в папке индекса, в подпапке sem_<модель>: частями, чтобы расчёт можно было прервать и продолжить.
Вектор документа считается заново, только если изменился его текст.
"""
import hashlib
import json
import os
import time

import numpy as np

from words import clean

MAX_TOKENS = 512
MODELS = {
    "e5": {"name": "multilingual-e5-large", "repo": "intfloat/multilingual-e5-large",
           "revision": "3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3", "query_prefix": "query: ", "doc_prefix": "passage: ",
           "weights": "model.safetensors"},
    "bge": {"name": "bge-m3", "repo": "BAAI/bge-m3",
            "revision": "5617a9f61b028005a4858fdac845db406aefb181", "query_prefix": "", "doc_prefix": "",
            "weights": "pytorch_model.bin"},      # в этой версии модели веса лежат только в таком файле
}
TEXT_RULE = "заголовок + перевод строки + текст; NFC, без невидимых знаков; регистр, апострофы и письменность как в источнике"
PART_DOCS = 320            # документов в одном файле векторов


def models_dir():
    from build_index import default_work
    return os.path.join(os.path.dirname(default_work()), "models")


def doc_text(doc):
    """Текст документа, который получает модель (без метки модели)."""
    return clean((doc.get("title") or "") + "\n" + (doc.get("text") or ""))


def text_hash(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def free_memory_gb():
    """Свободная оперативная память в ГБ или None, если узнать не удалось."""
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in
                            ("total", "avail", "total_page", "avail_page", "total_virtual", "avail_virtual", "avail_ext")]
            s = Status()
            s.length = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
            return s.avail / 2 ** 30
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable"):
                    return int(line.split()[1]) / 2 ** 20
    except Exception:
        pass
    return None


class Model:
    """Загруженная модель: превращает тексты в векторы длины 1."""

    def __init__(self, key, folder=None):
        from sentence_transformers import SentenceTransformer
        self.key, self.spec = key, MODELS[key]
        self.folder = folder or os.path.join(models_dir(), self.spec["name"])
        if not os.path.exists(os.path.join(self.folder, self.spec["weights"])):
            raise FileNotFoundError(f"Нет модели в папке {self.folder}. Сначала: py fetch_models.py")
        self.st = SentenceTransformer(self.folder, device="cpu")
        self.st.max_seq_length = MAX_TOKENS
        self.st.default_prompt_name = None           # метки ставит эта программа, а не библиотека
        pool = next((m for m in self.st if type(m).__name__ == "Pooling"), None)
        cfg = pool.get_config_dict() if pool is not None else {}
        self.pooling = cfg.get("pooling_mode") or ("cls" if cfg.get("pooling_mode_cls_token") else "mean" if cfg.get("pooling_mode_mean_tokens") else "?")
        self.dim = int(self.st.get_embedding_dimension())

    def settings(self):
        """Всё, от чего зависит вектор: при другом значении векторы считаются заново в другой папке."""
        return {"model": self.spec["repo"], "revision": self.spec["revision"], "max_tokens": MAX_TOKENS,
                "query_prefix": self.spec["query_prefix"], "doc_prefix": self.spec["doc_prefix"],
                "pooling": self.pooling, "normalized": True, "dim": self.dim, "text_rule": TEXT_RULE}

    def encode(self, texts, batch_size=8):
        v = self.st.encode(list(texts), batch_size=batch_size, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
        return np.asarray(v, dtype=np.float32)

    def encode_docs(self, texts, batch_size=8):
        return self.encode([self.spec["doc_prefix"] + t for t in texts], batch_size)

    def encode_query(self, query):
        return self.encode([self.spec["query_prefix"] + clean(query)])[0]

    def token_counts(self, texts):
        """Сколько токенов модель прочитает в каждом тексте (не больше MAX_TOKENS, вместе со служебными)."""
        tok = self.st[0].tokenizer
        out = []
        for i in range(0, len(texts), 256):
            enc = tok([self.spec["doc_prefix"] + t for t in texts[i:i + 256]], truncation=True, max_length=MAX_TOKENS)
            out += [len(x) for x in enc["input_ids"]]
        return out


class VectorStore:
    """Векторы документов одной модели, записанные частями: part-00000.npz, part-00001.npz, …"""

    def __init__(self, folder, settings=None):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        meta = os.path.join(folder, "settings.json")
        if os.path.exists(meta):
            with open(meta, encoding="utf-8") as f:
                self.settings = json.load(f)
            if settings is not None and settings != self.settings:
                diff = [k for k in settings if settings[k] != self.settings.get(k)]
                raise RuntimeError(f"В папке {folder} лежат векторы, посчитанные с другими настройками ({', '.join(diff)}). "
                                   "Удалите эту папку или посчитайте векторы в другой.")
        else:
            if settings is None:
                raise FileNotFoundError(f"В папке {folder} нет векторов. Сначала: py embed_docs.py")
            self.settings = settings
            with open(meta, "w", encoding="utf-8", newline="\n") as f:
                json.dump(settings, f, ensure_ascii=False, indent=1)
        self.where = {}                               # id → (отпечаток текста, номер части, строка)
        self.parts = sorted(n for n in os.listdir(folder) if n.startswith("part-") and n.endswith(".npz"))
        for p, name in enumerate(self.parts):
            z = np.load(os.path.join(folder, name))
            for row, (i, h) in enumerate(zip(z["ids"].tolist(), z["hashes"].tolist())):
                self.where[i] = (h, p, row)           # более поздняя часть заменяет более раннюю

    def has(self, doc_id, h):
        w = self.where.get(doc_id)
        return w is not None and w[0] == h

    def add(self, ids, hashes, vectors):
        name = f"part-{len(self.parts):05d}.npz"
        tmp = os.path.join(self.folder, "tmp-" + name)
        np.savez(tmp, ids=np.array(ids), hashes=np.array(hashes), vectors=np.asarray(vectors, np.float32))
        os.replace(tmp, os.path.join(self.folder, name))
        for row, (i, h) in enumerate(zip(ids, hashes)):
            self.where[i] = (h, len(self.parts), row)
        self.parts.append(name)

    def matrix(self, ids):
        """Векторы в порядке ids (массив N × dim). Ошибка, если какого-то документа нет."""
        missing = [i for i in ids if i not in self.where]
        if missing:
            raise KeyError(f"нет векторов для {len(missing)} документов (например, {missing[0]}). Сначала: py embed_docs.py")
        out = np.zeros((len(ids), int(self.settings["dim"])), np.float32)
        by_part = {}
        for n, i in enumerate(ids):
            _, p, row = self.where[i]
            by_part.setdefault(p, []).append((n, row))
        for p, pairs in by_part.items():
            v = np.load(os.path.join(self.folder, self.parts[p]))["vectors"]
            out[[n for n, _ in pairs]] = v[[r for _, r in pairs]]
        return out


def store_dir(index_dir, key):
    return os.path.join(index_dir, "sem_" + key)


def embed_collection(model, docs, index_dir, progress=print, batch_size=8):
    """Считает недостающие векторы документов и дописывает их в хранилище. Возвращает сведения о расчёте."""
    store = VectorStore(store_dir(index_dir, model.key), model.settings())
    todo, total = [], 0
    for d in docs:
        total += 1
        t = doc_text(d)
        h = text_hash(model.spec["doc_prefix"] + t)
        if not store.has(d["id"], h):
            todo.append((d["id"], h, t))
    info = {"docs": total, "computed": len(todo), "seconds": 0.0, "tokens": 0}
    if not todo:
        progress(f"  все {total} векторов уже посчитаны")
        return info
    counts = model.token_counts([t for _, _, t in todo])
    order = sorted(range(len(todo)), key=lambda i: -counts[i])          # длинные тексты рядом: меньше пустого счёта
    all_tokens = sum(counts)
    progress(f"  нужно посчитать {len(todo)} векторов из {total}; токенов {all_tokens}")
    t0, done_tokens, buf, shown = time.time(), 0, ([], [], []), time.time()
    for a in range(0, len(order), 32):
        group = order[a:a + 32]
        vec = model.encode_docs([todo[i][2] for i in group], batch_size)
        buf[0].extend(todo[i][0] for i in group)
        buf[1].extend(todo[i][1] for i in group)
        buf[2].append(vec)
        done_tokens += sum(counts[i] for i in group)
        if len(buf[0]) >= PART_DOCS or a + 32 >= len(order):
            store.add(buf[0], buf[1], np.concatenate(buf[2]))
            buf = ([], [], [])
        if time.time() - shown >= 15 or a + 32 >= len(order):          # не чаще раза в 15 секунд
            shown, spent = time.time(), time.time() - t0
            left = spent / done_tokens * (all_tokens - done_tokens)
            progress(f"  {min(a + 32, len(order))} из {len(order)}; прошло {spent / 60:.1f} мин, осталось около {left / 60:.1f} мин")
    info.update(seconds=round(time.time() - t0, 1), tokens=all_tokens)
    return info


class SemanticIndex:
    """Векторы всех документов индекса в порядке docs.tsv (то есть в порядке id)."""

    def __init__(self, index_dir, key, ids):
        self.store = VectorStore(store_dir(index_dir, key))
        self.ids = list(ids)
        self.matrix = self.store.matrix(self.ids)

    def search(self, query_vector, k=10):
        """Первые k документов: список (id, близость). Равная близость — в порядке id."""
        s = self.matrix @ np.asarray(query_vector, np.float32)
        top = np.lexsort((np.arange(len(s)), -s))[:k]
        return [(self.ids[i], float(s[i])) for i in top]
