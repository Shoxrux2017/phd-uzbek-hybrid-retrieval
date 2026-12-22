# -*- coding: utf-8 -*-
"""Что программа поиска считает словом.

Правило принято автором 22.12.2026. Оно одно для документов, запросов и всех вариантов поиска:
  1. Слово — буквы и цифры подряд (любой письменности): maktab, 2020, A4.
  2. Знак апострофа внутри слова (o‘zbek, ta’lim) и в конце после o или g (tog‘) — часть слова.
     Все знаки из APOSTROPHES считаются одним знаком.
  3. Знак апострофа в начале слова и в конце после других букв отбрасывается: это кавычка
     (‘Paxtakor’ → Paxtakor).
  4. Дефис, тире и все остальные знаки делят слова: ota-ona → ota, ona; 2020-yil → 2020, yil.
  5. Перед этим текст приводится к форме NFC, невидимые знаки (мягкий перенос и другие) удаляются.

Проверка на открытых размеченных текстах (UD_Uzbek-UT и открытая часть UD_Uzbek-UzUDT, 545 предложений):
со словами разметчиков совпало 5 406 слов из 5 420. Расхождения: десятичные числа (10,1), Wi-Fi, Mail.ru
и слова с дефисом, которые разметчики оставили целыми (bir-biridan, olsa-da).

    split_words(text)  слова, как они написаны в тексте
    lower_key(word)    запись u0: строчные буквы и один знак апострофа, письменность не меняется
                       (то же делает udlib.norm_key в программе нормализации)
"""
import re
import unicodedata

APOSTROPHES = "‘’ʻʼ'`´ʹˈ′‛ʽ"                      # те же 12 знаков, что в normalize.py и udlib.py
INVISIBLE = "\u00ad\u200b\u200c\u200d\u2060\ufeff"  # мягкий перенос, знаки нулевой ширины, BOM

_AP = re.escape(APOSTROPHES)
_CH = rf"[^\W_{_AP}]"                               # буква или цифра, но не знак апострофа
WORD_RE = re.compile(rf"{_CH}(?:{_CH}|[{_AP}](?={_CH})|(?<=[oOgG])[{_AP}])*")
_DROP = {ord(c): None for c in INVISIBLE}
_ONE_APOSTROPHE = {ord(c): "'" for c in APOSTROPHES}


def clean(text):
    """Текст в форме NFC без невидимых знаков. Буквы, регистр и апострофы не меняются."""
    return unicodedata.normalize("NFC", text).translate(_DROP)


def split_words(text):
    """Слова текста в порядке следования, как они написаны."""
    return WORD_RE.findall(clean(text))


def lower_key(word):
    """Запись u0 из текста 2.1: строчные буквы, один знак апострофа, без перевода письменности."""
    return word.translate(_ONE_APOSTROPHE).casefold()


if __name__ == "__main__":
    import sys
    for line in sys.argv[1:] or ["Қишлоғимизда мактаб қурилди", "‘Paxtakor’ 2020-yil tog‘ o`zbek ota-ona"]:
        print(line, "→", [lower_key(w) for w in split_words(line)])
