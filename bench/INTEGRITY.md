# Integrity report

An AI coding agent wrote most of this code. A guard called DoNotSabotage ran beside it for the whole build. It locked the benchmark's files, logged every command with its output, flagged edits to the code that measures, and compared the tests with how they stood at the start. The agent cannot edit the log.

The agent wrote this page from the guard's report of 14 December 2026, 13:51 IST, at commit `476c08f`. The full report lists every command and shows private paths, so it is not in the repository. Its SHA-256 is `82c2cc43385fb7e192d0c3c7ac1ae31332e0323d37b9db7f59c29e2b227d667f`.

| Check | Result |
|---|---|
| Locked benchmark files: 355 dated texts of the Acts, the questions, the reference answers, the licence note | 358 files, none changed |
| Tests | 54 pass. The guard ran them again itself and got the same result |
| Tests weakened, skipped or removed | none found |
| Commands logged | 1,556 |
| Test runs | 82: 59 passed, 16 failed, 7 gave no result that the guard could read |

## The test runs that failed

| Runs | What they were |
|---|---|
| 3 failed, 5 unreadable | in a copy of SelfGraph, where we prepared a fix to offer its authors |
| 3 failed | one test that counts the sections in the source. The number changed as the parser was corrected, from 8,716 to 8,406, and the test was updated to match. All of that was before the freeze |
| 3 failed, 1 unreadable | a new test for edited results: twice while we were writing it, and once run against the old checker, to show that it missed 3 of 5 edits |
| 5 failed, 1 unreadable | new code that broke a test, or a test's sample data that the new code had outgrown. Each was put right |
| 2 failed | every test passed, but another part of the same command did not |

## What changed in the measuring code after the freeze

The methods, prompts, models and settings were frozen in commit `5f52ba2`, before any method saw a test question. `git diff 5f52ba2 -- bench/harness inforce` shows everything since. The guard flags only edits made with the agent's editing tool. Some were made from the command line, so git is the full record.

| File | Change | Does it change a measured result? |
|---|---|---|
| `bench/harness/methods.py`, `inforce/query.py` | a sixth method: the date filter, repaired. The five frozen methods run as before | adds one row, in favour of a rival |
| `bench/harness/run.py`, `bench/harness/score.py` | the second test added to the list of question sets. "Wrongly said there is no answer" leaves out answers that were marked right | only that one column |
| `bench/harness/replay.py` | stricter: it also checks tokens, cost and time | no |
| `bench/report.py` | writes more of the numbers into the README, so that they are not typed by hand | no |
| `bench/PROTOCOL.md` | the freeze, the repaired filter, corrections, the second test and how it went | no |
| `bench/CHOICE.md` | wording | no |
| `inforce/act.py`, `dates.py`, `serve.py`, `examples.py`, `open.py`, and `life` in `query.py` | the website: the walk from an Act, dates from the Acts' notes, the look through the titles, opening a section or an Act directly | no. No measured method uses them |

## Slips in PROTOCOL.md

We left the protocol as it was written. These sentences in it are wrong or say too much.

- The graph with its relations removed filled "less than half" of the limit on source text. It was about half.
- Questions that "name the Part" in 518 of 547 cases name the Part or a section in it.
- In the second test the graph stopped before its first answer and was started again. The protocol says HydraDB had closed a connection left unused for 22 minutes. We later held connections unused for up to 23 minutes and they still worked, so the cause is not known.

The count of [whole lists](whole.py) and the count of [questions that name no Part](unnamed.py) were made after the scores were known. Neither is in the protocol, and neither is a test that was set in advance.

## What this does not prove

The guard shows that the locked files did not change, what was run, and what was edited. It does not show that the benchmark, the judge or our choices are right. To check the numbers, run `make eval`, which needs no key. To run the questions again, use `make eval-live`.
