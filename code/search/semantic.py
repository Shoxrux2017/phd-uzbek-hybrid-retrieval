# -*- coding: utf-8 -*-
"""Семантический поиск готовой моделью: векторы документов, вектор запроса, точный поиск ближайших.

Две модели для сравнения (одна выбирается в пробном эксперименте):
    e5   — intfloat/multilingual-e5-large: перед запросом метка «query: », перед документом «passage: »;
    bge  — BAAI/bge-m3 (плотные векторы): без меток.
Обе читают не больше MAX_TOKENS токенов (у E5 это предел модели; BGE-M3 ограничена так же, чтобы условия были равны).
Способ получения вектора из токенов (среднее по токенам у E5, первый токен у BGE-M3) берётся из файлов самой модели.
Векторы приводятся к длине 1, близость — скалярное произведение (косинус). Поиск точный: запрос сравнивается
с каждым документом. Документы с равной близостью идут в порядке номеров (id), как в лексическом поиске.

Текст для модели (решения автора 22.12.2026 по двум опытам, exp_apostrophe.py и exp_script.py):
  - документ: заголовок, перевод строки, текст (форма NFC, без невидимых знаков);
  - слова, написанные латиницей, подаются как написано: регистр и знаки апострофа не меняются;
  - слово, в котором есть кириллические буквы, заменяется единой записью зафиксированной программы нормализации
    (латиница, та же запись, что в лексическом поиске); заглавные буквы сохраняются; апострофы в таких словах:
    в документе ʻ (U+02BB) после o, g и ʼ (U+02BC) в остальных местах, в запросе прямой знак ' (U+0027);
  - запрос обрабатывается так же, как документ: запрос кириллицей модель получает латиницей.
Файл документов при этом не меняется: перевод делается здесь, перед моделью.

Векторы хранятся в папке индекса, в подпапке sem_<модель>: частями, чтобы расчёт можно было прервать и продолжить.
Вектор документа считается заново, только если изменился его текст.

Где считать: по умолчанию на процессоре; Model(key, device="cuda") считает на видеокарте NVIDIA (нужна сборка PyTorch
для видеокарты). Числа считаются с обычной точностью (32 бита) на обоих устройствах; векторы, посчитанные на
процессоре и на видеокарте, могут расходиться в последних знаках, поэтому устройство записывается в runs.json.
"""
import hashlib
import json
import os
import time

import numpy as np

from words import APOSTROPHES, WORD_RE, clean, lower_key

MAX_TOKENS = 512
MODELS = {
    "e5": {"name": "multilingual-e5-large", "repo": "intfloat/multilingual-e5-large",
           "revision": "3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3", "query_prefix": "query: ", "doc_prefix": "passage: ",
           "weights": "model.safetensors"},
    "bge": {"name": "bge-m3", "repo": "BAAI/bge-m3",
            "revision": "5617a9f61b028005a4858fdac845db406aefb181", "query_prefix": "", "doc_prefix": "",
            "weights": "pytorch_model.bin"},      # в этой версии модели веса лежат только в таком файле
}
TEXT_RULE = ("заголовок + перевод строки + текст; NFC, без невидимых знаков; слова латиницей как в источнике; "
             "слова с кириллическими буквами — единой записью normalize.py (латиница), заглавные буквы сохранены, "
             "апострофы U+02BB после o, g и U+02BC в остальных местах")
OLD_TEXT_RULES = ("заголовок + перевод строки + текст; NFC, без невидимых знаков; регистр, апострофы и письменность как в источнике",)
DOC_SIGNS = ("\u02bb", "\u02bc")   # апострофы в переведённых словах документа: после o, g и в остальных местах
QUERY_SIGNS = ("\u2018", "\u2019")  # апострофы во всех словах запроса, и латинских, и переведённых: ‘ после o, g и ’ в остальных
                                   # местах (решение автора 23.12.2026, протокол, часть 3в; основание — опыт exp_apostrophe.py)
PART_DOCS = 320            # документов в одном файле векторов
PROGRESS_FIRST = 15        # первые две минуты ход расчёта печатается не чаще раза в 15 секунд,
PROGRESS_LATER = 300       # дальше не чаще раза в 5 минут (долгий расчёт идёт много часов)
PROGRESS_SWITCH = 120      # когда кончаются «первые минуты», секунд


def how_long(seconds):
    """Время словами: до полутора часов в минутах, дольше в часах."""
    return f"{seconds / 60:.1f} мин" if seconds < 5400 else f"{seconds / 3600:.1f} ч"


def pick_device(name):
    """Где считать: "cpu" — процессор; "cuda" — видеокарта NVIDIA (ошибка, если PyTorch её не видит)."""
    if name in (None, "cpu"):
        return "cpu"
    if name != "cuda":
        raise ValueError("устройство: cpu или cuda")
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("PyTorch не видит видеокарту NVIDIA: нужны сборка PyTorch для видеокарты и свежий драйвер. "
                           "Без параметра --device расчёт идёт на процессоре.")
    return "cuda"


def finish_clock(seconds_left):
    """Когда закончится расчёт: «24.12 в 05:10». В шаблоне времени только латинские знаки (так надёжнее в Windows)."""
    t = time.localtime(time.time() + seconds_left)
    return time.strftime("%d.%m", t) + " в " + time.strftime("%H:%M", t)


def keep_awake():
    """Пока работает программа, Windows не уходит в сон сама по времени простоя. Настройки питания не меняются:
    после выхода из программы всё как было. Закрытая крышка и кнопка питания по-прежнему усыпляют компьютер."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        f = ctypes.windll.kernel32.SetThreadExecutionState
        f.argtypes, f.restype = [ctypes.c_uint], ctypes.c_uint
        return bool(f(0x80000000 | 0x00000001))          # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    except Exception:
        return False


def models_dir():
    from build_index import default_work
    return os.path.join(os.path.dirname(default_work()), "models")


def has_cyr(word):
    return any("\u0400" <= c <= "\u04ff" for c in word)


def restore_case(source, result):
    if len(source) > 1 and source.isupper():
        return result.upper()
    if source[:1].isupper():
        return result[:1].upper() + result[1:]
    return result


def put_signs(word, signs):
    """Слово, в котором любой знак апострофа заменён: после o, g — первым знаком пары signs, в остальных местах — вторым."""
    after_og, other = signs
    return "".join((after_og if i and word[i - 1] in "oOgG" else other) if c in APOSTROPHES else c for i, c in enumerate(word))


def to_latin(text, cards, signs, all_words=False):
    """Текст, в котором слова с кириллическими буквами заменены единой записью (латиница); остальное не меняется.
    cards — карточки слов (word_cards.WordCards или cards.Cards: результат один и тот же); signs — пара знаков апострофа
    для переведённых слов: после o, g и в остальных местах. То же правило, что проверено в опыте exp_script.py
    (функция text_to_latin). Список двойных написаний к тексту для модели не применяется (решение от 23.12.2026).
    all_words: поставить эти знаки и в словах, записанных латиницей (так обрабатывается запрос); кавычки вокруг слов
    апострофами не считаются и не меняются (правило words.py)."""

    def fix(m):
        w = m.group(0)
        if not has_cyr(w):
            return put_signs(w, signs) if all_words else w
        c = cards.card(lower_key(w))
        u = c.get("u_plain", c["u"])       # запись без списка двойных написаний: текст для модели от правил поиска не зависит
        if not u:
            return w
        return put_signs(restore_case(w, u), signs)
    return WORD_RE.sub(fix, clean(text))


def doc_text(doc, cards):
    """Текст документа, который получает модель (без метки модели)."""
    return to_latin((doc.get("title") or "") + "\n" + (doc.get("text") or ""), cards, DOC_SIGNS)


def query_text(query, cards):
    """Текст запроса, который получает модель (без метки модели): слова с кириллическими буквами — латиницей; знаки
    апострофа во всех словах ‘ и ’, каким бы знаком запрос ни был набран. На документы и на лексический поиск
    это не влияет: документы подаются как написано, а лексический поиск знаки апострофа не различает."""
    return to_latin(query, cards, QUERY_SIGNS, all_words=True)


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

    def __init__(self, key, folder=None, device="cpu"):
        self.device = pick_device(device)
        from sentence_transformers import SentenceTransformer
        self.key, self.spec = key, MODELS[key]
        self.folder = folder or os.path.join(models_dir(), self.spec["name"])
        if not os.path.exists(os.path.join(self.folder, self.spec["weights"])):
            raise FileNotFoundError(f"Нет модели в папке {self.folder}. Сначала: py fetch_models.py")
        self.st = SentenceTransformer(self.folder, device=self.device)
        self.st.max_seq_length = MAX_TOKENS
        self.st.default_prompt_name = None           # метки ставит эта программа, а не библиотека
        pool = next((m for m in self.st if type(m).__name__ == "Pooling"), None)
        cfg = pool.get_config_dict() if pool is not None else {}
        self.pooling = cfg.get("pooling_mode") or ("cls" if cfg.get("pooling_mode_cls_token") else "mean" if cfg.get("pooling_mode_mean_tokens") else "?")
        self.dim = int(self.st.get_embedding_dimension())

    def device_name(self):
        if self.device == "cpu":
            return "процессор"
        import torch
        return "видеокарта " + torch.cuda.get_device_name(0)

    def settings(self):
        """Всё, от чего зависит вектор: при другом значении векторы считаются заново в другой папке.
        Устройство (процессор или видеокарта) сюда не входит: оно меняет только последние знаки чисел."""
        return {"model": self.spec["repo"], "revision": self.spec["revision"], "max_tokens": MAX_TOKENS,
                "query_prefix": self.spec["query_prefix"], "doc_prefix": self.spec["doc_prefix"],
                "pooling": self.pooling, "normalized": True, "dim": self.dim, "text_rule": TEXT_RULE}

    def encode(self, texts, batch_size=8):
        v = self.st.encode(list(texts), batch_size=batch_size, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
        return np.asarray(v, dtype=np.float32)

    def encode_docs(self, texts, batch_size=8):
        return self.encode([self.spec["doc_prefix"] + t for t in texts], batch_size)

    def encode_query(self, query, cards):
        return self.encode([self.spec["query_prefix"] + query_text(query, cards)])[0]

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

    def __init__(self, folder, settings=None, old_text_rule_ok=False):
        """old_text_rule_ok: не считать ошибкой векторы, посчитанные по прежнему правилу текста (OLD_TEXT_RULES).
        Вектор хранится вместе с отпечатком своего текста, поэтому при новом правиле достаточно пересчитать
        документы, текст которых стал другим; это делает embed_collection и после этого записывает новое правило."""
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        meta = os.path.join(folder, "settings.json")
        if os.path.exists(meta):
            with open(meta, encoding="utf-8") as f:
                self.settings = json.load(f)
            if settings is not None and settings != self.settings:
                diff = [k for k in settings if settings[k] != self.settings.get(k)]
                old_rule = diff == ["text_rule"] and self.settings.get("text_rule") in OLD_TEXT_RULES
                if not (old_text_rule_ok and old_rule):
                    raise RuntimeError(f"В папке {folder} лежат векторы, посчитанные с другими настройками ({', '.join(diff)}). "
                                       + ("Запустите py embed_docs.py: пересчитаются только документы, текст которых изменился."
                                          if old_rule else "Удалите эту папку или посчитайте векторы в другой."))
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

    def save_settings(self, settings):
        self.settings = settings
        tmp = os.path.join(self.folder, "tmp-settings.json")
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(settings, f, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(self.folder, "settings.json"))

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


def embed_collection(model, docs, index_dir, cards, progress=print, batch_size=8):
    """Считает недостающие векторы документов и дописывает их в хранилище. Возвращает сведения о расчёте.
    cards — карточки слов (word_cards.WordCards): нужны для перевода кириллических слов в латиницу."""
    want = model.settings()
    store = VectorStore(store_dir(index_dir, model.key), want, old_text_rule_ok=True)
    old_rule = store.settings != want
    if old_rule:
        progress("  в папке векторы, посчитанные по прежнему правилу текста: пересчитываются только документы, текст которых стал другим")
    todo, total, translated = [], 0, 0
    progress("  читаю документы и готовлю текст для модели…")
    for d in docs:
        total += 1
        t = doc_text(d, cards)
        translated += t != clean((d.get("title") or "") + "\n" + (d.get("text") or ""))
        h = text_hash(model.spec["doc_prefix"] + t)
        if not store.has(d["id"], h):
            todo.append((d["id"], h, t))
    info = {"docs": total, "computed": len(todo), "seconds": 0.0, "tokens": 0, "docs_with_translated_words": translated}
    progress(f"  документов {total}; из них с переведёнными в латиницу словами {translated}")
    if not todo:
        if old_rule:
            store.save_settings(want)
        progress(f"  все {total} векторов уже посчитаны")
        return info
    progress(f"  считаю токены в {len(todo)} текстах (на большой коллекции это минута-две)…")
    counts = model.token_counts([t for _, _, t in todo])
    order = sorted(range(len(todo)), key=lambda i: -counts[i])          # длинные тексты рядом: меньше пустого счёта
    all_tokens = sum(counts)
    progress(f"  нужно посчитать {len(todo)} векторов из {total}; токенов {all_tokens}")
    t0, done_tokens, buf, shown = time.time(), 0, ([], [], []), time.time()
    step = max(32, batch_size)                    # столько текстов уходит в модель за один вызов
    for a in range(0, len(order), step):
        group = order[a:a + step]
        vec = model.encode_docs([todo[i][2] for i in group], batch_size)
        buf[0].extend(todo[i][0] for i in group)
        buf[1].extend(todo[i][1] for i in group)
        buf[2].append(vec)
        done_tokens += sum(counts[i] for i in group)
        if len(buf[0]) >= PART_DOCS or a + step >= len(order):
            store.add(buf[0], buf[1], np.concatenate(buf[2]))
            buf = ([], [], [])
        pause = PROGRESS_FIRST if time.time() - t0 < PROGRESS_SWITCH else PROGRESS_LATER
        if time.time() - shown >= pause or a + step >= len(order):
            shown, spent = time.time(), time.time() - t0
            left = spent / done_tokens * (all_tokens - done_tokens)
            progress(f"  {min(a + step, len(order))} из {len(order)}; прошло {how_long(spent)}, осталось около {how_long(left)}"
                     + (f" (закончится примерно {finish_clock(left)})" if left >= 600 else "") + f"; {done_tokens / spent:.0f} токенов в секунду")
    if old_rule:
        store.save_settings(want)                     # только теперь: все векторы соответствуют новому правилу
    info.update(seconds=round(time.time() - t0, 1), tokens=all_tokens)
    return info


class SemanticIndex:
    """Векторы всех документов индекса в порядке docs.tsv (то есть в порядке id)."""

    def __init__(self, index_dir, key, ids, settings=None):
        """settings — настройки загруженной модели (Model.settings()): если векторы посчитаны с другими, будет ошибка."""
        folder = store_dir(index_dir, key)
        self.store = VectorStore(folder)
        if settings is not None and settings != self.store.settings:
            diff = [k for k in settings if settings[k] != self.store.settings.get(k)]
            raise RuntimeError(f"Векторы в папке {folder} посчитаны с другими настройками ({', '.join(diff)}). "
                               f"Сначала: py embed_docs.py --model {key}")
        self.ids = list(ids)
        self.matrix = self.store.matrix(self.ids)

    def scores(self, query_vector):
        """Близость всех документов к запросу (массив длины N, в порядке id)."""
        return self.matrix @ np.asarray(query_vector, np.float32)

    def search(self, query_vector, k=10):
        """Первые k документов: список (id, близость). Равная близость — в порядке id."""
        return self.best(self.scores(query_vector), k)

    def best(self, s, k):
        """Первые k документов по готовой близости всех документов (scores)."""
        top = np.lexsort((np.arange(len(s)), -s))[:k]
        return [(self.ids[i], float(s[i])) for i in top]
