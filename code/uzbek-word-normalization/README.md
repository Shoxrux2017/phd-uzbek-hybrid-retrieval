# Алгоритм нормализации узбекских слов для поиска (задача 3)

Пробная версия алгоритма и его честная проверка: слово на входе → одна форма письменности → основа и лемма, проверенные по словарю. Формулировка задачи: D-030 в `decisions/DECISIONS.md`. Работа ведётся с помощью ИИ (Claude) по плану, одобренному автором 15.12.2026.

**Состояние на 15.12.2026: подготовка.** Алгоритма (`normalize.py`) и результатов пока нет.

## Что здесь лежит

| Файл | Что это |
|---|---|
| `EVAL_PROTOCOL.md` | Протокол оценки. Записан до разработки алгоритма. |
| `ANNOTATION_GUIDE.md` | Правила разметки лемм для набора Б. Черновик, ждёт правки автора. |
| `fetch_ud.py`, `ud_versions.json` | Скачивание наборов Universal Dependencies (UT, UzUDT) и деление UzUDT на открытую и закрытую части. |
| `build_dev_vocab.py`, `data/dev_vocab_hashes.txt` | Отпечатки слов из материалов разработки (сами слова не хранятся). |
| `draw_samples.py` | Случайная выборка слов из текстов автора: 300 для разработки, 250 для набора Б. |
| `udlib.py` | Общие функции. |

Папки `ud_data/` (тексты UD) и `local/` (результаты `draw_samples.py` с предложениями из новостей и лист разметки) в git не попадают.

## Как повторить подготовку

```
python fetch_ud.py          # нужен git; тексты UD скачиваются в ud_data/
python build_dev_vocab.py
pip install pyarrow openpyxl
python draw_samples.py      # читает ../../../data (D:\PhD\data), пишет в local/
```

## Источники и лицензии

- UD_Uzbek-UT (A. Akhundjanova, L. Talamo, 2025) и UD_Uzbek-UzUDT (S. Matlatipov, M. Aripov, 2026): CC BY-SA 4.0. Тексты в этот репозиторий не копируются.
- Открытые программы, с которыми идёт сравнение, ставятся из PyPI: UzMorphAnalyser 0.0.22, UzbekLemma 1.2, UzbekLemmatizer 2.5, UzbekStemmer 0.2.6, UzTransliterator 2.0.2 (все под лицензией MIT).
- Первая проверка этих программ на 225 словах: `../uzbek-morphology-check/REPORT.md`.
