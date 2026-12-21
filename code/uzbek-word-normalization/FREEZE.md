# Заморозка перед итоговой оценкой

С этого момента алгоритм, словарь, протокол и ответы набора Б не меняются. Итоговая оценка (`evaluate.py`) запускается один раз и перед запуском сверяет эти контрольные суммы.

Перед заморозкой (21.12.2026): правило для понудительного залога — снимается (`VOICE_MODE = "strip"`, ANNOTATION_GUIDE.md 1.1). Знак апострофа для UzMorphAnalyser, UzbekLemma и GibridStemUz: U+0027 (выбран на открытых данных, DEV_NOTES.md). GibridStemUz 1.1.0, коммит 23da0ab, без папки outputs/. Лист набора Б сохранён автором 20.12.2026 в 21:34; 21.12.2026 автор подтвердил, что после смены правила исправлять в нём нечего. Справочники data/lemma_counts.tsv и data/form_lemma.tsv собраны только из открытых данных (UT и 45 предложений UzUDT).

```json
{
 "когда": "2026-12-21T06:28:03",
 "sha256": {
  "normalize.py": "fb473acbda448ce6d334a35bdbe3d7bb01da463bb110cbc65f0bcf8400e77da9",
  "data/lexicon.tsv": "263461e36e3b3c0aac3a946eeffe99f7e33a95df73ec5c580b401f0a03b76c86",
  "data/lemma_counts.tsv": "305be6a0b3e9f963a4e1a860de753e98584fe6bd30f468203d8438a5390e98ac",
  "data/form_lemma.tsv": "c15eac82d6ec8ea5265149d7ab0948ddcfa19621b03924e67a195144d1c55536",
  "udlib.py": "ef344f651426ab8f72251a8244583b20e5bc17aa1094521971ef02e8c5583e76",
  "tools.py": "22ceb0d51e971955d7d399b3936b254a0512cd0ca4cc86d5d12ce03d7bf49ce3",
  "evaluate.py": "1772510eaa97c472a34bdcfb4b87a3efb5362ce17962db7f530f2b06ae0c863e",
  "build_lexicon.py": "d0a3555c0aabf9c61eeef613d1ab990cdbb2033ecf047b6fccd36030c3000880",
  "build_priors.py": "e3fc0241cf7452003f74fb839897a9faebb27d98b2ccbf0b5d90412ce3703502",
  "EVAL_PROTOCOL.md": "a889008408a0b9b1f92bd03de1a16e0eed91e313bb7fed5f2652ecfe550b49d6",
  "ANNOTATION_GUIDE.md": "f70ea3e2f2c787a07b6c07d2e215cc6f168c02d5f5be1d2dff7cb1d902709776",
  "data/dev_vocab_hashes.txt": "5bb8f70e34dbeda22c309abf63a2c7b430979378f256b64832f47ff85b4cfbf4",
  "data/seen_closed_hashes.txt": "b6dfed1edae53351fd139540e05c1ca64fc1c6d1fa82623c7b818950f0ed1f31",
  "fetch_gibridstemuz.py": "7a971d5023a0c00f025bedaf91fb8d439746d44d1408f69c8e1786e41e4679ab",
  "ext/gibridstemuz/gsu/analyzer.py": "16d9f20609fd668fa2567f37ea99c01431c9be7e072b82dc719c4092ecc6e240",
  "ext/gibridstemuz/gsu/api.py": "72b3a6dea23190a43d8bfd5b2e69353e3aae91a64500f73b66aa57ea65bf4618",
  "ext/gibridstemuz/gsu/lexicon.py": "596a536b9c02d2235daced7ca88f1df35eb67735d612450cc7b693729e9439dc",
  "ext/gibridstemuz/lexicon/morphodb_lexicon.json": "a308f199e7ee4cd33b8efc26b0ff37d6123afca411174738f6ecd4ce538ea124",
  "ext/gibridstemuz/models/weights_uzudt.json": "a0283b87d4430dd76a82d209916c44492769ce3e8e6e6bd6bf1137e7dde9f75a",
  "ext/gibridstemuz/pav/pav_stats.json": "83ec709e629326b411fe2c372e1bb1d5ac0103ebd4c639ce4642a5df54e5aa76",
  "ud_data/uzudt_closed.conllu": "99161c42806bd4f213e35da1cd7380d308fc17c659e760376a5ba5faab821666",
  "local/setB_sheet.xlsx": "fea8be640b2472a378ce7f4258b5b62ec7ca97f58ea0f9930449f79fac1a3506"
 }
}
```
