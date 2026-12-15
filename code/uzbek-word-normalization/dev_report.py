# -*- coding: utf-8 -*-
"""Точность алгоритма и открытых программ на материалах для разработки (не итоговая оценка)."""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dev_eval  # noqa: E402
import normalize  # noqa: E402
import tools  # noqa: E402

CACHE = os.path.join(os.environ.get("CS_WORKDIR", HERE), ".cache", "baseline_dev.json")


def baselines(forms):
    bl = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {"uma": {}, "uzl": {}}
    todo = [f for f in forms if f not in bl["uma"]]
    for f in todo:
        bl["uma"][f] = tools.uzmorph_lemma(tools.restyle(f, ("'", "'")))
        bl["uzl"][f] = tools.uzbeklemma(tools.restyle(f, ("'", "'")))
    if todo:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        json.dump(bl, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    return bl


HELD_OUT = {"UzUDT-45": "uzudt", "UT": "ut"}     # при проверке на наборе справочники собираются без него


def priors_dir(setname):
    import subprocess
    without = HELD_OUT.get(setname)
    if not without:
        return os.path.join(HERE, "data")
    d = os.path.join(os.environ.get("CS_WORKDIR", HERE), ".cache", "priors_no_" + without)
    subprocess.run([sys.executable, os.path.join(HERE, "build_priors.py"), "--without", without, "--out", d], check=True, capture_output=True)
    return d


def run(modes=("keep", "strip"), show=None, limit=60):
    dev = dev_eval.load_dev()
    uniq = {k: dev_eval.unique_pairs(v) for k, v in dev.items()}
    bl = baselines(sorted({f for v in uniq.values() for f, _, _ in v}))
    rows, errors = [], {}
    dirs = {k: priors_dir(k) for k in uniq}
    for mode in modes:
        normalize.VOICE_MODE = mode
        r = {}
        for k, v in uniq.items():
            normalize.set_priors(dirs[k])
            r[k] = dev_eval.accuracy(normalize.lemma, v)
        rows.append((f"алгоритм ({mode})", r))
        errors[mode] = {k: v[1] for k, v in r.items()}
    rows.append(("UzMorphAnalyser", {k: dev_eval.accuracy(lambda w: bl["uma"][w], v) for k, v in uniq.items()}))
    rows.append(("UzbekLemma", {k: dev_eval.accuracy(lambda w: bl["uzl"][w], v) for k, v in uniq.items()}))
    print(f"{'программа':20s} " + " ".join(f"{k:>9s}" for k in uniq))
    for name, r in rows:
        print(f"{name:20s} " + " ".join(f"{r[k][0] * 100:9.1f}" for k in uniq))
    if show:
        mode, setname = show
        normalize.VOICE_MODE = mode
        normalize.set_priors(dirs[setname])
        errs = errors[mode][setname]
        print(f"\nошибки алгоритма ({mode}) на {setname}: {len(errs)}; слово→эталон|ответ (? = нет в словаре)")
        print("; ".join(f"{f}→{g}|{a}{'' if normalize.normalize(f)['known'] else '?'}" for f, g, a, _ in errs[:limit]))
    normalize.set_priors(os.path.join(HERE, "data"))
    return errors
