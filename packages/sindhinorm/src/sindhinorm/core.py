"""sindhinorm: a corpus-guided, native-validated spelling normalizer for Sindhi (Arabic script).

Sindhi text typed on Urdu, Persian or Arabic keyboards mixes look-alike code points
(Farsi yeh ی for Sindhi ي, Urdu heh-goal ہ for ه, keheh ک or Arabic kaf ك for Sindhi ڪ) and
stray zero-width characters. Some of these are pure encoding variants; others are *different
Sindhi letters* (ک and ڪ are distinct letters: کي "to" vs ڪي "some"). A fixed character map
therefore either misses variants or corrupts real words.

sdnorm decides per **word**, using a frequency lexicon built from a Sindhi corpus:

* Letters are grouped into look-alike classes: yeh {ي ی ى ے}, heh {ه ھ ہ}, kaf {ڪ ک ك}.
* A word's candidate spellings are all combinations of class members at its class positions;
  the canonical spelling is the candidate most frequent in the lexicon.
* **Encoding-only** differences (ي/ی/ى, ه/ھ/ہ) are merged whenever the candidate is more
  frequent. A native reviewer judged these SAME in nearly all reviewed pairs.
* **Lexical** differences (any position involving ک, ڪ, ك or ے) are merged only when the
  rare form is at most ``lex_max_count`` times attested **and** the candidate is at least
  ``lex_ratio`` times more frequent, so that two real words (کي / ڪي) are never merged.
* Pairs a native reviewer judged DIFFERENT or UNSURE (``NATIVE_KEEP``) are never merged.
* Words absent from the lexicon get only the safest encoding folds (ی ى → ي, ہ → ه).
* Zero-width non-joiners/joiners that cannot affect shaping (next to a space, punctuation,
  a non-letter, a string edge, or another zero-width character) are removed; a ZWNJ between
  two letters is kept, because native review found those mark compound and ال-name joins.

Thresholds were fixed before evaluation. The evaluation (agreement with native judgements,
restoration of keyboard-substituted text) lives in the MorphoTok-SD-UR repository:
https://github.com/ArsalanKaleem/MorphoTok-SD-UR (``docs/sdnorm.md``).
"""

from __future__ import annotations

import gzip
import itertools
import json
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

ZWNJ, ZWJ = "‌", "‍"
CLASSES: dict[str, str] = {
    "ي": "yeh", "ی": "yeh", "ى": "yeh", "ے": "yeh",
    "ه": "heh", "ھ": "heh", "ہ": "heh",
    "ڪ": "kaf", "ک": "kaf", "ك": "kaf",
}  # fmt: skip
MEMBERS: dict[str, tuple[str, ...]] = {
    "yeh": ("ي", "ی", "ى", "ے"),
    "heh": ("ه", "ھ", "ہ"),
    "kaf": ("ڪ", "ک", "ك"),
}
LEXICAL = frozenset("ڪکكے")  # letters whose substitution can change the word
SAFE_OOV = {"ی": "ي", "ى": "ي", "ہ": "ه"}  # encoding folds applied to unknown words
MAX_CANDIDATES = 4096

# Keyboard mode (default since 0.2.0). Standard Sindhi uses ي, ه, ھ, ڪ and ک. The letters
# below are what Urdu, Persian or Arabic keyboards produce instead; they are rewritten only
# towards Sindhi letters, never written into a word.
NON_SINDHI: dict[str, tuple[str, ...]] = {
    "ی": ("ي",), "ى": ("ي",), "ے": ("ي",),
    "ہ": ("ه", "ھ"),
    "ك": ("ڪ", "ک"),
}  # fmt: skip
KEYBOARD_FOLD = {"ی": "ي", "ى": "ي", "ے": "ي", "ہ": "ه", "ك": "ڪ"}  # unknown words
KEHEH, SINDHI_KAF = "ک", "ڪ"  # an Urdu keyboard has no ڪ, so ڪ is often typed as ک
HEH_SHAPES = ("ه", "ھ")  # both used in Sindhi; merged only with fold_heh=True

# 0.3.0, urdu_letters=True: Urdu letters that stand in for Sindhi ones. Each has more than one
# possible Sindhi reading (ٹ is read as ٽ, or as ڻ, which it resembles), so they are rewritten
# only towards a spelling attested in the word list, never by a fixed map. Urdu aspirate digraphs
# (بھ, پھ ...) are deliberately not here: in Sindhi text they are almost always the other heh
# shape (پھرين for پهرين), not aspirates (docs/sdnorm.md, 0.3.0).
URDU_LETTERS: dict[str, tuple[str, ...]] = {"ٹ": ("ٽ", "ڻ"), "ڈ": ("ڊ", "ڏ"), "ڑ": ("ڙ",)}

# 0.3.0, sentence context. Pairs from NATIVE_KEEP whose first word contains a non-Sindhi letter
# and is exactly what an Urdu keyboard produces for the second. In isolation they are different
# words (Urdu تہ, کی); inside a clearly Sindhi sentence they are typing slips and are rewritten.
CONTEXT_PAIRS: dict[str, str] = {"تہ": "ته", "کی": "کي", "کئی": "ڪئي"}
# Evidence that a sentence is Sindhi: these words (after normalization), the signs ۾ and ۽, or
# a word with a letter Urdu does not use. Chosen so that Urdu text, or its keyboard look-alikes,
# cannot produce them (Urdu ہو, ہی, نہ, جو, جا normalize to Sindhi words, so they are left out).
SINDHI_WORDS = frozenset(
    "جي جون کي تي کان سان آهي آهن هئي هئا ٿو ٿي ٿا ٿيو ويو وئي هن پڻ جيڪو اهو ڪري ڪيو جنهن".split()
)
SINDHI_SIGNS = frozenset("۾۽")
SINDHI_ONLY_LETTERS = frozenset("ٻڄڃڇڏڊڌڍٽٿٺڀڦڻڳڱڙڪ")
# Evidence that a sentence is Urdu: words that keyboard-typed Sindhi cannot produce.
URDU_WORDS = frozenset("ہے ہیں کے سے نے اور یہ میں ہوں گیا والے".split())
SENTENCE_END = frozenset(".۔؟?!\n")
CONTEXT_MIN_SINDHI = 2  # tuned on dev data only (SiPOS dev, UD Sindhi dev, UD Urdu dev)

# Pairs (variant -> would-be canonical) that a native Sindhi reviewer judged DIFFERENT or
# UNSURE (review of 150 Wikipedia pairs, 2026-11-09; docs/findings_human_review.md §4), plus
# the 0.3.0 review below.
NATIVE_KEEP: frozenset[tuple[str, str]] = frozenset({
    ("جے", "جي"), ("ڪي", "کي"), ("کے", "کي"), ("کی", "کي"), ("ڪان", "کان"), ("تہ", "ته"),
    ("تھ", "ته"), ("کري", "ڪري"), ("كيو", "ڪيو"), ("کيو", "ڪيو"), ("ہے", "هي"), ("کئی", "ڪئي"),
    ("كئي", "ڪئي"), ("کئي", "ڪئي"), ("ڪيس", "کيس"), ("شاھھ", "شاهه"), ("کن", "ڪن"), ("كن", "ڪن"),
    ("ڪجھھ", "ڪجهه"), ("ڪجھہ", "ڪجهه"), ("ڪجهھ", "ڪجهه"), ("ڏڪڻ", "ڏکڻ"), ("کو", "ڪو"), ("کيل", "ڪيل"),
})  # fmt: skip
# 0.3.0: Urdu-letter rewrites a native reviewer judged DIFFERENT, a wrong word, or UNSURE
# (review of the 73 rewrites the rule makes in the word list, 2026-12-22; docs/sdnorm.md).
NATIVE_KEEP = NATIVE_KEEP | frozenset({
    ("لائٹ", "لائڻ"), ("بڑے", "بڙي"), ("پوٹا", "پوٽا"), ("پورٹ", "پورٽ"), ("پوٹن", "پوٽن"),
    ("ڏيٹ", "ڏيڻ"), ("کٹي", "کڻي"), ("گھٹي", "گھڻي"), ("سڈایو", "سڏايو"), ("ٹن", "ٽن"),
    ("ٹوٹ", "ٽوٽ"), ("ڄاٹ", "ڄاڻ"), ("ڳاٹيٽي", "ڳاڻيٽي"),
})  # fmt: skip


def is_word_char(c: str) -> bool:
    """Letters and combining marks form words; ZWNJ/ZWJ are handled separately."""
    return unicodedata.category(c)[0] in "LM"


def clean_zero_width(text: str) -> str:
    """Drop ZWNJ/ZWJ unless it sits directly between two word characters (one kept per run)."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c not in (ZWNJ, ZWJ):
            out.append(c)
            i += 1
            continue
        j = i
        while j < n and text[j] in (ZWNJ, ZWJ):
            j += 1
        run = text[i:j]
        left = out[-1] if out else ""
        right = text[j] if j < n else ""
        if left and right and is_word_char(left) and is_word_char(right) and ZWNJ in run:
            # a non-joiner between letters can change shaping; keep exactly one
            if unicodedata.category(left) != "Mn" and unicodedata.category(right) != "Mn":
                out.append(ZWNJ)
        i = j
    return "".join(out)


def tokens(text: str) -> Iterator[tuple[bool, str]]:
    """Split into (is_word, chunk) pieces; a ZWNJ between letters stays inside the word."""
    buf: list[str] = []
    word = None
    for i, c in enumerate(text):
        inside = is_word_char(c) or (
            c == ZWNJ and buf and word and i + 1 < len(text) and is_word_char(text[i + 1])
        )
        w = bool(inside)
        if word is None or w == word:
            buf.append(c)
        else:
            yield bool(word), "".join(buf)
            buf = [c]
        word = w
    if buf:
        yield bool(word), "".join(buf)


def build_lexicon(lines: Iterable[str]) -> Counter[str]:
    """Word frequencies after zero-width cleanup."""
    c: Counter[str] = Counter()
    for ln in lines:
        c.update(w for is_w, w in tokens(clean_zero_width(unicodedata.normalize("NFC", ln))) if is_w)
    return c


@dataclass
class Normalizer:
    """Corpus-guided word normalizer (see module docstring)."""

    lexicon: Counter[str]
    lex_ratio: float = 50.0
    lex_max_count: int = 100
    keep: frozenset[tuple[str, str]] = NATIVE_KEEP
    mode: str = "keyboard"  # "keyboard" (default since 0.2.0) or "frequency" (the 0.1.0 rules)
    fold_heh: bool = False  # keyboard mode: also merge ه/ھ spellings by frequency
    urdu_letters: bool = True  # keyboard mode (0.3.0): rewrite ٹ ڈ ڑ towards attested Sindhi spellings
    context: bool = True  # keyboard mode (0.3.0): fix تہ, کی, کئی inside clearly Sindhi sentences
    skip_urdu: bool = True  # keyboard mode (0.3.0): leave clearly Urdu sentences unchanged
    _cache: dict[str, tuple[str, str]] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if self.mode not in ("keyboard", "frequency"):
            raise ValueError(f"mode must be 'keyboard' or 'frequency', not {self.mode!r}")
        self._foreign = dict(NON_SINDHI)
        if self.mode == "keyboard" and self.urdu_letters:
            self._foreign.update(URDU_LETTERS)

    @classmethod
    def v020(cls, lexicon: Counter[str], **kw: object) -> Normalizer:
        """The 0.2.0 behaviour: keyboard mode without the 0.3.0 rules."""
        return cls(lexicon, urdu_letters=False, context=False, skip_urdu=False, **kw)  # type: ignore[arg-type]

    def candidates(self, word: str) -> Iterator[str]:
        """All spellings reachable by swapping look-alike letters (capped)."""
        slots = [MEMBERS[CLASSES[c]] if c in CLASSES else (c,) for c in word]
        if sum(len(s) > 1 for s in slots) > 8:
            yield word
            return
        for k, combo in enumerate(itertools.product(*slots)):
            if k >= MAX_CANDIDATES:
                return
            yield "".join(combo)

    def allowed(self, word: str, cand: str) -> bool:
        """Whether ``word`` may be rewritten as ``cand``."""
        if cand == word or (word, cand) in self.keep:
            return False
        f_w, f_c = self.lexicon.get(word, 0), self.lexicon.get(cand, 0)
        if f_c <= f_w:
            return False
        lexical = any(a != b and (a in LEXICAL or b in LEXICAL) for a, b in zip(word, cand, strict=True))
        if lexical:
            return f_w <= self.lex_max_count and f_c >= self.lex_ratio * max(f_w, 1)
        return True

    def decide(self, word: str) -> tuple[str, str]:
        """Canonical spelling of one word and the rule that produced it.

        Rules: ``no-variant-letters``, ``already-canonical`` (no more frequent variant),
        ``encoding-merge``, ``lexical-merge``, ``native-keep`` (blocked by a native judgement),
        ``lexical-guard`` (a more frequent variant exists but may be a different word),
        ``unknown-fold`` and ``unknown-kept`` (word not in the lexicon).
        """
        if not any(c in CLASSES or c in self._foreign for c in word):
            return word, "no-variant-letters"
        if self.mode == "keyboard":
            return self._decide_keyboard(word)
        return self._decide_frequency(word)

    def _keyboard_candidates(self, word: str) -> Iterator[str]:
        """Spellings reachable by replacing keyboard letters with Sindhi ones (capped)."""
        slots: list[tuple[str, ...]] = []
        for c in word:
            if c in self._foreign:
                slots.append(self._foreign[c])
            elif c == KEHEH:
                slots.append((KEHEH, SINDHI_KAF))
            elif self.fold_heh and c in HEH_SHAPES:
                slots.append(HEH_SHAPES)
            else:
                slots.append((c,))
        if sum(len(s) > 1 for s in slots) > 8:
            return
        for k, combo in enumerate(itertools.product(*slots)):
            if k >= MAX_CANDIDATES:
                return
            yield "".join(combo)

    def _decide_keyboard(self, word: str) -> tuple[str, str]:
        """Keyboard mode: rewrite only keyboard letters, only towards Sindhi letters."""
        f_w = self.lexicon.get(word, 0)
        foreign = any(c in self._foreign for c in word)
        ranked = sorted(self._keyboard_candidates(word), key=lambda x: -self.lexicon.get(x, 0))
        for cand in ranked:
            if cand == word:
                continue
            f_c = self.lexicon.get(cand, 0)
            if f_c == 0:
                break  # ranked by frequency: nothing attested is left
            if (word, cand) in self.keep:
                return word, "native-keep"  # a native speaker flagged this word: leave it alone
            lexical = any(a == KEHEH and b == SINDHI_KAF for a, b in zip(word, cand, strict=True))
            if lexical and not (f_w <= self.lex_max_count and f_c >= self.lex_ratio * max(f_w, 1)):
                continue
            if not foreign and f_c <= f_w:
                continue  # a word in Sindhi letters changes only towards a more frequent form
            return cand, "lexical-merge" if lexical else "encoding-merge"
        if foreign:
            folded = "".join(KEYBOARD_FOLD.get(c, c) for c in word)
            if folded == word:
                return word, "unknown-kept"  # only Urdu letters, none with an attested reading
            if (word, folded) not in self.keep:
                return folded, "unknown-fold"
            return word, "native-keep"
        better = any(self.lexicon.get(c, 0) > f_w for c in ranked if c != word)
        if better:
            return word, "lexical-guard"
        return word, "unknown-kept" if f_w == 0 else "already-canonical"

    def _decide_frequency(self, word: str) -> tuple[str, str]:
        """Frequency mode: the 0.1.0 rules (most frequent look-alike spelling wins)."""
        ranked = sorted(self.candidates(word), key=lambda x: -self.lexicon.get(x, 0))
        best = next((c for c in ranked if self.allowed(word, c)), word)
        if best != word:
            lexical = any(a != b and (a in LEXICAL or b in LEXICAL) for a, b in zip(word, best, strict=True))
            return best, "lexical-merge" if lexical else "encoding-merge"
        if self.lexicon.get(word, 0) == 0:
            folded = "".join(SAFE_OOV.get(c, c) for c in word)
            if folded != word and (word, folded) not in self.keep:
                return folded, "unknown-fold"
        top = next(
            (c for c in ranked if c != word and self.lexicon.get(c, 0) > self.lexicon.get(word, 0)), None
        )
        if top is not None:
            return word, "native-keep" if (word, top) in self.keep else "lexical-guard"
        return word, "unknown-kept" if self.lexicon.get(word, 0) == 0 else "already-canonical"

    def _decide_cached(self, word: str) -> tuple[str, str]:
        if word not in self._cache:
            self._cache[word] = self.decide(word)
        return self._cache[word]

    def normalize_word(self, word: str) -> str:
        """Canonical spelling of one word, without sentence context."""
        return self._decide_cached(word)[0]

    def sentence_language(self, pieces: list[tuple[bool, str]]) -> str:
        """``"sd"``, ``"ur"`` or ``""`` (unclear) for one sentence, from fixed evidence words.

        Sindhi evidence: a word in ``SINDHI_WORDS`` (after normalization), a word with a letter
        Urdu does not use, or the sign ۾ or ۽. Urdu evidence: a word in ``URDU_WORDS``. A sentence
        is Sindhi with at least ``CONTEXT_MIN_SINDHI`` Sindhi and no Urdu evidence, and Urdu
        with at least two Urdu and no Sindhi evidence.
        """
        sd = ur = 0
        for is_w, w in pieces:
            if not is_w:
                sd += sum(c in SINDHI_SIGNS for c in w)
            elif w in URDU_WORDS:
                ur += 1
            elif self.normalize_word(w) in SINDHI_WORDS or any(c in SINDHI_ONLY_LETTERS for c in w):
                sd += 1
        if sd >= CONTEXT_MIN_SINDHI and ur == 0:
            return "sd"
        if ur >= 2 and sd == 0:
            return "ur"
        return ""

    def _process(self, text: str) -> list[tuple[bool, str, str, str]]:
        """(is_word, input, output, rule) for every piece of ``text``."""
        text = clean_zero_width(unicodedata.normalize("NFC", text))
        pieces = list(tokens(text))
        use_ctx = self.mode == "keyboard" and (self.context or self.skip_urdu)
        out: list[tuple[bool, str, str, str]] = []
        start = 0
        for i, (is_w, w) in enumerate(pieces):
            end = i == len(pieces) - 1 or (not is_w and any(c in SENTENCE_END for c in w))
            if not end:
                continue
            sent = pieces[start : i + 1]
            start = i + 1
            lang = self.sentence_language(sent) if use_ctx else ""
            for s_is_w, s_w in sent:
                if not s_is_w:
                    out.append((False, s_w, s_w, ""))
                elif lang == "ur" and self.skip_urdu:
                    out.append((True, s_w, s_w, "urdu-sentence"))
                elif lang == "sd" and self.context and s_w in CONTEXT_PAIRS:
                    out.append((True, s_w, CONTEXT_PAIRS[s_w], "context-merge"))
                else:
                    o, rule = self._decide_cached(s_w)
                    out.append((True, s_w, o, rule))
        return out

    def explain(self, text: str) -> list[dict]:
        """Per-word decisions for ``text``: input, output, rule and lexicon counts."""
        return [
            {
                "word": w,
                "output": o,
                "rule": rule,
                "count_in": self.lexicon.get(w, 0),
                "count_out": self.lexicon.get(o, 0),
            }
            for is_w, w, o, rule in self._process(text)
            if is_w
        ]

    def normalize(self, text: str) -> str:
        """NFC, zero-width cleanup, then per-word normalization (with sentence context)."""
        return "".join(o for _, _, o, _ in self._process(text))

    def save(self, path: Path, min_count: int = 2) -> None:
        """Write the lexicon (counts ≥ ``min_count``) as JSON."""
        data = {w: n for w, n in self.lexicon.items() if n >= min_count}
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path, **kw: float) -> Normalizer:
        """Load a lexicon written by :meth:`save` (plain or ``.gz``)."""
        raw = path.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        return cls(Counter(json.loads(raw.decode("utf-8"))), **kw)  # type: ignore[arg-type]

    @classmethod
    def default(cls, **kw: float) -> Normalizer:
        """Normalizer with the bundled lexicon (Sindhi Wikipedia 2023-11-01, words seen ≥ 2 times)."""
        raw = resources.files("sindhinorm").joinpath("data/sd_lexicon.json.gz").read_bytes()
        return cls(Counter(json.loads(gzip.decompress(raw).decode("utf-8"))), **kw)  # type: ignore[arg-type]
