/* The parts of the page that need no browser: where a wording is on legislation.gov.uk, the citation that goes with it, and whether a question names an Act. */
export const day = d => new Date(d + "T00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

const IDS = { "Equality Act 2010": "ukpga/2010/15", "Income Tax (Earnings and Pensions) Act 2003": "ukpga/2003/1", "Finance Act 2003": "ukpga/2003/14", "Data Protection Act 2018": "ukpga/2018/12", "Localism Act 2011": "ukpga/2011/20" };

/* "Equality Act 2010, section 124", a source's "Equality Act 2010, Part 9, section 124: Remedies" or "..., Schedule 19 Part 1, paragraph 1: ..." */
function where(ref) {
  const [act, ...rest] = ref.split(": ")[0].split(", "), place = rest.join(", ");
  const s = place.match(/(?:^|, )section (\w+)$/), p = place.match(/^Schedule (\w+)(?: Part \w+)?,? paragraph (\w+)$/);
  return IDS[act] && (s || p) ? { act, id: IDS[act], section: s?.[1], schedule: p?.[1], paragraph: p?.[2] } : null;
}
export function address(ref, date) {
  const w = where(ref);
  return w && `https://www.legislation.gov.uk/${w.id}/${w.section ? `section/${w.section}` : `schedule/${w.schedule}/paragraph/${w.paragraph}`}${date ? "/" + date : ""}`;
}
/* The version of legislation.gov.uk that prints a wording. */
export const version = w => w.printed || w.from;
export const cardDate = line => (line.match(/that prints it is dated (\d{4}-\d\d-\d\d)/) || line.match(/\bversions? dated (\d{4}-\d\d-\d\d)/) || [])[1];

/* A note that names the section's own Act mostly says when the section began, so it is not shown as an amendment unless it repeals it. */
const own = (ref, by) => noThe(by) === ref.split(", ")[0];
export const madeBy = (ref, w) => w.made_by.filter(m => w.repealed || !own(ref, m.by));
export const noThe = by => by.replace(/^The /, "");
/* The facts behind the panel's warnings, worded once for the panel and the copied citation. */
export const stepped = (ref, s) => `${own(ref, s.by) ? `A note dates one step to ${day(s.date)}` : `The ${noThe(s.by)} changed it from ${day(s.date)}`}. The first wording held here with every change in it applies from ${day(s.whole_from)}.`;
export const noted = (ref, l) => `${own(ref, l.by) ? `The note gives ${day(l.date)}` : `The ${noThe(l.by)} changed it on ${day(l.date)}`}. The first version held here that prints ${own(ref, l.by) ? "these" : "the new"} words is dated ${day(l.shown_from)}.`;

/* `on` is the day asked about, or null when no day was asked about for this wording. `row` brings what the graph found
   about that day: a change made in steps (`stepping`) or a change printed only later (`late`). */
export function cite(ref, w, text, on, row = {}) {
  const at = where(ref), name = at ? `${at.act}, ${at.section ? `s ${at.section}` : `sch ${at.schedule} para ${at.paragraph}`}` : ref;
  const start = w.starts > w.from ? w.starts : w.from, url = address(ref, version(w));
  const steps = on && !w.repealed && row.stepping, late = on && !steps && row.late;
  const asked = !on ? "" : w.repealed ? `, repealed: no wording applied on ${day(on)}` : w.starts > on ? `, as printed on ${day(on)}, not yet in force` : steps ? `, as last printed before ${day(on)}` : `, as it applied on ${day(on)}`;
  const warn = [steps && `Not the full wording of that day: it was being changed in steps. ${stepped(ref, steps)} Check the official text.`, late && `Dated from the Act's own note. ${noted(ref, late)}`].filter(Boolean);
  const span = w.repealed ? `Repealed from ${day(w.from)}.` : w.until && start >= w.until ? `This wording: printed from ${day(w.from)} to ${day(w.until)}, not in force in that time.`
    : steps && w.until ? `This wording: printed from ${day(start)} to ${day(w.until)}.` : `This wording: from ${day(start)}${w.until ? ` to ${day(w.until)}.` : ". No later wording held here."}`;
  const by = w.made_by?.length ? `${w.repealed ? "Repealed by" : "Made by"}: ${w.made_by.map(m => m.by + (m.date ? ", " + day(m.date) : "")).join("; ")}.` : null;
  const undated = w.undated?.length ? `Also changed by ${w.undated.join("; ")}, on a day the notes do not give.` : null;
  return [text.trim(), "", `${name}${asked}.`, ...warn, span, by, undated, url && `Official text: ${url}`].filter(l => l != null).join("\n");
}

const NAMED = /\b(?:act|regulations|order|code|equality|eqa|itepa|income tax|earnings|finance|fa 2003|localism|data protection|dpa)\b/i;
const NUMBERED = /(?<![\w'’])(schedule|section|sch|paragraph|para|s)s?\.?\s?(\d+[a-z]*)\b/i;
const WORD = { sch: "Schedule", sec: "Section", s: "Section", par: "Paragraph" };
/* "Section 1" when a question gives a number but no Act, else null. */
export function needsAct(question) {
  const m = !NAMED.test(question) && question.match(NUMBERED);
  return m ? `${WORD[m[1].toLowerCase().slice(0, 3)]} ${m[2]}` : null;
}
