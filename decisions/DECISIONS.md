# Research Decisions

Format: `ID — date — status — decision — rationale`.

## D-001 — 2026-08-31 — ACTIVE
**GitHub `main` is the PhD source of truth.**

Rationale: new chats must recover research state without relying on conversation memory.

## D-002 — 2026-08-31 — ACTIVE
**Research gap is provisional and may change.**

Rationale: deeper literature review and experiments may invalidate current assumptions.

## D-003 — 2026-08-31 — ACTIVE
**Explain technical terms simply before relying on formal terminology.**

Rationale: user wants to understand papers deeply, not only receive academic summaries.

## D-004 — 2026-08-31 — ACTIVE
**BM25 remains the primary lexical baseline candidate.**

Rationale: robust and widely accepted baseline; supported by BM25 literature and BEIR.

This does not mean BM25 is assumed to be optimal for Uzbek.

## D-005 — 2026-08-31 — ACTIVE
**Do not claim Uzbek hybrid retrieval is absent.**

Rationale: USHRA and O-RAG already exist.

## D-006 — 2026-08-31 — ACTIVE
**Do not claim Uzbek semantic retrieval evaluation is absent.**

Rationale: 2026 work includes corpus-level Uzbek semantic retrieval with standard IR metrics and SIGTURK Uzbek semantic-retrieval benchmark.

## D-007 — 2026-08-31 — ACTIVE
**Do not treat fixed BM25+dense fusion, RRF, or dynamic alpha(q) as novelty by themselves.**

Rationale: established international literature already covers these mechanisms.

## D-008 — 2026-08-31 — ACTIVE
**Morphological normalization is currently treated as a lexical-representation variant, not automatically as a third independent retrieval paradigm.**

Rationale: independence must be demonstrated empirically.

Possible future revision: if raw lexical and morph-normalized lexical provide reliably independent gains, a three-component architecture can be justified.

## D-009 — 2026-08-31 — ACTIVE
**Separate language/semantic infrastructure from retrieval effectiveness.**

Examples:

- UzBERT/BERTbek → language models, not automatically retrievers.
- UZWORDNET → semantic resource, not ranker.
- SimRelUz/STS → similarity evaluation, not corpus-level IR.

## D-010 — 2026-08-31 — ACTIVE
**Separate RAG from IR.**

Rationale: final answer quality depends on retrieval + generator + context/prompt; answer accuracy cannot be interpreted as pure retrieval quality.

## D-011 — 2026-08-31 — ACTIVE
**Chapter I working structure is fixed for now.**

1.1 lexical
1.2 semantic
1.3 hybrid
chapter conclusions.

May change only if deeper evidence justifies restructuring.

## D-012 — 2026-08-31 — ACTIVE
**Do not reduce Chapter I page count yet.**

Rationale: current Word v0.9 is ~35 pages excluding bibliography, larger than previous target. User decided to postpone volume compression until deeper re-analysis of key research works.

## D-013 — 2026-08-31 — ACTIVE
**Current gap is about missing knowledge, not a predetermined algorithm.**

Rationale: adaptive fusion is a potential hypothesis/solution only if query-dependent complementarity is experimentally established.

## D-014 — 2026-08-31 — ACTIVE
**Use reliability levels A/B/C/D.**

Rationale: prevent model cards, preprints, aggregator pages and unverified manuscripts from being treated as equivalent to primary peer-reviewed sources/official PhDs.

## D-015 — 2026-08-31 — ACTIVE
**The unverified Scribd “Context-Aware Hybrid BM25–BERT Retrieval for Uzbek Legal Texts” is not citable evidence.**

Rationale: no reliable publisher record/full verified publication has been confirmed. Keep only as a search lead.

## D-016 — 2026-09-01 — ACTIVE
**Для текста диссертации принят Russian-first terminology policy, определённый в `decisions/TERMINOLOGY_GUIDE.md`.**

Rationale:

- основной научный текст должен оставаться русскоязычным;
- английский оригинал специализированного термина вводится при необходимости для точности и идентификации;
- далее преимущественно используется согласованная русская форма или общепринятая аббревиатура;
- официальные названия моделей, алгоритмов, методов и ресурсов не переводятся, если перевод может исказить или затруднить их идентификацию;
- решение основано на анализе практики реальных русскоязычных диссертаций по информационному поиску, NLP и векторной семантике.

Термины, отмеченные в `decisions/TERMINOLOGY_GUIDE.md` как pending или требующие отдельного согласования, нельзя самостоятельно стандартизировать.

## D-017 — 2026-09-10 — ACTIVE
**Current working gap is the morphology-induced change in lexical–semantic complementarity, not the existence of morphology-aware, dense, hybrid, or query-dependent retrieval components.**

Rationale: targeted analysis of Uzbek evidence plus UPERF, Aboasal et al., Shona SIGIR evidence and GreekBarRetrieval shows that the individual components and many of their pairwise combinations are already represented in the literature. The unresolved question is how changing the Uzbek lexical morphological representation changes the unique relevant evidence contributed by lexical versus semantic retrieval and the resulting incremental hybrid gain.

See `research/CURRENT_GAP.md` and `research/GAP_BOUNDARY_2026-09-10.md`.

## D-018 — 2026-09-10 — ACTIVE
**For the main morphology–complementarity experiment, keep the dense comparator and fusion protocol fixed across lexical morphology variants.**

Rationale: to attribute an observed change to lexical morphological representation, the core comparison should vary `BM25_raw`, `BM25_stem`, and `BM25_lemma` while holding the same modern dense retriever `D` and the same validated fusion procedure constant. Otherwise morphology effects are confounded with changes in the semantic model or fusion mechanism.

## D-019 — 2026-09-10 — ACTIVE
**Aggregate retrieval metrics alone are insufficient for the main explanatory claim about complementarity.**

Rationale: MAP/nDCG/Recall can show whether effectiveness changed, but they do not reveal how morphology changes the division of useful evidence between retrievers. Where qrels permit, the analysis should include per-query unique relevant hits, relevant-set overlap/intersection, oracle union, incremental hybrid gain and query-level statistical testing.

## D-020 — 2026-09-10 — ACTIVE
**Sharifbaev 2026 dissertation manuscript remains D-level evidence until an official final/defense record is verified.**

Rationale: the analyzed manuscript is highly relevant and describes lemmatized BM25, LaBSE, graph retrieval and adaptive control on Uzbek/Russian legal data, but contains unresolved placeholders and internal numerical/data-count inconsistencies. It may constrain gap search as a serious lead, but must not yet be cited as an established defended result.

## D-021 — 2026-09-10 — ACTIVE
**Broad generic research-gap search is provisionally saturated; future literature search should target direct residual-gap killers or new evidence.**

Rationale: recent searches increasingly return already-known component combinations. The current bottleneck is no longer collecting more broadly related papers, but testing whether the residual interaction actually exists: `morphological representation → lexical–dense overlap/unique hits → incremental hybrid gain → Uzbek query characteristics`.

This is not a claim that the literature search is exhaustive. Re-open the gap if a direct analogue, a stronger publication version, or pilot experimental evidence contradicts the current position.

## D-022 — 2026-09-15 — ACTIVE
**RQ/H v0.2 experimental boundary.**

1. RQ2 является центральным вопросом текущего **`v0.8 refined`**: как смена морфологического представления лексического канала изменяет его взаимодополняемость с одной и той же `D` и дополнительный эффект соответствующего гибридного поиска.
2. Основной контролируемый эксперимент различает взаимодополняемость на уровне множеств кандидатов / релевантных документов (candidate/relevant-set complementarity) и эффективность ранжирования после объединения (fusion ranking effectiveness). При смене `raw/stem/lemma` фиксируются `D`, её checkpoint/режим/предобработка, формула объединения, нормализация, один global `alpha`, глубина `k`, реализация/основные параметры BM25 и неморфологическая предобработка.
3. H2 допускает опровержение: H2a проверяет изменение взаимодополняемости множеств, H2b — сопровождающее его изменение incremental hybrid gain; им соответствуют отдельные H0₂a и H0₂b в [OPEN_QUESTIONS](../research/OPEN_QUESTIONS.md). Убедительная поддержка H0₂a ослабляет центральное основание **`v0.8 refined`**, и gap должен быть пересмотрен. При поддержке H2a и H0₂b часть постановки, относящаяся к hybrid gain, должна быть пересмотрена или сужена. Неотклонение H0 само по себе не доказывает отсутствия эффекта.
4. RQ3 ограничен объяснением связи заранее определённых интерпретируемых характеристик запроса с **morphology-induced complementarity change**. Он не является generic query-adaptive fusion / dynamic-alpha problem, предсказанием лучшего `alpha(q)` или выбором лучшей поисковой стратегии по характеристикам запроса; признаки рассчитываются независимо от результатов сравниваемых систем.
5. Отрицательный результат является допустимым научным результатом. Протокол должен различать свидетельства практически значимого эффекта, недостаточность свидетельств и свидетельства практически незначимого эффекта; численные equivalence margins / SESOI и конкретные статистические тесты будут заданы в `BENCHMARK_QRELS_PROTOCOL_v0.1`.
6. Нельзя заранее предполагать `lemma > stem > raw`, `hybrid > best standalone` или `dense > BM25`.

RQ/H v0.2 остаются **provisional / working**, а не окончательными формулировками диссертации. Решение уточняет экспериментальные границы и не изменяет текущий provisional research gap **v0.8 refined**.

Rationale:

- [CURRENT_GAP](../research/CURRENT_GAP.md) задаёт проверяемую связь смены морфологического представления с изменением взаимодополняемости и условие пересмотра gap; [OPEN_QUESTIONS](../research/OPEN_QUESTIONS.md) фиксирует рабочие RQ/H v0.2, нулевые гипотезы и логику измерений.
- [Query-Adaptive Hybrid Search boundary](../literature/deep-dives/2026_Posokhov_Query_Adaptive_Hybrid_Search.md) показывает, что Query-Driven Alpha Prediction и динамические веса компонентов уже представлены в литературе; RQ3 сохраняет узкий предмет morphology-induced изменения взаимодополняемости.
- [Bruch, Gai & Ingber](../literature/deep-dives/2023_Bruch_Gai_Ingber_Fusion_Functions_Hybrid_Retrieval.md) обосновывают разделение доступных релевантных документов в объединении кандидатов и качества их ранжирования после fusion. Это требует раздельной диагностики H2a/H2b; `per-query best-alpha oracle != oracle union`.

## D-023 — 2026-09-20 — ACTIVE

**Primary title/abstract screening for the systematic review is complete.**

Identification: **2224** raw records; **214** duplicates removed; **2010** screened. Final primary labels: **256 INCLUDE / 1111 EXCLUDE / 643 UNCERTAIN**.

Primary screening is **AI-assisted** and must not be described as dual-human screening or two independent human reviewers. Same-workflow calibration and corrections do not constitute independent second review. Actual second review and full-text assessment have not started.

Rationale: preserve the completed workflow milestone and its provenance without treating preliminary eligibility decisions as evidence synthesis or changing CURRENT_GAP **v0.8 refined — provisional**.

See [Systematic Review State](../research/SYSTEMATIC_REVIEW_STATE.md).

## D-024 — 2026-09-20 — ACTIVE

**Second-review design uses two analytically distinct cohorts.**

1. Frozen random sample: **402**, for agreement/stability analysis.
2. All primary UNCERTAIN: **643**, for targeted uncertainty resolution.

The second-review population is the **UNION** of those cohorts, with overlap to be calculated before review; the actual overlap is **NOT YET COMPUTED at this checkpoint**. Preserve the frozen random sample and cohort membership for analysis.

**Do not compute one headline agreement statistic on the enriched union.**

Rationale: the two cohorts have different sampling purposes. Enrichment with uncertain cases changes the composition of the review population; targeted uncertainty resolution and random-sample agreement/stability must be analyzed separately.

## D-025 — 2026-12-15 — SUPERSEDED by D-028

**Aim and tasks of the dissertation follow the scheme «анализ → модели → алгоритмы → программа и эксперимент».**

Цель: разработка моделей и алгоритмов гибридного поиска текстов на узбекском языке, учитывающих влияние морфологического представления на взаимодополняемость лексического и семантического поиска.

Задачи:

1. Проанализировать модели лексического, семантического и гибридного поиска и влияние на них морфологического представления текста; сформулировать требования к экспериментальной оценке. *(Глава I, решена.)*
2. Разработать модели представления узбекского текста (словоформы, основы и леммы после нормализации письменности) и гибридного поиска с показателями взаимодополняемости лексического и семантического поиска на уровне запросов. *(Глава II.)*
3. Разработать алгоритмы нормализации письменности и лексического поиска по словоформам, основам и леммам при прочих равных условиях. *(Глава II.)*
4. Разработать алгоритм гибридного поиска с выбором морфологического представления по заранее определённым характеристикам запроса при фиксированной модели плотного поиска. *(Глава II.)*
5. Выполнить программную реализацию; создать тестовую коллекцию на узбекском языке с запросами и оценками релевантности; экспериментально оценить влияние морфологического представления и эффективность алгоритма; подготовить рекомендации. *(Глава III.)*

Rationale: диссертация защищается по техническим наукам, где ожидаются модели и алгоритмы. Так устно указал научный руководитель (записано со слов автора).

Scope: модели и алгоритмы задач 2–4 пока являются планом, а не результатом. Тема диссертации и research gap **v0.8 refined** не меняются.

## D-026 — 2026-12-15 — ACTIVE

**RQ4 (в тексте диссертации — ИВ4) added: choice of the morphological representation per query.**

> Превосходит ли гибридный поиск с выбором морфологического представления для запроса гибридный поиск с лучшим постоянным представлением, определённым на валидационной выборке?

1. RQ4 проверяет алгоритм выбора представления (задача 6 в D-028; в прежней редакции D-025 — задача 4). RQ1–RQ3 не меняются, RQ2 остаётся центральным.
2. Граница RQ3 из D-022 сохраняется: RQ3 объясняет изменение взаимодополняемости и не является выбором стратегии. Выбор представления для запроса вынесен в отдельный вопрос RQ4. Это не подбор `alpha(q)`: модель плотного поиска и вес объединения остаются фиксированными.
3. До разработки алгоритма в пилоте проверяется верхний предел: для каждого запроса берётся лучшее из трёх представлений по известным оценкам релевантности. Если предел почти не выше лучшего постоянного представления, задача 6 и RQ4 пересматриваются.
4. Новизна ограничена. Выбор стемминга для отдельного запроса уже изучался в лексическом поиске (Göksel и соавторы, 2023), подбор веса объединения для запроса — в гибридном ([Posokhov и соавторы, 2026](../literature/deep-dives/2026_Posokhov_Query_Adaptive_Hybrid_Search.md)). В найденных работах несколько лексических представлений с одной моделью плотного поиска не объединялись; это не доказывает, что таких работ нет.
5. Отрицательный результат допустим: превосходство выбора над постоянным представлением заранее не предполагается.

Details: [OPEN_QUESTIONS, RQ4](../research/OPEN_QUESTIONS.md). `BENCHMARK_QRELS_PROTOCOL_v0.1` ещё не дополнен.

Note: в систематическом обзоре есть свой RQ4 (риск смещения и практика оценки). Это другой вопрос.

## D-027 — 2026-12-15 — ACTIVE

**Dissertation presentation and talk: one growing presentation of the whole dissertation.**

1. Презентация и доклад представляют всю диссертацию, доведённую до готового материала. Новые части (глава II и далее) добавляются в ту же презентацию.
2. Стиль доклада научный, с короткими пояснениями терминов в той же фразе; примеры берутся из узбекского языка и поиска.
3. Полные тексты главы, доклада и презентация хранятся в закрытом репозитории данных, папка `dissertation/` (локально `artifacts/dissertation/`). В этом открытом репозитории остаются решения, статусы и вопросы.

Rationale: пункты 1 и 2 выбрал автор. Пункт 3: текст главы не опубликован, и открытая копия может дать совпадения при проверке на заимствования.

## D-028 — 2026-12-15 — ACTIVE

**Aim and six tasks: one model, two algorithms. Supersedes D-025.**

Цель: установить, как морфологическое представление текста влияет на взаимодополняемость лексического и семантического поиска на узбекском языке, и разработать модель и алгоритмы гибридного поиска, использующие это влияние для повышения эффективности поиска.

Задачи:

1. Проанализировать модели лексического, семантического и гибридного поиска и влияние на них морфологического представления текста; определить нерешённые вопросы и требования к экспериментальной оценке. *(Глава I.)*
2. Разработать **модель** гибридного поиска, связывающую морфологическое представление, показатели взаимодополняемости на уровне запросов и прирост гибридного поиска. *(Глава II.)*
3. Разработать **алгоритм** нормализации узбекских слов для поиска: приведение письменности к одной форме и выделение основ и лемм с проверкой по словарю. *(Глава II. Формулировка расширена в D-030.)*
4. Создать тестовую коллекцию на основе открытых корпусов узбекского языка и обосновать выбор модели плотного поиска. *(Глава III.)*
5. Экспериментально установить, как переход от словоформ к основам и леммам изменяет взаимодополняемость и прирост гибридного поиска и с какими характеристиками запросов это связано (RQ1–RQ3). *(Глава III.)*
6. Разработать **алгоритм** гибридного поиска с выбором морфологического представления, реализовать его программно, проверить на новых запросах, подготовить рекомендации (RQ4). *(Глава III.)*

Rationale:

- Число моделей и алгоритмов выводится из проблемы, а не из образца. Модель нужна там, где связь ещё не описана; алгоритм — там, где готового нет. BM25, стеммеры, лемматизаторы и плотные модели известны: они используются, а не разрабатываются.
- Прежняя цель говорила только «разработать», хотя научная проблема §1.4 — «не установлено, как…». Центральный вопрос RQ2 был спрятан внутри задачи о программной реализации.
- Алгоритм выбора опирается на результаты эксперимента, поэтому стоит последним.
- Указание руководителя «модели и алгоритмы» сохраняется.

Known weak points:

- Формулы показателей (задача 2) в основном известны. Модель должна объяснять или предсказывать прирост, иначе это только набор метрик.
- Новизна задачи 3 ограничена, см. D-030.
- Задача 6 зависит от пилота (D-026, пункт 3).

## D-029 — 2026-12-15 — WORKING

**Corpus direction: open corpora first; no dependence on resources that may not be provided.**

1. Основа коллекции — открытые корпуса. Главный кандидат — Uzbek Language Corpus Министерства цифровых технологий (Hugging Face `Digitaluz/uzbek-language-corpus`, v1.4, 5 637 052 документа, ODC-By 1.0). Дополнительно — уже скачанные новости, Википедия и законы.
2. Ограничения кандидата: около 1,2 млн документов получены распознаванием; ошибки исправляла языковая модель; апострофы нормализованы. Для проверки алгоритма нормализации нужны тексты с исходным написанием.
3. Корпус и лемматизатор Б. Элова — желательное дополнение, а не условие: доступ, объём и лицензия неизвестны.
4. Запасной вариант для основ и лемм — открытые программы: UzMorphAnalyser, UzbekLemmatizer, UzbekStemmer. Первая небольшая проверка 15.12.2026 (225 слов, [отчёт](../code/uzbek-morphology-check/REPORT.md)): лучшие — UzMorphAnalyser (81 %) и UzbekLemma (77 %); чередования основ и ложные аффиксы остаются слабым местом, нужна доработка. UzTransliterator уже справляется с большинством написаний, поэтому формулировка задачи 3 расширена (D-030).

Окончательный выбор корпуса, стеммера и лемматизатора фиксируется после проверки, до сравнительного эксперимента (протокол v0.1).

## D-030 — 2026-12-15 — ACTIVE

**Task 3 widened from script normalization to word normalization.**

Новая формулировка: разработать алгоритм нормализации узбекских слов для поиска — приведение письменности к одной форме и выделение основ и лемм по правилам с проверкой по словарю. Прежняя: «алгоритм нормализации узбекской письменности для поиска».

Rationale ([проверка 225 слов](../code/uzbek-morphology-check/REPORT.md), предварительная):

1. Приведение письменности почти полностью решено: UzTransliterator 2.0.2 (10.10.2026) поддерживает кириллицу, действующую и новую латиницу, 5 из 7 знаков апострофа и смешанную запись.
2. Открытые программы для основ и лемм ошибаются: лучшая дала 81 % верных лемм на намеренно трудном наборе. Слабые места — чередования основ (*yurak — yuragi*) и слова, похожие на форму с аффиксом (*dengiz*).
3. Без точных основ и лемм нельзя отличить свойство морфологии от ошибки программы в эксперименте (задача 5).

Limits of novelty: анализаторы и лемматизаторы узбекского языка уже созданы (Бакаев, Хусаинова, Элов, Салаев, Шарипов). Новое — соединение правил чередования с проверкой по словарю и оценка по качеству поиска. Точность нужно измерить на отдельном размеченном наборе, не использованном при разработке.
