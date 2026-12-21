# Changelog

## 0.3.0 (unreleased)

* **Urdu letters** (`urdu_letters=True`, default): ٹ ڈ ڑ, which an Urdu keyboard types for
  the Sindhi ٽ ڊ ڙ (and, by look-alike, ڻ ڏ), are rewritten only towards a spelling attested
  in the word list (ٹنڈو → ٽنڊو, ماٹھو → ماڻھو, پڑھڻ → پڙھڻ). Unattested words are left as typed.
  A native reviewer checked all 73 rewrites in the word list: 60 were judged correct, and the
  13 judged different or unsure (such as لائٹ → لائڻ) were added to the keep-list (now 37 pairs).
  Urdu aspirate digraphs (بھ, پھ ...) are not rewritten: in Sindhi text they are the other heh
  shape, not aspirates.
* **Sentence context** (`context=True`, default): تہ, کی and کئی, which are real Urdu words and
  were left alone by 0.2.0, become ته, کي and ڪئي inside a sentence with clear Sindhi evidence
  (words such as آهي, جي, ۾, or letters Urdu does not use). These were most of the
  keyboard-typed words 0.2.0 could not restore.
* **Urdu sentences left alone** (`skip_urdu=True`, default): a sentence with clear Urdu
  evidence (ہے, ہیں, کے, سے ...) and no Sindhi evidence is not changed. 0.2.0 changed about half
  of the words in Urdu text.
* Results (held-out test splits, whole sentences; `scripts/21_sindhinorm_v030_eval.py`):
  keyboard-typed UD Sindhi restored 87.1% → 94.6%, SiPOS 88.3% → 95.5%; with ٹ ڈ ڑ also typed,
  79.9% → 93.7% and 81.4% → 95.0%; clean Sindhi changed: unchanged (0.03% UD, 0.00% SiPOS);
  UD Urdu words changed 51.5% → 7.6%.
* `Normalizer.v020(lexicon)` and the CLI flags `--no-urdu-letters`, `--no-context`,
  `--keep-urdu` give the 0.2.0 behaviour. New rules in `explain`: `context-merge`, `urdu-sentence`.
* Browser playground: the same rules; the JavaScript port matches Python in all modes.

## 0.2.0 (2026-11-22)

* New default `mode="keyboard"`: only letters produced by Urdu, Persian or Arabic keyboards
  (ی ى ے ہ ك) are rewritten, only towards Sindhi letters, plus the guarded ک → ڪ. Words written
  entirely in Sindhi letters are left alone. On clean Sindhi news text (SiPOS) the share of
  changed tokens falls from 0.39% to 0.002%; restoration of keyboard-typed words rises from
  94.0% to 94.9%.
* `fold_heh=True` (CLI `--fold-heh`) merges the two heh shapes ه / ھ by frequency, as 0.1.0 did.
* `mode="frequency"` (CLI `--mode frequency`) reproduces the 0.1.0 rules exactly.
* Unknown words: keyboard letters get their usual Sindhi letter (ی ى ے → ي, ہ → ه, ك → ڪ).
* Browser playground: rule switch and heh option; JavaScript port matches Python in all modes.
* Tested downstream (preregistered): on Urdu-keyboard-typed SiPOS news, a BiLSTM tagger goes
  from 0.494 to 0.924 accuracy with normalization, with no measurable change on clean text.

## 0.1.0 (2026-11-10)

* First release: corpus-guided, native-validated normalizer with the bundled Sindhi Wikipedia
  word list, `normalize`, `explain`, and the `sindhinorm` command line.
