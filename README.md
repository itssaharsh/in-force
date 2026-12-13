# In Force

**Ask what a UK Act said on a date, what changed since, and which law changed it.**

<!-- claim --><!-- /claim -->

<!-- results -->
<!-- /results -->

<!-- rival --><!-- /rival -->

```
make eval
```

recomputes every number on this page from the recorded runs, with no key and no database, and writes the tables back. If `git diff` shows nothing, the numbers match.

**Try it:** https://in-force.vercel.app

## One answer, with its path

<!-- example -->
<!-- /example -->

Every answer on the site shows this path as a timeline, with the text of each source and the words that changed.

## Why a graph

Advice about a past year has to use the law of that year. Search finds the text that looks most like the question, which may be any version of it, and nothing in the text says which version applied on a given day or what replaced it.

Here each provision is a node, and so is each wording it has had. SelfGraph reads the text into that graph and HydraDB stores it:

```
Act's Part  <-VERSION_OF-  Version  -REPLACES->  Version
    ^                         ^
 IN_PART                  CHANGED_IN (amended, inserted, repealed, came into force)
    |                         |
Provision ------------------------
    |
HAS_WORDING   one at a time: a new wording retires the last on the day it starts
    v
 Wording  -AMENDED_BY->  amending Act, with its date and what it did
          -REFERS_TO->   other provisions
          -DEFINES->     terms
```

A question about 5 April 2026 walks `HAS_WORDING` as of that day and gets the one text that applied. "What changed?" walks `CHANGED_IN` and `AMENDED_BY`. "Graph, relations removed" in the table is the same system with the relations switched off. It is not a baseline: without the relations it has less text to send. The fair test of whether the graph is needed is the search with a date filter.

## Results by question type

Every type in the benchmark, with 95% intervals for the difference.

<!-- types -->
<!-- /types -->

**Checks that need no model.** Where the reference answer contains dates, code compares them directly. Where it says there is no answer, code looks for that too.

<!-- checks -->
<!-- /checks -->

<!-- judge --><!-- /judge -->

<!-- build --><!-- /build -->

## The benchmark

[VersionQA-Legal](https://huggingface.co/datasets/VersionRAG/VersionQA-Legal) from the [VersionRAG paper](https://arxiv.org/abs/2510.08109): 547 questions, the `test` split, over 355 dated versions of 96 Parts of five UK Acts, with reference answers. We did not write or change any of it, and it is downloaded at a pinned revision with a checksum.

- **Same for every method:** the cleaned text, the answer prompt, the model (Claude Haiku 5.5) and the limit on source text. They differ in how they find sources and how they label them: the graph sends whole provisions and says until when each applied, while RAG sends the chunks it found with the dates of the versions that print them.
- **Strong RAG** is a serious baseline: keyword and embedding search together, then a cross-encoder reranker, with each text labelled with the dates of the versions it appears in. **Strong RAG + date filter** also gets the graph's own question parser and searches only the versions in force on the date asked about. A review after the freeze found that this filter lost the middle of a period, which favoured the graph, so a **repaired** filter was added and run once as well. Both are in the table.
- **No tuning on the test.** Settings were chosen on 130 development questions of our own, then frozen in a commit. Each method ran on the test once. The repaired date filter is the only one written after the freeze, before any test answer had been scored. [PROTOCOL.md](bench/PROTOCOL.md) lists the rules and every choice made along the way; [INTEGRITY.md](bench/INTEGRITY.md) is the log kept by the tool that locked the data and the tests.
- **Limits:** the judge, the answering model and the author of the reference answers are all Claude models. That cannot favour one method over another here, but it may lift every score.

## What's real

| Part | State |
|---|---|
| Answers on the site | live: HydraDB on one server in Mumbai, with a limit of 10 questions an hour per visitor and $1 a day in total. The three example questions are saved answers from the same system |
| Library | five Acts: Equality Act 2010, Income Tax (Earnings and Pensions) Act 2003, Finance Act 2003, Data Protection Act 2018, Localism Act 2011, in the versions the benchmark holds |
| Timelines and changes | computed from the Acts' text, not written by a model |
| Amending Acts, references and definitions | read from the Acts' own notes and text by a model, once, when the graph is built |
| Customers | none yet. [Who it is for and what they pay today](docs/GTM.md) |

It is not legal advice, and it covers no case law or guidance.

## Run it

Needs Python 3.12 and, for the graph, Docker.

| Command | What it does | Needs |
|---|---|---|
| `make eval` | recomputes every number here from the recorded runs | nothing else |
| `make test` | runs the tests | nothing else |
| `make graph` | starts HydraDB, builds the graph from the recorded extraction, then checks 733 dated lookups against the Acts' text | Docker |
| `make eval-live` | asks all 547 questions again, with every method | Docker, `ANTHROPIC_API_KEY`, about $8 |

| Folder | Holds |
|---|---|
| [inforce/](inforce/) | the graph: schema, extraction, question parser, retrieval, the server behind the site |
| [bench/](bench/) | the benchmark: baselines, runner, judge, tests, protocol and every recorded run, failures included |
| [web/](web/) | the page |

All code written during the event (13-15 Dec 2026). It uses open-source libraries as dependencies, chiefly [HydraDB](https://github.com/hydra-db/hydradb) and [SelfGraph](https://github.com/hydra-db/selfgraph).

Code: [Apache-2.0](LICENSE). The Acts (© Crown copyright) and the benchmark are used under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
