#!/usr/bin/env python3
"""Builds Tongues' sentence decks (cloze/data/<lang>.json) from Tatoeba exports.

  python3 build_decks.py TATOEBA_DIR [lang ...]

TATOEBA_DIR holds the unpacked per-language exports from downloads.tatoeba.org/exports/per_language/:
<lang>_sentences.tsv, <lang>-eng_links.tsv and eng_sentences.tsv. Polish also needs pl_50k.txt
(FrequencyWords, OpenSubtitles 2018) and the simplemma package.

Each item is [sentence, english, offset of the gap word, gap word, its frequency rank, tatoeba id].
A deck only ever grows: every sentence already in it stays, because the app saves progress by sentence id.
New ones are spread over sentence lengths (Polish: over CEFR levels), leave out near-copies of a sentence
already taken (the same words with another name), and use each gap word at most GAP_MAX times.
"""
import json, math, re, sys, unicodedata
from collections import Counter
from pathlib import Path

META = {
    "pol": ("Polish", "pl-PL"), "deu": ("German", "de-DE"),
    "nob": ("Norwegian", "nb-NO"), "cym": ("Welsh", "cy-GB"),
}
COUNT = 20000
WORDS = 12000      # a sentence qualifies if all its words are among this many commonest
GAP_MAX = 12
NAME_SHARE = .12   # Tom, Mary and friends: at most about one new sentence in eight
# share of the deck per sentence length (words): a few short ones to start, most in the middle, some long
BANDS = [((3, 4), .12), ((5, 6), .28), ((7, 8), .28), ((9, 11), .22), ((12, 16), .10)]
WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
NAMES = {"tom", "mary", "john", "alice", "jack", "ken", "bob", "tony", "mike", "jim", "lucy", "emily", "bill"}


def toks(s):
    return WORD_RE.findall(unicodedata.normalize("NFC", s).lower().replace("’", "'"))


def load(tsv, lang=None):
    out = {}
    with open(tsv, encoding="utf8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3 and (lang is None or p[1] == lang):
                out[int(p[0])] = p[2].replace("\u200b", "")     # stray zero-width spaces
    return out


def linked(src: Path, code: str, eng: dict):
    """Sentences of the language, and the English for those that have one."""
    sents = load(src / f"{code}_sentences.tsv", code)
    en_of = {}
    with open(src / f"{code}-eng_links.tsv", encoding="utf8") as f:
        for line in f:
            a, b = map(int, line.split("\t")[:2])
            if a in sents and b in eng and a not in en_of:
                en_of[a] = eng[b]
    return sents, en_of


def near_key(t):
    """The same for sentences that differ only in a name, capitals or punctuation."""
    return " ".join("@" if w in NAMES else w for w in t)


def gap_words(s, rank_of):
    """Words that could be the gap, rarest first: (rank, match). rank_of gives None for unusable words."""
    out = []
    for m in WORD_RE.finditer(s):
        w = m.group().lower().replace("’", "'")
        r = rank_of(w) if len(w) > 1 else None
        if r is not None:
            out.append((r, m))
    return sorted(out, key=lambda x: (-x[0], x[1].start()))


def grow(kept, pools, quotas, total):
    """Adds sentences to the kept ones until each group has its quota, then fills up to total.
    kept: [(group, item)]; pools: per group, [(sentence, english, id, tokens, gaps)] in order of preference."""
    chosen = list(kept)
    have = Counter(g for g, _ in kept)
    keys = {near_key(toks(it[0])) for _, it in kept}
    gaps = Counter(it[3].lower() for _, it in kept)
    named = 0
    pools = [iter(p) for p in pools]

    def take(g, want):
        nonlocal named
        for s, en, sid, t, cand in pools[g]:
            if want <= 0:
                return
            key, name = near_key(t), any(w in NAMES for w in t)
            gap = next((m for _, m in cand if gaps[m.group().lower()] < GAP_MAX), None)
            if key in keys or gap is None or (name and named >= total * NAME_SHARE):
                continue
            keys.add(key); gaps[gap.group().lower()] += 1; named += name
            chosen.append((g, [s, en, gap.start(), gap.group(), 0, sid]))
            have[g] += 1; want -= 1

    for g, q in enumerate(quotas):
        take(g, min(q - have[g], total - len(chosen)))
    for g in sorted(range(len(quotas)), key=lambda g: -quotas[g]):   # some groups ran short: fill from the rest
        take(g, total - len(chosen))
    return chosen


def finish(code, items, old, **extra):
    freq = Counter(w for it in items for w in toks(it[0]))
    words = [w for w, _ in freq.most_common() if w not in NAMES and len(w) > 1]
    rank = {w: i for i, w in enumerate(words)}
    for it in items:
        it[4] = rank.get(it[3].lower().replace("’", "'"), len(words))
    return {"lang": code, "name": META[code][0], "voice": META[code][1], "count": len(items),
            "v": (old or {}).get("v", 1) + 1, "credit": "Sentences from Tatoeba (tatoeba.org), CC-BY 2.0 FR",
            **extra, "words": words, "items": items}


def build(src: Path, code: str, eng: dict, old: dict | None):
    from cefr_pl import proper_nouns
    sents, en_of = linked(src, code, eng)
    # a name makes a poor gap. Only Norwegian: German capitalises every noun, Welsh has too few sentences to tell
    prop = proper_nouns(sents.values(), None) if code == "nob" else set()
    old_items = old["items"] if old else []
    old_ids = {it[5] for it in old_items}
    band = lambda n: next((i for i, ((_, hi), _) in enumerate(BANDS) if n <= hi), len(BANDS) - 1)
    cand = []
    for sid in sorted(en_of):           # oldest ids first: the most checked sentences win near-copies
        s = unicodedata.normalize("NFC", sents[sid].strip())
        t = toks(s)
        if sid in old_ids or not 3 <= len(t) <= 16 or len(s) > 95 or re.search(r"\d|[\"“”„«»()\[\]]", s):
            continue
        cand.append((s, en_of[sid], sid, t))
    freq = Counter(w for c in cand for w in c[3])
    freq.update(w for it in old_items for w in toks(it[0]))
    words = [w for w, _ in freq.most_common() if w not in NAMES and len(w) > 1][:WORDS]
    rank = {w: i for i, w in enumerate(words)}
    pools = [[] for _ in BANDS]
    for s, en, sid, t in cand:
        if sum(w in NAMES for w in t) > 1 or any(w not in rank and w not in NAMES and len(w) > 1 for w in t):
            continue
        pools[band(len(t))].append((s, en, sid, t, gap_words(s, lambda w: None if w in prop else rank.get(w))))
    for p in pools:
        p.sort(key=lambda x: (x[2] * 2654435761) % 2**32)     # a fixed shuffle, so difficulty is mixed
    kept = [(band(len(toks(it[0]))), it) for it in old_items]
    chosen = grow(kept, pools, [round(COUNT * share) for _, share in BANDS], COUNT)
    return finish(code, [it for _, it in chosen], old)


# Polish uses absolute CEFR levels (cefr_pl.py): sentences per level in the deck
POL_QUOTA = [3000, 4500, 5000, 4500, 3000]
POL_BAD = {"ziri", "rima", "skura", "yanni", "mennad", "baya", "sami", "layla", "taninna", "nuja", "sharif",
           "czarnuch", "czarnuchem"}   # and a slur


def build_pol(src: Path, eng: dict, old: dict | None):
    """Polish deck on true levels: up to 25 words, wide vocabulary, each sentence tagged A1–C1 by cefr_pl."""
    from cefr_pl import Scorer, proper_nouns
    sents, en_of = linked(src, "pol", eng)
    with open(src / "pl_50k.txt", encoding="utf8") as f:
        sc = Scorer(f, (w for s in sents.values() for w in toks(s)))
    prop = proper_nouns(sents.values(), None) | NAMES
    old_items = old["items"] if old else []
    old_ids = {it[5] for it in old_items}
    pools = [[] for _ in POL_QUOTA]
    for sid in sorted(en_of):
        s = unicodedata.normalize("NFC", sents[sid].strip())
        if sid in old_ids or len(s) > 170 or re.search(r"\d|[\"“”„«»()\[\]'’]", s):
            continue
        t = toks(s)
        if not 3 <= len(t) <= 25 or any(w in POL_BAD for w in t) or sum(w in prop for w in t) > 1:
            continue
        r = sc.level(t, NAMES, prop)
        if r is not None:
            pools[r[0]].append((s, en_of[sid], sid, t, gap_words(s, lambda w: None if w in prop else sc.rank(w))))
    for p in pools:
        p.sort(key=lambda x: (x[2] * 2654435761) % 2**32)     # a fixed shuffle
    kept = [(int(l), it) for l, it in zip(old["lv"], old_items)] if old else []
    chosen = grow(kept, pools, POL_QUOTA, COUNT)
    got = Counter(g for g, _ in chosen)
    print("  " + ", ".join(f"{n}: {got[i]} (of {len(pools[i])} spare)" for i, n in enumerate("A1 A2 B1 B2 C1".split())))
    return finish("pol", [it for _, it in chosen], old, levels="absolute", lv="".join(str(g) for g, _ in chosen))


def main():
    src = Path(sys.argv[1])
    codes = sys.argv[2:] or list(META)
    eng = load(src / "eng_sentences.tsv", "eng")
    data = Path(__file__).resolve().parent.parent / "data"
    for code in codes:
        f = data / f"{code}.json"
        old = json.loads(f.read_text(encoding="utf8")) if f.exists() else None
        d = build_pol(src, eng, old) if code == "pol" else build(src, code, eng, old)
        f.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf8")
        L = sorted(len(toks(it[0])) for it in d["items"])
        print(f"{code}: {d['count']} sentences ({d['count'] - len(old['items'] if old else [])} new), "
              f"{len({it[3].lower() for it in d['items']})} gap words, words/sentence median {L[len(L)//2]}, "
              f"10–90% {L[len(L)//10]}–{L[len(L)*9//10]}, {f.stat().st_size//1024} KB")


if __name__ == "__main__":
    main()
