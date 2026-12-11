# Contributing

Thank you for helping. This repository has two parts:

* **`packages/sindhinorm`**: the `sindhinorm` spelling normalizer for Sindhi, published on PyPI.
  Most contributions are expected here.
* **The research code** (`src/morphtok`, `scripts/`, `prereg/`): a preregistered study of
  tokenization for Sindhi and Urdu. Its hypotheses and analysis plan are frozen by git tags
  (`prereg-v*`); changes to them go through a dated amendment in `prereg/AMENDMENTS.md`.

## Reporting a word sindhinorm gets wrong

This is the most useful contribution, and you do not need to write code.
[Open an issue](https://github.com/ArsalanKaleem/MorphoTok-SD-UR/issues/new/choose) with the
**Wrong normalization** template and give:

* the text you typed (one sentence is enough; the sentence matters since 0.3.0),
* what sindhinorm produced (`sindhinorm explain "your text"` also shows the rule it used),
* what it should be, and why: a keyboard slip, two different words, a name, an Urdu word ...

Native Sindhi judgements decide these cases. A pair that a native speaker judges to be two
different words is added to the keep-list (`NATIVE_KEEP` in `core.py`) and is never merged.

## Asking for help

Use [GitHub issues](https://github.com/ArsalanKaleem/MorphoTok-SD-UR/issues) for questions as
well as bugs; there is no other support channel.

## Changing the code

```bash
git clone https://github.com/ArsalanKaleem/MorphoTok-SD-UR.git
cd MorphoTok-SD-UR
python -m pip install -e ".[dev]" -e ./packages/sindhinorm
python -m pytest
ruff check . && ruff format --check .
```

Rules for sindhinorm changes:

1. **Never write a non-Sindhi letter into a word**, and never change a word written entirely
   in Sindhi letters unless the change is an explicit option (`fold_heh`, `mode="frequency"`).
2. **Measure before and after.** Run `python scripts/12_sdnorm_eval.py --min-count 2` and
   `python scripts/21_sindhinorm_v030_eval.py --split dev`. Tune on `dev` only; report `test`.
   Both need the corpora listed in `data/raw/SOURCE.md` (not in the repository).
3. **Keep the browser playground in step.** `packages/sindhinorm/playground/sindhinorm.js` is a
   port of `core.py` and must give identical results. Check with:

   ```bash
   python packages/sindhinorm/playground/make_parity_cases.py parity.json
   node packages/sindhinorm/playground/parity_test.mjs parity.json packages/sindhinorm/src/sindhinorm/data/sd_lexicon.json.gz
   ```

4. Add a test in `tests/test_sindhinorm.py` and a line in `packages/sindhinorm/CHANGELOG.md`.

GitHub Actions runs the tests on Python 3.10 to 3.13 and the parity check on every pull request.

## Data

Do not add corpus text to the repository. Several datasets used here are under licences that
forbid redistribution or were shared privately; results files contain metrics only.

## Conduct

Be kind and specific. Disagreements about Sindhi spelling are normal; give examples.
