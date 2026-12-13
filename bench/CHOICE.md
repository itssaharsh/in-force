# Why this industry and this benchmark

Chosen 13 December 2026, before any retrieval code or model call existed.

**Pick: UK legislation as it changes over time, tested on [VersionQA-Legal](https://huggingface.co/datasets/VersionRAG/VersionQA-Legal).**
547 questions over 355 dated versions of five UK Acts: Data Protection Act 2018, Equality Act 2010, Finance Act 2003, Income Tax (Earnings and Pensions) Act 2003, Localism Act 2011. The documents are real statutes from legislation.gov.uk.

The question a professional asks is "what did this section say on the day my client acted?" An old version of a section looks almost identical to the current one, so a search by similarity finds all of them and cannot tell which one was the law.

## The three candidates, scored

Each line is scored 0 to 5. Split sizes were read from the Hugging Face dataset server on 13 December 2026 unless marked.

| | VersionQA-Legal | ObliQA-XRef (ADGM) | ContractNLI |
|---|---|---|---|
| Domain | UK Acts, dated versions | financial regulation, cross-references | non-disclosure agreements |
| Official test split, public gold | `test`, 547 | `test`, 502 | `test`, 2,091 labels on 123 contracts (counted in a public copy) |
| a. Structural reason for a graph | **5**: versions, supersession, "when did this change" | 4: a rule plus the rule it cites | 1: one contract at a time |
| Published evidence | [VersionRAG](https://arxiv.org/abs/2510.08109), Table 5: naive RAG 20.7 to 26.0%, version graph 67.6 to 74.8% across four models | the dataset's own results file: expanding cross-references raises "both passages found in the top 10" | none found |
| b. Official split and gold | 4: gold is model-written and corpus-checked; the authors' audit of 60 legal items found none wrong, one partly right | 3: long synthetic answers; scored on passages | 5: expert labels |
| c. A paying buyer | 5: law firm knowledge teams, tax and payroll teams | 4: compliance teams | 4: contract review teams |
| d. Cost to run | 4: 2.15M tokens of distinct text | 4: about 1.3M tokens | 5: about 0.35M tokens |
| e. Few rivals will pick it | 5: the dataset went up on Hugging Face on 16 November 2026 | 4 | 3 |
| **Total of 25** | **23** | **19** | **18** |

## Rejected for having no official test split

MultiHop-RAG (`train` only, 2,556), FinanceBench (`train` only, 150). ECT-QA, the earnings-call benchmark, also ships without a test split.

## What could make this pick look better than it is

Written down now so that it cannot be left out later.

1. **A date filter may do much of the work.** On the authors' software set, search inside the right version, with no graph, scored 85.5% against 86.1% for their graph without its change layer. They did not report that filter on the legal set. We run it as a third baseline and report it beside the others.
2. **Version-listing questions favour any system that stores versions.** We report every question type separately, and the total with and without that type.
3. **Amendment notes sit in the text.** The authors found 9 of 10 sampled "when did it change" items also stated in a note in the text, so good keyword search can answer some of them.
4. **Gold answers were written by a model** (Claude Opus 4.8) and checked by the dataset's authors, not by lawyers.
5. **There is no development split.** We tune on our own development questions, written from the same Acts by an agent that was never shown the test questions or gold answers. So the development questions share documents with the test, but not questions. See [PROTOCOL.md](PROTOCOL.md).
