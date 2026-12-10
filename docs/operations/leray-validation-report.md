# Leray primer extraction validation report

Checks that every record in the Leray-cropped FASTA is an unaltered
sub-sequence of its source record in the original BOLD FASTA. Output of the
validation for `src/evospaice/ingest/extract_primer_regions.py`; see
[validation-report.md](validation-report.md#leray-cropping) for context.

## Files

| | Path |
|---|---|
| Cropped file | `BOLD/cropped/BOLD_Public_27-Mar-2026_leray.fasta` |
| Original file | `BOLD/latest/BOLD_Public.27-Mar-2026.fasta` |

## Summary

| | Records | Share |
|---|---:|---:|
| Records in cropped file | 7,303,227 | |
| ✓ Confirmed sub-sequence of original | 7,303,227 | 100.0% |
| ✗ Header not found in original | 0 | 0.0% |
| ✗ Sequence not found inside original | 0 | 0.0% |

## Length distributions (confirmed records, n = 7,303,227)

| Length (bp) | min | p10 | p25 | median | p75 | p90 | max |
|---|---:|---:|---:|---:|---:|---:|---:|
| Cropped sequence | 140 | 247 | 310 | 312 | 313 | 313 | 600 |
| Original sequence | 182 | 588 | 651 | 654 | 658 | 658 | 1723 |

## Crop position within original (% of original length, n = 7,303,227)

| Position | min | p10 | p25 | median | p75 | p90 | max |
|---|---:|---:|---:|---:|---:|---:|---:|
| Start | 4 | 52 | 52 | 52 | 52 | 58 | 82 |
| End | 100 | 100 | 100 | 100 | 100 | 100 | 100 |

## Examples (first 5 confirmed records)

The crop is shown in brackets inside the original sequence.

| Record | Taxon | Original | Crop | Positions | Original sequence |
|---|---|---:|---:|---|---|
| AANIC002-10 | Geometridae: *Arhodia lasiocamparia* | 658 bp | 313 bp | 345–658 (52.4%–100.0%) | `...TTTATCCTCC[TTTATCCTCTAATATTGCTCATGGAGGAAG...]...` |
| AANIC061-10 | Geometridae: *Arhodia lasiocamparia* | 658 bp | 313 bp | 345–658 (52.4%–100.0%) | `...TTTATCCTCC[TTTATCTTCTAATATTGCTCACGGAGGAAG...]...` |
| AANIC069-10 | Geometridae: *Arhodia lasiocamparia* | 658 bp | 313 bp | 345–658 (52.4%–100.0%) | `...TTTATCCTCC[TTTATCTTCTAATATTGCTCATGGAGGAAG...]...` |
| AANIC072-10 | Geometridae: *Arhodia lasiocamparia* | 658 bp | 313 bp | 345–658 (52.4%–100.0%) | `...TTTATCCTCC[TTTATCCTCTAATATTGCTCATGGAGGAAG...]...` |
| AANIC076-10 | Crambidae: *Tawhitia pentadactylus* | 407 bp | 313 bp | 94–407 (23.1%–100.0%) | `...TTTATCCCCC[ACTTTCATCTAATATTGCTCATGGGGGTAG...]...` |

All five are COI-5P records of Lepidoptera (class Insecta).

## Verdict

**PASS.** Every cropped sequence is a confirmed sub-sequence of its original
record. The extraction is correct.
