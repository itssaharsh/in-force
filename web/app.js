const $ = (s, at = document) => at.querySelector(s);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter(k => k != null)); return n; };
const day = d => new Date(d + "T00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const short = ref => { const [act, ...rest] = ref.split(", "); return [rest.join(", ").replace(/^s/, "S"), act]; };
const today = new Date().toISOString().slice(0, 10);
let shown = null, examples = [], mode = "graph";

/* ---------- the timeline, drawn from what the graph returned ---------- */

const inForce = (row, date) => row.wordings.find(w => w.from <= (date || today) && (!w.until || (date || today) < w.until));
const dead = w => !/[a-z]{2}/i.test(w.text.split("\n").filter(l => !/^\[F|^(Textual|Commence|Modif|Extent)/.test(l)).join(" ").replace(/\[\w+\]/g, ""));

function draw(p) {
  const box = $("#picture"), cal = $("#calendar");
  box.replaceChildren(); $("#path").replaceChildren();
  cal.classList.toggle("none", !p?.rows.length);
  if (!p?.rows.length) return;
  const date = p.date && p.date < today ? p.date : today;
  const first = [date, ...p.rows.flatMap(r => r.wordings.map(w => w.from))].sort()[0];
  const t = d => Date.parse(d), a = t(first) - 2e10, z = t(today) + 6e9;
  const x = d => Math.max(0, Math.min(100, 100 * (t(d) - a) / (z - a)));
  const [y0, y1] = [new Date(a).getUTCFullYear() + 1, new Date(z).getUTCFullYear()], step = Math.max(1, Math.ceil((y1 - y0) / 6));
  const axis = el("div", { className: "axis" });
  for (let y = y0; y <= y1; y += step) { const s = el("span", {}, String(y)); s.style.left = x(`${y}-01-01`) + "%"; axis.append(s); }
  const rows = el("div", { className: "rows" });
  const pin = el("div", { className: "pin" }); pin.style.left = x(date) + "%"; rows.append(pin);
  for (const row of p.rows) {
    const bars = el("div", { className: "bars" }), on = inForce(row, date), [name, act] = short(row.ref);
    row.wordings.forEach((w, i) => {
      const left = x(w.from), right = w.until ? x(w.until) : 100, wide = right - left;
      const by = w.made_by.at(-1), gone = dead(w);
      const label = gone ? "Repealed" + (by ? ` by the ${by.by}` : "") : w === on ? (p.date ? `In force on ${day(p.date)}` : "In force now") : by ? `Changed by the ${by.by}` : `Wording from ${day(w.from)}`;
      const b = el("button", { className: "bar" + (w === on ? " on" : "") + (gone ? " dead" : "") + (wide < 11 ? " slim" : ""), title: `${name}, wording from ${day(w.from)}${w.until ? " until " + day(w.until) : ""}. ${label}` }, el("span", {}, label));
      b.style.left = left + "%"; b.style.width = `calc(${wide}% - ${w.until ? 4 : 0}px)`;
      b.setAttribute("aria-label", b.title); b.onclick = () => read(row, w, date);
      bars.append(b);
    });
    rows.append(el("div", { className: "row" }, el("h3", {}, el("b", {}, name), ` ${row.wordings.at(-1).title}`, p.rows.some(r => short(r.ref)[1] !== act) ? ` (${act})` : ""), bars));
  }
  box.append(axis, rows);
  const [Y, M, D] = date.split("-");
  $("b", cal).textContent = new Date(date + "T00:00Z").toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" });
  $("strong", cal).textContent = +D; $("i", cal).textContent = Y;
  cal.style.setProperty("--x", Math.max(innerWidth < 640 ? 15 : 10, Math.min(90, x(date))));
  cal.classList.remove("turn"); void cal.offsetWidth; cal.classList.add("turn");
}

function chain(data) {
  const list = $("#path"), p = data.picture, add = (edge, text, cls = "") => list.append(el("li", {}, edge && el("em", {}, edge), el("b", { className: cls }, text)));
  list.replaceChildren();
  const versions = data.path.filter(s => s.kind === "version").map(s => s.date).sort();
  if (p?.rows.length) {
    const row = p.rows[0], on = inForce(row, p.date), next = on && row.wordings[row.wordings.indexOf(on) + 1];
    add("", p.date ? day(p.date) : "Today", "asked");
    if (on) add("falls in", `${short(row.ref)[0]}, wording from ${day(on.from)}`, "hit");
    if (next) {
      for (const m of next.made_by.slice(0, 2)) add("changed by", `${m.by}${m.date ? ", " + day(m.date) : ""}`);
      add("replaced by", dead(next) ? `Repealed, ${day(next.from)}` : `Wording from ${day(next.from)}`);
    }
    for (const s of data.path.filter(s => s.kind === "reference" && s.from.startsWith(row.ref + ", ")).slice(0, 2)) add("refers to", short(s.to)[0]);
  } else if (versions.length) versions.slice(-6).forEach((d, i) => add(i ? "replaced by" : "", `Version of ${day(d)}`));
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
  const row = p?.rows[0], on = row && inForce(row, p.date);
  if (!on) return null;
  const at = row.wordings.indexOf(on), next = row.wordings[at + 1], name = short(row.ref)[0];
  const box = (cls, head, small) => el("div", { className: "since " + cls }, el("i"), el("div", {}, head, el("small", {}, small)));
  const late = p.rows.find(r => r.late);
  if (late) return box("warn", `Check ${short(late.ref)[0].replace(/^S/, "s")} again for this date`, `The ${late.late.by} changed it on ${day(late.late.date)}. The first version held here that shows it is dated ${day(late.late.shown_from)}.`);
  if (next) return box("", `Changed since: ${name.replace(/^S/, "s")} has new wording from ${day(next.from)}`, next.made_by.length ? `Made by the ${next.made_by.at(-1).by}` : "See it in the timeline");
  return box("same", `${name} still reads this way`, `No later wording up to the version dated ${day(row.versions.at(-1))}`);
}

function show(data) {
  shown = data;
  const d = mode === "strong" && data.strong ? data.strong : data, box = $("#answer");
  const text = d.answer.trim(), cut = text.match(/^(.{12,150}?[.!?:])(?=\s|$|\s*\[)\s*((?:\[\d[\d, ]*\]\s*)*)/);
  const head = cut ? cut[1] : "", rest = cut ? cut[2] + text.slice(cut[0].length) : text;
  box.innerHTML = (head ? `<h2>${inline(head).replace(/<\/?strong>/g, "").replace(/:$/, "")}</h2>` : "") + `<div class="body">${prose(rest)}</div>`;
  const body = $(".body", box);
  if (body.scrollHeight > 230) { body.classList.add("more"); const b = el("button", { className: "open" }, "Read the whole answer"); b.onclick = () => { body.classList.remove("more"); b.remove(); }; box.append(b); }
  if (mode === "graph") { const s = since(data.picture); if (s) box.append(s); }
  box.append(el("p", { className: "took" }, `${d.sources.length} sources read in ${d.seconds.toFixed(1)} seconds, for $${d.usd.toFixed(4)}`));
  $(".toggle").hidden = !data.strong;
  document.querySelectorAll(".toggle button").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === mode));
  if (mode === "graph") { draw(data.picture); chain(data); } else { draw(null); $("#path").replaceChildren(el("li", {}, el("b", {}, "Search returns passages. There are no dates to walk."))); }
  $("#sources").hidden = false;
  $("#sources div").replaceChildren(...d.sources.map(s => {
    const [, n, name, rest] = s.match(/^\[(\d+)\] (.*)\n?([\s\S]*)$/), [when, ...law] = rest.split("\n");
    return el("details", { id: "s" + n }, el("summary", {}, `${n}. ${name}`, el("small", {}, when)), el("div", { className: "law" }, law.join("\n")));
  }));
  const row = data.picture?.rows[0], on = row && inForce(row, data.picture.date);
  if (on && mode === "graph") read(row, on, data.picture.date, false); else $("#read").hidden = true;
}

/* ---------- then and now ---------- */

function read(row, w, date, jump = true) {
  const at = row.wordings.indexOf(w), other = at + 1 < row.wordings.length ? row.wordings.at(-1) : row.wordings[at - 1];
  $("#read").hidden = !other; if (!other) return;
  const [a, b] = other.from < w.from ? [other, w] : [w, other], name = short(row.ref)[0];
  const lines = v => v.text.split("\n"), fill = (box, v, against) => box.replaceChildren(el("h3", {}, name), el("p", { className: "when" }, v.until ? `From ${day(v.from)} until ${day(v.until)}` : `From ${day(v.from)}`),
    el("div", { className: "law" }, ...lines(v).flatMap(l => [against.has(l) ? l : el("mark", {}, l), "\n"])));
  fill($("#then"), a, new Set(lines(b))); fill($("#now"), b, new Set(lines(a)));
  document.querySelectorAll(".bar").forEach(x => x.setAttribute("aria-pressed", "false"));
  if (jump) $("#read").scrollIntoView({ block: "center" });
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

$("#ask").onsubmit = e => { e.preventDefault(); if ($("#go").getAttribute("aria-disabled") !== "true") ask($("#q").value.trim().replace(/\s+/g, " ")); };
document.querySelectorAll(".toggle button").forEach(b => b.onclick = () => { mode = b.dataset.mode; show(shown); });
addEventListener("hashchange", () => { const d = document.getElementById(location.hash.slice(1)); if (d?.tagName === "DETAILS") d.open = true; });

examples = await (await fetch("/data/examples.json")).json();
$("#examples").append(...examples.map(e => { const b = el("button", { type: "button" }, e.label); b.dataset.q = e.question; b.onclick = () => { $("#q").value = e.question; ask(e.question); }; return b; }));
const wanted = new URLSearchParams(location.search).get("q") || examples[0].question;
$("#q").value = wanted;
if (examples.some(e => e.question === wanted)) ask(wanted); else { show(examples[0]); mark(""); }
