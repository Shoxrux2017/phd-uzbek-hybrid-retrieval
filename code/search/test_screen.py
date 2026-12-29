# -*- coding: utf-8 -*-
"""Проверка экрана поиска (screen.py): python test_screen.py [--sem e5|bge] [--collection | --docs ФАЙЛ --index ПАПКА]
Без параметров берётся пробная выборка и только лексический поиск (модель не загружается, несколько секунд).
С параметром --sem модель загружается, как при обычном запуске экрана (около минуты).

Экран запускается на свободном адресе этого компьютера, и проверка обращается к нему так же, как страница.
1. Страница отдаётся, в ней нет ссылок наружу, браузеру запрещено что-либо загружать с других адресов.
2. Списки на экране те же, что считает search.py (search.collect): те же документы на тех же местах, те же оценки;
   вклады слов в сумме дают оценку.
3. Тексты: куски, из которых страница собирает текст, вместе дают текст документа без изменений; подчёркнуты
   ровно те слова, термин которых есть в запросе, и их столько, сколько раз термины запроса есть в документе.
4. Запрос кириллицей и тот же запрос латиницей дают один список (вариант «словоформы»).
5. С моделью: семантический список и оба объединения (сумма оценок с разным весом α и по местам) те же, что у
   search.py; места документа в исходных списках верны; запрос кириллицей модель получает в латинице.
6. Неверные обращения получают понятный отказ; обращение под чужим именем сайта не принимается.
7. Экран слушает только адрес 127.0.0.1 и ничего не пишет в окно при запросах.
Запросы для проверки составляются из заголовков случайных документов; запросы эксперимента не используются.
"""
import argparse
import contextlib
import http.client
import io
import json
import os
import random
import re
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

SEED = 20261223
N_QUERIES = 12


def check(name, ok, details=""):
    print(f"   {'верно' if ok else 'ОШИБКА'}: {name}" + (f" ({details})" if details and not ok else ""))
    return 0 if ok else 1


class Client:
    def __init__(self, port):
        self.port = port

    def call(self, method, path, body=None, headers=None):
        """(код ответа, заголовки, тело) — напрямую, без посредников."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=600)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            r = conn.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            conn.close()

    def search(self, q, variant="lemma", k=10, how=None, alpha=None):
        """how и alpha: способ объединения и вес; None — страница их не указала."""
        ask = {"q": q, "variant": variant, "k": k}
        ask.update({name: x for name, x in (("how", how), ("alpha", alpha)) if x is not None})
        body = json.dumps(ask).encode("utf-8")
        code, _, data = self.call("POST", "/api/search", body, {"Content-Type": "application/json"})
        return code, json.loads(data)


def trial_queries(engine, rng):
    """Запросы из заголовков случайных документов: первые три слова заголовка."""
    from words import split_words
    out, rows = [], list(range(engine.ix.n_docs))
    rng.shuffle(rows)
    for i in rows:
        w = split_words(engine.ix.titles[i])
        if len(w) >= 3 and all(len(x) > 2 for x in w[:3]):
            out.append(" ".join(w[:3]))
        if len(out) == N_QUERIES:
            break
    return out


def test_page(client):
    print("1. Страница")
    code, head, body = client.call("GET", "/")
    text = body.decode("utf-8")
    bad = check("страница отдаётся", code == 200 and "<title>Поиск по коллекции</title>" in text, str(code))
    outside = re.findall(r"""(?:src|href|action)\s*=|url\(|@import|https?://|//[a-z]""", text, re.I)
    bad += check("в странице нет ссылок и загрузок с других адресов", not outside, str(outside[:5]))
    rules = head.get("Content-Security-Policy", "")
    bad += check("браузеру запрещены обращения к другим адресам", "default-src 'none'" in rules and "connect-src 'self'" in rules, rules)
    bad += check("страница не сохраняется в памяти браузера", head.get("Cache-Control") == "no-store")
    code, _, data = client.call("GET", "/api/info")
    return bad + check("сведения о коллекции отдаются", code == 200 and json.loads(data)["docs"] > 0, str(code))


def test_lists(client, engine, queries):
    print("2. Списки на экране и в search.py")
    from search import collect
    bad_order = bad_score = bad_sum = bad_total = n = 0
    for q in queries:
        for v in engine.lexical.VARIANTS:
            code, got = client.search(q, v, 10)
            want = collect(engine.ix, engine.cards, q, (v,), engine.k1, engine.b)["lex"][v]
            n += 1
            if code != 200 or [x["id"] for x in got["lex"]] != [d for d, _ in want[:10]]:
                bad_order += 1
                continue
            bad_score += any(abs(x["score"] - s) > 1e-4 for x, (_, s) in zip(got["lex"], want))
            bad_sum += any(abs(sum(p["value"] for p in x["parts"]) - x["score"]) > 1e-3 for x in got["lex"])
            bad_total += got["lex_total"] < len(want) or [x["place"] for x in got["lex"]] != list(range(1, len(got["lex"]) + 1))
    bad = check(f"те же документы на тех же местах ({n} списков: {len(queries)} запросов, 4 варианта)", bad_order == 0, f"не совпало {bad_order}")
    bad += check("те же оценки", bad_score == 0, f"не совпало {bad_score}")
    bad += check("вклады слов в сумме дают оценку", bad_sum == 0, f"не совпало {bad_sum}")
    bad += check("места идут подряд, число найденных не меньше длины списка", bad_total == 0, f"не совпало {bad_total}")
    code5, got5 = client.search(queries[0], "u", 5)
    code100, got100 = client.search(queries[0], "u", 100)
    bad += check("число документов на экране меняется (5 и 100)", code5 == 200 and len(got5["lex"]) <= 5 and code100 == 200
                 and [x["id"] for x in got100["lex"][:5]] == [x["id"] for x in got5["lex"]], f"{len(got5.get('lex', []))}")
    return bad


def test_texts(client, engine, queries):
    print("3. Тексты и подчёркнутые слова")
    from words import WORD_RE, clean, lower_key
    bad_text = bad_marks = bad_count = docs = marks = 0
    for q in queries:
        for v in ("u0", "lemma"):
            _, got = client.search(q, v, 10)
            terms = {t["term"] for t in got["terms"]}
            for x in got["lex"]:
                d, src = got["docs"][x["id"]], engine._doc(x["id"])
                docs += 1
                for field in ("title", "text"):
                    bad_text += "".join(s for s, _ in d[field]) != clean(src.get(field) or "")
                    for s, hit in d[field]:
                        if hit:
                            marks += 1
                            bad_marks += not (WORD_RE.fullmatch(s) and engine.cards.term(lower_key(s), v) in terms)
                        else:
                            bad_marks += any(engine.cards.term(lower_key(w), v) in terms for w in WORD_RE.findall(s))
                found = sum(hit for field in ("title", "text") for _, hit in d[field])
                want = sum(f for _, _, _, f, _ in engine.ix.explain(v, sorted(terms), x["id"], engine.k1, engine.b))
                bad_count += found != want
    bad = check(f"текст на экране тот же, что в файле ({docs} документов)", bad_text == 0, f"не совпало {bad_text}")
    bad += check(f"подчёркнуты слова запроса и только они ({marks} слов)", bad_marks == 0 and marks > 0, f"ошибок {bad_marks}")
    bad += check("подчёркнутых слов столько, сколько раз термины запроса есть в документе", bad_count == 0, f"не совпало {bad_count}")
    return bad


def test_scripts(client, engine):
    print("4. Запрос кириллицей и латиницей")
    from words import lower_key, split_words
    import semantic
    done = same = 0
    for i in range(engine.ix.n_docs):
        w = split_words(engine.ix.titles[i])[:3]
        if len(w) == 3 and all(semantic.has_cyr(x) for x in w):
            cyr = " ".join(w)
            lat = " ".join(engine.cards.card(lower_key(x))["u"] for x in w)
            if engine.lexical.query_terms(lat, engine.cards, "u") != engine.lexical.query_terms(cyr, engine.cards, "u"):
                continue                                 # редкое слово, которое в латинице делится на слова иначе
            a, b = client.search(cyr, "u", 20)[1], client.search(lat, "u", 20)[1]
            done += 1
            same += [x["id"] for x in a["lex"]] == [x["id"] for x in b["lex"]] and bool(a["lex"])
            if done == 5:
                break
    if not done:
        code, a = client.search("ахборот хизмати", "u", 20)
        _, b = client.search("axborot xizmati", "u", 20)
        return check("в выборке нет кириллических заголовков; запрос «ахборот хизмати» = «axborot xizmati»",
                     code == 200 and [x["id"] for x in a["lex"]] == [x["id"] for x in b["lex"]])
    return check(f"один список для обеих письменностей ({done} запросов из кириллических заголовков)", same == done, f"совпало {same}")


def test_semantic(client, engine, queries):
    print(f"5. Семантический список и объединение ({engine.info()['model']})")
    from search import collect
    import semantic
    bad_sem = bad_places = bad_seen = bad_parts = 0
    ways = (("wsum", None), ("wsum", 0.1), ("wsum", 0.85), ("rrf", None))
    bad_hyb = dict.fromkeys(ways, 0)
    for q in queries:
        vector = engine.model.encode_query(q, engine.cards)
        for how, alpha in ways:
            code, got = client.search(q, "lemma", 10, None if (how, alpha) == ways[0] else how, alpha)
            want = collect(engine.ix, engine.cards, q, ("lemma",), engine.k1, engine.b, engine.sem, vector, alpha=alpha)
            if code != 200:
                bad_sem += 1
                continue
            bad_sem += [x["id"] for x in got["sem"]] != [d for d, _ in want["sem"][:10]]
            fused = want[how]["lemma"]
            bad_hyb[how, alpha] += ([x["id"] for x in got["hyb"]] != [e["id"] for e in fused[:10]] or got["how"] != how
                                    or any(abs(x["score"] - e["score"]) > 1e-5 for x, e in zip(got["hyb"], fused))
                                    or got["distinct"] != len(fused))
            if how == "wsum":                        # «из чего оценка»: показанные числа дают показанную сумму
                a = got["alpha"]
                bad_parts += any(abs(a * x["lex"] + (1 - a) * x["sem"] - x["score"]) > 2e-4 for x in got["hyb"])
            place = {e["id"]: e["places"] for e in fused}
            for d, info in got["docs"].items():
                bad_places += (info["lex_place"], info["sem_place"]) != (place[d]["lex"], place[d]["sem"])
            bad_seen += got["seen"] is not None and got["seen"] != semantic.query_text(q, engine.cards)
    bad = check(f"семантический список тот же ({len(queries)} запросов)", bad_sem == 0, f"не совпало {bad_sem}")
    for (how, alpha), n in bad_hyb.items():
        title = "по местам" if how == "rrf" else f"сумма оценок, α = {alpha}" if alpha is not None else f"сумма оценок, α по умолчанию {engine.fusion.ALPHA}"
        bad += check(f"объединённый список и оценки те же ({title})", n == 0, f"не совпало {n}")
    bad += check("две показанные оценки с весами дают показанную сумму", bad_parts == 0, f"не совпало {bad_parts}")
    bad += check("места документов в исходных списках верны", bad_places == 0, f"не совпало {bad_places}")
    _, cyr = client.search("ахборот хизмати", "lemma", 5)
    bad += check("запрос кириллицей модель получает в латинице", bad_seen == 0 and cyr.get("seen") == "axborot xizmati", str(cyr.get("seen")))
    _, lat = client.search("axborot xizmati", "lemma", 5)
    return bad + check("запрос латиницей модель получает как написано", lat.get("seen") is None, str(lat.get("seen")))


def test_refusals(client):
    print("6. Неверные обращения")
    code, got = client.search("  ...  ")
    bad = check("запрос без слов: отказ с объяснением", code == 400 and "нет слов" in got.get("error", ""), str(code))
    code, got = client.search("maktab", "xyz")
    bad += check("неизвестный способ сравнения слов: отказ", code == 400 and "error" in got, str(code))
    code, got = client.search("maktab", how="sum")
    bad += check("неизвестный способ объединения: отказ", code == 400 and "объединения" in got.get("error", ""), str(code))
    codes = [client.search("maktab", alpha=x)[0] for x in (1.5, -0.1, "много", float("nan"))]
    bad += check("вес α не от 0 до 1: отказ", codes == [400] * 4, str(codes))
    body = json.dumps({"q": "maktab"}).encode()
    code, _, _ = client.call("POST", "/api/search", body, {"Content-Type": "text/plain"})
    bad += check("обращение не от страницы поиска: отказ", code == 415, str(code))
    code, _, _ = client.call("POST", "/api/search", body, {"Content-Type": "application/json", "Host": "example.com"})
    bad += check("обращение под чужим именем сайта: отказ", code == 403, str(code))
    code, _, _ = client.call("GET", "/", headers={"Host": "example.com"})
    bad += check("страница под чужим именем сайта: отказ", code == 403, str(code))
    code, _, _ = client.call("POST", "/api/search", b"{" + b" " * 30000 + b"}", {"Content-Type": "application/json"})
    bad += check("слишком длинный запрос: отказ", code == 400, str(code))
    try:
        code = client.call("POST", "/api/search", b"x" * (3 << 20), {"Content-Type": "application/json"})[0]
    except OSError:                                  # экран закрыл соединение, не дочитав: тоже отказ
        code = 400
    bad += check("очень длинное обращение экран не читает", code == 400, str(code))
    code, _, _ = client.call("POST", "/api/search", b"[1, 2]", {"Content-Type": "application/json"})
    bad += check("непонятное содержимое: отказ", code == 400, str(code))
    code, _, _ = client.call("GET", "/docs.jsonl")
    bad += check("файлы компьютера через экран не отдаются", code == 404, str(code))
    code, got = client.search("maktab")
    return bad + check("после отказов экран работает", code == 200 and "lex" in got, str(code))


def main():
    ap = argparse.ArgumentParser(description="Проверка экрана поиска")
    ap.add_argument("--docs", default=None)
    ap.add_argument("--index", default=None)
    ap.add_argument("--collection", action="store_true")
    ap.add_argument("--sem", choices=("e5", "bge"), default=None)
    args = ap.parse_args()
    import screen
    try:
        docs, index = screen.resolve_paths(args.docs, args.index, args.collection)
        engine = screen.Engine(index, docs, args.sem, say=lambda s: print(s, flush=True))
    except (FileNotFoundError, KeyError, RuntimeError) as e:
        sys.exit(str(e))
    server = screen.Server(("127.0.0.1", 0), None)
    port = server.server_address[1]
    server.RequestHandlerClass = screen.make_handler(engine, screen.read_page(), port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = Client(port)
    queries = trial_queries(engine, random.Random(SEED))
    print(f"Документов: {engine.ix.n_docs}; пробных запросов из заголовков: {len(queries)}")
    quiet_out, quiet_err = io.StringIO(), io.StringIO()
    bad = 0
    try:
        bad += test_page(client)
        with contextlib.redirect_stderr(quiet_err):          # сюда попало бы всё, что экран пишет при запросах
            real_out = sys.stdout
            bad += test_lists(client, engine, queries)
            bad += test_texts(client, engine, queries[:6])
            bad += test_scripts(client, engine)
            if args.sem:
                bad += test_semantic(client, engine, queries[:6])
            bad += test_refusals(client)
            sys.stdout = quiet_out
            try:
                client.search(queries[0])
                client.call("GET", "/")
            finally:
                sys.stdout = real_out
        print("7. Адрес и записи")
        bad += check("экран слушает только адрес 127.0.0.1", server.server_address[0] == "127.0.0.1", str(server.server_address))
        bad += check("при запросах в окно ничего не пишется", quiet_out.getvalue() == "" and quiet_err.getvalue() == "",
                     repr((quiet_out.getvalue() + quiet_err.getvalue())[:200]))
    finally:
        server.shutdown()
        server.server_close()
    print(f"\nОшибок: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
