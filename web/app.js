"use strict";
const $ = (id) => document.getElementById(id);
const state = { brief: null, plan: null, busy: false, evaluation: null };

// every piece of text goes in through textContent, so nothing typed can become markup
function el(tag, cls, ...kids) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  for (const k of kids) if (k !== null && k !== undefined && k !== false) n.append(k.nodeType ? k : String(k));
  return n;
}
const inr = (x) => "₹" + Math.round(x).toLocaleString("en-IN");
const num = (x) => x >= 1e7 ? (x / 1e7).toFixed(1) + " crore" : x >= 1e5 ? (x / 1e5).toFixed(1) + " lakh"
  : x >= 1e3 ? Math.round(x / 1e3) + "k" : String(Math.round(x));
const COLORS = ["#9d7bff", "#5fd0c5", "#ffb454", "#ff7aa2", "#7db7ff", "#b6e36a", "#e0a3ff", "#ffd966"];

function say(text, who) {
  $("log").append(el("div", "msg " + who, text));
  $("log").scrollTop = $("log").scrollHeight;
}
function chips(options) {
  $("chips").replaceChildren(...options.map((o) => action(o, o, "chip")));
  $("log").scrollTop = $("log").scrollHeight;
}
function action(label, message, cls) {
  const b = el("button", cls, label);
  b.type = "button";
  b.onclick = () => send(message);
  return b;
}

async function send(message) {
  if (state.busy || !message.trim()) return;
  state.busy = true; $("send").disabled = true;
  say(message, "me"); $("input").value = ""; chips([]);
  try {
    const res = await fetch("api/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, brief: state.brief, previous: state.plan }) });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    state.brief = data.brief;
    say(data.reply, "ai");
    if (data.question) { if (data.question.text) say(data.question.text, "ai"); chips(data.question.options); }
    else if (data.plan && data.plan.picks.length) chips(data.brief.approved ? [] :
      ["Cut the budget to ₹6,00,000", "What could go wrong?", "What did you give up?", "Smaller creators", "Approve"]);
    if (data.plan) { state.plan = data.plan; render(data); }
    else if (!data.brief.topics.length) resetPlan();
  } catch (e) {
    say("I could not reach the planner. It may be waking up; try again in a few seconds.", "err");
    $("input").value = message;
  } finally {
    state.busy = false; $("send").disabled = false; $("input").focus();
  }
}

const emptyView = $("plan").firstElementChild.cloneNode(true);
function resetPlan() { state.plan = null; $("plan").replaceChildren(emptyView.cloneNode(true)); }

function rangeBar(p, max) {
  const at = (v) => (100 * Math.log1p(v) / Math.log1p(max)).toFixed(1) + "%";
  const bar = el("div", "range"), band = el("i"), mid = el("b"), usual = el("u");
  band.style.left = at(p.low); band.style.width = `calc(${at(p.high)} - ${at(p.low)})`;
  mid.style.left = at(p.mid); usual.style.left = at(p.usual);
  bar.title = "Shaded: 80% range. Purple line: expected. Grey line: their usual. (log scale)";
  bar.append(band, usual, mid);
  return [bar, el("div", "cap", `${num(p.mid)} expected a post · 80% range ${num(p.low)} to ${num(p.high)} · usual ${num(p.usual)}`)];
}

function card(p, max, isNew) {
  const badge = el("span", "badge " + p.status, p.status === "clear" ? "numbers look fine" : p.status === "check" ? "check first" : "on hold");
  const list = el("ul", "", ...p.why.map((w) => el("li", "", w)), ...p.doubts.map((d) => el("li", "doubt", d)));
  return el("div", "card" + (isNew ? " new" : ""),
    el("div", "row",
      el("div", "", el("span", "who", p.creator), el("span", "tag", `${p.category} · ${num(p.followers)} followers`), badge),
      el("div", "money", `${inr(p.spend)} · ${p.posts} × ${p.format}`)),
    ...rangeBar(p, max), list,
    p.condition && el("div", "cond", "Condition: " + p.condition),
    el("div", "acts", action("Remove", `remove ${p.creator}`, "chip"), action("Explain", `why ${p.creator}`, "chip")));
}

function section(title, items, open) {
  if (!items.length) return null;
  const d = el("details", "", el("summary", "", title), el("ul", "", ...items.map((t) => el("li", "", t))));
  d.open = !!open;
  return d;
}

function trustSection() {
  const r = state.evaluation;
  if (!r || !r.errors) return null;
  const e = r.errors, plan = r.plan_test.blend;
  return section("How much to trust these numbers", [
    `Tested on ${r.split.test_posts} later posts. A typical prediction is off by a factor of ${e["trained model"].typical_factor}; using a creator's recent average is off by ${e["creator's recent average"].typical_factor}.`,
    `The 80% ranges held the real result ${Math.round(r.calibration.overall * 100)}% of the time.`,
    `Against the creator's recent median for the same format (${e["recent median, same format"].typical_factor}), the model is no clear improvement.`,
    `In ${plan.n} test briefs, picks got ${plan.median_ratio}x the views of buying the most-followed (median); ${plan.wins} wins, ${plan.ties} tie, ${plan.losses} losses.`,
    "Prices are simulated, posts were not sponsored, and all data was collected on one day.",
  ]);
}

function render({ plan, diff, brief }) {
  const root = el("div", "wrap");
  if (!plan.picks.length) {
    root.append(el("h2", "", "No plan fits these limits yet."));
    $("plan").replaceChildren(root);
    return;
  }
  const max = Math.max(...plan.picks.map((p) => p.high), 10);
  const bar = el("div", "bar", ...plan.picks.map((p, i) => {
    const s = el("i"); s.style.width = (100 * p.spend / plan.budget) + "%"; s.style.background = COLORS[i % COLORS.length];
    s.title = `${p.creator}: ${inr(p.spend)}`; return s;
  }));
  const stat = (v, l) => el("div", "", el("b", "", v), el("span", "", l));
  const t = plan.total;
  root.append(el("div", "headline",
    el("div", "big", `Back ${plan.picks.length} creators with ${inr(plan.spend)}`),
    el("div", "sub", `${brief.product || "Campaign"} · of ${inr(plan.budget)} · ${plan.objective === "views" ? "built for reach" : "built for engagement"}${plan.cautious ? " · cautious" : ""}${brief.approved ? " · APPROVED" : ""}`),
    el("div", "stats",
      stat(num(t.views.mid), "expected views"),
      stat(`${num(t.views.low)} – ${num(t.views.high)}`, "80% range"),
      stat(num(t.engagements.mid), "likes + comments"),
      stat(String(plan.posts), "posts"),
      stat(inr(plan.budget - plan.spend), "unspent")),
    bar));
  if (diff && (diff.added.length || diff.removed.length || diff.changed.length)) {
    const bits = [diff.added.length && "Added " + diff.added.join(", "), diff.removed.length && "Dropped " + diff.removed.join(", "),
      diff.changed.length && "Re-priced " + diff.changed.join(", "),
      diff.views_before && `Expected views ${num(diff.views_before)} → ${num(diff.views_after)}`].filter(Boolean);
    root.append(el("div", "changes", "What changed: " + bits.join(" · ")));
  }
  root.append(el("h2", "", "Who to back, and why"));
  plan.picks.forEach((p) => root.append(card(p, max, diff && diff.added.includes(p.creator))));

  if (plan.disagreements.length) {
    root.append(el("h2", "", "Where my agents disagreed"));
    plan.disagreements.forEach((d) => root.append(el("div", "card",
      el("div", "who", d.creator),
      el("ul", "", el("li", "", "For: " + d.for), el("li", "doubt", "Against: " + d.against), el("li", "", "My call: " + d.ruling)),
      el("div", "acts", action(plan.picks.some((p) => p.creator === d.creator) ? "Remove them" : "Add them anyway",
        (plan.picks.some((p) => p.creator === d.creator) ? "remove " : "add ") + d.creator, "chip")))));
  }
  root.append(el("h2", "", "Before you approve"),
    section("What would prove me wrong", plan.risks, true),
    section("What I gave up", plan.given_up.map((g) => `${g.creator}: ${num(g.expected)} views at ${inr(g.price)}. Passed over: ${g.reason}.`)),
    section("What Trend Scout sees", plan.trends.map((x) => x.direction === "unclear" ? `${x.topic}: too few recent posts to call a trend`
      : `${x.topic}: ${x.direction} (${x.change > 0 ? "+" : ""}${Math.round(x.change * 100)}% forecast, ${x.posts} recent posts)`)),
    trustSection() || "");

  const approve = action(brief.approved ? "Approved ✓" : "Approve this plan", "approve", "");
  approve.disabled = !!brief.approved;
  const csv = el("button", "ghost", "Download CSV"); csv.onclick = () => download(plan, brief);
  const print = el("button", "ghost", "Print / save PDF");
  print.onclick = () => { document.querySelectorAll("details").forEach((d) => (d.open = true)); window.print(); };
  root.append(el("div", "approve", approve, csv, print),
    el("div", "note", "Creator names are hidden on purpose. Prices are SIMULATED. Views are predictions from public YouTube data as of the date shown at the top. A flag means “check”, not wrongdoing."));
  $("plan").replaceChildren(root);
}

function download(plan, brief) {
  const rows = [["creator", "format", "posts", "spend_inr_simulated", "expected_views_per_post", "low_80", "high_80", "status", "condition"],
    ...plan.picks.map((p) => [p.creator, p.format, p.posts, p.spend, p.mid, p.low, p.high, p.status, p.condition || ""])];
  const text = rows.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\r\n");
  const a = el("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv" }));
  a.download = brief.approved ? "approved-plan.csv" : "draft-plan.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}

$("form").onsubmit = (e) => { e.preventDefault(); send($("input").value); };
$("reset").onclick = () => { state.brief = null; $("log").replaceChildren(); resetPlan(); greet(); };
function greet() {
  say("Hi, I plan creator campaigns with you. What are you launching, who is it for, and what can you spend?", "ai");
  chips(["We are launching a sunscreen for college students and we have ₹10 lakh", "Wireless earbuds, ₹6 lakh", "A coding course for students, ₹8 lakh"]);
}
greet();
fetch("api/health").then((r) => r.json()).then((h) => {
  $("status").textContent = `Planning as of ${h.as_of} · ${h.creators} creators`;
}).catch(() => { $("status").textContent = "Planner is not reachable"; });
fetch("api/evaluation").then((r) => (r.ok ? r.json() : null)).then((r) => { state.evaluation = r; }).catch(() => {});
