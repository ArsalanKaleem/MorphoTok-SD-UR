# sindhinorm

Spelling normalization for Sindhi text typed on mixed keyboards. No dependencies, Python ≥ 3.10.

Sindhi text often mixes look-alike Unicode letters from Urdu, Persian and Arabic keyboards:
Farsi yeh **ی** or alef maksura **ى** for Sindhi **ي**, Urdu heh-goal **ہ** or do-chashmi **ھ** for
**ه**, keheh **ک** or Arabic kaf **ك** for **ڪ**, plus stray zero-width characters. They look the
same but are different characters to software, so search, counting and NLP models treat one
word as several.

A fixed character map does not work for Sindhi, because **ک and ڪ are both real Sindhi
letters**: کي ("to") and ڪي ("some") are different words. sindhinorm decides **per word**: it
replaces only the letters a non-Sindhi keyboard produces, uses how often each spelling occurs in
Sindhi Wikipedia to choose between Sindhi letters, and never merges a pair that a native Sindhi
speaker judged to be different words. Text already written in Sindhi letters is left alone.

```bash
pip install sindhinorm
```

Try it without installing: [sindhinorm Playground](https://arsalankaleem.me/MorphoTok-SD-UR/).

```python
from sindhinorm import Normalizer, default_normalizer, explain, normalize

normalize("هي ڪتاب آهی")  # 'هي ڪتاب آهي' (Farsi yeh fixed)
normalize("ڪي کي")  # 'ڪي کي' (two different words: left alone)
normalize("هن چيو تہ ٹنڈو ۾ آهي")  # 'هن چيو ته ٽنڊو ۾ آهي' (0.3.0: Urdu letters, context)
normalize("یہ کتاب میں نے پڑھی ہے")  # unchanged: an Urdu sentence is left alone

explain("ہن آهی کري کتاب")
# [{'word': 'ہن',   'output': 'هن',   'rule': 'encoding-merge', 'count_in': 0,  'count_out': 22047},
#  {'word': 'آهی',  'output': 'آهي',  'rule': 'encoding-merge', 'count_in': 0,  'count_out': 62425},
#  {'word': 'کري',  'output': 'کري',  'rule': 'native-keep',    'count_in': 14, 'count_out': 14},
#  {'word': 'کتاب', 'output': 'ڪتاب', 'rule': 'lexical-merge',  'count_in': 16, 'count_out': 6786}]

lexicon = default_normalizer().lexicon
Normalizer(lexicon, fold_heh=True)  # also merge the two heh shapes (ھن -> هن) by frequency
Normalizer(lexicon, mode="frequency")  # the 0.1.0 rules, for reproducing earlier results
Normalizer.v020(lexicon)  # the 0.2.0 rules (no Urdu letters, no sentence context)
```

Command line:

```bash
sindhinorm < input.txt > output.txt
sindhinorm input.txt -o output.txt
sindhinorm explain "ہن آهی کري"
sindhinorm --fold-heh < input.txt > output.txt
sindhinorm --mode frequency < input.txt > output.txt     # 0.1.0 rules
sindhinorm --no-urdu-letters --no-context --keep-urdu < input.txt > output.txt   # 0.2.0 rules
sindhinorm build-lexicon my_corpus.txt -o my_lexicon.json.gz   # your own word counts
sindhinorm -l my_lexicon.json.gz < input.txt > output.txt
```

## Rules (keyboard mode, the default since 0.2.0)

1. Unicode NFC. Zero-width non-joiners and joiners are removed unless a ZWNJ sits between
   two letters (native review found those mark compound and ال-name joins).
2. Only letters that Urdu, Persian or Arabic keyboards produce instead of Sindhi ones are
   rewritten: ی ى ے → ي, ہ → ه or ھ, ك → ڪ or ک. These letters are never written into a word.
3. Where there is a choice of Sindhi letter, the spelling more frequent in Sindhi Wikipedia wins.
4. An Urdu keyboard has no ڪ, so ک is often typed for it. ک → ڪ is allowed only if the typed
   form occurs ≤ 100 times **and** the other form is ≥ 50× more frequent.
5. A word written entirely in Sindhi letters is otherwise left as it is. Both heh shapes
   (ه, ھ) are used in Sindhi; `fold_heh=True` merges them by frequency.
6. 37 pairs judged different or unsure by a native reviewer are never merged (24 from the
   0.1.0 review, 13 Urdu-letter rewrites from the 0.3.0 review).
7. Words not in the word list get the usual Sindhi letter for each keyboard letter
   (ی ى ے → ي, ہ → ه, ك → ڪ).
8. *(0.3.0)* Urdu letters ٹ ڈ ڑ, typed for ٽ ڊ ڙ (or the look-alikes ڻ ڏ), are rewritten
   only towards a spelling in the word list: ٹنڈو → ٽنڊو, ماٹھو → ماڻھو. Otherwise they are kept.
9. *(0.3.0)* Text is split into sentences. In a sentence with clear Sindhi evidence (at least
   two of: words such as آهي, جي, کان; the signs ۾ ۽; letters Urdu does not use) and no Urdu
   evidence, the Urdu-keyboard forms تہ, کی, کئی become ته, کي, ڪئي. Alone, they are left as
   typed, because they are real Urdu words.
10. *(0.3.0)* A sentence with clear Urdu evidence (ہے, ہیں, کے, سے, نے ...) and no Sindhi
   evidence is left unchanged.

`mode="frequency"` restores the 0.1.0 rules: the most frequent look-alike spelling wins, in
either direction. `explain` reports which rule decided each word: `encoding-merge`,
`lexical-merge`, `native-keep`, `lexical-guard` (a more frequent variant exists but may be another
word), `already-canonical`, `no-variant-letters`, `unknown-fold`, `unknown-kept`,
`context-merge` (rule 9) or `urdu-sentence` (rule 10). Each 0.3.0 rule can be switched off:
`urdu_letters=False`, `context=False`, `skip_urdu=False`.

## How well it works

Measured with the bundled word list (details and scripts:
[MorphoTok-SD-UR, docs/sdnorm.md](https://github.com/ArsalanKaleem/MorphoTok-SD-UR/blob/main/docs/sdnorm.md)):

| Test | 0.2.0 (default) | 0.1.0 rules |
|---|---|---|
| UD Sindhi test, every ي typed as ی: altered words restored | **94.9%** | 94.0% |
| Same words, one random letter changed (control): "restored" | 0.3% | 0.4% |
| Clean UD Sindhi words changed | **0.03%** | 1.35% |
| Clean Sindhi news (SiPOS, 293,683 tokens) changed | **0.002%** | 0.39% |

0.3.0 against 0.2.0, held-out test splits, whole sentences
([results](https://github.com/ArsalanKaleem/MorphoTok-SD-UR/blob/main/results/sdnorm/eval_v030_test.md)):

| Test | 0.2.0 | 0.3.0 |
|---|---|---|
| Keyboard-typed UD Sindhi (ي ه ڪ typed as ی ہ ک): restored exactly | 87.1% | **94.6%** |
| Keyboard-typed SiPOS news: restored exactly | 88.3% | **95.5%** |
| Same, with ٽ ڊ ڙ also typed as ٹ ڈ ڑ: UD / SiPOS | 79.9% / 81.4% | **93.7% / 95.0%** |
| Clean Sindhi changed: UD / SiPOS | 0.03% / 0.00% | 0.03% / 0.00% |
| Urdu text (UD Urdu) changed (lower is better) | 51.5% | **7.6%** |

**Does it help NLP models?** In a preregistered test, a part-of-speech tagger trained on Sindhi
news (SiPOS) scored 0.982 on clean text but only 0.494 on the same text typed on an Urdu keyboard.
Normalizing with 0.2.0 brought it back to **0.924** (+0.43), with no measurable change on clean
text (−0.002, interval includes 0). Details: [docs/findings_norm_pos.md](https://github.com/ArsalanKaleem/MorphoTok-SD-UR/blob/main/docs/findings_norm_pos.md).

The 0.1.0 rules followed Wikipedia's majority spelling even into non-Sindhi letters, for example
عبدالقدير → عبدالقدیر, or between real words, لڪيل → لکيل. Version 0.2.0 makes neither change.

**Limits.**
* Frequency cannot always tell a rare real word from a typing slip when ک and ڪ both give real
  words. The native keep-list covers the reviewed cases.
* One native reviewer. Sindhi only (no Urdu mode).
* Sentence context relies on a short list of evidence words: a very short Sindhi sentence
  (one or two words) usually has too little evidence, so تہ and کی stay as typed there.
* Spelling slips that are not keyboard letters (ڇوڪڑو for ڇوڪرو, بولي for ٻولي) are not fixed.

## Citing

Kaleem, A. (2026). *sindhinorm: a corpus-guided, native-validated spelling normalizer for Sindhi*
(Version 0.2.0) [Software]. Zenodo. https://doi.org/10.5281/zenodo.24448229

To cite whichever version is newest, use the all-versions DOI
[10.5281/zenodo.24093293](https://doi.org/10.5281/zenodo.24093293).

## Licences

* Code: MIT (`LICENSE`).
* Bundled word list: CC BY-SA 4.0 (`LICENSE-DATA`). It is derived from Sindhi Wikipedia
  (2023-11-01): 61,718 words seen at least twice, with counts.
