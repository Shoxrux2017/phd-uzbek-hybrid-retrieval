# Chapter I Status

**Working version:** v1.8  
**Date:** 2026-12-15  
**Full text:** `artifacts/dissertation/chapter-1/CHAPTER_1_v1.8_2026-12-15.md` (закрытый репозиторий `phd-uzbek-hybrid-retrieval-data`)

## Title

> **АНАЛИЗ СОСТОЯНИЯ ИССЛЕДОВАНИЙ ЛЕКСИЧЕСКОГО, СЕМАНТИЧЕСКОГО И ГИБРИДНОГО ПОИСКА ДЛЯ МОРФОЛОГИЧЕСКИ БОГАТЫХ ЯЗЫКОВ И ПОСТАНОВКА ЗАДАЧИ ИССЛЕДОВАНИЯ**

## Sections

- 1.1. Модели информационного поиска: лексическое, семантическое и гибридное сопоставление.
- 1.2. Морфология как фактор информационного поиска и особенности узбекского языка.
- 1.3. Систематический обзор исследований влияния морфологии на лексический, семантический и гибридный поиск.
- 1.4. Взаимодополняемость лексического и семантического поиска и постановка задачи исследования.
- Выводы по первой главе.
- Список использованных источников к первой главе.

## What changed

| Версия | Дата | Что изменено |
|---|---|---|
| v1.8 | 2026-12-15 | §1.4: задача 3 расширена — нормализация узбекских слов, а не только письменности (D-030). §1.2: уточнено, что приведение письменности в основном решено готовыми средствами. |
| v1.7 | 2026-12-15 | §1.4: цель и шесть задач — одна модель, два алгоритма (D-028). §1.2: исправлено описание средств транслитерации — новая латиница уже поддерживается. |
| v1.6 | 2026-12-15 | §1.4: новые цель и задачи (модели и алгоритмы, D-025), добавлен ИВ4 (D-026). Остальной текст прежний. |
| v1.5 | 2026-12-14 | Глава переработана после систематического обзора. |
| v0.9 | 2026-08-31 | Первая собранная версия, другое название и структура; запись сохранена ниже. |

## Open

- Числа §1.3 и выводов предварительные: они взяты из рукописи обзора v0.6 и обновятся после ручной проверки данных.
- Объект и предмет исследования есть на слайде 4 презентации, в тексте главы их нет; они войдут во введение диссертации.
- В §1.2 пока нет ссылок на открытые программы для основ и лемм (Салаев, Шарипов), которые названы в таблице научных школ; добавить в список источников.
- Пометку о рабочей версии в начале главы удалить перед сдачей.
- Правки руководителя принимаются на сайте (репозиторий `dissertation-review`); после них сделать новый снимок главы.

---

## History: v0.9

**Working version:** v0.9  
**Date:** 2026-08-31

### Title

> **АНАЛИЗ МЕТОДОВ И МОДЕЛЕЙ ЛЕКСИЧЕСКОГО, СЕМАНТИЧЕСКОГО И ГИБРИДНОГО ИНФОРМАЦИОННОГО ПОИСКА**

### Sections

#### 1.1
Теоретические основы и модели лексического информационного поиска.

Status: working final text created.

Core conclusions:

- lexical retrieval remains relevant;
- BM25 strong baseline;
- learned sparse matters;
- Uzbek morphology/script variation affect lexical representation;
- morphology normalization reduces form mismatch but not semantic mismatch.

#### 1.2
Современные методы и модели семантического поиска текстовой информации.

Status: working final text created and updated with 2026 Uzbek retrieval evidence.

Core conclusions:

- semantic representation does not equal retriever;
- cross-encoder / bi-encoder / late interaction differ by interaction/scalability;
- dense retrieval solves part of vocabulary mismatch but has exact/rare-detail limitations;
- Uzbek semantic infrastructure exists;
- Uzbek semantic retrieval has direct IR evaluation in some 2026 specialized tasks;
- pure semantic retrieval cannot be assumed optimal without comparison.

#### 1.3
Методы интеграции лексических и семантических моделей в гибридном поиске текстов на узбекском языке.

Status: working final text created.

Core conclusions:

- hybrid methods exist at score/rank/learned/representation/query-adaptive levels;
- RRF/fixed fusion/dynamic alpha are known methods;
- Uzbek hybrid/RAG exists;
- gap must concern missing understanding of complementarity, not absence of hybrid search.

### Current volume

Word layout used:

- A4;
- Times New Roman 14;
- 1.5 spacing;
- margins 30/15/20/20 mm.

Approximate pages:

- 1.1: 9
- 1.2: 13
- 1.3: 10
- conclusions: 3
- total without bibliography: ~35.

### Decision

Do **not** perform page-count compression yet.

Reason:

Before shortening, deeply re-check the closest scientific works. The gap and chapter content may change.

### Next chapter-I maintenance after deep dives

- update claims that are narrowed/contradicted;
- reduce repeated explanation;
- citation/metadata audit;
- terminology normalization;
- only then decide final page target.
