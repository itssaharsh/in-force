# Who needs In Force, and what they would pay

## The problem

Advice about a past year has to use the law of that year. The text that comes up first is today's.

- In *Copeland v E Coomes (Holdings) Ltd* (UKEAT/0606/12, 13 June 2013) an employment tribunal dismissed an age claim under regulation 30 of the 2006 Age Regulations. That rule had been repealed on 1 October 2010. Both sides and the appeal tribunal had to rebuild the "legislative trail", and the claim was sent back to be heard again. [Judgment](https://assets.publishing.service.gov.uk/media/5992ce39ed915d57479fd302/Mrs_L_Copeland_v_E_Coomes__Holdings__Ltd_UKEAT_0606_12_LA.pdf)
- On 6 April 2026 the Finance Act 2026 raised the asset limit for companies granting EMI share options from £30 million to £120 million, except for some in Northern Ireland. One day decides whether a £50 million company passes that test.

AI makes this worse when it gives the current text without saying so. A Stanford study found that commercial legal research tools made things up in 17% to 33% of answers when it tested them in 2024. [Paper](https://arxiv.org/abs/2405.20362)

## Who buys

**The head of tax technical, or of knowledge, at an accountancy or law firm.** They answer for what the firm's advisers rely on, and they already hold the budget for legislation services. The daily user is the adviser or trainee who checks the wording behind a letter.

**Where we start:** advisers on employee share schemes. EMI's limits changed on 6 April 2026, so every grant now needs its date checked against the right text, and the Act is already in the library.

**Two questions it answers.** What did this say on the date that matters to my client? And when a new Act lands, what did it change? For the second, In Force lists the sections held here that the Act changed, with the old words beside the new ones. For ITEPA 2003 the Finance Act 2026 comes to 23.

## What organisations pay today

From public contract notices, and for Rushcliffe its reply to a freedom of information request.

| Buyer | What for | Price |
|---|---|---|
| [HMRC](https://www.contractsfinder.service.gov.uk/Notice/e4b2407e-f602-42f7-a554-2dd5180795e5) | Croner-i tax library | £1,350,000 for 3 years |
| [Manchester City Council](https://www.find-tender.service.gov.uk/Notice/055241-2025) | online legal research | £496,586 for 3 years |
| [Rushcliffe Borough Council](https://www.rushcliffe.gov.uk/about-us/about-the-council/freedom-of-information/foi-responses-contracts-and-procurement/foi-responses-contracts-and-procurement-2026/4018390/) | Practical Law and Westlaw, 5 licences | £21,846 a year, or £4,369 a licence |
| [The National Archives](https://www.find-tender.service.gov.uk/Notice/023626-2025) | Lexis+ legislation | £12,098 |

## What one practitioner told us

One person's view, in our words: a law intern who is a friend of the builder. They are not the buyer described above, and one view proves nothing.

- **The work.** Last week they were drafting counterarguments and affidavits for a court case. The AI models they tried kept giving different answers, so they went to books and spent about an hour searching online for the official law and what it said.
- **The page.** Their first question was what section 1 is about, with no Act named. The test results meant little to them.
- **Trust.** If it is right 65% of the time, they would still check the answer.
- **Paying.** To them it is a knowledge database. People might pay, depending on how accurate it is and, they said, on who you know.

What we changed the same day: every wording links to the official text of that version and can be copied with its citation, a question with no Act named asks which one, any section opens directly on a date with no AI, and the test results start in plain words.

## Our price

**£40 a user a month**, £480 a year, as an addition to those libraries and not a replacement.

- **What it has to save:** 17 minutes a month of a trainee or paralegal, at the courts' [guideline rate](https://www.gov.uk/guidance/solicitors-guideline-hourly-rates) of £142 an hour outside London, or 8 minutes of a senior solicitor at £295.
- **What it costs us:** <!-- cost -->$0.0018<!-- /cost --> of model calls per question, measured on the benchmark. The site also reads the list of section titles for each question, which brings an answer to under $0.01. An adviser asking 20 questions a working day costs us under £4 a month in model calls.

## What else is out there

Westlaw UK, Lexis+ and vLex show older versions of an Act, and legislation.gov.uk does so free for many. It also [lists the changes an Act made](https://www.legislation.gov.uk/changes), free, with the section and the kind of change. Open-source connectors give chat tools access to legislation.gov.uk. With all of these the reader still picks the version and compares the texts. In Force takes the question with its date and returns the wording, what changed it and when, with each step shown. Next to legislation.gov.uk it adds the old and new words side by side and the sections a wording refers to, and it links each wording back to that version there. We also publish a test of how often it is right, including where it loses.

## What is not proven yet

- No customer has paid. One law intern has looked at it, and no firm has tried it. The price is our proposal.
- It covers five Acts. Adding one means loading its dated versions: <!-- build -->Reading the library into the graph took $1.44 of model calls, once, for 3,749 distinct texts. Loading them into HydraDB as 3,925 dated wordings took 9 minutes.<!-- /build -->
- It reads Acts only: no case law, guidance or regulations in their own right.
