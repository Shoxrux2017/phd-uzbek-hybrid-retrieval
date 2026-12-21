# Алгоритм нормализации узбекских слов для поиска (задача 3)

Пробная версия алгоритма и его честная проверка: слово на входе → одна форма письменности → основа и лемма, проверенные по словарю. Формулировка задачи: D-030 в `decisions/DECISIONS.md`. Работа ведётся с помощью ИИ (Claude) по плану, одобренному автором 15.12.2026.

**Состояние на 15.12.2026: идёт разработка.** Алгоритм (`normalize.py`) существует в рабочей версии и отлаживается на открытых материалах. Он не заморожен, итоговая оценка не проводилась, результатов нет. Ход разработки и промежуточные цифры: `DEV_NOTES.md`.

## Что здесь лежит

| Файл | Что это |
|---|---|
| `EVAL_PROTOCOL.md` | Протокол оценки. Записан до разработки алгоритма. |
| `ANNOTATION_GUIDE.md` | Правила разметки лемм для набора Б, версия 1.0. |
| `normalize.py` | Алгоритм: письменность → разбор по словарю и правилам → лемма, основа, пометка «неизвестное». Рабочая версия. |
| `build_lexicon.py`, `data/lexicon.tsv` | Словарь алгоритма (из списков слов UzbekLemma, MIT). |
| `build_priors.py` | Справочники частот лемм по открытым данным UD. Сами справочники в git не хранятся. |
| `fetch_ud.py`, `ud_versions.json` | Скачивание наборов UD (UT, UzUDT) и деление UzUDT на открытую и закрытую части. |
| `build_dev_vocab.py`, `data/dev_vocab_hashes.txt` | Отпечатки слов из материалов разработки (сами слова не хранятся). |
| `draw_samples.py` | Случайная выборка слов из текстов автора: 300 для разработки, 250 для набора Б. |
| `export_setB_gold.py` | После итоговой оценки выгружает леммы набора Б в `data/setB_gold.csv` без предложений. |
| `fetch_gibridstemuz.py` | Скачивает GibridStemUz 1.1.0 (И. И. Бакаев, MIT) в `ext/gibridstemuz/` без папки `outputs/` (там правильные леммы части набора A). Нужен для итоговой оценки. |
| `find_causatives.py` | Помощник автору после смены правила 21.12.2026: показывает строки листа набора Б, где его лемма похожа на глагол с понудительным залогом. Ничего не меняет и не подсказывает. |
| `tools.py`, `dev_eval.py`, `dev_report.py` | Открытые программы для сравнения и подсчёт точности при разработке. |
| `freeze.py`, `evaluate.py` | Заморозка и итоговая оценка. Итоговая оценка запускается один раз. |
| `udlib.py` | Общие функции. |

Папки `ud_data/` (тексты UD), `ext/` (GibridStemUz) и `local/` (результаты `draw_samples.py` с предложениями из новостей и лист разметки) в git не попадают.

## Как собрать и запустить

```
pip install UzMorphAnalyser==0.0.22 UzbekLemma==1.2 UzTransliterator==2.0.2 openpyxl pyarrow
python fetch_ud.py          # нужен git; тексты UD скачиваются в ud_data/
python build_dev_vocab.py
python build_lexicon.py     # data/lexicon.tsv
python build_priors.py      # data/lemma_counts.tsv, data/form_lemma.tsv
python normalize.py kitoblarimizdan қишлоғим
python draw_samples.py      # читает ../../../data (D:\PhD\data), пишет в local/
```

## Источники и лицензии

- UD_Uzbek-UT (A. Akhundjanova, L. Talamo, 2025) и UD_Uzbek-UzUDT (S. Matlatipov, M. Aripov, 2026): CC BY-SA 4.0. Тексты в этот репозиторий не копируются.
- Открытые программы, с которыми идёт сравнение, ставятся из PyPI: UzMorphAnalyser 0.0.22, UzbekLemma 1.2, UzbekLemmatizer 2.5, UzbekStemmer 0.2.6, UzTransliterator 2.0.2 (все под лицензией MIT).
- Первая проверка этих программ на 225 словах: `../uzbek-morphology-check/REPORT.md`.
