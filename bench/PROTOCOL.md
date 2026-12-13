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
| **Graph** | SelfGraph over HydraDB: provisions, the wording in force on each date, their dated versions, what replaced what, the instrument that amended them, and the provisions they cite. Its starting points come from the question parser and from the Strong RAG search |
| Graph without edges | the same question parser, search and text lookup by name and date, with no relation walked: no history, changes, amending Acts or references. It shows what the edges contribute |

## Rules

1. Prompts are written for UK legislation in general. No prompt or code mentions a benchmark question type or matches a benchmark question pattern.
2. Settings are chosen only on our own development questions (`bench/dev/`), written by an agent that was not shown the test questions or gold answers. Every choice made after looking at development results is listed below.
3. The configuration is frozen as a git commit before the test. Each method then runs on the test set once.
4. Every run is kept in `bench/runs/`, failures included. A run that crashes is resumed from its saved answers, never restarted to get a different answer.
5. The README reports every question type, losses included, with the number of questions and 95% bootstrap intervals (10,000 resamples, seed 0, paired by question).

## Scoring

- **Main score:** a fixed model judge marks each answer right or wrong against the gold answer, without being told which method wrote it. The judge prompt is frozen with the configuration. The judge is Claude Sonnet 5.5. The dataset's gold answers were written by Claude Opus 4.8 and our answers by Claude Haiku 5.5, so all three come from one family: we had hoped for a judge from another family and had no key for one. Every method is answered and judged by the same two models, so this cannot favour one method over another, but it may lift all scores.
- **Check without a model:** where the gold answer contains dates, code checks that the answer gives every one of them. The README reports this beside the judge's verdicts.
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
| 13 Dec | Parser corrected again: text quoted from one Act inside another is no longer read as a section of its own, and footnotes are numbered within each provision, so a renumbered note no longer looks like a change in the law | the corpus only; every insertion and removal between versions is now explained by its notes |
| 13 Dec | One model call reads each text for all its facts. SelfGraph's built-in extractor asks for entities and relations in two calls and drops a relation when the two disagree on a name; it lost most amending Acts | 120 corpus texts, checked against their notes: 82 of 83 amending Acts and 57 of 57 dates found |
| 13 Dec | The question parser reports only what a question says, and can only name Acts and Parts that are in the library. An earlier wording let it guess Parts and dates from its own knowledge | the 72 development questions: all 31 named Parts are found |
| 13 Dec | Each distinct text of a provision became its own node, which a later text retires on the date it starts. Before, the facts of a whole Part were restated for every version and loading slowed to a halt | loading times, no question |
| 13 Dec | Reranker: `jina-reranker-v1-turbo-en`, for every method that reranks. It put 97% of the evidence inside the context limit, against 91% for both MiniLM rerankers; `bge-reranker-base` was too slow on a CPU to consider | evidence found for 48 development questions, every setting in `bench/dev/retrieval.py` |
| 13 Dec | Judge prompt: the facts that count are the ones the question asks for. It had failed answers for leaving out a detail that only the reference mentioned | its verdicts on Naive RAG's 72 development answers, before any other method had run |
| 13 Dec | The reranker runs as its 8-bit build with texts of similar length batched together, for every method. It is twice as fast and agrees with the full model on 96% of the top 15 | speed and ranking on 12 development questions; Strong RAG's first development run is kept in `bench/runs/dev-1-full-reranker/` |
| 13 Dec | Server changed from t3a.xlarge to c6a.xlarge, because the first throttles its processor under load. All methods are timed on the second | retrieval times |
| 13 Dec | A provision or date reaches the lookup only if the question contains its number or year, checked in code. The question parser had added "section 40" and a 2024 date to a question that gave neither. Date-filtered RAG uses the same parser, so it gains too | the 72 development questions. The parser without thinking was tried on them ($0.06) and dropped, because it guessed Parts in 25 |
| 13 Dec | When a question asks for history or changes, the graph's history comes before the provision texts; and a change lookup that finds nothing for a named provision widens to its Part | the graph's 5 misses on the development questions |
| 13 Dec | A second batch of 60 harder development questions, again written by an agent barred from the test files, because Strong RAG and the graph both passed 90% on the first | first development results: Naive RAG 71%, Strong RAG 92%, graph 93% |
| 13 Dec | Parser corrected a third time, for every method. The source prints "Valid from 01/10/2010" above law that is not in force yet; that line had been read as part of the section before it. Sources now say "not yet in force: it applies from ...". Headings such as "Part 1E+W+SPublic authorities" lost their territorial mark, and paragraphs written "1A.(1)" are read as paragraphs. The graph gained 318 "came into force" events, and changes to the unnumbered lists in Equality Act Schedule 19 | the corpus only: faults reported by the agent that wrote the second batch |
| 13 Dec | A question that names a Schedule but not its Part is searched in every Part of that Schedule, for Date-filtered RAG and the graph alike. When a question names a provision, that provision decides the Part, and a Part the parser adds counts only if the question gives its number | one question typed into our own page, and one miss in the second batch (D116) |
| 13 Dec | The history of a named provision now returns each of its wordings, not only the list of versions. References are followed in both directions, so a duty leads to the section that punishes its breach; the linked provisions are ranked against the question and placed after the five best search results | the graph's 14 misses on the second batch. The scores then: Naive RAG 42%, Strong RAG 52%, date-filtered 65%, no edges 32%, graph 77%. Kept in `bench/runs/dev2/` |
| 13 Dec | "Since 2018" has no end, even when the question parser gives 2018 as the date wanted too; the graph had looked at an empty period. A graph source now names every version that prints its text, as Strong RAG's sources do, with and without relations. A change that altered no words says so. The parser's description of a version question covers "which version applied" | the graph's misses on both development sets: D111, D119, D120 and D055. The scores then, on the second batch: Naive RAG 41%, Strong RAG 55%, date-filtered 62%, no relations 28%, graph 84%; graph on the first batch 93%. Kept in `bench/runs/dev2-3/` and `bench/runs/dev-3/` |
| 13 Dec | A second judge, Claude Opus 5.5, marks 300 of the test answers again, drawn at random with seed 0, and the README reports how often the two agree. The main score stays with the first judge | nothing: added so that the headline does not rest on one judge |
| 13 Dec | Development questions D089 and D117 dropped, because more than half of their words also appear in one test question. The second batch is now 58 questions | overlap counts; no test question was displayed |
| 13 Dec | Last development check before the freeze, of the methods the changes above touch. Second batch: graph 88%, date-filtered 60%, no relations 34%. First batch: graph 94%, date-filtered 93%, no relations 88%; Strong RAG, unchanged since the run before, 55% and 93% | kept in `bench/runs/dev2-4/` and `bench/runs/dev-4/` |
| 13 Dec | **Frozen.** Code, prompts, models, settings and judge are those of the commit named under "The freeze" | |

## The freeze

The commit below was made before any method had seen a test question. Each method then ran on the test set once, from that code.

Frozen commit: `5f52ba2ff88e320ad849b88bc54d60af78c784d0`

## After the freeze

An independent review of the code arrived at about 22:35 IST on 13 December, while the test run was going on and before any test answer had been scored. It found the faults below. Nothing in the frozen methods was changed: all five rows come from the frozen commit.

**One method added: Strong RAG + date filter, repaired** (`period` in the code). The frozen date filter has a fault that makes a baseline weaker. For "since 2018" or "between 2015 and 2019" it kept only the versions in force at the ends of the period and hid those in between, and for a question without a date it did not filter by version at all. The graph does not have this fault, so leaving it would have flattered the graph. The repaired filter keeps every version of the period, adds the version before it when the question asks what changed, and keeps only the latest version when the question gives no date and does not ask about history. On the development questions it scores 67% on the second batch, where the frozen filter scored 60%, and 92% on the first, where the frozen filter scored 93% (`bench/runs/dev2-5/`, `bench/runs/dev-5/`). It was written once and not adjusted after those scores. It then ran on the test once, like the others. Both rows are reported.

**Corrections to what is written above.** The text above is left as it was.

- "Cut into the same chunks" holds for the RAG methods and for the graph's own search. The graph then gives the model whole provisions of up to 3,000 characters, or longer for one the question names, where RAG gives it the chunk it found.
- The graph's sources say until when a text applied. RAG's sources name every version that prints the text, and not the one that ended it.
- The shared limit is 24,000 characters of sources, not tokens.
- The date filters take the Act, the Part and the dates from the graph's question parser. The graph also takes the parser's reworded query for its search and looks up the sections the question names. So a gap between the graph and a date filter is not due to relations alone.
- The repair of the date filter was not all gain. For a question without a date it now reads only the latest version, as the graph does. On the test that lowered it on Content Retrieval from 81 to 73 of 93, and overall the repaired filter is the weaker of the two. Comparisons use the better one.
- `replay` shows that each recorded answer is the model's reply to the stored sources and that nothing was edited afterwards. It does not search again, so it does not show that a method would find those sources. `make eval-live` does.
- Reading the Acts cost $1.44 for the texts now in the graph. All calls of that kind, with those of earlier versions of the reader, cost $1.97.
- "Graph without edges" is the graph pipeline with its relations switched off. It is not a baseline: on the development questions it filled less than half of the limit, so part of its distance from the graph is simply less text. The date-filtered rows are the fairer test of whether the graph is needed.
- Keyword search ignores words of one character, so "section 9" is searched as "section". Every method that searches by keyword shares this. Keeping them changed the evidence found for 1 of 94 development questions.

**Changes to the checks, not to any method.**

- `replay` now also compares each answer's tokens, cost and answering time with the recorded reply. Before, an edited cost passed. The benchmark repeats 17 of its questions word for word; where two of them were asked at the same moment, two replies were recorded, and `replay` accepts the one that the answer came from. All 547 questions are scored as they stand.
- "Wrongly said there is no answer" no longer counts an answer that the judge marked right.
- The scorer reports how many answers got no verdict. They count as wrong.

## A second test, of what the relations add

Registered at 23:47 IST on 13 December, **after** the scores on the public benchmark were known and before any question below was written.

**Why.** On the public benchmark the graph beats Strong RAG by 19.9 points and does not beat the same search with a date filter (85.4% against 87.6% as frozen and 85.7% repaired). Its questions name the Part they are about in 518 of 547 cases, so a filter by Part and date does most of the work. They do not show whether walking relations is worth having. This test asks that.

**It is our own test, so it counts for less.** The public benchmark stays the headline. This result is reported beside it as a test we wrote ourselves, whichever way it goes. If the graph is not ahead of the better date filter here, the README says that we found no gain in accuracy from the relations.

| Rule | |
|---|---|
| Questions | 120, in six kinds of 20. Two kinds have no reason to favour a graph: `current` (today's text) and `dated_subject` (the text on a date, asked by subject without naming the Part). Four need a link between texts, so a graph should do better if it is any use: `which_act` (what made a change, and when), `by_act` (what a named Act changed), `history` (how one provision has read over time), `linked` (the answer needs a provision and another that it refers to) |
| Authors | two agents that see only the Acts' text. They are not shown the code, the methods, the development questions, the benchmark's questions or any result, and are not told what is being compared |
| Reference answers | each with word-for-word quotes from the files, checked by code; then each author checks the other's answers against the files. Faulty questions are corrected or dropped at that stage and not later |
| Overlap | a question that shares half of its words with a benchmark or development question is dropped |
| Sealing | questions and answers are committed before any method sees them |
| Run | all six methods, unchanged, once. Same model, prompt, limits and judge |
| Report | accuracy for each method and kind, with the paired interval for graph minus the better date filter |

**Settled on 14 December, before the questions were sealed and before any method saw them.** A second independent review of the plan above, and the writing itself, led to these.

- **The result that counts** is graph minus the better of the two date filters over all the questions, each counting the same. It is a gain only if the lower end of its 95% interval is above zero. Figures for one kind rest on 18 to 20 questions and are for information.
- **We expect the graph to lead, and here is why.** `by_act`, `history` and `linked` are like kinds in our second development batch. The graph was improved on that batch and scored 88% there, against 67% for the repaired date filter. So this test shows whether that lead holds on questions nobody tuned on. It does not show that such questions are common, and we chose the kinds.
- **A lead would not be due to relations alone.** The graph also gets a reworded query and the named sections from the question parser, and the date filters do not.
- **Overlap.** The rule was applied as written, counting every different word of the new question, "the" and "of" included. It dropped 43 of the first 120 questions, 17 of them from `by_act`. New ones were written for the gaps by five more agents, one for each Act, and went through the same rule. They saw the Acts' text and the questions already kept, and nothing else. 64 were written and 18 of those dropped for the same reason.
- **Size.** The sealed set has 118 questions: 20 of each kind, and 18 of `by_act`.
- **Who checked.** Fresh agents checked the answers against the files, not the other author as planned. They had no part in writing them. They confirmed all but one answer, which was corrected.
- **The run, 00:33 to 01:04 IST on 14 December.** Five methods finished. The graph came last and stopped before its first answer, because HydraDB had closed a connection left unused for 22 minutes. It was started again with the same code and answered all 118 questions. No answer was replaced. The run was committed before it was scored.
- **What the first two authors could see.** They opened no question, code or result. But their start-up context listed this repository's recent commit titles, and those name the graph, the date filter and their scores on the public benchmark. The later authors had no such list.
