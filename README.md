# In Force

**Ask what a UK Act said on a date, what changed since, and which law changed it.**

<!-- claim -->On 547 questions from a public benchmark it answers **85.4%** correctly. Strong RAG over the same text, with the same model, answers **65.4%**. Give that search our question parser and a date filter, and it answers **87.6%**.<!-- /claim -->

Asked for everything one Act changed, <!-- lists -->search finds 57% of the changes even with room for the whole list, and a walk from the Act, added after both tests, finds 99%<!-- /lists -->. A plain match on the Act's exact name finds them all too ([how we counted](#what-did-this-act-change)).

## What you can do with it

**Watch it:** the [43-second launch video](https://x.com/Saharshbugging/status/2132461893134823567) or the [4-minute walkthrough](https://youtu.be/ReKSSRKHPsc).

**Try it** at https://in-force.vercel.app. Three ways in:

- **Ask a question** with its date. A model answers from what the graph finds and shows the path: the wordings and the Act that changed them.
- **Open a section.** Pick an Act, a section and a date, and read that day's wording from the graph, with the sections linked to it. No model, so no limit.
- **What an Act changed.** Pick one of 258 amending Acts and orders to see every section held here that it changed, old words beside new. No model.

Every wording links to its official text on legislation.gov.uk and copies with its citation.

## How often is it right?

<!-- results -->
| Method | Right | 95% interval | Graph is ahead by | Cost per 1,000 questions | Median time | 95th percentile |
|---|---|---|---|---|---|---|
| Naive RAG | 58.0% | 53.7 to 62.0 | +27.4 (+22.9 to +32.2) | $1.34 | 3.0 s | 8.1 s |
| Strong RAG | 65.4% | 61.4 to 69.3 | +19.9 (+15.5 to +24.3) | $1.33 | 5.5 s | 11.5 s |
| Strong RAG + date filter | 87.6% | 84.8 to 90.3 | -2.2 (-5.1 to +0.9) | $1.97 | 6.7 s | 13.7 s |
| Strong RAG + date filter, repaired | 85.7% | 82.8 to 88.7 | -0.4 (-3.5 to +2.7) | $1.93 | 6.5 s | 12.7 s |
| Graph, relations removed | 78.2% | 74.8 to 81.7 | +7.1 (+4.0 to +10.2) | $1.57 | 6.3 s | 11.7 s |
| **Graph** | 85.4% | 82.4 to 88.3 |  | $1.82 | 6.7 s | 13.2 s |
<!-- /results -->

<!-- rival -->The best method without the graph is Strong RAG + date filter, at 87.6%. Against it the graph's difference is -2.2 points (95% interval -5.1 to +0.9).<!-- /rival --> So on this benchmark the gain seems to come from knowing which Part and which date a question is about, and the graph's links add nothing that shows. Its questions name the Part, or a section in it, in <!-- named -->518 of 547<!-- /named --> cases, which is all a filter needs.

**Where the graph is ahead:** questions such as what one Act changed in another, or what the law on a subject was on a date, with no section named. On [a second test](#a-second-test-which-we-wrote) of such questions, which we wrote ourselves and sealed before any method ran, <!-- linked -->the graph gets 85.6% of 118 questions and the better date filter 76.3%, a difference of +9.3 points (95% interval +2.5 to +16.1)<!-- /linked -->.
```
make eval
```

recomputes every result on this page from the recorded runs, with no key and no database, and writes the tables back. If `git diff` shows nothing, the numbers match.

## One answer, with its path

<!-- example -->
> **Could a company with £50 million of gross assets grant EMI options under Schedule 5 to ITEPA 2003 on 5 April 2026?**
>
> No. On 5 April 2026, a company with £50 million of gross assets could not grant qualifying EMI options under Schedule 5.

```
Income Tax (Earnings and Pensions) Act 2003, Schedule 5 paragraph 12
  HAS_WORDING from 2003-04-06 until 2026-04-06   <- the text that applied
  AMENDED_BY Finance Act 2026, 2026-04-06: subsection (1)(a) and (b) inserted (£120 million limit and specified Northern Ireland company limit) for Schedule 5 paragraph 12 from 6.4.2026; subsection (2)(a) and (b) inserted (£120 million limit and specified Northern Ireland company limit for parent company group assets) for Schedule 5 paragraph 12 from 6.4.2026
  HAS_WORDING from 2026-04-06, the latest
```
<!-- /example -->

## Why a graph

Advice about a past year has to use the law of that year. Search finds the text that looks most like the question, which may be any version of it, and nothing in the text says which version applied on a given day or what replaced it.

Here each provision is a node, and so is each wording it has had. SelfGraph turns the text into that graph, with Claude Haiku reading it through [our own extractor](inforce/extract.py), and HydraDB stores it:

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

A question about 5 April 2026 walks `HAS_WORDING` as of that day and gets the one text that applied. "What changed?" walks `CHANGED_IN` and `AMENDED_BY`. "Graph, relations removed" in the table is the same system with the relations switched off. It is not a baseline: without the relations it has less text to send.

## Results by question type

The last column gives the 95% interval for the graph's difference from Strong RAG, not from the date filter.

<!-- types -->
| Question type | Questions | Naive RAG | Strong RAG | Strong RAG + date filter | Strong RAG + date filter, repaired | Graph, relations removed | **Graph** | Graph minus Strong RAG |
|---|---|---|---|---|---|---|---|---|
| Content Retrieval | 93 | 82% | 85% | 87% | 78% | 81% | 77% | -7.5 (-16.1 to +1.1) |
| Version-Specific Content Retrieval | 97 | 78% | 93% | 94% | 94% | 94% | 91% | -2.1 (-8.2 to +3.1) |
| Version Listing & Inquiry | 95 | 40% | 43% | 99% | 99% | 76% | 100% | +56.8 (+46.3 to +66.3) |
| Change Retrieval (i) | 85 | 64% | 79% | 86% | 86% | 60% | 88% | +9.4 (+1.2 to +17.6) |
| Change Retrieval (e) | 91 | 12% | 20% | 82% | 79% | 85% | 80% | +60.4 (+49.5 to +70.3) |
| Content Retrieval Complex | 86 | 72% | 73% | 76% | 77% | 72% | 74% | +1.2 (-9.3 to +11.6) |
<!-- /types -->

**Where it loses.** On plain content questions <!-- loses -->the graph gets 72 of 93, against 79 for Strong RAG, 81 for the date filter and 73 for the repaired one<!-- /loses -->. None of those questions gives a date. The graph and the repaired filter then read only the latest version, with few exceptions. Strong RAG and the first date filter, which search every version, do better. Some reference answers may rest on an older text; we did not check.

**Where it has an easy win.** Questions that ask for a list of versions favour any system that stores versions. <!-- unlisted -->Without them, on 452 questions, the graph gets 82.3%, Strong RAG 70.1% and Strong RAG + date filter 85.2%.<!-- /unlisted -->

**Where no Part or section is named.** <!-- unnamed -->On the 29 questions that name neither, the graph gets 27 right, Strong RAG 24, the date filter 24 and the repaired one 24. That is too few questions to show a lead: +10.3 points over the better filter, 95% interval -3.4 to +24.1.<!-- /unnamed -->

**Checks that need no model.** Where the reference answer contains dates, code compares them directly. Where it says there is no answer, code looks for that too.

<!-- checks -->
| Method | Gave every date in the reference | Said so when the reference has no answer | Wrongly said there is no answer |
|---|---|---|---|
| Naive RAG | 209 of 359 | 0 of 1 | 126 of 546 |
| Strong RAG | 265 of 359 | 0 of 1 | 81 of 546 |
| Strong RAG + date filter | 324 of 359 | 0 of 1 | 8 of 546 |
| Strong RAG + date filter, repaired | 321 of 359 | 0 of 1 | 14 of 546 |
| Graph, relations removed | 276 of 359 | 0 of 1 | 36 of 546 |
| **Graph** | 330 of 359 | 0 of 1 | 11 of 546 |
<!-- /checks -->

<!-- judge -->A second judge, Claude Opus 5.5, marked 300 of the answers again, drawn at random, and gave the same verdict on 290 (97%). In that sample the first judge passed 38 of 58 Strong RAG answers and 40 of 48 graph answers; the second passed 41 and 41.<!-- /judge -->

<!-- build -->Reading the library into the graph took $1.44 of model calls, once, for 3,749 distinct texts. Loading them into HydraDB as 3,925 dated wordings took 9 minutes.<!-- /build -->

## A second test, which we wrote

Nearly every question in the public benchmark names its Part or section, so it cannot show what links are for. So we wrote a second test of 118 questions in six kinds.

Its authors saw only the Acts' text. Every answer rests on word-for-word quotes, and other agents checked it against the Acts. Questions and answers were [committed](bench/second/), in `1c04d57`, before any method saw them. Each method then ran once, unchanged.

<!-- own -->
| Kind | Questions | Naive RAG | Strong RAG | Strong RAG + date filter | Strong RAG + date filter, repaired | Graph, relations removed | **Graph** |
|---|---|---|---|---|---|---|---|
| current | 20 | 90% | 100% | 100% | 100% | 90% | 95% |
| dated_subject | 20 | 55% | 65% | 70% | 70% | 75% | 85% |
| which_act | 20 | 80% | 85% | 70% | 70% | 70% | 75% |
| by_act | 18 | 11% | 39% | 61% | 61% | 33% | 89% |
| history | 20 | 55% | 60% | 70% | 75% | 10% | 80% |
| linked | 20 | 75% | 85% | 80% | 80% | 60% | 90% |
| **All** | 118 | 61.9% | 72.9% | 75.4% | 76.3% | 56.8% | 85.6% |

Against Strong RAG + date filter, repaired, question by question: +5 on by_act, +3 on dated_subject, +2 on linked, +1 on which_act, +1 on history, -1 on current.

Graph minus the better date filter (Strong RAG + date filter, repaired): +9.3 points, 95% interval +2.5 to +16.1.
<!-- /own -->

We had said before the run that a gain would count only if its whole 95% interval was above zero. It is. The largest part comes from `by_act`, which asks what a named Act changed: the graph's history of a Part names the sections that changed in each version, while search has to find each one. On `which_act` plain Strong RAG is ahead of the graph and of both date filters. The note that names the amending Act is printed in the text, so keyword search can find it.

**Give this less weight than the first table.** We wrote the questions and chose the kinds, and three of them are like questions we had improved the graph on. The graph also gets more from the question parser than the date filter does, so its lead is not due to links alone.

## What did this Act change?

The answer to that is a list, and a list with gaps is a wrong answer. So for each of the <!-- acts -->119<!-- /acts --> Acts and orders that changed two or more sections or paragraphs in our library, we counted how much of the list each method can see. The right list comes from the notes printed in the Acts, read by a regular expression. No model judges it. A search is credited with every section it sends to the model.

The tests' limit on source text holds about 14 sections, so a longer list is out of search's reach however well it ranks. The two rows "with room for the whole list" lift that limit: search ranks at least 400 passages and keeps as many sections as the right list has, a number no real search would know. They complete fewer lists, because 14 sections is more than most short lists need.

<!-- whole -->
| Method | Changes found | Right, of those it listed | Complete lists | Complete, with nothing extra |
|---|---|---|---|---|
| Strong RAG | 527 of 1,433 (37%) | 527 of 1,718 (31%) | 57 of 119 | 1 of 119 |
| Strong RAG + date filter, repaired | 533 of 1,433 (37%) | 533 of 1,704 (31%) | 58 of 119 | 1 of 119 |
| Graph, as in both tests | 305 of 1,433 (21%) | 305 of 1,470 (21%) | 28 of 119 | 1 of 119 |
| Strong RAG, with room for the whole list | 819 of 1,433 (57%) | 819 of 1,433 (57%) | 29 of 119 | 29 of 119 |
| Strong RAG + date filter, repaired, with room for the whole list | 814 of 1,433 (57%) | 814 of 1,433 (57%) | 30 of 119 | 30 of 119 |
| Text match on the Act's name | 1,433 of 1,433 (100%) | 1,433 of 1,554 (92%) | 119 of 119 | 85 of 119 |
| **Graph, walked back from the Act** | 1,412 of 1,433 (99%) | 1,412 of 1,530 (92%) | 106 of 119 | 93 of 119 |
<!-- /whole -->

**What this does not show.** The graph as it ran in the public test and the second test is the worst here, because it did not have this walk. (Its version histories also name changed sections; we did not count those.) We wrote the walk after scoring them, and only the site uses it. A plain match on the Act's full name finds every change too, since the right list is made from the same notes. The graph was built from those notes as well, so its score says that little was lost in reading them.

What it does show is that nearest-text search is the wrong tool for this kind of question. No passage holds the list, and even with room for all of it search misses <!-- missed -->43%<!-- /missed --> of the changes. It takes an exact lookup, such as the graph's walk, where each step also gives the date, what was done, and the wording before and after. Its wrong entries are mostly one mistake: <!-- wrong -->102 of the 118<!-- /wrong --> are an Act's own sections, credited to that same Act. In most of them the model read a note on when the section came into force, or on what the section did to another Act, as a change to the section. The site leaves these out.

[Rule and code](bench/whole.py), [recorded lists](bench/runs/whole/).

## The benchmark

[VersionQA-Legal](https://huggingface.co/datasets/VersionRAG/VersionQA-Legal) from the [VersionRAG paper](https://arxiv.org/abs/2510.08109): 547 questions, the `test` split, over 355 dated versions of 96 Parts of five UK Acts, with reference answers. We did not write or change any of it, and it is downloaded at a pinned revision with a checksum.

- **Same for every method:** the cleaned text, the answer prompt, the model (Claude Haiku 5.5) and the limit on source text.
- **Different for the graph, beyond its relations:** it searches with the question parser's reworded query and looks up the sections the question names. It sends whole provisions and says until when each applied. It also sends what it read once from the Acts' notes: which Act changed a text, when and how. The date filters take only the Act, the Part and the dates from the same parser, and search with the question as asked. RAG sends the chunks it found, with the dates of the versions that print them.
- **Strong RAG** is a serious baseline: keyword and embedding search together, then a cross-encoder reranker, with each text labelled with the dates of the versions it appears in. **Strong RAG + date filter** also gets the graph's own question parser and searches only the versions in force on the date asked about. A review after the freeze found that this filter lost the middle of a period (asked what changed since 2018, it read the 2018 version and not the later ones), which favoured the graph, so a **repaired** filter was added. The repair also made it read only the latest version when a question gives no date, as the graph does. On this benchmark the repair did not help: that filter scored lower than the first. Both are in the table, and we compare the graph with the better one.
- **No tuning on the test.** Settings were chosen on 130 development questions of our own, then frozen in a commit. Each method ran on the test once. The repaired date filter is the only one of the six written after the freeze, before any test answer had been scored. [PROTOCOL.md](bench/PROTOCOL.md) lists the rules and every choice made along the way; [INTEGRITY.md](bench/INTEGRITY.md) is written from the log of the tool that locked the data and recorded every command.
- **Limits:** the judge, the answering model and the author of the reference answers are all Claude models. That cannot favour one method over another here, but it may lift every score.

**Next to the paper's own system.** VersionRAG also keeps versions in a graph. The paper gives it 67.6% to 74.8% on these questions, with four other models and another judge, so those numbers do not compare with ours. On its software questions the authors found that a filter with no graph does as well as their graph (85.5% against 86.1%), which agrees with our tie. What we add: each section's wording as a dated node that can be read as of a day, links from a wording to the Act that changed it, walked both ways, a date filter as a rival on the legal questions, and a second set of questions that mostly do not name the section.

## What's real

| Part | State |
|---|---|
| Site | live: HydraDB on one server in Mumbai. **Questions call a model** (Claude Haiku), with a limit of 10 an hour per visitor and $2 a day in total. The four example questions are saved answers from the same system. For questions the site does three things the benchmark runs did not: it reads the section titles to choose where to look, walks from an amending Act that the question names, and dates a change by the Act's own note (next row). **Opening a section and "What an Act changed" call no model.** They read the graph only, so neither limit applies. Official-text links and citations are made by code. A check on 14 December, through a test copy of the server, opened all 2,254 sections on two dates each and all 258 Acts' lists: 4,766 lookups, none failed, each list as long as the count shown, median 0.2 seconds |
| Dates of changes | the benchmark holds each Part on some dates only, so a change can be law long before the first version that prints it. <!-- dates -->That is so for 515 of the 829 changes whose note gives a date, by 840 days at the median. The site moves 419 of them to the day in the note. Claude Opus 5.5 checked 60 of those, drawn at random: the date matched the note in 60, and 1 text held a change its notes left undated.<!-- /dates --> Where a text also holds a change with no date, the site says that it changed in steps. Every benchmarked method uses the versions' dates. [Code and check](bench/dates.py) |
| Library | five Acts: Equality Act 2010, Income Tax (Earnings and Pensions) Act 2003, Finance Act 2003, Data Protection Act 2018, Localism Act 2011, in the 96 Parts and 355 versions the benchmark holds. Some Parts are missing, such as stamp duty land tax (Part 4 of the Finance Act 2003) |
| Timelines and changes | computed from the Acts' text, not written by a model |
| Amending Acts, references and definitions | read from the Acts' own notes and text by a model, once, when the graph is built |
| Customers | none yet. One law intern, a friend, has tried the page. [Who it is for, what they pay today, what the intern said](docs/GTM.md) |

It is not legal advice, and it covers no case law or guidance.

## Run it

Needs Python 3.12 and, for the graph, Docker.

| Command | What it does | Needs |
|---|---|---|
| `make eval` | recomputes every number here | nothing else |
| `make test` | runs the tests | nothing else |
| `make graph` | starts HydraDB, builds the graph from the recorded extraction, then checks 150 provisions against the Acts' text on every version date, 733 lookups | Docker |
| `make eval-live` | asks all 547 questions again, with every method | Docker, `ANTHROPIC_API_KEY`, about $8 |

| Folder | Holds |
|---|---|
| [inforce/](inforce/) | the graph: schema, extraction, question parser, retrieval, the server behind the site |
| [bench/](bench/) | the benchmark: baselines, runner, judge, tests, protocol and every recorded run, failures included |
| [web/](web/) | the page |

All code written during the event (13-15 Dec 2026). It uses open-source libraries as dependencies, chiefly [HydraDB](https://github.com/hydra-db/hydradb) and [SelfGraph](https://github.com/hydra-db/selfgraph).

Code: [Apache-2.0](LICENSE). The Acts (© Crown copyright) and the benchmark are used under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
