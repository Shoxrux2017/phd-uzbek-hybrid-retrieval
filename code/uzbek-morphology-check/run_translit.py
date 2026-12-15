# -*- coding: utf-8 -*-
"""UzTransliterator 2.0.2: одно слово в разных написаниях -> одна ли форма получается. Ответы составлены до запуска."""
from UzTransliterator import UzTransliterator
T = UzTransliterator() if callable(UzTransliterator) else UzTransliterator.UzTransliterator()
def conv(x, a, b):
    try: return T.transliterate(x, from_=a, to=b)
    except Exception as e: return "ОШИБКА " + type(e).__name__
W = [("ўзбек","o‘zbek","özbek"),("қишлоғим","qishlog‘im","qişloğim"),("шаҳар","shahar","şahar"),("чорва","chorva","çorva"),("китобларимиздан","kitoblarimizdan","kitoblarimizdan"),
 ("ўғил","o‘g‘il","öğil"),("таълим","ta’lim","ta’lim"),("маъно","ma’no","ma’no"),("сентябрь","sentabr","sentabr"),("цирк","sirk","sirk"),("объект","obyekt","obyekt"),("Исҳоқ","Is’hoq","Is’hoq"),
 ("тонг","tong","tong"),("ёш","yosh","yoş"),("эълон","e’lon","e’lon"),("ер","yer","yer"),("Ўзбекистон","O‘zbekiston","Özbekiston"),("ташкилот","tashkilot","taşkilot"),("мўъжиза","mo‘jiza","möjiza"),("асҳоб","as’hob","as’hob")]
ok = {}
for c, l, n in W:
    for name, x, a, b, y in (("кир→лат", c, "cyr", "lat", l), ("лат→нов", l, "lat", "nlt", n), ("нов→лат", n, "nlt", "lat", l), ("лат→кир", l, "lat", "cyr", c)):
        g = conv(x, a, b).strip(); good = g == y; ok.setdefault(name, []).append(good)
        if not good: print("не совпало", name, x, "->", repr(g), "| ожидалось", y)
print({k: f"{sum(v)}/{len(v)}" for k, v in ok.items()})
print("\nРазные апострофы, латиница -> новая латиница:")
for ap in "‘'`ʻʼ’´": print(f"U+{ord(ap):04X}", [conv(w.replace("‘", ap), "lat", "nlt") for w in ("o‘zbek", "qishlog‘im", "ko‘ngil")])
print("\nСмешанная запись:", [(x, conv(x, "cyr", "lat")) for x in ("kitob китоб", "Тошkent", "o‘zбek", "IT соҳаси")])
