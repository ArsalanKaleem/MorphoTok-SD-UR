"""Write expected outputs for the JavaScript parity test.

Covers every lexicon word, keyboard-substituted forms, and random texts with zero-width
characters and punctuation.

    python packages/sindhinorm/playground/make_parity_cases.py OUT.json
"""

from __future__ import annotations

import json
import random
import sys

import sindhinorm

norm = sindhinorm.default_normalizer()
words = list(norm.lexicon)
sub = str.maketrans({"ي": "ی", "ه": "ہ", "ڪ": "ک"})
urdu = str.maketrans({"ٽ": "ٹ", "ڊ": "ڈ", "ڙ": "ڑ", "ڻ": "ٹ", "ڏ": "ڈ"})
rng = random.Random(7)
variants = []
for w in words:
    variants.append(w.translate(sub))
    variants.append(w.replace("ي", "ى").replace("ه", "ھ"))
    if w.translate(urdu) != w:
        variants.append(w.translate(urdu).translate(sub))
    chars = list(w)
    for i, c in enumerate(chars):
        if c in sindhinorm.CLASSES and rng.random() < 0.5:
            chars[i] = rng.choice(sindhinorm.MEMBERS[sindhinorm.CLASSES[c]])
    variants.append("".join(chars))
all_words = sorted(set(words) | set(variants))
# words that drive the 0.3.0 sentence rules, drawn often so that texts exercise them
context_words = sorted(sindhinorm.CONTEXT_PAIRS) + "جي کي آهي آهن ۾ ۽ ہے ہیں کے سے نے اور یہ میں".split()
pieces = ["\u200c", "\u200d", " ", "، ", ". ", "\n", "ءَ", "123", "abc", "\u200c\u200c", "؟"]
texts = []
for _ in range(3000):
    parts = []
    for _ in range(rng.randint(1, 12)):
        parts.append(rng.choice(context_words if rng.random() < 0.4 else all_words))
        parts.append(rng.choice(pieces))
    texts.append("".join(parts))
MODES = {  # name -> Normalizer options (the JS port uses the camelCase spelling)
    "keyboard": {"mode": "keyboard"},
    "frequency": {"mode": "frequency"},
    "keyboard_foldheh": {"mode": "keyboard", "fold_heh": True},
    "v020": {"mode": "keyboard", "urdu_letters": False, "context": False, "skip_urdu": False},
}
cases: dict = {"modes": {}}
for name, opts in MODES.items():
    n = sindhinorm.Normalizer(norm.lexicon, **opts)
    cases["modes"][name] = {
        "options": opts,
        "words": [[w, *n.decide(w)] for w in all_words],
        "texts": [[t, n.normalize(t), n.explain(t)] for t in texts],
    }
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(cases, f, ensure_ascii=False)
print(len(all_words), "words,", len(texts), "texts, modes:", ", ".join(MODES))
