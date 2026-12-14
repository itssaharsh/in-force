// node web/cite.test.mjs
import assert from "node:assert/strict";
import { address, cardDate, cite, madeBy, needsAct, noted, stepped, version } from "./cite.js";

const L = "https://www.legislation.gov.uk/";
assert.equal(address("Equality Act 2010, section 124", "2010-07-06"), L + "ukpga/2010/15/section/124/2010-07-06");
assert.equal(address("Income Tax (Earnings and Pensions) Act 2003, Schedule 5 paragraph 12", "2026-04-06"), L + "ukpga/2003/1/schedule/5/paragraph/12/2026-04-06");
assert.equal(address("Equality Act 2010, Part 9, section 124: Remedies: general", "2015-10-01"), L + "ukpga/2010/15/section/124/2015-10-01");
assert.equal(address("Data Protection Act 2018, Schedule 19 Part 1, paragraph 1: Registration Service Act 1953 (c. 37)", "2018-05-25"), L + "ukpga/2018/12/schedule/19/paragraph/1/2018-05-25");
assert.equal(address("Income Tax (Earnings and Pensions) Act 2003, Part 7A, section 554Z1", "2011-07-19"), L + "ukpga/2003/1/section/554Z1/2011-07-19");
assert.equal(address("Finance Act 2003, Schedule 4ZA paragraph 3", "2016-09-15"), L + "ukpga/2003/14/schedule/4ZA/paragraph/3/2016-09-15");
assert.equal(address("Localism Act 2011, section 1"), L + "ukpga/2011/20/section/1");
assert.equal(address("Version history of Equality Act 2010, Part 5 (Work)", "2010-07-06"), null);
assert.equal(address("Every provision changed by the Finance Act 2026", "2026-04-06"), null);
assert.equal(address("Equality Act 2010, Schedule 3 Part 1, opening text", "2010-10-01"), null);
assert.equal(address("Finance Act 2026, section 1", "2026-04-06"), null);

assert.equal(cardDate("This text applies from 2010-04-01, the date its notes give. The first version held here that prints it is dated 2014-10-01. It is in the latest version"), "2014-10-01");
assert.equal(cardDate("This text is printed from the version dated 2010-07-06 until the version dated 2013-10-01, but was not yet in force: it applies from 2010-10-01"), "2010-07-06");
assert.equal(cardDate("In the versions dated 2003-04-06, 2007-07-19"), "2003-04-06");
assert.equal(cardDate("Changed by the Finance Act 2026, from 2026-04-06: words inserted"), undefined);

assert.equal(version({ from: "2024-01-01", printed: "2026-04-06" }), "2026-04-06");
assert.equal(version({ from: "2024-01-01" }), "2024-01-01");

const first = { from: "2010-07-06", until: "2015-10-01", starts: "2010-10-01", repealed: false, made_by: [], printed: "2010-07-06" };
assert.equal(cite("Equality Act 2010, section 124", first, "(1)This section applies...\n(2)The tribunal may\n", "2012-03-01"),
  "(1)This section applies...\n(2)The tribunal may\n\nEquality Act 2010, s 124, as it applied on 1 March 2012.\nThis wording: from 1 October 2010 to 1 October 2015.\nOfficial text: " + L + "ukpga/2010/15/section/124/2010-07-06");
assert.match(cite("Equality Act 2010, section 124", first, "x", "2010-08-01"), /s 124, as printed on 1 August 2010, not yet in force\./);
const later = { from: "2024-01-01", until: null, starts: null, repealed: false, printed: "2026-04-06", made_by: [{ by: "Crime and Courts Act 2013", date: "2014-04-22" }, { by: "Deregulation Act 2015", date: "2015-10-01" }] };
assert.equal(cite("Income Tax (Earnings and Pensions) Act 2003, Schedule 5 paragraph 12", later, "x", null),
  "x\n\nIncome Tax (Earnings and Pensions) Act 2003, sch 5 para 12.\nThis wording: from 1 January 2024. No later wording held here.\nMade by: Crime and Courts Act 2013, 22 April 2014; Deregulation Act 2015, 1 October 2015.\nOfficial text: " + L + "ukpga/2003/1/schedule/5/paragraph/12/2026-04-06");
assert.match(cite("Equality Act 2010, section 26", { from: "2010-07-06", until: "2010-10-01", starts: "2010-10-01", made_by: [] }, "x", null), /printed from 6 July 2010 to 1 October 2010, not in force in that time\./);
assert.match(cite("Equality Act 2010, section 125", { from: "2015-10-01", until: null, repealed: true, made_by: [{ by: "Deregulation Act 2015", date: "2015-10-01" }] }, "(taken out)", "2016-03-01"),
  /s 125, repealed: no wording applied on 1 March 2016\.\nRepealed from 1 October 2015\.\nRepealed by: Deregulation Act 2015, 1 October 2015\./);
assert.doesNotMatch(cite("Finance Act 2003, section 9", { from: "2026-04-01", made_by: [] }, "x", null), /undefined|Made by/);

/* The copy never claims more than the panel. */
const ref124 = "Equality Act 2010, section 124", steps = { by: "Crime and Courts Act 2013", date: "2014-04-22", whole_from: "2015-10-01" };
const stepCopy = cite(ref124, first, "x", "2014-06-01", { stepping: steps });           // being changed in steps
assert.match(stepCopy, /\nEquality Act 2010, s 124, as last printed before 1 June 2014\.\nNot the full wording of that day: it was being changed in steps\. The Crime and Courts Act 2013 changed it from 22 April 2014\. The first wording held here with every change in it applies from 1 October 2015\. Check the official text\.\nThis wording: printed from 1 October 2010 to 1 October 2015\.\n/);
assert.doesNotMatch(stepCopy, /as it applied/);
assert.ok(stepCopy.includes(stepped(ref124, steps)));
assert.doesNotMatch(cite(ref124, first, "x", null, { stepping: steps }), /steps|printed before|applied on/);   // no day asked: no claim about one
const late = { by: "Finance Act 2026", date: "2026-04-06", shown_from: "2026-05-01" };   // dated from the note, printed later
const lateCopy = cite(ref124, { ...first, until: null }, "x", "2026-04-10", { late });
assert.match(lateCopy, /as it applied on 10 April 2026\.\nDated from the Act's own note\. The Finance Act 2026 changed it on 6 April 2026\. The first version held here that prints the new words is dated 1 May 2026\.\n/);
assert.ok(lateCopy.includes(noted(ref124, late)));
const early = cite(ref124, first, "x", "2010-08-01");                                    // printed, not yet in force
assert.match(early, /as printed on 1 August 2010, not yet in force\.\nThis wording: from 1 October 2010/);
assert.doesNotMatch(early, /applied on/);
const gone = cite("Equality Act 2010, section 125", { from: "2015-10-01", until: null, repealed: true, made_by: [] }, "(taken out)", "2016-03-01", { stepping: steps });   // repealed
assert.match(gone, /repealed: no wording applied on 1 March 2016\.\nRepealed from 1 October 2015\./);
assert.doesNotMatch(gone, /as it applied|steps/);
assert.doesNotMatch(cite(ref124, first, "x", null), /applied on|printed on|printed before/);   // before the first version held, or a day still to come: the page passes no day
const undated = cite(ref124, { ...first, undated: ["Equality Act 2010 (Amendment) Order 2012"] }, "x", "2012-03-01");   // a change with no day in its note
assert.match(undated, /\nAlso changed by Equality Act 2010 \(Amendment\) Order 2012, on a day the notes do not give\.\n/);
assert.doesNotMatch(cite(ref124, { ...first, undated: [] }, "x", "2012-03-01"), /Also changed/);

assert.equal(needsAct("What does section 1 pertain to?"), "Section 1");
assert.equal(needsAct("what does sch 5 para 12 say"), "Schedule 5");
assert.equal(needsAct("Paragraph 12 on 5 April 2026?"), "Paragraph 12");
assert.equal(needsAct("Explain s.124A"), "Section 124A");
assert.equal(needsAct("What is the actual rule in sections 3 to 5"), "Section 3");
assert.equal(needsAct("What does section 1 pertain to? (Equality Act 2010)"), null);
assert.equal(needsAct("Section 45 of the DPA in 2019"), null);
assert.equal(needsAct("Did ITEPA schedule 5 change?"), null);
assert.equal(needsAct("section 9 of FA 2003"), null);
assert.equal(needsAct("Section 1 of the localism law"), null);
assert.equal(needsAct("EQUALITY section 4"), null);
assert.equal(needsAct("it's 3 years after the change, what applies?"), null);
assert.equal(needsAct("What changed for EMI options on 6 April 2026?"), null);
assert.equal(needsAct("Was there a limit in 2012?"), null);
const own = { by: "Equality Act 2010", date: "2010-10-01" }, other = { by: "Deregulation Act 2015", date: "2015-10-01" };
assert.deepEqual(madeBy("Equality Act 2010, section 128", { made_by: [own, other] }), [other]);
assert.deepEqual(madeBy("Equality Act 2010, section 186", { made_by: [own], repealed: true }), [own]);
assert.equal(noted("Equality Act 2010, section 128", { by: "The Equality Act 2010", date: "2010-10-01", shown_from: "2015-10-01" }), "The note gives 1 October 2010. The first version held here that prints these words is dated 1 October 2015.");
assert.match(stepped("Data Protection Act 2018, section 204", { by: "Data Protection Act 2018", date: "2019-12-02", whole_from: "2024-12-13" }), /^A note dates one step to 2 December 2019\./);
console.log("cite.js: all checks pass");
