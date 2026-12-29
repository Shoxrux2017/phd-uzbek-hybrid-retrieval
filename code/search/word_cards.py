# -*- coding: utf-8 -*-
"""Карточка слова для поиска: зафиксированная программа нормализации и правила программы поиска.

Программа нормализации (cards.py → normalize.py) зафиксирована 21.12.2026 и не меняется. К ней добавлены правила
программы поиска: модуль search_rules.py и два списка, rules_spellings.tsv и rules_new_words.txt. Правила приняты автором
24.12.2026 и описаны в диссертации (глава III, алгоритм нормализации узбекских слов). Здесь они не меняются: контрольные
суммы трёх файлов сверяются перед работой (RULE_FILES).

До публикации работы эти три файла и их проверка test_rules.py в открытый репозиторий не входят (они перечислены
в .gitignore этой папки и хранятся в закрытом репозитории автора). Без них программа поиска не запускается:
WordCards сообщает, каких файлов нет. Чтобы программа работала, файлы кладутся рядом с этим файлом.

Все программы поиска берут карточку слова только отсюда, одинаково для документов и запросов:

    from word_cards import WordCards
    cards = WordCards()
    cards.card("maktablarida")          # поля как у cards.Cards и ещё u_plain
    cards.term("maktablarida", "lemma") # термин слова в варианте поиска

Поле u — единая запись со списком двойных написаний (термин поиска по словоформам).
Поле u_plain — единая запись без списка: её получает семантическая модель (semantic.to_latin), поэтому текст для
модели от правил не зависит и сохранённые векторы не пересчитываются.

Документы и запрос должны быть обработаны одними и теми же правилами. Поэтому контрольные суммы файлов правил пишутся
в сведения об индексе (meta.json, поле rules), а lexical.Index отказывается работать с индексом, построенным иначе.
"""
import hashlib
import os

from cards import Cards

HERE = os.path.dirname(os.path.abspath(__file__))

# Контрольные суммы из claude/search-rules-py.md (правила окончательные: автор, 24.12.2026, 21:31).
# Считаются по тексту файла с концами строк \n, как у файлов зафиксированной программы.
RULE_FILES = {
    "search_rules.py": "0f85fd01be94a0eb7e9942248762ebe2bde708277e3e81069a0a80a4b30b3d08",
    "rules_spellings.tsv": "faaf8d8a6bf8d540bd198f8c991b303a22cdf0ef93739f12dffc8d7f8c3c33e7",
    "rules_new_words.txt": "d3c138794600587e15d72ff410bf9118ce01d78a62b6b5297727e8fa02ced8d6",
}
STAMP = dict(RULE_FILES)          # это записывается в meta.json индекса и сверяется при загрузке индекса


def rules_problems(folder=HERE):
    """Список расхождений файлов правил с принятыми; пустой список — всё совпало."""
    problems = []
    for name, want in RULE_FILES.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            problems.append(f"нет файла {path}")
            continue
        with open(path, "rb") as f:
            got = hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()
        if got != want:
            problems.append(f"файл {path} отличается от принятого 24.12.2026")
    return problems


class WordCards:
    """Карточки слов с правилами программы поиска; каждое слово разбирается один раз."""

    stamp = STAMP

    def __init__(self, check=True):
        if check:
            problems = rules_problems()
            if problems:
                raise RuntimeError("Правила программы поиска не в принятом виде:\n  " + "\n  ".join(problems))
        plain = Cards(check=check)                 # проверяет зафиксированную программу и добавляет её папку в путь
        from search_rules import Rules             # заменяет при запуске три функции программы нормализации
        self._rules = Rules(plain, folder=HERE)

    def card(self, u0):
        """Карточка слова, записанного строчными буквами с одним знаком апострофа (words.lower_key)."""
        return self._rules.card(u0)

    def term(self, u0, variant):
        """Термин слова в варианте поиска: u0, u, stem или lemma."""
        return u0 if variant == "u0" else self._rules.card(u0)[variant]

    def plain(self, u0):
        """Единая запись без списка двойных написаний: то, что получает семантическая модель."""
        return self._rules.card(u0)["u_plain"]


def index_problem(meta, folder="", stamp=None):
    """Пустая строка, если индекс построен с теми же правилами, что действуют сейчас; иначе объяснение.
    stamp: нужная отметка о правилах, если она не обычная (voice.py: индекс со снятым залогом)."""
    if meta.get("rules") == (stamp or STAMP):
        return ""
    if stamp:
        return f"Индекс в папке {folder} — не индекс со снятым залогом. Его строит программа voice.py: py voice.py --collection"
    if (meta.get("rules") or {}).get("voice"):
        return (f"Индекс в папке {folder} — второй, для запросов-примеров: в леммах снят понудительный залог. "
                "Для обычного поиска нужен основной индекс (папка index); с этим работает voice.VoiceIndex.")
    how = "без правил программы поиска" if not meta.get("rules") else "с другими правилами программы поиска"
    return (f"Индекс в папке {folder} построен {how}, а слова запроса обрабатываются с правилами от 24.12.2026: "
            "термины запроса и документов не совпадали бы. Постройте индекс заново: py build_index.py (пробная выборка) "
            "или py build_index.py --collection (вся коллекция). Папки векторов sem_e5 и sem_bge при этом остаются.")


if __name__ == "__main__":
    import sys
    from words import split_words, lower_key
    cards = WordCards()
    for text in sys.argv[1:] or ["Qishlog‘imizda maktab qurildi", "Қишлоғимизда мактаб қурилди"]:
        for w in split_words(text):
            print(cards.card(lower_key(w)))
