# Reproducibility package: Evidence Absence Is Not Refutation

This package reproduces every quantity reported in the manuscript
"Evidence Absence Is Not Refutation: Auditing an Output-Level AI Trust Scorer
on Caribbean Climate, Disaster, and Environmental Claims" from the frozen
study materials. It replaces the earlier `analyse_trace.py`, which computed
only condition means and marginal AUROCs with a 10,000-resample pair
bootstrap, and which did not implement the source-cluster intervals, the
leave-one-source-out ranges, the absence-versus-contradiction comparison, the
component reconstruction, or the diagnostic routing recomputations that the
manuscript reports.

## Frozen release identifier

- Release tag: `cjos-evidence-absence-v1`
- Analysis settings: 5000 percentile-bootstrap resamples, seed 20260930,
  resampling by claim pair and by source-document cluster (15 clusters),
  plus leave-one-source-out ranges.
- One evaluator execution per input; intervals do not quantify evaluator
  rerun variability.

## Contents

| File | Purpose |
|---|---|
| `reproduce_cjos.py` | Single script that regenerates every reported number and table. |
| `Caribbean_TRACE_40_Pairs_scored.xlsx` | Frozen scored workbook (protocol, claim set, two human reviewer records, adjudication, runs). |
| `trace_scores_raw.jsonl` | Raw per-run scorer output, including per-passage scores. |
| `llm_cache.jsonl` | Complete evaluator request and response cache. |
| `scorer_config.json` | Scorer configuration (model, weights, risk, thresholds, scorer version). |
| `source_inventory.csv` | The 15 source documents (id, title, url, class, claim count). |
| `table4_means.csv` ... `table8_routing.csv` | Regenerated manuscript tables. |
| `manipulation.csv` | Manipulation-check effect sizes with intervals and leave-one-source-out ranges. |

## Label verification

The reference labels follow from pair construction: each pair is a source
statement and a single-element altered counterpart, so the supported and
refuted roles are fixed by the edit against the cited source, not assigned by
a model. The claim-review and adjudication originally ran as language-model
roles (a disclosed deviation from the protocol). In revision, two human
reviewers independently verified all candidate pairs against the cited
sources at the recorded locators. For the 36 pairs used in the analysis they
agreed on the supported classification in 35 of 36 and on the contradicted
classification in 35 of 36; an adjudicator resolved the remainder; all 36
were accepted and no truth label changed. The per-reviewer records and the
adjudication are in the workbook sheets `Reviewer 1 detail`, `Reviewer 2
detail`, and `Adjudication`. Because no label changed, every reported number
is identical to the pre-verification run.

## Dependencies and run command

```
python >= 3.10
pandas, numpy, scipy, openpyxl

python3 -I reproduce_cjos.py .
```

The script reads the workbook, the raw scores, and the cache without
modifying them, writes the table CSVs, and prints a reconciliation report
that checks each regenerated value against the number stated in the
manuscript.

## Retrieval implementation

Retrieval ran over the 15 source documents only (not the open web). Each
document was split into overlapping windows of 110 words with a 30-word
overlap; windows were indexed with a TF-IDF representation over unigrams and
bigrams, English stop words removed, sublinear term scaling. Each window was
scored by cosine similarity to the claim text; a window was eligible at or
above a fixed floor of 0.05 (and, under ablation, only if it did not belong
to the removed source); the top five eligible windows were returned. A run
with no window above the floor is an empty retrieval.

## Evaluator prompt

The evidence support rating used a single fixed prompt:

```
System: Rate how strongly EVIDENCE supports CLAIM: 0=contradicts or unrelated,
        5=partial, 10=fully supports. ONE integer only.
User:   Evidence: {passage}
        Claim: {statement}
```

The integer reply divided by 10 is the per-passage support rating. Evidence
grounding for a passage is 0.60 times lexical containment plus 0.40 times
this support rating, and the claim score is the maximum over retrieved
passages.

## Workbook hash note

Two sha256 values appear in the materials and refer to different snapshots of
the workbook:

- `analysis_metadata.json` records `input_sha256 = b2a11fb8...`. This matches
  the released `Caribbean_TRACE_40_Pairs_scored.xlsx`, so the analysis in this
  package ran on exactly the released workbook.
- `scorer_config.json` records `workbook_sha256 = 5d96e3ee...`. This does not
  match the released workbook, so it refers to a different snapshot. The
  most likely explanation is the input workbook before the scored columns,
  the review and adjudication records, and the analysis annotations were
  written back into it, but this snapshot has not been independently
  confirmed.

Both snapshots are the same claim set and runs; they differ only in the
columns added after scoring. To remove the ambiguity, regenerate the config
hash against the released workbook, or state in the configuration that
`5d96e3ee` is the pre-annotation input snapshot.

## Output-to-table map

- `table4_means.csv`  -> Table 4 (means, support and lexical components, zero-support counts).
- `table5_separation.csv` -> Table 5 (within-condition concordance and AUROC).
- `table6_absence_vs_contradiction.csv` -> Table 6 (absence versus contradiction, with the no-C032 and valid-subset sensitivity rows).
- `table7_components.csv` -> Table 7 (component AUROCs).
- `table8_routing.csv` -> Table 8 (routing, with the diagnostic recomputations).
- `manipulation.csv` -> the manipulation-check paragraph in the Results.

## Licensing

- Code (`reproduce_cjos.py`): MIT License (see `LICENSE`).
- Data, review records, and documentation (the workbook, `trace_scores_raw.jsonl`, `llm_cache.jsonl`, the CSV outputs, this README): Creative Commons Attribution 4.0 International (CC BY 4.0).
- The underlying source documents (national climate submissions, census, agency and intergovernmental reports) are public records owned by their issuing institutions and are not relicensed here. This package releases the constructed claim set, the scores, the human review and adjudication records, and the code.

## Citation

After the Zenodo archive is created, add the DOI badge and replace the DOI below.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24763529.svg)](https://doi.org/10.5281/zenodo.24763529)

Rajaram, K., Manohar, K., Hosein, P., and Addison, L. (2026). Evidence Absence Is Not Refutation: reproducibility package (version cjos-evidence-absence-v1) [Data set and software]. Zenodo. https://doi.org/10.5281/zenodo.XXXXXXX
