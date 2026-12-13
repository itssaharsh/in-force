# Protocol

Written 13 December 2026, before any model call and before any retrieval code was run on a benchmark question. Changes after that date are listed at the end, with the reason.

## What is tested

- **Benchmark:** VersionQA-Legal, revision `6490cd770a69ddb451fed57a7cddf8ada9824f16`, split `test`, all 547 questions. No subset, so no seed. If cost forces a subset, the subset and seed are written here before the run.
- **Data checksum:** `bench/data.sha256`. `make data` downloads the pinned revision and refuses to continue if the checksum differs.
- **Gold answers** sit in their own file, `bench/data/gold.jsonl`. Only the scorer opens it. Gold answers never reach indexing, prompts or retrieval.

## Methods

Every method reads the same cleaned text (`bench/harness/corpus.py`), cut into the same chunks, and sends the same answer prompt to the same model with the same limit on context tokens.

| Method | What it does |
|---|---|
| Naive RAG | embeds every chunk of every dated version, takes the nearest |
| **Strong RAG** (the headline comparison) | BM25 and embeddings combined, then a cross-encoder reranker; identical text from several versions is collapsed and labelled with all its dates |
| Strong RAG + date filter | the same, searched only inside the version in force on the date the question asks about; uses the same question parser as the graph |
| **Graph** | SelfGraph over HydraDB: provisions, their dated versions, what replaced what, the instrument that amended them, and the provisions they cite |
| Graph without edges | the same graph store and question parser with every relation removed, to show what the edges contribute |

## Rules

1. Prompts are written for UK legislation in general. No prompt or code mentions a benchmark question type or matches a benchmark question pattern.
2. Settings are chosen only on our own development questions (`bench/dev/`), written by an agent that was not shown the test questions or gold answers. Every choice made after looking at development results is listed below.
3. The configuration is frozen as a git commit before the test. Each method then runs on the test set once.
4. Every run is kept in `bench/runs/`, failures included. A run that crashes is resumed from its saved answers, never restarted to get a different answer.
5. The README reports every question type, losses included, with the number of questions and 95% bootstrap intervals (10,000 resamples, seed 0, paired by question).

## Scoring

- **Main score:** a fixed model judge marks each answer right or wrong against the gold answer, without being told which method wrote it. The judge prompt is frozen with the configuration. The judge is Claude Sonnet 5.5. The dataset's gold answers were written by Claude Opus 4.8 and our answers by Claude Haiku 5.5, so all three come from one family: we had hoped for a judge from another family and had no key for one. Every method is answered and judged by the same two models, so this cannot favour one method over another, but it may lift all scores.
- **Check without a model:** where the gold answer is a date, a list of dates or a count, we also score by comparing the dates and numbers directly, and report how often the judge agrees.
- **No-answer questions:** where the gold answer says there is no information, we report how often each method says so, and how often each method wrongly says so elsewhere.

## Cost and time

Cost is tokens reported by the model provider multiplied by its list price. Building the graph once and answering each question are reported apart. Time per question is measured from question to finished answer, at the 50th and 95th percentile.

## Unlocking locked data

`bench/data/` is locked by a tool that the building agent cannot switch off alone. Any unlock needs its reason written here first. So far: none.

## Changes and choices

| When (IST) | Choice | Seen before choosing |
|---|---|---|
| 13 Dec | Development questions are self-written, because the benchmark has no development split and legislation.gov.uk does not serve automated downloads, which ruled out using other Acts | the dataset card, the corpus files, counts per question type |
| 13 Dec | Claude Haiku 5.5 (`claude-haiku-5-5`) reads the text into the graph, parses questions and writes every method's answers; Claude Sonnet 5.5 (`claude-sonnet-5-5`) judges. A cap of $20 in code covers all benchmark calls | five test calls on a made-up question |
| 13 Dec | Text parser corrected: footnote markers had fused with section numbers (`F15` + `19A`), and schedule paragraphs were not split. The numbering now agrees with the Acts' own amendment notes in 96% of cases; most of the rest are notes that name a range. All methods read this text | the corpus only, no question |
| 13 Dec | Development question D049 replaced, because it shared 61% of its words with a test question. No other development question shares 50% | overlap counts; the test question itself was not displayed |
