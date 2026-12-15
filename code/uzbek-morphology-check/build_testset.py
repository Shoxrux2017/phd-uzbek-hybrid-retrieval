# -*- coding: utf-8 -*-
"""Проверочный набор: 45 слов, у каждого 4 формы. Ответы составлены ДО запуска программ (Claude, 15.12.2026);
автор (носитель языка) должен их подтвердить. Апостроф в o‘, g‘ — U+2018, знак ъ/ʼ в ta’lim — U+2019."""
import csv
G = {
 "обычные": {
  "kitob": "kitobi kitoblar kitobimiz kitoblarimizdan", "maktab": "maktabda maktablar maktabimizning maktablardagi",
  "bola": "bolalar bolaning bolasi bolalarimizga", "davlat": "davlatlar davlatning davlatimiz davlatga",
  "qonun": "qonunlar qonuni qonunlarga qonunning", "o‘qituvchi": "o‘qituvchilar o‘qituvchining o‘qituvchimiz o‘qituvchisi",
  "til": "tillar tilida tilimiz tilning", "uy": "uyda uylar uyimiz uylarimizda",
  "talaba": "talabalar talabaning talabasi talabalarga", "gazeta": "gazetalar gazetada gazetasi gazetaning"},
 "чередование": {
  "shahar": "shahri shahridagi shaharlar shaharda", "yurak": "yuragi yuragim yuraklar yurakdan",
  "qishloq": "qishlog‘im qishlog‘i qishloqlar qishloqqa", "burun": "burni burnim burunlar burundan",
  "o‘g‘il": "o‘g‘li o‘g‘lim o‘g‘illar o‘g‘ilning", "singil": "singlisi singlim singillar singlingiz",
  "quloq": "qulog‘i qulog‘im quloqlar quloqqa", "ko‘ngil": "ko‘ngli ko‘nglim ko‘ngildan ko‘ngillar",
  "og‘iz": "og‘zi og‘zim og‘izda og‘izlar", "o‘rtoq": "o‘rtog‘i o‘rtog‘im o‘rtoqlar o‘rtoqning"},
 "ложный аффикс": {
  "olim": "olimlar olimning olimlari olimga", "dengiz": "dengizda dengizlar dengizi dengizdan",
  "ta’lim": "ta’limning ta’limda ta’limi ta’limga", "bilim": "bilimlar bilimi bilimga bilimning",
  "odam": "odamlar odamning odami odamga", "kiyim": "kiyimlar kiyimi kiyimni kiyimda",
  "paxta": "paxtani paxtaning paxtasi paxtadan", "dala": "dalada dalalar dalaning dalasi",
  "olma": "olmalar olmani olmaning olmasi", "mehmon": "mehmonlar mehmonga mehmoni mehmonning"},
 "имена и заимствования": {
  "Toshkent": "Toshkentda Toshkentning Toshkentga Toshkentdan", "Navoiy": "Navoiyning Navoiyga Navoiyni Navoiydan",
  "Samarqand": "Samarqandda Samarqandning Samarqandga Samarqanddan", "internet": "internetda internetdan internetga internetning",
  "kompyuter": "kompyuterlar kompyuterda kompyuteri kompyuterni"},
 "глаголы": {
  "yoz": "yozdi yozgan yozadi yozyapman", "kel": "keldi kelgan keladi kelmoqda", "o‘qi": "o‘qidi o‘qigan o‘qiydi o‘qiyapti",
  "ishla": "ishladi ishlagan ishlaydi ishlayapti", "ber": "berdi bergan beradi bermadi", "ko‘r": "ko‘rdi ko‘rgan ko‘radi ko‘rmoqda",
  "bil": "bildi biladi bilmaydi bilgan", "so‘ra": "so‘radi so‘ragan so‘raydi so‘rayapti",
  "tushun": "tushundi tushunadi tushungan tushunmadi", "yasha": "yashadi yashagan yashaydi yashayapti"},
}
with open("testset.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["category", "lemma", "word"])
    n = 0
    for c, d in G.items():
        for lem, forms in d.items():
            for x in [lem] + forms.split():
                w.writerow([c, lem, x]); n += 1
print(n, "слов,", sum(len(d) for d in G.values()), "лексем")
