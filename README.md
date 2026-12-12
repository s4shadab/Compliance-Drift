# Compliance drift under schema evolution

Code, data and reference outputs for the study of compliance drift under schema evolution:
executable data-governance controls evaluated at every schema release of 195 open-source
project histories, with a hash-chained, Merkle-committed evidence log.

## Contents

| Path | Content |
|---|---|
| `code/` | DDL parser, recogniser, replay simulator, drivers and analysis scripts |
| `synthea_csv/` | Synthea output used in the study (seed 20261119, Massachusetts, `-p 2000`), reduced to the columns the code reads |
| `corpus/` | Production corpus: harvesting script, harvested tables and analysis for 37 public repositories that keep governance metadata beside their data definitions |
| `reference/` | Outputs of the runs reported in the paper |
| `run_all.bat`, `run_all.sh` | Run every step in order (Windows / Linux, macOS) |

The schema histories are not redistributed here. Download
`SCHEMA_EVO_2019_v1_HecateResults.zip` from
<https://github.com/DAINTINESS-Group/Schema_Evolution_Datasets>
(`SchemaEvolutionDatasets2020/schemaHistories/version20200420`) and unzip it. The folder
`SCHEMA_EVO_2019_PUBLIC` it contains is the `<schema_root>` used below.

## Requirements

Python 3.11 or later and the packages in `requirements.txt`:

    pip install -r requirements.txt

## Run

    run_all.bat "<path>\SCHEMA_EVO_2019_PUBLIC"        (Windows)
    ./run_all.sh  <path>/SCHEMA_EVO_2019_PUBLIC         (Linux, macOS)

or step by step from `code/`:

    python validate_parser.py <schema_root>                      > parser_validation.txt
    python run_main.py    <schema_root> ../synthea_csv out_main 5
    python analyse_main.py out_main                              > out_main/analysis_output.txt
    python sensitivity.py <schema_root> ../synthea_csv           > out_main/sensitivity_output.txt
    python evidence.py    out_main/evidence.csv
    python robust.py      <schema_root> ../synthea_csv out_robust
    python robust_q0.py   <schema_root> ../synthea_csv out_robust
    python analyse_robust.py                                     > out_robust/robust_output.txt
    python calibrated.py  <schema_root> ../synthea_csv out_calibrated
    python analyse_calibrated.py out_calibrated                  > out_calibrated/calibrated_output.txt

`run_main.py` is resumable: finished projects are skipped when it is started again.
The full sequence takes one to two hours on two cores.

## Outputs

| File | Reproduces |
|---|---|
| `code/parser_validation.txt` | Parser agreement with the change counts published with the dataset |
| `out_main/analysis_output.txt` | Benchmark statistics, drift by change class, strategy comparison, recogniser quality (five seeds) |
| `out_main/sensitivity_output.txt` | Whole-table mislabelling (five seeds) |
| `out_main/evidence.csv` | Evidence generation and verification cost, tamper detection |
| `out_robust/robust_output.txt` | Twenty-seed repeat and sensitivity to the assumed rates |
| `out_calibrated/calibrated_output.txt` | Replay with governance response calibrated from the production corpus |
| `corpus/corpus_output.txt` | Governance-field coverage and drift in the production corpus |
| `corpus/enforcement_output.txt` | Repository-level and item-level tests of enforced against unenforced fields |

All random choices are seeded. Every value except the timings in `evidence.csv` is
reproduced exactly; summed exposure can differ in the third decimal place because projects
are processed in parallel.

## Files in `code/`

| File | Role |
|---|---|
| `ddl.py` | DDL parser and change classification (table birth and death, attribute injection and ejection, type change, inferred renames) |
| `recogniser.py` | Binding of tables to Synthea entities, naming conditions, name and value evidence |
| `simulator.py` | Governance response model, controls C1–C6, detection strategies |
| `run_main.py`, `analyse_main.py` | Main experiment and its tables |
| `sensitivity.py` | Whole-table mislabelling |
| `robust.py`, `robust_q0.py`, `analyse_robust.py` | Twenty-seed repeat and sensitivity sweeps |
| `calibrated.py`, `analyse_calibrated.py` | Replay with response rates drawn from the production corpus |
| `evidence.py` | Evidence log (SHA-256 hash chain, Merkle tree, inclusion proofs, tamper tests) |
| `validate_parser.py` | Parser check against the dataset's change counts |

## Production corpus

`corpus/tables/` holds one `_metrics.csv` (one row per data item) and one `_series.csv` (one row per version) for each
repository. To rebuild them, download `repositories.yaml` from <https://github.com/mozilla/probe-scraper> into `corpus/`
as `repos.yaml`, install `pyyaml`, and run from `corpus/`:

    python harvest.py            (clones each repository without file contents and fetches only the definition files)
    python analyse_corpus.py     > corpus_output.txt
    python enforcement_test.py   > enforcement_output.txt   (enforced versus unenforced fields: tests, repository_fields.csv and the repository figure; needs no harvest)

The harvest reflects the repositories on the day it is run, so counts grow as the projects continue to change;
the shipped tables are the snapshot of 11 December 2026 used in the paper.

## Data sources

- Schema histories: Schema_Evolution_Datasets, DAINTINESS-Group (link above).
- Synthetic personal data: Synthea (<https://github.com/synthetichealth/synthea>), generated with
  `java -jar synthea-with-dependencies.jar -s 20261119 -cs 20261119 -p 2000 --exporter.csv.export=true --exporter.fhir.export=false Massachusetts`.
  `observations.csv` is stored gzip-compressed; the code reads it directly.

## Licence

The code in this repository is released under the MIT License (see `LICENSE`). The files in `synthea_csv/` were
generated with Synthea, and the tables in `corpus/tables/` are derived from the public repositories named in them;
the schema histories are not redistributed here and remain with their source.
