# Проверка открытых программ для узбекских основ и лемм

15.12.2026. Выполнено с помощью ИИ (Claude) с разрешения автора. Программы взяты из PyPI, код локальный, в сеть не обращается, лицензии MIT.

**Это небольшая ориентировочная проверка, а не оценка качества программ.** 45 слов, у каждого начальная форма и 4 формы, всего 225. Правильные ответы составил ИИ до запуска. 23.12.2026 автор, носитель языка, подтвердил начальные формы всех 45 слов и правила записи: глагол без -moq (*yozdi → yoz*), производные слова не сокращаются (*o‘qituvchilar → o‘qituvchi*, *bilimga → bilim*), *olma* — существительное. Набор намеренно трудный: две группы из пяти взяты специально там, где программы обычно ошибаются. Поэтому числа нельзя сравнивать с точностью, которую сообщают авторы программ.

## Доля верных ответов

| Программа | Всего | Обычные | Чередование | Ложный аффикс | Имена и заимствования | Глаголы |
|---|---|---|---|---|---|---|
| UzMorphAnalyser 0.0.22 (лемма) | 81 % | 92 % | 72 % | 64 % | 100 % | 86 % |
| UzbekLemma 1.2 | 77 % | 64 % | 50 % | 88 % | 100 % | 96 % |
| UzMorphAnalyser 0.0.22 (основа) | 76 % | 92 % | 52 % | 64 % | 100 % | 86 % |
| UzbekStemmer 0.2.6 | 55 % | 76 % | 38 % | 28 % | 68 % | 72 % |
| UzbekLemmatizer 2.5 | 54 % | 56 % | 44 % | 44 % | 80 % | 58 % |

Группы: «чередование» — основа меняется (*yurak — yuragi*, *burun — burni*); «ложный аффикс» — слово само оканчивается как аффикс (*olim*, *dengiz*, *kiyim*).

## Что важно для поиска

| Программа | Начальная форма не испорчена | Форма сведена к своему слову |
|---|---|---|
| UzMorphAnalyser 0.0.22 (лемма) | 78 % | 77 % |
| UzbekLemma 1.2 | 89 % | 82 % |
| UzMorphAnalyser 0.0.22 (основа) | 78 % | 74 % |
| UzbekStemmer 0.2.6 | 64 % | 71 % |
| UzbekLemmatizer 2.5 | 47 % | 53 % |
| Усечение до 5 букв (для сравнения) | 56 % | 63 % |

## Выводы

1. По этому набору ни одну программу не стоит брать в эксперимент без доработки. Лучшие: UzMorphAnalyser (лемма) и UzbekLemma, но ошибаются они в разном.
2. UzMorphAnalyser отрезает аффиксы без словаря: *dengiz → de*, *gazeta → gaze*, *bilim → bil*, *maktab → makta*.
3. UzbekLemma опирается на словарь и почти не портит слова на ложный аффикс, но не знает чередований (*yuragi*, *qulog‘i*) и иногда принимает существительное за глагол: *yurak → yurmoq*, *talaba → talamoq*, *olma → olmoq*. Для поиска это опасно: «сердце» находится по запросу «ходить».
4. UzbekLemmatizer и UzbekStemmer часто отрезают часть корня: *kitob → kito*, *olim → ol*.
5. Чередования — слабое место всех программ (лучший результат 72 %).
6. Пакет `uzbek-stemmer` 0.0.1 пустой: стеммера в нём нет.

Если в эксперименте использовать такие программы как есть, плохой результат «основ» или «лемм» может означать ошибки программы, а не свойство морфологии. Перед экспериментом нужен инструмент с измеренной точностью.

## Транслитерация: UzTransliterator 2.0.2

20 слов, подробный вывод в `translit_output.txt`.

- кириллица → латиница 17 из 20; латиница → новая латиница 20 из 20; новая латиница → латиница 20 из 20; латиница → кириллица 18 из 20;
- ошибки: знак между *s* и *h* (*as’hob*, *Is’hoq*) и *ъ* после *ў* (*mo‘jiza*);
- из 7 знаков апострофа 5 распознаются; U+02BC (ʼ) и U+00B4 (´) — нет;
- слова, где смешаны кириллица и латиница, в четырёх примерах обработаны верно.

Вывод: нормализация письменности в основном уже решена. Отдельный новый алгоритм только для этого обосновать трудно (задача 3 в D-028).

## Как повторить

```
pip install -r requirements.txt
python build_testset.py && python run_check.py && python score.py && python run_translit.py
```

## Все слова

Точка — верно. Глагол UzbekLemma на -moq считается верным.

| Слово | Верно | UzMorph (лемма) | UzbekLemma | UzbekStemmer | UzbekLemmatizer |
|---|---|---|---|---|---|
| kitob | kitob | · | · | · | kito |
| kitobi | kitob | · | · | · | · |
| kitoblar | kitob | · | · | · | kito |
| kitobimiz | kitob | · | · | · | · |
| kitoblarimizdan | kitob | · | · | · | kitoblari |
| maktab | maktab | makta | · | · | makta |
| maktabda | maktab | · | · | · | · |
| maktablar | maktab | · | · | · | makta |
| maktabimizning | maktab | · | · | · | maktabi |
| maktablardagi | maktab | · | · | · | maktablardag |
| bola | bola | · | · | · | bol |
| bolalar | bola | · | bo | · | bol |
| bolaning | bola | · | · | · | · |
| bolasi | bola | · | · | · | · |
| bolalarimizga | bola | · | bolalarimiz | · | bolalari |
| davlat | davlat | · | · | · | · |
| davlatlar | davlat | · | · | · | · |
| davlatning | davlat | · | · | · | · |
| davlatimiz | davlat | · | · | · | davl |
| davlatga | davlat | · | · | davlatga | · |
| qonun | qonun | · | · | · | · |
| qonunlar | qonun | · | · | · | · |
| qonuni | qonun | qonu | · | qonu | qonu |
| qonunlarga | qonun | · | · | · | · |
| qonunning | qonun | · | · | · | · |
| o‘qituvchi | o‘qituvchi | · | o'qitmoq | o‘qit | o‘qituv |
| o‘qituvchilar | o‘qituvchi | · | o'qitmoq | o‘qit | o‘qituvch |
| o‘qituvchining | o‘qituvchi | · | o'qitmoq | o‘qit | o‘qituvch |
| o‘qituvchimiz | o‘qituvchi | · | o'qitmoq | o‘qituvch | o‘qituvch |
| o‘qituvchisi | o‘qituvchi | · | o'qitmoq | o‘qit | · |
| til | til | · | tilmoq | · | · |
| tillar | til | · | ti | · | · |
| tilida | til | · | · | tili | · |
| tilimiz | til | · | tilim | · | · |
| tilning | til | · | · | · | · |
| uy | uy | · | · | · | · |
| uyda | uy | · | · | uyda | · |
| uylar | uy | · | uylamoq | uylar | u |
| uyimiz | uy | · | uyi | u | · |
| uylarimizda | uy | · | uylamoq | uylar | uylari |
| talaba | talaba | · | talamoq | · | talab |
| talabalar | talaba | · | talamoq | · | talab |
| talabaning | talaba | · | talamoq | · | · |
| talabasi | talaba | · | talamoq | · | · |
| talabalarga | talaba | · | talamoq | · | · |
| gazeta | gazeta | gaze | · | · | gazet |
| gazetalar | gazeta | · | · | · | gazet |
| gazetada | gazeta | · | · | · | · |
| gazetasi | gazeta | gaze | · | · | · |
| gazetaning | gazeta | · | · | · | · |
| shahar | shahar | shah | · | shah | shah |
| shahri | shahar | · | shahri | shahr | shah |
| shahridagi | shahar | · | shahri | shahr | shahridag |
| shaharlar | shahar | · | · | · | shah |
| shaharda | shahar | · | · | · | shah |
| yurak | yurak | · | yurmoq | · | yur |
| yuragi | yurak | yurag | yurmoq | yurag | yurag |
| yuragim | yurak | yurag | yurmoq | yurag | yurag |
| yuraklar | yurak | · | yurmoq | · | · |
| yurakdan | yurak | · | yurmoq | · | · |
| qishloq | qishloq | · | · | · | qishl |
| qishlog‘im | qishloq | qishlog‘ | qishlog'im | qishlog‘ | qishlog‘ |
| qishlog‘i | qishloq | qishlog‘ | qishlog'i | qishlog‘ | qishlog‘ |
| qishloqlar | qishloq | · | · | · | · |
| qishloqqa | qishloq | · | · | · | · |
| burun | burun | · | · | · | · |
| burni | burun | · | burni | bur | bu |
| burnim | burun | · | burnim | burnim | bu |
| burunlar | burun | · | · | · | · |
| burundan | burun | · | · | · | · |
| o‘g‘il | o‘g‘il | · | · | o‘g‘ | · |
| o‘g‘li | o‘g‘il | · | o'g'li | o‘g‘ | o‘g‘l |
| o‘g‘lim | o‘g‘il | · | o'g'lim | o‘g‘ | o‘g‘l |
| o‘g‘illar | o‘g‘il | · | · | o‘g‘ | · |
| o‘g‘ilning | o‘g‘il | · | · | o‘g‘ | · |
| singil | singil | sing | · | · | · |
| singlisi | singil | singli | singl | sing | singli |
| singlim | singil | · | singlim | singl | singl |
| singillar | singil | · | · | · | · |
| singlingiz | singil | · | singli | singl | singl |
| quloq | quloq | · | · | · | qul |
| qulog‘i | quloq | · | qulog'i | qulog‘ | qulog‘ |
| qulog‘im | quloq | · | qulog'im | qulog‘ | qulog‘ |
| quloqlar | quloq | · | · | · | · |
| quloqqa | quloq | · | · | · | · |
| ko‘ngil | ko‘ngil | ko‘ng | · | · | · |
| ko‘ngli | ko‘ngil | ko‘ng | ko'ngli | ko‘ng | ko‘ngl |
| ko‘nglim | ko‘ngil | ko‘ngli | ko'nglim | ko‘ngl | ko‘ngl |
| ko‘ngildan | ko‘ngil | · | · | · | · |
| ko‘ngillar | ko‘ngil | · | ko'ngillamoq | · | · |
| og‘iz | og‘iz | · | · | og‘ | · |
| og‘zi | og‘iz | og‘z | og'zi | og‘z | og‘z |
| og‘zim | og‘iz | og‘z | og'zim | og‘z | og‘z |
| og‘izda | og‘iz | · | · | og‘ | · |
| og‘izlar | og‘iz | · | · | og‘ | · |
| o‘rtoq | o‘rtoq | · | · | o‘rt | o‘rt |
| o‘rtog‘i | o‘rtoq | o‘rtog‘ | o'rtog'i | o‘rtog‘ | o‘rtog‘ |
| o‘rtog‘im | o‘rtoq | o‘rtog‘ | o'rtog'im | o‘rtog‘ | o‘rtog‘ |
| o‘rtoqlar | o‘rtoq | · | · | o‘rt | · |
| o‘rtoqning | o‘rtoq | · | · | o‘rt | · |
| olim | olim | · | · | ol | ol |
| olimlar | olim | · | · | ol | oli |
| olimning | olim | · | · | ol | oli |
| olimlari | olim | · | · | · | · |
| olimga | olim | · | · | olimga | oli |
| dengiz | dengiz | de | · | den | · |
| dengizda | dengiz | de | · | den | · |
| dengizlar | dengiz | de | · | den | · |
| dengizi | dengiz | · | · | den | · |
| dengizdan | dengiz | de | · | den | · |
| ta’lim | ta’lim | ta’l | · | ta’ | ta’l |
| ta’limning | ta’lim | ta’l | · | ta’ | ta’li |
| ta’limda | ta’lim | ta’l | · | ta’ | ta’li |
| ta’limi | ta’lim | ta’l | · | ta’ | ta’l |
| ta’limga | ta’lim | ta’l | · | ta’limga | ta’li |
| bilim | bilim | bil | · | bil | bil |
| bilimlar | bilim | · | · | bil | bili |
| bilimi | bilim | bil | · | bili | bil |
| bilimga | bilim | bil | · | bilimga | bili |
| bilimning | bilim | bil | · | bil | bili |
| odam | odam | · | · | · | oda |
| odamlar | odam | · | · | · | oda |
| odamning | odam | · | · | · | oda |
| odami | odam | · | · | oda | oda |
| odamga | odam | · | · | odamga | oda |
| kiyim | kiyim | kiy | · | kiy | kiy |
| kiyimlar | kiyim | · | · | kiy | kiyi |
| kiyimi | kiyim | kiy | · | kiy | kiy |
| kiyimni | kiyim | kiy | · | kiy | kiyi |
| kiyimda | kiyim | kiy | · | kiy | kiyi |
| paxta | paxta | · | · | · | paxt |
| paxtani | paxta | · | · | · | · |
| paxtaning | paxta | · | · | · | · |
| paxtasi | paxta | · | · | · | · |
| paxtadan | paxta | · | · | · | · |
| dala | dala | · | · | · | dal |
| dalada | dala | · | · | · | · |
| dalalar | dala | · | · | · | dal |
| dalaning | dala | · | dalan | · | · |
| dalasi | dala | · | · | · | · |
| olma | olma | · | olmoq | ol | · |
| olmalar | olma | · | olmoq | ol | · |
| olmani | olma | · | olmoq | olmani | · |
| olmaning | olma | · | olmoq | ol | · |
| olmasi | olma | · | olmoq | ol | · |
| mehmon | mehmon | · | · | mehm | · |
| mehmonlar | mehmon | · | · | mehm | · |
| mehmonga | mehmon | · | · | mehm | · |
| mehmoni | mehmon | mehmo | · | mehmo | mehmo |
| mehmonning | mehmon | · | · | mehm | · |
| Toshkent | Toshkent | · | · | · | · |
| Toshkentda | Toshkent | · | · | · | · |
| Toshkentning | Toshkent | · | · | · | · |
| Toshkentga | Toshkent | · | · | Toshkentga | · |
| Toshkentdan | Toshkent | · | · | · | · |
| Navoiy | Navoiy | · | · | Navo | · |
| Navoiyning | Navoiy | · | · | Navo | · |
| Navoiyga | Navoiy | · | · | Navo | · |
| Navoiyni | Navoiy | · | · | Navo | · |
| Navoiydan | Navoiy | · | · | Navo | · |
| Samarqand | Samarqand | · | · | · | · |
| Samarqandda | Samarqand | · | · | · | · |
| Samarqandning | Samarqand | · | · | · | · |
| Samarqandga | Samarqand | · | · | Samarqandga | · |
| Samarqanddan | Samarqand | · | · | · | · |
| internet | internet | · | · | · | · |
| internetda | internet | · | · | · | · |
| internetdan | internet | · | · | · | · |
| internetga | internet | · | · | internetga | · |
| internetning | internet | · | · | · | · |
| kompyuter | kompyuter | · | · | · | kompyute |
| kompyuterlar | kompyuter | · | · | · | kompyute |
| kompyuterda | kompyuter | · | · | · | kompyute |
| kompyuteri | kompyuter | · | · | · | kompyute |
| kompyuterni | kompyuter | · | · | · | kompyute |
| yoz | yoz | · | · | · | · |
| yozdi | yoz | · | · | · | · |
| yozgan | yoz | · | · | · | · |
| yozadi | yoz | · | · | · | · |
| yozyapman | yoz | · | · | · | · |
| kel | kel | · | · | · | · |
| keldi | kel | · | · | · | · |
| kelgan | kel | · | · | · | · |
| keladi | kel | · | · | · | · |
| kelmoqda | kel | · | · | · | · |
| o‘qi | o‘qi | o‘q | · | o‘q | o‘q |
| o‘qidi | o‘qi | · | · | · | o‘q |
| o‘qigan | o‘qi | · | · | · | · |
| o‘qiydi | o‘qi | · | · | · | o‘qiy |
| o‘qiyapti | o‘qi | · | · | · | o‘q |
| ishla | ishla | · | · | ish | ishl |
| ishladi | ishla | · | · | ish | ishl |
| ishlagan | ishla | · | · | ish | · |
| ishlaydi | ishla | · | ishlaymoq | ish | ishlay |
| ishlayapti | ishla | · | ishlaymoq | ish | ishl |
| ber | ber | · | · | · | · |
| berdi | ber | · | · | rd | · |
| bergan | ber | · | · | rg | · |
| beradi | ber | · | · | rad | · |
| bermadi | ber | · | · | · | berma |
| ko‘r | ko‘r | · | · | ko‘ | ko‘ |
| ko‘rdi | ko‘r | · | · | ko‘ | ko‘ |
| ko‘rgan | ko‘r | · | · | · | · |
| ko‘radi | ko‘r | · | · | ko‘ | · |
| ko‘rmoqda | ko‘r | · | · | · | ko‘ |
| bil | bil | · | · | · | · |
| bildi | bil | · | · | · | · |
| biladi | bil | · | · | · | · |
| bilmaydi | bil | · | · | · | · |
| bilgan | bil | · | · | · | · |
| so‘ra | so‘ra | · | · | · | so‘r |
| so‘radi | so‘ra | so‘r | · | so‘ | so‘r |
| so‘ragan | so‘ra | · | · | · | · |
| so‘raydi | so‘ra | · | · | · | so‘ray |
| so‘rayapti | so‘ra | · | · | · | so‘r |
| tushun | tushun | · | · | · | · |
| tushundi | tushun | tushu | · | · | · |
| tushunadi | tushun | tushu | · | · | · |
| tushungan | tushun | tushu | · | · | · |
| tushunmadi | tushun | tushu | · | · | tushunma |
| yasha | yasha | · | · | · | yash |
| yashadi | yasha | yash | · | yash | yash |
| yashagan | yasha | · | · | · | · |
| yashaydi | yasha | · | · | · | yashay |
| yashayapti | yasha | · | · | · | yash |
