# -*- coding: utf-8 -*-
"""Алгоритм нормализации узбекских слов для поиска. Пробная версия (задача 3, D-030).

Слово на входе → одна форма письменности → основа и лемма, проверенные по словарю.

Шаги:
  1. Письменность: кириллица, новая латиница и любые знаки апострофа приводятся к одной записи.
  2. Если слово целиком есть в словаре, аффиксы не отрезаются.
  3. Иначе аффиксы отрезаются по правилам, и каждый остаток проверяется по словарю.
  4. Если остатка в словаре нет, пробуются чередования: g → k, g‘ → q, выпавший гласный,
     удвоенный согласный.
  5. Если ничего не нашлось, возвращается осторожный вариант с пометкой «неизвестное».
Если разборов несколько, возвращается самый «дешёвый», остальные — в списке вариантов.

Правила записи лемм: ANNOTATION_GUIDE.md. Словарь: data/lexicon.tsv (build_lexicon.py).

Использование:
    from normalize import normalize
    normalize("қишлоғимиздагилар")  ->  {"lemma": "qishloq", "stem": "qishlog‘", "known": True, ...}
"""
import functools
import math
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
APOSTROPHES = "‘’ʻʼ'`´ʹˈ′‛ʽ"
_AP_RE = re.compile("[" + re.escape(APOSTROPHES) + "]")

# ======================================================================================
# 1. Письменность
# ======================================================================================
_CYR = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y",
        "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
        "ф": "f", "х": "x", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "'", "ь": "", "ы": "i", "э": "e", "ю": "yu",
        "я": "ya", "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h"}
_CYR_VOWELS = set("аеёиоуэюяўы")
_NEW_LATIN = {"ö": "o'", "õ": "o'", "ó": "o'", "ğ": "g'", "ǵ": "g'", "ş": "sh", "ç": "ch", "ñ": "ng"}


def to_latin(word, new_latin=True):
    """Слово строчными буквами в действующей латинице; все апострофы записаны знаком '.
    new_latin=False: буквы ö, ğ, ş, ç остаются как есть (иностранное имя, а не слово в новом алфавите)."""
    w = unicodedata.normalize("NFC", word).strip().strip("_").casefold()
    w = _AP_RE.sub("'", w)
    out, prev = [], ""
    for i, ch in enumerate(w):
        if ch == "е":
            out.append("ye" if prev == "" or prev in _CYR_VOWELS or prev in "ъь" or not ("Ѐ" <= prev <= "ӿ") else "e")
        elif ch == "ц":
            out.append("ts" if prev in _CYR_VOWELS and i + 1 < len(w) else "s")
        elif ch == "ъ" and prev == "ў":
            pass                                   # мўъжиза → mo'jiza
        elif ch == "ҳ" and prev == "с":
            out.append("'h")                       # асҳоб → as'hob: иначе читалось бы «sh»
        elif ch in _CYR:
            out.append(_CYR[ch])
        elif new_latin and ch in _NEW_LATIN:
            out.append(_NEW_LATIN[ch])
        else:
            out.append(ch)
        prev = ch
    w = "".join(out)
    w = re.sub(r"'+", "'", w).lstrip("'")
    if w.endswith("'") and not w.endswith(("o'", "g'")):
        w = w[:-1]                                 # закрывающая кавычка, а не буква
    return w


def display(key):
    """Запись для показа: o‘ и g‘ с знаком ‘ (U+2018), остальные апострофы ’ (U+2019)."""
    key = re.sub(r"(?<=[og])'", "‘", key)
    return key.replace("'", "’")


def script_of(word):
    cyr = sum("Ѐ" <= ch <= "ӿ" for ch in word)
    lat = sum(ch.isalpha() and ch < "ɐ" for ch in word)
    return "кириллица" if cyr and not lat else "латиница" if lat and not cyr else "смешанная" if cyr and lat else "другое"


# ======================================================================================
# 2. Словарь
# ======================================================================================
def _load_lexicon():
    lex = {}
    path = os.path.join(HERE, "data", "lexicon.tsv")
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            w, pos = line.rstrip("\n").split("\t")
            lex[w] = frozenset(pos.split(","))
    return lex


LEX = _load_lexicon()


PRIORS_DIR = os.environ.get("NORMALIZE_PRIORS_DIR") or os.path.join(HERE, "data")


def _load_priors(folder):
    cnt, memo = {}, {}
    path = os.path.join(folder, "lemma_counts.tsv")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if not line.startswith("#") and line.strip():
                w, c, n = line.rstrip("\n").split("\t")
                cnt[(w, c)] = int(n)
    path = os.path.join(folder, "form_lemma.tsv")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if not line.startswith("#") and line.strip():
                form, lem, c, n, total = line.rstrip("\n").split("\t")
                memo[form] = (lem, c, int(n))
    return cnt, memo


LEMMA_COUNT, FORM_LEMMA = _load_priors(PRIORS_DIR)


def set_priors(folder):
    """Заменяет справочники частот (нужно только при разработке, для проверки на отложенных данных)."""
    global LEMMA_COUNT, FORM_LEMMA
    LEMMA_COUNT, FORM_LEMMA = _load_priors(folder)
    analyses.cache_clear()


def bonus(lemma, cls):
    """Чем чаще слово встречалось как лемма в открытых данных, тем дешевле разбор с ним (не больше 1.0)."""
    n = LEMMA_COUNT.get((lemma, cls), 0)
    return 0.0 if n == 0 else min(1.0, 0.4 + 0.2 * math.log2(n))


WHOLE_COST = 0.9      # цена «слово целиком есть в словаре» для слова со строчной буквы
WHOLE_COST_CAP = 0.3  # то же для слова с заглавной буквы (скорее всего, имя)
# Правило для понудительного залога (ANNOTATION_GUIDE.md, версия 1.1, решение автора 21.12.2026):
# "strip" — снимать, если без аффикса остаётся глагол (как в UzUDT); "keep" — оставлять (версия 1.0).
VOICE_MODE = "strip"
NOMINAL = frozenset(("N", "A", "ADV", "NUM", "F", "PRON"))


def is_vowel_final(s):
    return bool(s) and (s[-1] in "aeiou" or s.endswith("o'"))


def is_nominal(s):
    return s in LEX and bool(LEX[s] & NOMINAL)


def is_verb(s):
    return s in LEX and "V" in LEX[s]


# Местоимения и их неправильные формы: форма → лемма
def _closed_forms():
    m = {}
    for base in ("men", "sen"):
        for suf in ("ing", "i", "ga", "da", "dan", "dek", "day", "dagi", "iki", "siz"):
            m[base + suf] = base
    for base in ("u", "bu", "shu", "o'sha"):
        for suf in ("ni", "ning", "nga", "nda", "ndan", "nday", "ndek", "ndagi", "niki", "nisi", "ndoq",
                    "lar", "larni", "larning", "larga", "larda", "lardan", "lardek", "larday", "lardagi", "larniki"):
            m[base + suf] = base
    return m


CLOSED = _closed_forms()
PRONOUNS = ("men", "sen", "u", "biz", "siz", "bu", "shu", "o'sha", "o'z", "kim", "nima", "hamma", "barcha", "har",
            "qaysi", "hech", "kimdir", "nimadir", "allakim", "allanima", "ana", "mana", "ba'zi", "boshqa", "ushbu", "mazkur")

# ======================================================================================
# 3. Именная цепочка аффиксов:  ОСНОВА (lar) (принадлежность) (падеж) ((gi|ki) …)* (связка) (частицы)
# ======================================================================================
PARTICLES = ("mi", "chi", "ku", "da", "u", "yu", "oq", "yoq", "gina", "kina", "qina", "a", "ya")
COPULA = ("dir", "man", "san", "miz", "siz", "dirlar")
CASES = ("ning", "ni", "ga", "ka", "qa", "da", "dan", "dek", "day", "gacha", "kacha", "qacha")
POSS_C = ("imiz", "ingiz", "im", "ing", "i")        # после согласного
POSS_V = ("miz", "ngiz", "m", "ng", "si", "yi")     # после гласного
COST = {"part": 2.0, "cop": 2.5, "case": 1.0, "poss": 1.0, "plur": 1.0, "gi": 1.0}


def _case_ok(rem, suf):
    if suf in ("ka", "kacha"):
        return rem.endswith("k")
    if suf in ("qa", "qacha"):
        return rem.endswith("q")
    return True


def _strip_core(w, cost, sufs, depth):
    """(лексема)(lar)(принадл.)(падеж) с возможным повтором после -gi / -ki."""
    out = [(w, cost, sufs)]
    # падеж
    stage1 = [(w, cost, sufs)]
    for c in CASES:
        if w.endswith(c) and len(w) > len(c) + 1 and _case_ok(w[:-len(c)], c):
            stage1.append((w[:-len(c)], cost + COST["case"], sufs + (c,)))
    if w.endswith("icha") and len(w) > 6 and not sufs and not is_nominal(w[:-3]):
        stage1.append((w[:-3], cost + COST["case"] + 0.5, sufs + ("cha",)))      # qilinishicha → qilinishi → qil; yangicha не трогаем
    # принадлежность
    stage2 = list(stage1)
    for r, k, s in stage1:
        for p in POSS_C:
            if r.endswith(p) and len(r) > len(p) + 1 and not is_vowel_final(r[:-len(p)]):
                stage2.append((r[:-len(p)], k + COST["poss"], s + (p,)))
        for p in POSS_V:
            if r.endswith(p) and len(r) > len(p) + 1 and is_vowel_final(r[:-len(p)]):
                stage2.append((r[:-len(p)], k + COST["poss"], s + (p,)))
    for r, k, s in list(stage2):
        if s and s[-1] == "si" and r.endswith("i") and len(r) > 3 and not is_vowel_final(r[:-1]):
            stage2.append((r[:-1], k + 0.3, s[:-1] + ("i",)))     # singlisi → singl- (+ i + si)
    # множественное число
    stage3 = list(stage2)
    for r, k, s in stage2:
        if r.endswith("lar") and len(r) > 4:
            stage3.append((r[:-3], k + COST["plur"], s + ("lar",)))
    out = stage3
    # -dagi, -niki, -gi: после них цепочка повторяется
    if depth < 2:
        more = []
        for r, k, s in stage3:
            if (r.endswith("dagi") or r.endswith("niki")) and len(r) > 5:
                more += _strip_core(r[:-2], k + COST["gi"], s + (r[-2:],), depth + 1)
        out = out + more
    return out


@functools.lru_cache(maxsize=200000)
def nominal_remainders(w):
    """Все способы снять именные аффиксы: список (остаток, цена, аффиксы справа налево)."""
    start = [(w, 0.0, ())]
    for p in PARTICLES:                                   # одна частица
        hy = "-" + p
        if w.endswith(hy) and len(w) > len(hy) + 1:
            start.append((w[:-len(hy)], 0.5, (hy,)))
        elif p not in ("a", "ya") and w.endswith(p) and len(w) > len(p) + 2:
            start.append((w[:-len(p)], COST["part"], (p,)))
    stage = list(start)
    for r, k, s in start:                                 # связка, личные показатели сказуемого
        for c in COPULA:
            if r.endswith(c) and len(r) > len(c) + 2:
                stage.append((r[:-len(c)], k + COST["cop"], s + (c,)))
    res = {}
    for r, k, s in stage:
        for rr, kk, ss in _strip_core(r, k, s, 0):
            if rr not in res or kk < res[rr][0]:
                res[rr] = (kk, ss)
    return [(r, k, s) for r, (k, s) in res.items()]


def _repairs(rem, last_suffix):
    """Чередования основы перед аффиксом: возможные словарные формы остатка."""
    out = []
    vowel_suffix = last_suffix in POSS_C
    if vowel_suffix:
        if rem.endswith("g'"):
            out.append(rem[:-2] + "q")                    # qishlog'i → qishloq
        elif rem.endswith("g"):
            out.append(rem[:-1] + "k")                    # yuragi → yurak
        if len(rem) >= 3 and rem[-1] == rem[-2]:
            out.append(rem[:-1])                          # haqqi → haq, hissi → his (гласный между одинаковыми согласными не выпадает)
        elif len(rem) >= 3 and rem[-1] not in "aeiou'" and rem[-2] not in "aeiou":
            head, tail = (rem[:-2], rem[-2:]) if rem.endswith("g'") else (rem[:-1], rem[-1])
            for v in ("i", "u", "a"):
                out.append(head + v + tail)               # burni → burun, shahri → shahar, o'g'li → o'g'il
    if last_suffix in ("qa", "qacha") and rem.endswith("q"):
        out.append(rem[:-1] + "g'")                       # toqqa → tog'
    if last_suffix in ("ka", "kacha") and rem.endswith("k"):
        out.append(rem[:-1] + "g")
    return out


# Слова арабского происхождения, у которых перед -i, -im, -ing удваивается согласный: haq — haqqi, his — hissi
GEMINATE_STEMS = frozenset(("haq", "his", "sir", "had", "tib", "zid", "xat", "hal", "rad", "qad", "shak", "zim", "dur"))

NUM_SUFFIXES = ("tadan", "tacha", "ta", "lab", "inchi", "nchi", "ovlon", "ov", "ala")

# ======================================================================================
# 4. Глагольные окончания
# ======================================================================================
_PERS1 = ("", "man", "san", "miz", "siz", "lar")           # после -gan, -moqda, -ar, -mas, -yap(ti)
_PERS2 = ("m", "ng", "", "k", "ngiz", "lar")               # после -di, -sa


def _verb_endings():
    e = {}                                                 # окончание → (условие, цена); условие: C, V или *

    def add(s, env, cost=1.0):
        if s not in e or cost < e[s][1]:
            e[s] = (env, cost)

    for p in _PERS2:
        add("di" + p, "*", 1.0 if p != "" else 0.8)
        add("sa" + p, "*", 1.2)
        add("gandi" + p, "*"); add("kandi" + p, "k"); add("qandi" + p, "q")
        add("ardi" + p, "C", 1.2); add("rdi" + p, "V", 1.2); add("masdi" + p, "*", 1.2)
    for g, env in (("gan", "*"), ("kan", "k"), ("qan", "q")):
        for p in _PERS1:
            add(g + p, env, 0.8 if p == "" else 1.2)
        add(g + "lik", env, 1.0)
        add(g + "lig", env, 1.0)                           # bo'lganligi
        add(g + "cha", env, 1.5)
    for p in ("man", "san", "di", "miz", "siz", "dilar"):
        add("a" + p, "C", 1.0); add("y" + p, "V", 1.0)
    for p in ("man", "san", "ti", "miz", "siz", "tilar"):
        add("yap" + p, "*", 1.0); add("ayap" + p, "C", 1.0)
    for p in _PERS1:
        add("moqda" + p, "*", 1.0)
        add("moqchi" + p, "*", 1.0)
        add("ar" + p, "C", 1.6 if p == "" else 1.3); add("r" + p, "V", 2.2 if p == "" else 1.5)
        add("mas" + p, "*", 1.3)
    for p in ("", "di", "man", "san", "miz", "siz", "dilar", "ti"):
        add("ib" + p, "C", 1.0 if p else 0.9); add("b" + p, "V", 1.0 if p else 1.3)
    for s, env, c in (
        ("moq", "*", 0.8), ("ish", "C", 0.5), ("sh", "V", 1.2), ("uv", "C", 2.5),
        ("ayotgan", "C", 0.8), ("yotgan", "V", 0.8), ("adigan", "C", 0.8), ("ydigan", "V", 0.8),
        ("gach", "*", 1.0), ("kach", "k", 1.0), ("qach", "q", 1.0),
        ("guncha", "*", 1.0), ("kuncha", "k", 1.0), ("quncha", "q", 1.0),
        ("gani", "*", 1.5), ("kani", "k", 1.5), ("qani", "q", 1.5),
        ("gudek", "*", 1.2), ("masdan", "*", 1.0), ("may", "*", 1.2), ("maslik", "*", 1.0), ("maslig", "*", 1.0),
        ("ing", "C", 1.8), ("ingiz", "C", 1.5), ("inglar", "C", 1.3), ("ng", "V", 2.5), ("ngiz", "V", 2.0), ("nglar", "V", 1.5),
        ("sin", "*", 1.3), ("sinlar", "*", 1.2), ("ay", "C", 2.0), ("ayin", "C", 1.5), ("aylik", "C", 1.2),
        ("y", "V", 3.0), ("yin", "V", 1.8), ("ylik", "V", 1.5), ("gin", "*", 1.8), ("kin", "k", 1.8), ("qin", "q", 1.8),
        ("a", "C", 3.0), ("gay", "*", 2.0), ("ajak", "C", 1.5), ("yajak", "V", 1.5),
        ("gandek", "*", 1.2), ("gunga", "*", 2.0), ("uvchi", "C", 2.5), ("ovchi", "C", 2.5),
        ("ayotgandi", "C", 1.0), ("yotgandi", "V", 1.0), ("gaylar", "*", 1.5), ("ayotir", "C", 1.5), ("yotir", "V", 1.5),
        ("ayotib", "C", 1.3), ("yotib", "V", 1.3), ("arkan", "C", 1.5), ("rkan", "V", 1.5), ("gancha", "*", 1.5),
    ):
        add(s, env, c)
    return e


VERB_ENDINGS = _verb_endings()
# После этих окончаний возможны именные аффиксы (причастия, имена действия)
NOMINALIZING = frozenset(("gan", "kan", "qan", "ayotgan", "yotgan", "adigan", "ydigan", "ish", "sh", "moq", "ar", "r", "mas",
                          "maslik", "ganlik", "kanlik", "qanlik", "maslig", "ganlig", "kanlig", "qanlig", "uv", "uvchi", "ovchi"))
CAUSATIVE = ("tir", "dir", "giz", "g'iz", "kiz", "qiz", "kaz", "qaz", "g'az", "sat", "ir", "ar", "iz", "t")
# Глаголы, у которых -il, -in, -ish, -l, -n, -sh не залог, а часть слова
KEEP_VOICE = frozenset()


def _verb_env_ok(stem, env):
    if env == "*":
        return True
    if env == "C":
        return not is_vowel_final(stem)
    if env == "V":
        return is_vowel_final(stem)
    return stem.endswith(env)                               # "k" или "q"


def _verb_lemmas(stem):
    """Глагольная основа → список (лемма, добавка к цене). Страдательный и взаимный залог снимаются;
    понудительный — по VOICE_MODE."""
    out = []
    variants = [stem]
    if stem.endswith("k"):
        variants.append(stem[:-1] + "g")                    # tekkan → teg
    if stem.endswith("q"):
        variants.append(stem[:-1] + "g'")                   # tuqqan → tug'
    for st in variants:
        extra = 0.0 if st == stem else 0.3
        if is_verb(st) and st.endswith("ol") and len(st) > 4 and is_verb(st[:-2]):
            out.append((_reduce_voice(st[:-2]), extra + 0.2))          # kelol-, yozol-: «мочь», а не отдельный глагол
        elif is_verb(st):
            out.append((_reduce_voice(st), extra))
        else:
            base = _strip_voice(st)                         # основа с залогом, которой нет в словаре
            if base:
                out.append((_reduce_voice(base), extra + 0.4))
                continue
            c = _causative_base(st)
            if c:
                out.append((_reduce_voice(c) if VOICE_MODE == "strip" else st, extra + 0.8))
            elif len(st) >= 6 and is_nominal(DENOMINAL.sub("", st)):
                out.append((st, extra + 1.6))               # haybatlan, g'azablan: глагола в словаре нет, но есть имя haybat, g'azab
    return out


DENOMINAL = re.compile(r"(lan|lash|lashtir|la)$")
# Глаголы, у которых конечное -t, -ir, -ar и т. п. не понудительный залог или у короткого глагола другой смысл
# (ANNOTATION_GUIDE.md, решение автора 1): o'tir «сидеть» не от o't «пройти», chaqir «звать» не от chaq «жалить».
KEEP_CAUSATIVE = frozenset(("yet", "kuzat", "tuzat", "yarat", "uzat", "o'tir", "o'ltir", "o'tqaz", "kechir", "art", "yubor",
                            "chaqir", "bo'kir", "o'pir", "oqar", "shimar", "tarat", "yutqaz", "yutqiz", "turt", "surt", "kert"))


def _causative_base(st):
    """o'qit → o'qi, qoldir → qol, tushir → tush, o'zgart → o'zgar; иначе None."""
    if st in KEEP_CAUSATIVE or st.endswith("lashtir"):      # -lashtir: глагол от имени, остаётся целиком
        return None
    if VOICE_MODE != "strip":
        for c in CAUSATIVE:
            if st.endswith(c) and len(st) > len(c) + 1 and LEMMA_COUNT.get((st, "V"), 0) > 0 and LEMMA_COUNT.get((st[:-len(c)], "V"), 0) == 0:
                return None                                 # в открытых данных встречалась только эта основа
    for c in CAUSATIVE:
        if st.endswith(c) and len(st) > len(c) + 1:
            base = st[:-len(c)]
            if c == "sat" and base != "ko'r":
                continue                                    # -sat есть только у ko'rsat; oqsat = oqsa + t
            if c == "t" and not (is_vowel_final(base) or (base[-1] in "ry" and len(base) >= 5)):
                continue                                    # o'qit, ishlat; после согласного только o'zgart, ko'payt
            if c in ("ir", "ar", "iz") and is_vowel_final(base):
                continue
            if is_verb(base):
                return base
            if c in ("kiz", "kaz") and base.endswith("k") and is_verb(base[:-1] + "g"):
                return base[:-1] + "g"                      # tekkiz → teg
            if c in ("qiz", "qaz") and base.endswith("q") and is_verb(base[:-1] + "g'"):
                return base[:-1] + "g'"
    return None


def _other_voice_inside(st):
    """Есть ли в основе страдательный, возвратный или взаимный залог (с понудительным или без него)."""
    for _ in range(3):
        if _strip_voice(st):
            return True
        st = _causative_base(st) if VOICE_MODE == "strip" else None
        if not st:
            return False
    return False


def _reduce_voice(st):
    """Снимает залоги с глагольной основы по правилам (не больше трёх аффиксов)."""
    for _ in range(3):
        base = _strip_voice(st)
        if base is None and VOICE_MODE == "strip":
            base = _causative_base(st)
        if base is None:
            break
        st = base
    return st


def _strip_voice(st):
    """yozil → yoz, o'qil → o'qi, kirish → kir, gaplash → gapla; иначе None."""
    if st in KEEP_VOICE:
        return None
    for suf, env in (("il", "C"), ("in", "C"), ("ish", "C"), ("l", "V"), ("n", "V"), ("sh", "V")):
        if st.endswith(suf) and len(st) > len(suf) + 1:
            base = st[:-len(suf)]
            if _verb_env_ok(base, env) and (is_verb(base) or _causative_base(base)):
                return base                                 # chiqaril → chiqar (самого chiqar в словаре глаголов нет)
    return None


# ======================================================================================
# 5. Разбор слова
# ======================================================================================
@functools.lru_cache(maxsize=200000)
def analyses(key, capitalized=False):
    """Все разборы слова: список (лемма, основа, цена, часть речи), отсортированный по цене."""
    cands = {}
    junk = set()

    def put(lemma, stem, cost, pos):
        cost -= bonus(lemma, "V" if pos == "V" else "N")
        if lemma and (lemma not in cands or cost < cands[lemma][1]):
            cands[lemma] = (stem, cost, pos)

    whole = WHOLE_COST_CAP if capitalized else WHOLE_COST
    if key in CLOSED:
        put(CLOSED[key], key, -4.0, "PRON")
    if key in PRONOUNS:
        put(key, key, -4.0, "PRON")
    for rem, cost, sufs in nominal_remainders(key):
        last = sufs[-1] if sufs else ""
        base_cost = cost + (whole if not sufs else 0.0)
        if rem in CLOSED:
            put(CLOSED[rem], rem, cost - 0.5, "PRON")
        if rem in PRONOUNS:
            put(rem, rem, cost - 0.3, "PRON")
        if is_nominal(rem):
            put(rem, rem, base_cost, "N")
            if len(sufs) >= 2 and rem != key and any(x in POSS_C or x in POSS_V for x in sufs) and any(x in CASES for x in sufs):
                junk.add(key)
        for fix in _repairs(rem, last):
            if is_nominal(fix):
                if fix in GEMINATE_STEMS and rem == fix + fix[-1]:
                    put(fix, rem, cost - 0.1, "N")           # hissi: в словаре есть и hiss, словарная форма — his
                    continue
                put(fix, rem, cost + (0.0 if is_nominal(rem) else 0.15), "N")   # shahr и shahar: берём словарную shahar
                if len(sufs) == 1:
                    junk.add(key)     # в словаре запись вроде shahri, burni: это форма с чередованием, а не лемма
        for ns in NUM_SUFFIXES:                              # uchta, beshinchi, yuzlab
            if rem.endswith(ns) and rem[:-len(ns)] in LEX and "NUM" in LEX[rem[:-len(ns)]]:
                put(rem[:-len(ns)], rem[:-len(ns)], cost + 0.5, "NUM")
        if rem.endswith("roq") and rem[:-3] in LEX and LEX[rem[:-3]] & {"A", "ADV"}:
            put(rem[:-3], rem[:-3], cost + 0.5, "A")
        # глагольные формы
        if is_verb(rem):
            for lemma, extra in _verb_lemmas(rem):           # повелительное наклонение или основа
                put(lemma, rem, cost + whole + extra + (1.5 if sufs else 0.0), "V")
        if rem.endswith("ma") and len(rem) > 3 and is_verb(rem[:-2]):
            for lemma, extra in _verb_lemmas(rem[:-2]):       # olma = ol + ma («не бери»)
                put(lemma, rem[:-2], cost + 2.2 + extra + (1.5 if sufs else 0.0), "V")
        for end, (env, ecost) in VERB_ENDINGS.items():
            if not rem.endswith(end) or len(rem) <= len(end) + 1:
                continue
            if sufs and end not in NOMINALIZING and not all(x.lstrip("-") in PARTICLES for x in sufs):
                continue                                     # именные аффиксы только после причастий и имён действия
            stem = rem[:-len(end)]
            for neg, ncost in (("", 0.0), ("ma", 0.5)):
                st = stem
                if neg:
                    if not st.endswith("ma") or len(st) < 4:
                        continue
                    st = st[:-2]
                    if not _verb_env_ok(stem, env):          # после -ma основа оканчивается на гласный
                        continue
                elif not _verb_env_ok(st, env):
                    continue
                cands_v = _verb_lemmas(st)
                if not cands_v and st.endswith("ol") and len(st) > 3:      # kelolmadi = kel + ol + ma + di
                    cands_v = [(l, x + 0.6) for l, x in _verb_lemmas(st[:-2])]
                for lemma, extra in cands_v:
                    if end in ("ish", "sh") and lemma != st and is_nominal(st + end) and (VOICE_MODE != "strip" or _other_voice_inside(st)):
                        extra += 1.5                         # ko'rinish, qurilish: устоявшееся существительное
                    put(lemma, st, cost + ecost + ncost + extra, "V")
    for j in junk:
        if j in cands and cands[j][2] == "N" and LEMMA_COUNT.get((j, "N"), 0) == 0:
            del cands[j]
    memo = FORM_LEMMA.get(key)                               # слово уже встречалось в открытых данных
    if memo:
        mlemma = memo[0]
        if memo[1] == "V" and VOICE_MODE == "strip":         # в UT залог чаще оставлен: приводим к правилу
            for _ in range(2):
                mlemma = _causative_base(mlemma) or mlemma
        if mlemma == key or mlemma in cands or (memo[2] >= 2 and (mlemma in LEX or mlemma in PRONOUNS)):
            stem0 = cands[mlemma][0] if mlemma in cands else key
            cands[mlemma] = (stem0, -3.0, "V" if memo[1] == "V" else "MEMO")
    return sorted(((l, s, c, p) for l, (s, c, p) in cands.items()), key=lambda x: (x[2], -len(x[0])))


def best_lemma(key, capitalized=False, depth=0):
    """Лучший разбор. Если выбранная «лемма» сама разбирается как форма другого слова
    (в словаре есть записи вроде shahri, ustida), берётся лемма этого разбора."""
    found = analyses(key, capitalized)
    if not found:
        return None, found
    lemma, stem, cost, pos = found[0]
    if lemma != key and depth < 2 and pos == "N" and cost > -2.5:
        deeper, _ = best_lemma(lemma, False, depth + 1)
        if deeper and deeper[0] != lemma:
            return (deeper[0], stem, cost, deeper[3]), found
    return found[0], found


SAFE_UNKNOWN = re.compile(r"^(.{3,}?)(lar)?(imiz|ingiz|lari)?(ning|ni|ga|da|dan|dagi|gacha)$")
SAFE_PLURAL = re.compile(r"^(.{3,}?)lar$")


def normalize(word):
    """Нормализация одного слова. Возвращает dict:
    word, script, latin (единая запись), lemma, stem, known (нашлась ли основа в словаре),
    alternatives (другие возможные леммы), analysis (часть речи выбранного разбора)."""
    key = to_latin(word)
    res = {"word": word, "script": script_of(word), "latin": display(key)}
    stripped = word.strip().strip("_")
    capitalized = stripped[:1].isupper() and not stripped.isupper()
    top, found = best_lemma(key, capitalized)
    if top:
        lemma, stem, cost, pos = top
        alts = [l for l, _, _, _ in found if l != lemma][:3]
        res.update(lemma=display(lemma), stem=display(stem), known=True, analysis=pos, alternatives=[display(a) for a in alts])
        return res
    if any(ch in _NEW_LATIN for ch in stripped.casefold()):
        key = to_latin(word, new_latin=False)                # Stöckel, Elâzığ: слова в словаре нет, буквы не меняем
        res["latin"] = display(key)
    if "-" in key:                                           # парное слово: mehr-muhabbatini → mehr-muhabbat
        head, tail = key.rsplit("-", 1)
        t_top, _ = best_lemma(tail, False) if len(tail) >= 3 else (None, None)
        if head and t_top and t_top[3] not in ("V", "PRON") and t_top[0] != tail:
            lemma = head + "-" + t_top[0]
            res.update(lemma=display(lemma), stem=display(head + "-" + t_top[1]), known=is_nominal(head), analysis="N-N",
                       alternatives=[display(key)])
            return res
    m = SAFE_UNKNOWN.match(key) or SAFE_PLURAL.match(key)   # осторожный вариант для неизвестного слова
    lemma = m.group(1) if m else key
    if m and m.re is SAFE_UNKNOWN and m.group(2) is None and m.group(3) is None and m.group(4) in ("da", "ga", "ni") and len(m.group(1)) < 5:
        lemma = key                                          # Kanada, Olga, Riga: короткий остаток не режем
    res.update(lemma=display(lemma), stem=display(lemma), known=False, analysis="?", alternatives=[display(key)] if lemma != key else [])
    return res


def lemma(word):
    return normalize(word)["lemma"]


if __name__ == "__main__":
    import sys
    for w in sys.argv[1:]:
        print(normalize(w))
