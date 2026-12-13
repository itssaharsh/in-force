const $ = (s, at = document) => at.querySelector(s);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter(k => k != null)); return n; };
const day = d => new Date(d + "T00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const noThe = by => by.replace(/^The /, "");
const short = ref => { const [act, ...rest] = ref.split(", "); return [rest.join(", ").replace(/^s/, "S"), act]; };
const dated = s => s.replace(/\b(\d{4}-\d\d-\d\d)\b/g, (m, d) => isNaN(Date.parse(d)) ? m : day(d));
const today = new Date().toISOString().slice(0, 10);
let shown = null, examples = [], mode = "graph";

/* ---------- the timeline, drawn from what the graph returned ---------- */

const inForce = (row, date) => row.wordings.find(w => w.from <= (date || today) && (!w.until || (date || today) < w.until));
const when = p => p.date && p.date < today ? p.date : today;
/* A question that names only a month or a year is read at its last day, and the calendar says so. */
function asked(question, date) {
  const [Y, M, D] = date.split("-"), d = new Date(date + "T00:00Z"), month = d.toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" });
  const last = new Date(Date.parse(date) + 864e5).getUTCDate() === 1 && date !== today;
  if (last && M === "12" && !/\bdec|\b31\b|-12-/i.test(question)) return { top: "Year", big: Y, low: "at its end", label: `End of ${Y}`, wide: true };
  if (last && !new RegExp(`\\b${D}(st|nd|rd|th)?\\b`).test(question)) return { top: month, big: Y, low: "at month end", label: `${month} ${Y}`, wide: true };
  return { top: month, big: String(+D), low: Y, label: date === today ? "Today" : day(date) };
}
/* The calendar page: what it says, and how far along the panel it hangs. */
function leaf(on, x) {
  const cal = $("#calendar");
  $("b", cal).textContent = on.top; $("strong", cal).textContent = on.big; $("i", cal).textContent = on.low; cal.classList.toggle("wide", !!on.wide);
  cal.style.setProperty("--x", Math.max(innerWidth < 640 ? 15 : 10, Math.min(90, x)));
  cal.classList.remove("turn"); void cal.offsetWidth; cal.classList.add("turn");
}
const dead = w => w.repealed, early = (w, d) => w.starts && d < w.starts;

function draw(p) {
  const box = $("#picture"), cal = $("#calendar");
  box.replaceChildren(); $("#path").replaceChildren();
  cal.classList.toggle("none", !p?.rows.length);
  if (!p?.rows.length) return;
  const date = when(p);
  const first = [date, ...p.rows.flatMap(r => r.wordings.map(w => w.from))].sort()[0];
  const t = d => Date.parse(d), a = t(first) - 2e10, z = t(today) + 6e9;
  const x = d => Math.max(0, Math.min(100, 100 * (t(d) - a) / (z - a)));
  const [y0, y1] = [new Date(a).getUTCFullYear() + 1, new Date(z).getUTCFullYear()], step = Math.max(1, Math.ceil((y1 - y0) / (innerWidth < 640 ? 4 : 6)));
  const axis = el("div", { className: "axis" });
  for (let y = y0; y <= y1 && x(`${y}-01-01`) < 95; y += step) { const s = el("span", {}, String(y)); s.style.left = x(`${y}-01-01`) + "%"; axis.append(s); }
  const rows = el("div", { className: "rows" });
  const pin = el("div", { className: "pin" }); pin.style.left = x(date) + "%"; rows.append(pin);
  for (const row of p.rows) {
    const bars = el("div", { className: "bars" }), on = inForce(row, date), [name, act] = short(row.ref);
    row.wordings.forEach((w, i) => {
      const left = x(w.from), right = w.until ? x(w.until) : 100, wide = right - left;
      const by = w.made_by.at(-1), gone = dead(w);
      const label = gone ? "Repealed" + (by ? ` by the ${noThe(by.by)}` : "") : early(w, w === on ? date : w.from) ? `Not in force until ${day(w.starts)}` : w === on ? (p.change ? `New wording${by ? `, made by the ${noThe(by.by)}` : ""}` : p.date ? "In force that day" : "In force now") : by ? `Changed by the ${noThe(by.by)}` : `Wording from ${day(w.from)}`;
      const b = el("button", { className: "bar" + (w === on ? " on" : "") + (gone || early(w, w === on ? date : w.from) ? " dead" : "") + (wide / 100 * box.clientWidth < 92 ? " slim" : ""), title: `${name}, wording from ${day(w.from)}${w.until ? " until " + day(w.until) : ""}. ${label}` }, el("span", {}, label));
      b.style.left = left + "%"; b.style.width = `calc(${wide}% - ${w.until ? 4 : 0}px)`;
      if (w === on) { const m = el("i"); m.style.left = `calc(${100 * (x(date) - left) / wide}% - 2px)`; b.append(m); }
      b.setAttribute("aria-label", b.title); b.onclick = () => read(row, w);
      bars.append(b);
    });
    rows.append(el("div", { className: "row" }, el("h2", {}, el("b", {}, name), ` ${row.wordings.at(-1).title}`, p.rows.some(r => short(r.ref)[1] !== act) ? ` (${act})` : ""), bars));
  }
  box.append(axis, rows);
  leaf(asked(shown.question, date), x(date));
}

/* ---------- one Act and everything it changed, walked backwards in the graph ---------- */

const brief = d => new Date(d + "T00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const count = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
function fan(a) {
  const dates = a.rows.flatMap(r => r.notes.map(n => n.date).filter(Boolean)), many = new Set(a.rows.map(r => short(r.ref)[1])).size > 1, SHOWN = 8;
  const most = [...new Set(dates)].sort((x, y) => dates.filter(d => d === y).length - dates.filter(d => d === x).length)[0];
  const list = el("ol", { className: "fan" });
  a.rows.forEach((r, i) => {
    const [name, act] = short(r.ref), when = [...new Set(r.notes.map(n => n.date).filter(Boolean))], w = r.wordings.at(-1);
    const b = el("button", { type: "button" }, el("span", {}, el("b", {}, name), w ? ` ${law(w.title)}` : ""), el("time", {}, when.length ? when.map(brief).join(", ") : "No date in the note"), el("small", {}, r.notes.map(n => n.detail).filter(Boolean).join("; ")));
    b.onclick = () => { pick(b); read(r, w); };
    if (many && act !== (a.rows[i - 1] && short(a.rows[i - 1].ref)[1])) list.append(el("li", { className: "law-name", hidden: i >= SHOWN }, act));
    list.append(el("li", { hidden: i >= SHOWN }, b));
  });
  const pick = b => list.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b));
  pick($("button", list));
  $("#picture").replaceChildren(el("div", { className: "fan-head" }, el("h2", {}, a.name), el("p", {}, `changed ${count(a.rows.length, "section or paragraph", "sections and paragraphs")} held here`)), list);
  if (a.rows.length > SHOWN) { const all = el("button", { type: "button", className: "all" }, `Show all ${a.rows.length}`); all.onclick = () => { list.querySelectorAll("li").forEach(li => li.hidden = false); all.remove(); }; $("#picture").append(all); }
  $("#path").replaceChildren(); $("#calendar").classList.toggle("none", !most);
  if (most) { const [Y, , D] = most.split("-"); leaf({ top: new Date(most).toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" }), big: String(+D), low: Y }, 0); }
}

function chain(data) {
  const list = $("#path"), p = data.picture, add = (edge, text, cls = "") => list.append(el("li", {}, edge && el("em", {}, edge), el("b", { className: cls }, text)));
  list.replaceChildren();
  const versions = data.path.filter(s => s.kind === "version").map(s => s.date).sort();
  if (p?.rows.length) {
    const row = p.rows[0], on = inForce(row, when(p)), next = on && row.wordings[row.wordings.indexOf(on) + 1];
    const old = p.change && on && row.wordings[row.wordings.indexOf(on) - 1];
    if (old) {
      add("", `${short(row.ref)[0]}, wording from ${day(old.from)}`);
      for (const m of on.made_by.slice(0, 2)) add("changed by", m.by);
      add("on", day(on.from), "asked"); add("replaced by", `Wording from ${day(on.from)}`, "hit");
    } else {
      add("", asked(data.question, when(p)).label, "asked");
      if (on) add("falls in", `${short(row.ref)[0]}, wording from ${day(on.from)}`, "hit");
      for (const m of on?.made_by.slice(0, 1) ?? []) add("made by", `${m.by}${m.date ? ", " + day(m.date) : ""}`);
      if (on && early(on, when(p))) add("not in force until", day(on.starts));
    }
    if (next) {
      for (const m of next.made_by.slice(0, 2)) add("changed by", `${m.by}${m.date ? ", " + day(m.date) : ""}`);
      add("replaced by", dead(next) ? `Repealed, ${day(next.from)}` : `Wording from ${day(next.from)}`);
    }
    for (const s of data.path.filter(s => s.kind === "reference" && s.from.startsWith(row.ref + ", ")).slice(0, 2)) add("refers to", short(s.to)[0]);
    for (const s of data.path.filter(s => s.kind === "reference" && s.to === row.ref).slice(0, 2)) add("referred to by", short(s.from.split(", wording from")[0])[0]);
  } else if (versions.length) versions.slice(-6).forEach((d, i) => add(i ? "replaced by" : "", `Version of ${day(d)}`));
}

/* ---------- nothing found: say what is held instead ---------- */

const HELD = { "Income Tax (Earnings and Pensions) Act 2003": 2003, "Finance Act 2003": 2002, "Equality Act 2010": 2010, "Localism Act 2011": 2011, "Data Protection Act 2018": 2018 };
const missing = d => /^\W*The sources (?:do not|don't) (?:contain|include|give|state|say)\b/.test(d.answer);
function held() {
  draw(null);
  $("#picture").replaceChildren(el("div", { className: "held" }, el("h2", {}, "What In Force holds"), el("ul", {}, ...Object.entries(HELD).map(([act, year]) => el("li", {}, el("b", {}, act), ` as it read from ${year} to 2026`))), el("p", {}, "Most Parts and Schedules of each, not all of them. No case law and no guidance.")));
}

/* ---------- the answer ---------- */

const safe = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const inline = s => safe(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\s*\[(\d+(?:,\s*\d+)*)\]/g, (_, n) => `<sup>${n.split(",").map(i => `<a href="#s${i.trim()}" aria-label="Source ${i.trim()}">${i.trim()}</a>`).join(" ")}</sup>`);
function prose(text) {
  let html = "", list = false;
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)/);
    if (item && !list) html += "<ul>"; if (!item && list && line.trim()) html += "</ul>";
    if (line.trim()) list = !!item;
    html += item ? `<li>${inline(item[1])}</li>` : line.trim() ? `<p>${inline(line.replace(/^#+\s*/, ""))}</p>` : "";
  }
  return html + (list ? "</ul>" : "");
}

function since(p) {
  const row = p?.rows[0], on = row && inForce(row, when(p));
  if (!on) return null;
  const at = row.wordings.indexOf(on), next = row.wordings[at + 1], name = short(row.ref)[0];
  const box = (cls, head, small) => el("div", { className: "since " + cls }, el("i"), el("div", {}, head, el("small", {}, small)));
  const late = p.rows.find(r => r.late), steps = p.rows.find(r => r.stepping);
  if (p.date > today) return box("warn", `${day(p.date)} has not come yet`, `This is the latest wording held here, up to the version dated ${day(row.versions.at(-1))}. Check again nearer the date.`);
  if (early(on, when(p))) return box("warn", `${name} was printed but not yet law on this date`, `It came into force on ${day(on.starts)}.`);
  if (steps) return box("warn", `${short(steps.ref)[0]} was being changed in steps on this date`, `The ${noThe(steps.stepping.by)} changed it from ${day(steps.stepping.date)}. The first wording held here with every change in it applies from ${day(steps.stepping.whole_from)}.`);
  if (late) return box("", `${short(late.ref)[0]} is dated from the Act's own note`, `The ${noThe(late.late.by)} changed it on ${day(late.late.date)}. The first version held here that prints the new words is dated ${day(late.late.shown_from)}.`);
  if (next) return box("", `Changed since: ${name.replace(/^S/, "s")} has new wording from ${day(next.from)}`, next.made_by.length ? `Made by the ${noThe(next.made_by.at(-1).by)}` : "See it in the timeline");
  return box("same", `${name} still reads this way`, `No later wording up to the version dated ${day(row.versions.at(-1))}`);
}

function show(data) {
  shown = data;
  const d = mode !== "graph" && data[mode] ? data[mode] : data, box = $("#answer");
  const none = missing(d), text = none ? "Not in the law held here. Ask about one of these five Acts, and give the date that matters." : dated(d.answer.trim().replace(/^\**(?:short )?answer:?\**:?\s*/i, "")), cut = text.match(/^\**((?:Yes|No)\.)\**\s+()/) || text.match(/^(.{12,150}?[.!?:](?:\*\*)?)(?=\s|$|\s*\[)\s*((?:\[\d[\d, ]*\]\s*)*)/);
  const head = cut ? cut[1] : "", rest = cut ? cut[2] + text.slice(cut[0].length) : text;
  const s = !none && mode === "graph" && since(data.picture);
  box.innerHTML = (head ? `<h2${head.length < 5 ? ' class="verdict"' : ""}>${inline(head).replace(/<\/?strong>/g, "").replace(/:$/, "")}</h2>` : "") + `<div class="body">${prose(rest)}</div>`;
  const body = $(".body", box); if (s) body.before(s);
  if (data.gloss) body.before(el("p", { className: "gloss" }, data.gloss));
  body.classList.add("more");
  if (body.scrollHeight < body.clientHeight + 60) body.classList.remove("more");
  else { const b = el("button", { className: "open" }, "Read the whole answer"); b.onclick = () => { body.classList.remove("more"); b.remove(); }; box.append(b); }
  box.append(el("p", { className: "took" }, `${data.saved ? `Saved answer from ${day(data.saved)}: ` : ""}${d.sources.length} sources read in ${d.seconds.toFixed(1)} seconds, for $${d.usd.toFixed(4)}`));
  $(".toggle").hidden = !data.strong;
  document.querySelectorAll(".toggle button").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === mode));
  $(".time").classList.toggle("fanned", mode === "graph" && !!data.act); $(".time").classList.toggle("empty", none);
  if (none) held();
  else if (mode !== "graph") { draw(null); $("#path").replaceChildren(el("li", {}, el("b", {}, data.act ? "Search returns passages. It has no list of what an Act changed." : mode === "dated" ? "The filter keeps the versions in force on the date, then searches them." : "Search returns passages. There are no dates to walk."))); }
  else if (data.act) fan(data.act); else { draw(data.picture); chain(data); }
  $("#sources").hidden = false;
  const cited = new Set([...d.answer.matchAll(/\[(\d+(?:,\s*\d+)*)\]/g)].flatMap(m => m[1].split(",").map(Number)));
  const cards = d.sources.map(s => {
    const [, n, name, rest] = s.match(/^\[(\d+)\] (.*)\n?([\s\S]*)$/), [when, ...law] = rest.split("\n");
    return el("details", { id: "s" + n }, el("summary", {}, `${n}. ${name}`, el("small", {}, dated(when))), el("div", { className: "law" }, dated(law.join("\n"))));
  }), [first, others] = [true, false].map(want => cards.filter((c, i) => cited.has(i + 1) === want));
  $("#sources div").replaceChildren(...first);
  $("#rest").hidden = !others.length; $("#rest summary").textContent = `${others.length} more passages the model was given`; $("#rest div").replaceChildren(...others);
  const row = data.picture?.rows[0], on = row && inForce(row, when(data.picture));
  if (none) $("#read").hidden = true;
  else if (mode === "graph" && data.act) read(data.act.rows[0], data.act.rows[0].wordings.at(-1), false);
  else if (on && mode === "graph") read(row, on, false); else $("#read").hidden = true;
}

/* ---------- then and now ---------- */

const law = t => t.split("\n").slice(0, (n => n < 0 ? undefined : n)(t.split("\n").findIndex(l => /^(Textual Amendments|Commencement Information|Modifications etc|Extent Information)/.test(l)))).join("\n")
  .replace(/\[(?:\[?[A-Z]\d+\]\s?)+|\[[A-Z]\d+\]\s?/g, "").replace(/\](?=[\s,.;)—]|$)/gm, "").replace(/(?:\. ?){6,}/g, "(taken out)")
  .replace(/ (?:U\.K\.|E\+W(?:\+S)?(?:\+N\.I\.)?)$/gm, "").replace(/^((?:\d+[A-Z]*)?\(\w+\))(?=\S)/gm, "$1 ");

function compare(a, b) {          /* the words only one side has, by longest common subsequence */
  const [x, y] = [a, b].map(t => t.match(/\s+|[^\s]+/g) || []);
  if (x.length * y.length > 4e6) return [x, y].map(t => t.map(w => [w, false]));
  const w = y.length + 1, n = new Uint16Array((x.length + 1) * w);
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) n[i * w + j] = x[i] === y[j] ? n[(i + 1) * w + j + 1] + 1 : Math.max(n[(i + 1) * w + j], n[i * w + j + 1]);
  const out = [[], []]; let i = 0, j = 0;
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && x[i] === y[j]) { out[0].push([x[i++], false]); out[1].push([y[j++], false]); }
    else if (j >= y.length || (i < x.length && n[(i + 1) * w + j] >= n[i * w + j + 1])) out[0].push([x[i], !!x[i++].trim()]);
    else out[1].push([y[j], !!y[j++].trim()]);
  }
  return out;
}
function marked(words) {
  const out = []; let open = null;
  words.forEach(([w, changed], k) => {
    if (changed || (open && !w.includes("\n") && !w.trim() && words[k + 1]?.[1])) { if (!open) out.push(open = el("mark")); open.append(w); } else { open = null; out.push(w); }
  });
  return out;
}

function read(row, w, jump = true) {
  const at = row.wordings.indexOf(w), a = at ? (jump || at + 1 === row.wordings.length ? row.wordings[at - 1] : w) : w, b = row.wordings[row.wordings.indexOf(a) + 1], name = short(row.ref)[0];
  const words = b ? compare(law(a.text), law(b.text)) : [[[law(a.text), false]], []];
  const fill = (box, v, t) => { box.hidden = !v; if (v) box.replaceChildren(el("h3", {}, row.notes ? `As printed on ${day(v.from)}` : v.until ? `${day(v.from)} to ${day(v.until)}` : `From ${day(v.from)}`), el("p", {}, name), el("div", { className: "law", tabIndex: 0 }, ...marked(t))); };
  fill($("#then"), a, words[0]); fill($("#now"), b, words[1]);
  $("#read").hidden = false; $("#read").classList.toggle("one", !b);
  if (jump) $("#read").scrollIntoView({ block: "nearest" });
}

/* ---------- the benchmark, drawn from the scorer's own file ---------- */

const NAMES = { graph: "In Force: search plus the graph", period: "Search with a date filter", dated: "Search with a date filter", strong: "Search: keywords, meaning, then re-ranked", naive: "Plain vector search", noedges: "In Force with its links cut" };
const KINDS = { "Content Retrieval": "What a section says", "Content Retrieval Complex": "What a section says, harder", "Version-Specific Content Retrieval": "What it said in one version", "Version Listing & Inquiry": "Which versions exist", "Change Retrieval (i)": "When a change first appeared", "Change Retrieval (e)": "A change that a note records" };
const pct = v => (100 * v).toFixed(1) + "%", pts = v => (100 * v).toFixed(1).replace("-", "−");
function results(t) {
  const m = t.methods, gap = m.strong.graph_minus, filter = m.period.accuracy > m.dated.accuracy ? "period" : "dated", near = m[filter].graph_minus, box = $("#table"), order = ["graph", filter, "strong", "naive", "noedges"];
  const tie = near[1] <= 0 && near[2] >= 0, own = t.own && t.own.methods[t.own.methods.period.accuracy > t.own.methods.dated.accuracy ? "period" : "dated"].graph_minus;
  const whole = t.lists && (k => Math.round(100 * t.lists.methods[k].found / t.lists.changes));
  if (tie && own?.[1] > 0 && whole) box.append(el("p", { className: "verdict-line" }, `Search got ${Math.round(100 * m.strong.accuracy)} in 100 right, In Force ${Math.round(100 * m.graph.accuracy)}. Give search the date and it catches up. It still cannot list what an Act changed: it finds ${whole("strong_room")}%, In Force ${whole("walk")}%.`));
  box.append(el("p", { className: "lead" }, `Right answers on every question of VersionQA-Legal, a public test of UK Acts as they changed. Every method had the same Acts, the same model and the same limit on source text. The thin line shows how far each score could move with other questions like these.`));
  const bars = el("table", { className: "bars-table" }, el("thead", {}, el("tr", {}, ...["Method", "Right", "Cost of 1,000 questions", "Typical wait", "Slowest 5%"].map(h => el("th", { scope: "col" }, h)))));
  const body = el("tbody"); bars.append(body);
  for (const k of order) {
    const r = m[k], track = el("div", { className: "track" }, el("i"), el("s"), el("b", {}, pct(r.accuracy)));
    track.style.setProperty("--v", 100 * r.accuracy); track.style.setProperty("--a", 100 * r.interval[0]); track.style.setProperty("--b", 100 * r.interval[1]);
    body.append(el("tr", { className: k }, el("th", { scope: "row" }, NAMES[k]), el("td", {}, track), el("td", {}, "$" + r.usd_per_1000.toFixed(2), el("small", {}, " per 1,000")), el("td", {}, r.p50.toFixed(1) + " s", el("small", {}, " typical")), el("td", {}, "over " + r.p95.toFixed(1) + " s", el("small", {}, " slowest"))));
  }
  const kinds = el("table", { className: "kinds" }, el("thead", {}, el("tr", {}, ...["Kind of question", "Questions", "In Force", "Search", "Search with a date filter"].map(h => el("th", { scope: "col" }, h)))));
  const rows = el("tbody"); kinds.append(rows);
  for (const [name, r] of Object.entries(t.types).sort((a, b) => (b[1].graph - b[1].strong) / b[1].questions - (a[1].graph - a[1].strong) / a[1].questions)) {
    const p = k => Math.round(100 * r[k] / r.questions), best = Math.max(p("graph"), p("strong"), p(filter));
    rows.append(el("tr", {}, el("th", { scope: "row", title: name }, KINDS[name] || name), el("td", {}, String(r.questions)), ...["graph", "strong", filter].map(k => el("td", { className: p(k) === best ? "best" : "" }, p(k) + "%"))));
  }
  box.append(bars, el("p", { className: "lead" }, `Over search without a date filter, In Force gains ${pts(gap[0])} points (95% range ${pts(gap[1])} to ${pts(gap[2])}). Give that search our date filter and In Force is no longer ahead: the difference is ${pts(near[0])} points (range ${pts(near[1])} to ${pts(near[2])}). So on this test, knowing the date is what counts.`), kinds);
  if (t.own) {
    const o = t.own, f = o.methods.period.accuracy > o.methods.dated.accuracy ? "period" : "dated", g = o.methods[f].graph_minus;
    box.append(el("h3", {}, `A second test, with ${o.questions} questions we wrote`), el("p", { className: "lead" }, `The public test names the Part or the section in nearly every question. Ours also ask what one Act changed in another, or how a section has read over time. We fixed the questions and answers before any method ran. In Force got ${pct(o.methods.graph.accuracy)}, search with a date filter ${pct(o.methods[f].accuracy)} and search alone ${pct(o.methods.strong.accuracy)}. The lead over the date filter is ${pts(g[0])} points (95% range ${pts(g[1])} to ${pts(g[2])}). Give it less weight than the public test, because we chose the questions.`));
  }
  if (t.lists) {
    const l = t.lists, share = k => Math.round(100 * l.methods[k].found / l.changes), bar = (name, k, cls = "") => {
      const track = el("div", { className: "track" }, el("i"), el("b", {}, share(k) + "%")); track.style.setProperty("--v", share(k));
      return el("tr", { className: cls }, el("th", { scope: "row" }, name), el("td", {}, track), el("td", {}, `${l.methods[k].complete} of ${l.acts}`));
    };
    box.append(el("h3", {}, "Everything one Act changed"), el("p", { className: "lead" }, `A list with gaps is a wrong answer. We took the ${l.acts} Acts and orders that changed two or more sections held here, ${l.changes.toLocaleString("en-GB")} changes in all, and counted how many of them each method can see. Search sends the closest passages, and no passage holds the list. So we also gave search room for as many sections as the right list has. The graph goes back from the Act to each section it changed. This is the walk the site uses. It was written after the two tests above, and an exact match on the Act's name finds every section too.`),
      el("table", { className: "bars-table lists" }, el("thead", {}, el("tr", {}, ...["Method", "Changes found", "Complete lists"].map(h => el("th", { scope: "col" }, h)))), el("tbody", {}, bar("In Force, from the Act", "walk", "graph"), bar("Exact match on the Act's name", "match"), bar("Search, with room for the whole list", l.methods.strong_room.found > l.methods.period_room.found ? "strong_room" : "period_room"), bar("Search, with the tests' limit on text", "strong"), bar("In Force as in the tests above", "graph"))));
  }
  $("#results").hidden = false;
}

/* ---------- asking ---------- */

const note = (text, busy = false) => { $("#note").textContent = text; $("#note").classList.toggle("busy", busy); };
async function ask(question) {
  const saved = examples.find(e => e.question === question);
  mode = "graph"; mark(question);
  if (saved) { note(""); history.replaceState(null, "", "?q=" + encodeURIComponent(question)); return show(saved); }
  if (question.length < 8) { note("Type a question first, with the Act and the date that matters."); return $("#q").focus(); }
  $("#go").setAttribute("aria-disabled", "true");
  const steps = ["Finding the Act and the date", "Walking the versions in the graph", "Reading the wording that applied", "Writing the answer"], start = Date.now();
  note(steps[0], true); const timer = setInterval(() => note(steps[Math.min(3, Math.floor((Date.now() - start) / 2200))], true), 300);
  try {
    const r = await fetch("/api/ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question }) }), data = await r.json();
    clearInterval(timer);
    if (!r.ok) return note(data.error); note(""); show(data); history.replaceState(null, "", "?q=" + encodeURIComponent(question));
  } catch { clearInterval(timer); note("New questions are paused for the moment. The examples below still work."); }
  finally { $("#go").setAttribute("aria-disabled", "false"); }
}
const mark = q => document.querySelectorAll("#examples button").forEach(b => b.setAttribute("aria-pressed", b.dataset.q === q));

const grow = () => { const q = $("#q"); q.style.height = "auto"; q.style.height = q.scrollHeight + "px"; };
$("#q").oninput = grow; $("#q").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#ask").requestSubmit(); } };
$("#ask").onsubmit = e => { e.preventDefault(); if ($("#go").getAttribute("aria-disabled") !== "true") ask($("#q").value.trim().replace(/\s+/g, " ")); };
document.querySelectorAll(".toggle button").forEach(b => b.onclick = () => { mode = b.dataset.mode; show(shown); });
addEventListener("hashchange", () => { const d = document.getElementById(location.hash.slice(1)); if (d?.tagName === "DETAILS") d.open = true; });

fetch("/data/results.json").then(r => r.ok && r.json()).then(t => t && results(t)).catch(() => {});
examples = await (await fetch("/data/examples.json")).json();
$("#examples").append(...examples.map(e => { const b = el("button", { type: "button" }, e.label); b.dataset.q = e.question; b.onclick = () => { $("#q").value = e.question; grow(); ask(e.question); }; return b; }));
$("#emi").onclick = () => { const b = [...document.querySelectorAll("#examples button")].find(b => /EMI/.test(b.textContent)); b?.click(); scrollTo({ top: 0 }); };
const wanted = new URLSearchParams(location.search).get("q") || examples[0].question;
$("#q").value = wanted; grow(); document.fonts.ready.then(grow);
if (examples.some(e => e.question === wanted)) ask(wanted); else { show(examples[0]); mark(""); note("Press Look it up to ask this. Below is an example.", true); }
