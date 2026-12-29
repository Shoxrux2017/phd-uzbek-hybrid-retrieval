# -*- coding: utf-8 -*-
"""Экран поиска: страница в браузере, которая работает только на этом компьютере.

Запуск:   python screen.py                              пробная выборка, только лексический поиск
          python screen.py --sem e5                     ещё семантический поиск (multilingual-e5-large) и объединение
          python screen.py --collection --sem bge       вся коллекция: collection/docs.jsonl и search-work/collection/index
          python screen.py --docs ФАЙЛ --index ПАПКА    свои пути
Параметры: --port 8765; --no-browser (не открывать страницу самому); --k1, --b (как в search.py).

Программа один раз загружает индекс (и модель, если задан --sem), пишет адрес страницы и открывает её в браузере.
На странице: строка запроса, способ сравнения слов и три списка рядом — лексический, семантический и
объединённый: взвешенная сумма оценок с выбранным весом α (доля лексического поиска) или по местам (RRF); правила
обоих объединений — в fusion.py. У каждого документа видны текст, оценка, вклад слов запроса и его места в исходных
списках; слова запроса в тексте подчёркнуты. Списки считают те же функции, что в search.py (search.collect).

Страница доступна только с этого компьютера (адрес 127.0.0.1) и сама ничего не загружает из интернета.
Запросы никуда не отправляются, в файлы и в это окно не записываются и в адрес страницы не попадают.
Остановить программу: Ctrl+C в этом окне.

Запросы эксперимента на странице не вводить, пока не закончены оценки (протокол, 5.4 и 13.5).
"""
import argparse
import hashlib
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

K_CHOICES = (5, 10, 20, 50, 100)
MAX_BODY = 20000                      # байт в теле запроса к программе
MAX_READ = 1 << 20                    # больше этого программа не читает и закрывает соединение
# Страница не может ничего загрузить или отправить за пределы этого адреса: браузер сам это запрещает.
PAGE_RULES = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
              "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Engine:
    """Индекс, тексты и (если задана) семантическая модель; один запрос за раз."""

    def __init__(self, index, docs_path, sem_key=None, k1=None, b=None, say=print):
        import fusion
        import lexical
        from word_cards import WordCards
        self.lexical, self.fusion = lexical, fusion
        self.index, self.docs_path = index, docs_path
        self.cards = WordCards()
        say("Загружаю лексический индекс…")
        self.ix = lexical.Index(index)
        self.row = self.ix.row
        self.k1 = lexical.K1 if k1 is None else k1
        self.b = lexical.B if b is None else b
        say("Читаю файл документов (нужен, чтобы показывать тексты)…")
        self.offset = self._offsets(index, docs_path)
        self.file = open(docs_path, "rb")
        self.model = self.sem = None
        self.sem_key = sem_key
        if sem_key:
            import semantic
            say(f"Загружаю модель {semantic.MODELS[sem_key]['name']} и векторы (около минуты, дольше при нехватке памяти)…")
            self.model = semantic.Model(sem_key)
            self.sem = semantic.SemanticIndex(index, sem_key, self.ix.ids, self.model.settings())
        self.lock = threading.Lock()

    def _offsets(self, index, docs_path):
        """Где в файле лежит каждый документ: id → смещение строки. Заодно сверяется, что файл тот, по которому строили индекс."""
        with open(os.path.join(index, "meta.json"), encoding="utf-8") as f:
            want = json.load(f).get("docs_sha256")
        h, offset, pos = hashlib.sha256(), {}, 0
        with open(docs_path, "rb") as f:
            for line in f:
                h.update(line)
                if line.strip():
                    offset[json.loads(line)["id"]] = pos
                pos += len(line)
        if want and h.hexdigest() != want:
            raise RuntimeError(f"Файл {docs_path} не тот, по которому построен индекс {index} (не совпал отпечаток). "
                               "Укажите верные --docs и --index.")
        missing = sum(1 for d in self.ix.ids if d not in offset)
        if missing:
            raise RuntimeError(f"В файле {docs_path} нет {missing} документов из индекса.")
        return offset

    def info(self):
        model = None
        if self.sem_key:
            import semantic
            model = semantic.MODELS[self.sem_key]["name"]
        parts = sum(1 for d in self.ix.ids if re.search(r"-p\d+$", d))
        return {"docs": self.ix.n_docs, "avg_words": round(self.ix.avgdl), "model": model,
                "unit": "part" if 2 * parts >= self.ix.n_docs else "doc",            # документы коллекции — части текстов
                "variants": [{"key": v, "title": self.lexical.VARIANT_TITLES[v]} for v in self.lexical.VARIANTS],
                "k_choices": list(K_CHOICES), "depth": self.fusion.DEPTH, "k1": self.k1, "b": self.b,
                "alphas": list(self.fusion.ALPHAS), "alpha": self.fusion.ALPHA}

    def _doc(self, doc_id):
        self.file.seek(self.offset[doc_id])
        return json.loads(self.file.readline())

    def segments(self, text, variant, terms):
        """Текст по кускам [строка, 1 или 0]: 1 — слово, термин которого (в выбранном варианте) есть среди terms."""
        from words import WORD_RE, clean, lower_key
        t, out, pos = clean(text or ""), [], 0

        def add(s, hit):
            if s:
                if out and not hit and not out[-1][1]:
                    out[-1][0] += s
                else:
                    out.append([s, hit])
        for m in WORD_RE.finditer(t):
            add(t[pos:m.start()], 0)
            add(m.group(0), int(self.cards.term(lower_key(m.group(0)), variant) in terms))
            pos = m.end()
        add(t[pos:], 0)
        return out

    def search(self, query, variant, k, how="wsum", alpha=None):
        """how: "wsum" — взвешенная сумма оценок с весом alpha, "rrf" — объединение по местам."""
        from search import collect
        from words import clean, split_words
        if variant not in self.lexical.VARIANTS:
            return {"error": "Неизвестный способ сравнения слов."}
        try:
            k = max(1, min(int(k), self.fusion.DEPTH))
        except (TypeError, ValueError):
            return {"error": "Число документов должно быть целым."}
        if how not in ("wsum", "rrf"):
            return {"error": "Неизвестный способ объединения."}
        try:
            alpha = self.fusion.ALPHA if alpha is None else float(alpha)
        except (TypeError, ValueError):
            alpha = -1
        if not 0 <= alpha <= 1:
            return {"error": "Вес α — число от 0 до 1."}
        if not split_words(query):
            return {"error": "В запросе нет слов. Напишите хотя бы одно слово."}
        with self.lock:
            t0 = time.perf_counter()
            vector = self.model.encode_query(query, self.cards) if self.sem is not None else None
            res = collect(self.ix, self.cards, query, (variant,), self.k1, self.b, self.sem, vector, alpha=alpha)
            terms = res["terms"][variant]
            lex, sem, hyb = res["lex"][variant], res["sem"], res[how].get(variant)
            lex_place = {d: i for i, (d, _) in enumerate(lex, 1)}
            sem_place = {d: i for i, (d, _) in enumerate(sem or [], 1)}
            out = {"query": clean(query), "variant": variant, "k": k, "depth": self.fusion.DEPTH,
                   "terms": [{"term": t, "df": self.ix.df(variant, t)} for t in terms],
                   "lex_total": int((self.ix.scores(variant, terms, self.k1, self.b) > 0).sum()),
                   "lex": [], "sem": None, "hyb": None, "how": how, "alpha": alpha, "docs": {}, "seen": None}
            for place, (d, score) in enumerate(lex[:k], 1):
                parts = [{"term": t, "value": round(c, 4)}
                         for t, _, _, f, c in self.ix.explain(variant, terms, d, self.k1, self.b) if f]
                out["lex"].append({"place": place, "id": d, "score": round(score, 4), "parts": parts})
            if sem is not None:
                import semantic
                seen = semantic.query_text(query, self.cards)
                out["seen"] = seen if seen != clean(query) else None
                out["sem"] = [{"place": p, "id": d, "score": round(s, 4)} for p, (d, s) in enumerate(sem[:k], 1)]
                out["hyb"] = [{"place": p, "id": e["id"], "score": round(e["score"], 5)} for p, e in enumerate(hyb[:k], 1)]
                if how == "wsum":
                    for item, e in zip(out["hyb"], hyb):
                        item.update(lex=round(e["lex"], 4), sem=round(e["sem"], 4))
                out["distinct"] = len(hyb)
                out["both"] = sum(1 for e in hyb if e["places"]["lex"] and e["places"]["sem"])
            hits = set(terms)
            for name in ("lex", "sem", "hyb"):
                for item in out[name] or []:
                    d = item["id"]
                    if d not in out["docs"]:
                        doc = self._doc(d)
                        out["docs"][d] = {"source": doc.get("source") or "",
                                          "title": self.segments(doc.get("title"), variant, hits),
                                          "text": self.segments(doc.get("text"), variant, hits),
                                          "words": int(self.ix.len[self.row[d]]),
                                          "lex_place": lex_place.get(d),
                                          "sem_place": sem_place.get(d) if sem is not None else None}
            out["seconds"] = round(time.perf_counter() - t0, 2)
            return out


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"        # в Windows иначе два экрана заняли бы один адрес без ошибки
    daemon_threads = True

    def handle_error(self, request, client_address):
        """Страницу закрыли раньше, чем пришёл ответ, — не ошибка. О другом сбое одна строка, без текста запроса."""
        kind = sys.exc_info()[0]
        if kind is None or not issubclass(kind, ConnectionError):
            print(f"Сбой при ответе странице: {kind.__name__ if kind else 'причина неизвестна'}", file=sys.stderr, flush=True)


def make_handler(engine, page, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "SearchScreen"
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):            # в окно ничего не пишется: запросы не должны оставаться нигде
            pass

        def _send(self, code, body, kind, rules=None):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if rules:
                self.send_header("Content-Security-Policy", rules)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, data):
            self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _local(self):
            """Обращение идёт к этому компьютеру по его собственному адресу (а не через чужой сайт)."""
            if self.headers.get("Host") in hosts:
                return True
            self._json(403, {"error": "Страница открывается только по адресу программы на этом компьютере."})
            return False

        def do_GET(self):
            if not self._local():
                return
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                self._send(200, page, "text/html; charset=utf-8", PAGE_RULES)
            elif path == "/api/info":
                self._json(200, engine.info())
            else:
                self._json(404, {"error": "Нет такой страницы."})

        def _body(self):
            """Тело обращения. None, если длина не указана верно или слишком велика: тогда соединение закрывается."""
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= MAX_READ:
                self.close_connection = True
                return None
            return self.rfile.read(n) if n else b""

        def do_POST(self):
            body = self._body()                    # прочитать до ответа, иначе остаток примут за следующее обращение
            if not self._local():
                return
            if self.path != "/api/search":
                return self._json(404, {"error": "Нет такой страницы."})
            if not (self.headers.get("Content-Type") or "").lower().startswith("application/json"):
                return self._json(415, {"error": "Запрос принимается только от страницы поиска."})
            if not body or len(body) > MAX_BODY:
                return self._json(400, {"error": "Запрос пустой или слишком длинный."})
            try:
                data = json.loads(body.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError
                result = engine.search(str(data.get("q") or ""), str(data.get("variant") or "lemma"), data.get("k") or 10,
                                       str(data.get("how") or "wsum"), data.get("alpha"))
            except (ValueError, TypeError):
                return self._json(400, {"error": "Запрос не прочитан."})
            except Exception as e:                # показать причину на странице; программа продолжает работать
                return self._json(500, {"error": f"Ошибка программы: {type(e).__name__}: {e}"})
            self._json(400 if "error" in result else 200, result)

    return Handler


def resolve_paths(docs=None, index=None, collection=False):
    """Файл документов и папка индекса: пробная выборка, вся коллекция (collection) или заданные пути."""
    from build_index import default_work
    work = os.path.dirname(default_work())                                   # …/search-work
    if collection:
        docs = docs or os.path.join(os.path.dirname(work), "collection", "docs.jsonl")
        index = index or os.path.join(work, "collection", "index")
    else:
        docs = docs or os.path.join(default_work(), "docs.jsonl")
        index = index or os.path.join(os.path.dirname(os.path.abspath(docs)), "index")
    if not os.path.exists(docs):
        raise FileNotFoundError(f"Нет файла документов {docs}")
    if not os.path.exists(os.path.join(index, "docs.tsv")):
        raise FileNotFoundError(f"Нет индекса в папке {index}. Сначала: py build_index.py --docs {docs} --out {index}")
    return docs, index


def read_page():
    with open(os.path.join(HERE, "screen.html"), "rb") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser(description="Экран поиска: страница в браузере на этом компьютере")
    ap.add_argument("--docs", default=None, help="файл документов (JSONL)")
    ap.add_argument("--index", default=None, help="папка индекса")
    ap.add_argument("--collection", action="store_true", help="вся коллекция: collection/docs.jsonl и search-work/collection/index")
    ap.add_argument("--sem", choices=("e5", "bge"), default=None, help="семантический поиск этой моделью и объединение списков")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--k1", type=float, default=None)
    ap.add_argument("--b", type=float, default=None)
    ap.add_argument("--no-browser", action="store_true", help="не открывать страницу в браузере")
    args = ap.parse_args()
    try:
        import numpy  # noqa: F401
    except ImportError:
        sys.exit("Не установлена библиотека numpy. Команда: py -m pip install numpy")
    try:
        docs, index = resolve_paths(args.docs, args.index, args.collection)
    except FileNotFoundError as e:
        sys.exit(str(e))
    page = read_page()
    t0 = time.time()
    try:
        engine = Engine(index, docs, args.sem, args.k1, args.b, say=lambda s: print(s, flush=True))
    except ImportError:
        sys.exit("Не установлена библиотека. Команда: py -m pip install sentence-transformers")
    except (FileNotFoundError, KeyError, RuntimeError) as e:
        sys.exit(str(e))
    try:
        server = Server(("127.0.0.1", args.port), make_handler(engine, page, args.port))
    except OSError:
        sys.exit(f"Адрес 127.0.0.1:{args.port} занят: возможно, экран поиска уже запущен в другом окне. "
                 f"Закройте его или добавьте --port {args.port + 1}")
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Готово за {time.time() - t0:.0f} с. Документов: {engine.ix.n_docs}; семантическая модель: "
          + (engine.info()["model"] or "не подключена (параметр --sem e5 или --sem bge)"))
    print(f"\nСтраница поиска: {url}\nОна работает, пока открыто это окно. Остановить: Ctrl+C.", flush=True)
    if not args.no_browser:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
