// Draws every page from DATA (data.js, rebuilt by the daily update), PHOTOS and STORIES.
// Headlines and names come from outside: they are plain text, so everything from DATA goes
// through esc() on its way into the page. tests/test_web_pages.py checks that.
if ([typeof DATA, typeof PHOTOS, typeof STORIES].includes("undefined")) {
  document.querySelector("#m").innerHTML = '<section class="w page"><h1>Back soon</h1><p class="lead" style="margin-top:18px">We couldn’t load the latest rumours. Please try again in a few minutes.</p></section>';
  throw new Error("a data file is missing");
}
const { players: PL, done: DN, reporters: RP, news: NW } = DATA;
const dict = pairs => Object.assign(Object.create(null), Object.fromEntries(pairs)); // no inherited names, so "#/club/constructor" finds nothing
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const H = (k, n) => `#/${k}/${encodeURIComponent(n).replace(/'/g, "%27")}`;
const NOW = Date.now(), TODAY = new Date(NOW).toISOString().slice(0, 10);
const pl = (n, w) => `${n} ${w}${n == 1 ? "" : "s"}`;
const cap1 = s => s ? s[0].toUpperCase() + s.slice(1) : "";
const plain = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const low1 = s => s ? s[0].toLowerCase() + s.slice(1) : "";

/* ---------- words and dates ---------- */
const day = (d, o = {}) => d ? new Date(d.slice(0, 10) + "T12:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC", ...o }) : "";
const ageDays = d => Math.round((Date.parse(TODAY) - Date.parse(d.slice(0, 10))) / 864e5);
const when = d => { if (!d) return "date unknown"; const n = ageDays(d); return n <= 0 ? "today" : n == 1 ? "yesterday" : n < 7 ? n + " days ago" : day(d); };
// Window dates come with the data, so the wording changes by itself on opening and closing day.
const WINLINE = (() => {
  const long = d => day(d, { month: "long" });
  for (const [label, opens, closes] of DATA.windows || []) {
    if (NOW < Date.parse(opens)) return `The ${label.toLowerCase()} window opens on ${long(opens)}.`;
    if (NOW < Date.parse(closes)) return `The ${label.toLowerCase()} window shuts on ${long(closes)}.`;
  }
  return "";
})();
// `updated` is the last healthy update, so a run that half-failed does not make old rumours look new.
const hoursOrDays = h => h < 48 ? pl(Math.floor(h), "hour") : pl(Math.floor(h / 24), "day");
// Date and time are joined here, not by the browser: browsers differ on "28 December at" and "28 December,".
const clock = d => `${d.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}, ${d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZoneName: "short" })}`;
let UPDATED = "", LATE = "", OURS = "Our number today";
// Worked out again on every page and when a tab is opened again: one left open must not call old numbers new.
const setAge = () => {
  if (!DATA.updated) return;
  const now = Date.now(), since = d => (now - Date.parse(d)) / 36e5, at = new Date(DATA.updated), age = since(DATA.updated);
  // Updates come three times a day in a window and twice a week outside one, so past 30 hours or 120 one is late. A window's
  // 30 hours start when it opens. 30, not 24: over summer 2026 healthy gaps reached 24.4 hours, and every outage passed 37.
  const open = DATA.windows ? DATA.windows.find(w => since(w[1]) >= 0 && since(w[2]) < 0) : ["", DATA.updated];
  const late = age > 120 || (open && Math.min(age, since(open[1])) > 30);
  UPDATED = `Updated ${age < 1 ? "less than an hour" : hoursOrDays(age)} ago (${clock(at)})`;
  LATE = late ? `These numbers are ${hoursOrDays(age)} old. Our updates ${age < 48 ? "are running late" : "have stopped for now"}, so check the news before you trust them.` : "";
  OURS = late ? `Our number on ${at.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}` : "Our number today";
};
setAge();
// Straight quotes to curly, and off with the "Papers:" and "- Monday's gossip" labels: the byline says that.
const tidy = t => {
  t = String(t ?? "").replace(/\s+/g, " ").replace(/^Papers: /, "").replace(/ - (?:\w+(?:['’]s)? )?gossip$/i, "");
  const m = t.match(/^['‘](.*)['’]$/);
  return (m && !/['‘’]/.test(m[1]) ? m[1] : t).replace(/(^|[\s(])'/g, "$1‘").replace(/'/g, "’").replace(/ - /g, " – ");
};

/* ---------- the scale: must match stagemap.py ---------- */
const STAGE = dict(Object.entries({
  rumour_link: ["Linked", 15], interest: ["Interested", 15], talks: ["Talking", 35], advanced: ["Close", 60], agreement: ["Agreed", 80],
  medical: ["Medical", 92], here_we_go: ["Confirmed by reporters", 99], official: ["Signed", 99], denied: ["Ruled out", 2]
}));
const stage = s => STAGE[s] || ["Reported", 0];
const SAID = {
  denied: "Someone has ruled it out, which is 2% on our scale.",
  rumour_link: "The name has come up and little else. On our scale that is 15%.",
  interest: "This says a club is interested. On our scale that is 15%, until somebody reports talks.",
  talks: "This says the clubs have been in touch, or an offer has been made. On our scale that is 35%.",
  advanced: "This says it is close. On our scale that is 60%.",
  agreement: "This says a deal is agreed. On our scale that is 80%, because agreed deals still fall through.",
  medical: "This says a medical is booked or done. On our scale that is 92%.",
  here_we_go: "This says it is as good as done. On our scale that is 99%.",
  official: "This says it is official. On our scale that is 99%, until our own check confirms it."
};

/* ---------- players ---------- */
const byId = dict(PL.map(p => [p.id, p]));
const main = p => p.to[0], chance = t => t[1] ?? 0;
const last = p => p.reports[0]?.[0] || "", quiet = p => !last(p) || ageDays(last(p)) > 21;
const surname = p => { const n = p.n.replace(/ (?:Jr\.?|Junior|Júnior)$/i, ""); return n.match(/(?:^| )((?:(?:van|von|de|di|da|dos|ter|el|al) )+\S+)$/i)?.[1] || n.split(" ").pop(); };
const joins = (p, t = main(p)) => t[0] ? `join ${t[0]}` : `leave ${p.from || "his club"}`;
const ask = p => `Will ${surname(p)} ${joins(p)}?`;
const move = (p, t) => esc(t[0] ? `${p.from ? p.from + " to " : "To "}${t[0]}` : `Leaving ${p.from || "his club"}`);
// Reports that move this destination's number. Those naming no club count where build_data.py says it counted them.
const about = (p, t) => p.reports.filter(r => r[3] != "denied" && (r[6] != null ? r[6] == t[0] : p.loose === undefined ? p.to.length == 1 : p.loose === (t[0] ?? null)));
// Ruled out means the newest report says so, even while older ones still hold the number up.
const off = (p, t = main(p)) => p.shut ? p.shut.includes(t[0] ?? null) : chance(t) <= 2;
const gone = (p, t = main(p)) => off(p, t) && !p.review ? ", ruled out" : "";      // goes wherever a number is shown without its word
// Why a report adds nothing to any chance, or "" if it does.
const unused = (p, r) => r[3] == "denied" ? "" : r[6] != null ? (p.from && r[6] == p.from ? "stay" : "") : p.loose === false ? "vague" : "";
const furthest = (p, t) => off(p, t) ? 0 : Math.max(0, ...about(p, t).map(r => stage(r[3])[1]));
const word = (p, t) => { const c = chance(t); return p.review ? "Checking" : off(p, t) ? "Ruled out" : c < 30 ? "Long shot" : c < 50 ? "Possible" : c < 75 ? "Likely" : "Nearly done"; };
const newest = [...PL].sort((a, b) => last(b).localeCompare(last(a)));
const CHECKING = "We’re checking this one: it doesn’t fit with the club our records have him at.";
// what the latest report says, in its own words
const say = p => {
  if (p.review) return CHECKING;
  const r = p.reports[0], since = p.reports[p.reports.length - 1][0];
  return `${byline(r)}, ${when(r[0])}: “${tidy(r[2]).replace(/[“”]/g, m => m == "“" ? "‘" : "’")}”.${p.reports.length > 1 && since ? ` That makes ${p.reports.length} reports since ${day(since)}.` : ""}`;
};

/* ---------- photos ---------- */
const slug = n => n.normalize("NFKD").replace(/[^\x00-\x7f]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, " ").trim().replace(/\s+/g, "-");
const PH = dict(Object.entries(PHOTOS));
// A photo only if it is really him: some names are shared, and those need a club to match too.
const hasPhoto = (id, clubs) => !!PH[id] && (!PH[id][4] || clubs.some(c => PH[id][4].includes(c)));
const pic = p => hasPhoto(p.id, [p.from, ...p.to.map(t => t[0])]);
const donePic = d => hasPhoto(slug(d.n), [d.f, d.t]);
const picture = (id, name, ok, lazy = true) => ok
  ? `<img class="photo" src="p/${esc(id)}.jpg" alt="${esc(name)}"${lazy ? ' loading="lazy"' : ""}>`
  : `<span class="photo none" role="img" aria-label="No photo of ${esc(name)}"><b>${esc(surname({ n: name }))}</b></span>`;
const photo = (p, lazy) => picture(p.id, p.n, pic(p), lazy);
const face = p => pic(p) ? `<img class="face" src="f/${esc(p.id)}.jpg" alt="" width="120" height="120" loading="lazy">` : `<span class="face none" aria-hidden="true">${esc(surname(p).slice(0, 1))}</span>`;
const LICENCE = { "CC0": "publicdomain/zero/1.0", "Public domain": "publicdomain/mark/1.0", "CC BY 2.0": "licenses/by/2.0", "CC BY 4.0": "licenses/by/4.0", "CC BY-SA 3.0": "licenses/by-sa/3.0", "CC BY-SA 4.0": "licenses/by-sa/4.0" };
const credit = id => { const c = PH[id]; return c ? `Photo: ${esc(c[1])}${c[3] ? ", " + c[3] : ""}, <a href="https://creativecommons.org/${LICENCE[c[2]]}/">${c[2]}</a>, cropped` : ""; };

/* ---------- clubs ---------- */
const CL = dict([]), blank = n => ({ n, in: [], out: [], signed: [], sold: [] }), cl = n => CL[n] ??= blank(n);
PL.forEach(p => { if (p.from) cl(p.from).out.push(p); p.to.forEach(t => { if (t[0]) cl(t[0]).in.push([p, t]); }); });
DN.forEach(d => { CL[d.t]?.signed.push(d); CL[d.f]?.sold.push(d); });
Object.values(CL).forEach(c => c.in.sort((a, b) => off(...a) - off(...b) || chance(b[1]) - chance(a[1])));
const CLUBS = Object.values(CL).sort((a, b) => (b.in.length + b.out.length) - (a.in.length + a.out.length) || (b.signed.length + b.sold.length) - (a.signed.length + a.sold.length) || a.n.localeCompare(b.n));
const clubNames = CLUBS.map(c => c.n).sort((a, b) => a.localeCompare(b));
// The shown spelling can change from day to day ("Monaco", then "AS Monaco"), so a saved name or an old link finds today's.
const AKA = dict(Object.entries(DATA.aka || {})), clubNow = n => AKA[n] || n;
const clubLine = c => [c.in.length ? `${c.in.length} linked in` : "", c.out.length ? `${c.out.length} could leave` : ""].filter(Boolean).join(", ") || "No live rumours";

/* ---------- reporters: only calls made before the announcement count ---------- */
const rec = n => RP.find(r => r.n == n), tested = r => r.hit + r.miss;
const verdict = r => tested(r) < 8 ? ["Too few to judge", "few"] : r.miss / tested(r) < .1 ? ["Good so far", "good"] : r.miss / tested(r) < .35 ? ["Usually right", "ok"] : ["Mixed so far", "bad"];
const recLine = r => r.miss ? `${r.miss} of ${pl(tested(r), "early call")} fell through` : `${pl(r.hit, "early call")}, none fell through yet`;
const gossip = r => /\bgossip\b/i.test(r[2]) && (r[5] || r[1]) == "BBC Sport" ? "BBC gossip column" : /^Papers: /.test(r[2]) ? "Sky’s paper round-up" : "";
const byline = r => gossip(r) || r[1] || r[5] || "A report";
const HONEST = "Records look better than they are: we have checked far more finished moves than collapsed ones. This gets fairer after each window.";

/* ---------- what is yours: kept in this browser only ---------- */
const load = k => { try { const v = JSON.parse(localStorage.getItem(k)); return v && typeof v == "object" ? v : {}; } catch { return {}; } };
const unsaved = new Set();      // what this browser last refused to store: say so on every page
const save = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); unsaved.delete(k); } catch { unsaved.add(k); } };
const me = load("tt-me"), my = load("tt-calls");
if (me.club) me.club = clubNow(String(me.club));
for (const k of Object.keys(my)) { const [id, c] = k.split("|"), to = c && `${id}|${clubNow(c)}`; if (to && to != k) { my[to] ??= my[k]; delete my[k]; } }
save("tt-calls", my);
// which reports were here last time, so "new" means new to this reader whatever date they carry
const reportKeys = PL.flatMap(p => p.reports.map(r => p.id + "|" + (r[4] || r[2]))), had = Array.isArray(me.had) ? new Set(me.had) : null;
me.had = reportKeys; save("tt-me", me);
const myClub = () => me.club ? CL[me.club] || blank(me.club) : null;
const keyOf = (p, t = main(p)) => p.id + "|" + (t[0] || "");
// Another tab may have saved something since this one opened: take that in before changing anything.
const fresh = (k, o) => { if (unsaved.has(k)) return; try { const v = JSON.parse(localStorage.getItem(k)); if (v && typeof v == "object") { Object.keys(o).forEach(x => delete o[x]); Object.assign(o, v); } } catch { } };
// A call is "y" or "n" and the day of the newest report it was made on, which says which window it was about.
const said = k => String(my[k] ?? "")[0], saidOn = k => String(my[k]).slice(1);
const setCall = (k, v) => { fresh("tt-calls", my); if (said(k) === v) delete my[k]; else my[k] = v + (last(byId[k.split("|")[0]]) || TODAY); save("tt-calls", my); };
const called = () => PL.flatMap(p => p.to.filter(t => my[keyOf(p, t)]).map(t => [p, t]));      // any of his clubs, not just today's likeliest
// Calls on a move that is no longer listed, and what became of him.
const ended = () => {
  const live = new Set(PL.flatMap(p => p.to.map(t => keyOf(p, t))));
  return Object.keys(my).filter(k => !live.has(k) && k.includes("|")).map(k => {
    const [id, c] = k.split("|"), his = DN.filter(d => slug(d.n) == id && !(saidOn(k) > d.w)), hit = c && his.find(d => d.t == c), p = byId[id], d = hit || his[0];
    const now = hit ? "He signed" : p ? (main(p)[0] && !off(p) && !p.review ? `Now linked with ${main(p)[0]}` : "Still in the news") : d ? `Joined ${d.t}${d.d ? `, ${day(d.d)}` : ""}` : "No longer in the news";
    return { n: p?.n || d?.n || PH[id]?.[0] || id.split("-").map(cap1).join(" "), c, said: said(k) == "y" ? "yes" : "no", now };
  });
};
const callBtns = (p, t = main(p)) => {
  const k = esc(keyOf(p, t)), v = said(keyOf(p, t));
  return `<div class="call" role="group" aria-label="Your call on ${esc(p.n)}"><button data-my="${k}" data-v="y" aria-pressed="${v == "y"}">Yes</button><button data-my="${k}" data-v="n" aria-pressed="${v == "n"}">No</button></div>`;
};
const yours = p => {
  const v = said(keyOf(p)), c = chance(main(p));
  if (!v) return unsaved.has("tt-calls") ? "" : "Your call is saved on this device only.";
  return `${(c >= 50 && !off(p)) == (v == "y") ? "The reporters agree with you." : "The reporters disagree with you."}${v == "y" && c < 30 ? ` If it happens, you called a ${c}% shot.` : ""} <a href="#/calls">See your calls</a>`;
};

/* ---------- what is on screen ---------- */
let hi = 0, F = { club: "", show: "all", sort: "new" }, pi = 0, nk = NW.some(n => n.k) ? 1 : 0, Q = null;
const NAV = [["stories", "Stories"], ["rumours", "Rumours"], ["clubs", "Clubs"], ["trust", "Who to trust"], ["news", "News"], ["done", "Done deals"], ["quiz", "Quiz"], ["calls", "Your page"]];
// Lead stories: the newest live rumours, those with a photo first. Ruled-out ones only fill gaps, photo or not.
const LEAD = newest.filter(p => !p.review).map((p, i) => [(off(p) ? 2 : 0) + (pic(p) ? 0 : 1), i, p]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).slice(0, 5).map(x => x[2]);
const leadFor = () => Math.max(0, me.club ? LEAD.findIndex(p => p.from == me.club || p.to.some(t => t[0] == me.club)) : 0);
const TOLD = dict(Object.entries(STORIES));
const ALLST = [...LEAD.map(p => ({ href: H("player", p.id), q: ask(p), pic: photo(p), sub: `${chance(main(p))}% going by reporters${gone(p)}` })),
  ...Object.entries(STORIES).map(([id, s]) => ({ href: H("story", id), q: s.q, pic: picture(id, s.n, !!PH[id]), sub: `How it happened: ${s.n}` }))];

/* ---------- pieces ---------- */
const row = (p, t = main(p)) => {
  const c = chance(t), r = p.reports[0], href = H("player", p.id);
  return `<li class="row"><a href="${href}" tabindex="-1" aria-hidden="true">${face(p)}</a><a href="${href}"><h3>${esc(p.n)}</h3><span class="g sm">${move(p, t)}${p.to.length > 1 ? ` +${p.to.length - 1}` : ""}</span></a><span class="rp">${esc(tidy(r[2]))}<br><span class="g sm">${esc(byline(r))}, ${when(r[0])}</span></span><span class="n num">${c}%<small>${word(p, t)}</small></span><span class="cl">${callBtns(p, t)}</span></li>`;
};
const rhead = `<div class="rh" aria-hidden="true"><span>Player</span><span class="rp">Latest report</span><span>Going by reporters</span><span>Your call</span></div>`;
const rows = () => PL.filter(p => (!F.club || p.from == F.club || p.to.some(t => t[0] == F.club)) && (F.show == "all" || (F.show == "live" ? !quiet(p) && !off(p) : off(p))))
  .sort((a, b) => F.sort == "az" ? a.n.localeCompare(b.n) : (F.sort == "top" ? off(a) - off(b) || chance(main(b)) - chance(main(a)) : 0) || last(b).localeCompare(last(a)));
const squares = r => '<i class="x"></i>'.repeat(r.miss) + "<i></i>".repeat(r.hit);
const trow = r => `<a class="tr" href="${H("reporter", r.n)}"><h3>${esc(r.n)}</h3><span class="v ${verdict(r)[1]}">${verdict(r)[0]}</span><span class="g sm">${recLine(r)}</span><span class="sq" aria-hidden="true">${squares(r)}</span></a>`;
const pcard = (p, t) => `<li><a href="${H("player", p.id)}">${photo(p)}<p class="n num">${p.review ? "Checking" : `${chance(t)}%${off(p, t) ? ' <span class="g sm">Ruled out</span>' : ""}`}</p><h3>${esc(p.n)}</h3><span class="g sm">${esc(p.from)}</span></a></li>`;
const doneLine = d => `${esc(d.f ? `${d.f} to ${d.t}` : `To ${d.t}`)}${d.d ? ", " + day(d.d) : ""}`;
const dcard = d => {
  const b = `${picture(slug(d.n), d.n, true)}<h3>${esc(d.n)}</h3><span class="g sm">${doneLine(d)}</span>`, s = TOLD[slug(d.n)];
  return `<li>${s && s.t == d.t ? `<a href="${H("story", slug(d.n))}" style="text-decoration:none;display:block">${b}<br><span class="sm" style="text-decoration:underline;text-underline-offset:4px">How it happened</span></a>` : b}</li>`;
};
const clubA = c => `<a href="${H("club", c.n)}"><b>${esc(c.n)}</b><span class="g sm">${clubLine(c)}</span></a>`;
const link = (url, text) => url ? `<a href="${esc(url)}">${text}</a>` : text;
const rep = (r, p) => {
  const g = gossip(r), k = !g && rec(r[1]), why = p ? unused(p, r) : "";
  const who = g ? `${g}<br><span class="g">Repeating another outlet</span>`
    : `${k ? `<a href="${H("reporter", r[1])}">${esc(r[1])}</a>` : esc(byline(r))}${r[5] && !byline(r).startsWith(r[5]) ? `<span class="g">, ${esc(r[5])}</span>` : ""}<br><span class="g">${k ? verdict(k)[0] : "No record yet"}</span>`;
  return `<li><span class="g sm">${day(r[0])}</span><span>${link(r[4], esc(tidy(r[2])))}<br><span class="g sm">${stage(r[3])[0]}, ${why == "stay" ? "but about him staying: not counted" : why == "vague" ? "but no club named: not counted" : `${stage(r[3])[1]}% on our scale`}</span></span><span class="sm">${who}</span></li>`;
};

/* ---------- home ---------- */
const heroIn = () => {
  const p = LEAD[hi];
  return `<div class="txt"><h1>${esc(ask(p))}</h1><p class="say">${esc(say(p))}</p><div class="two num"><span><b>${chance(main(p))}%</b>Going by reporters${gone(p)}</span></div><div class="ask"><a class="btn" href="${H("player", p.id)}">Read the story</a>${callBtns(p)}</div><p class="vs" aria-live="polite">${yours(p)}</p></div><a class="pic" href="${H("player", p.id)}" tabindex="-1" aria-hidden="true">${photo(p, false)}</a><div class="rail" role="group" aria-label="Lead stories">${LEAD.map((p, i) => `<button data-hero="${i}" aria-pressed="${i == hi}">${face(p)}<span><b>${esc(surname(p))}</b><span class="num">${chance(main(p))}% to ${esc(joins(p))}${gone(p)}</span></span></button>`).join("")}</div>`;
};
const sinceLast = () => {
  if (!had) return "";
  const n = reportKeys.filter(k => !had.has(k)).length;
  return n ? `${pl(n, "new report")} since you were last here.` : "Nothing new since you were last here.";
};
const clubBox = () => {
  const c = myClub(), s = sinceLast();
  if (!CLUBS.length && !c) return "";
  if (!c) return `<div class="you" id="you"><div class="w"><div class="hdr"><h2>Who do you support?</h2><span class="g sm">${s || "We’ll put your club first. No account needed."}</span></div><div class="pick">${CLUBS.slice(0, 8).map(c => `<button class="chip" data-club="${esc(c.n)}">${esc(c.n)}</button>`).join("")}<select class="chip" id="myc" aria-label="Another club"><option value="">Another club</option>${clubNames.map(n => `<option>${esc(n)}</option>`).join("")}</select></div></div></div>`;
  const L = [...new Map([...c.out.map(p => [p.id, [p, main(p), "out"]]), ...c.in.map(([p, t]) => [p.id, [p, t, "in"]])]).values()].sort((a, b) => last(b[0]).localeCompare(last(a[0])));
  return `<div class="you" id="you"><div class="w"><div class="hdr"><h2>${esc(c.n)}, your club</h2><span class="g sm">${L.length ? s || clubLine(c) : "No live rumours right now."}</span><button class="linkb" data-club="">Change club</button></div><div class="mine4">${L.slice(0, 4).map(([p, t, k]) => `<a href="${H("player", p.id)}">${face(p)}<span><b>${esc(p.n)}</b><span class="g sm">${p.review ? "We’re checking this one" : k == "in" ? `${chance(t)}% to come in${gone(p, t)}` : `${chance(t)}% to ${esc(joins(p))}${gone(p)}`}</span></span></a>`).join("")}</div>${L.length > 4 ? `<p style="margin-top:14px"><a class="linkb" href="${H("club", c.n)}">All ${L.length} ${esc(c.n)} rumours</a></p>` : ""}</div></div>`;
};
// the club with the most players linked, if there are enough faces to fill the wall
const busiest = () => {
  const c = CLUBS.map(c => ({ n: c.n, in: c.in.filter(x => !x[0].review) })).sort((a, b) => b.in.length - a.in.length)[0], faces = c ? c.in.filter(([p]) => pic(p)) : [];
  if (faces.length < 4) return "";
  const talks = c.in.filter(x => furthest(...x) >= 35).length, ruled = c.in.filter(x => off(...x)).length;
  return `<div class="feat"><div class="w"><div class="txt"><h2>${esc(c.n)} are linked with ${c.in.length} players.</h2><p>${talks ? `${cap1(count(talks))} ${talks == 1 ? "has" : "have"} got as far as talks.` : "None has got as far as talks."}${ruled ? ` ${cap1(count(ruled))} ${ruled == 1 ? "has" : "have"} been ruled out.` : ""}</p><a class="btn" href="${H("club", c.n)}">See the whole list</a></div><div class="wall pics">${faces.slice(0, faces.length < 8 ? 4 : faces.length < 12 ? 8 : 12).map(([p]) => `<a href="${H("player", p.id)}" aria-label="${esc(p.n)}"><img src="p/${esc(p.id)}.jpg" alt="" loading="lazy"></a>`).join("")}</div></div></div>`;
};
const count = n => ["none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"][n] || String(n);

/* ---------- quick calls ---------- */
const play = () => {
  const open = newest.filter(p => !my[keyOf(p)] && !p.review && !off(p)), L = [...open.filter(p => !LEAD.includes(p)), ...open.filter(p => LEAD.includes(p))];
  if (!L.length) return `<div class="w in"><span></span><div><h2>${PL.length ? "You’ve called every live rumour" : "Nothing to call today"}</h2><p>${WINLINE}</p><div class="ask"><a class="btn" href="#/calls">See your calls</a></div></div></div>`;
  const p = L[pi % L.length];
  return `<div class="w in">${photo(p)}<div><p class="g">${called().length} called, ${L.length} to go</p><h2>Will ${esc(p.n)} ${esc(joins(p))}?</h2><p>${esc(say(p))}</p><div class="ask">${callBtns(p)}<button class="chip" style="min-height:48px" data-skip>Skip</button></div></div></div>`;
};

/* ---------- quiz: real reports from past windows, and what really happened ---------- */
const QS = dict(Object.entries({ interest: "there was interest", talks: "the clubs were talking", advanced: "it was close", agreement: "a deal was agreed", medical: "he was about to have a medical", here_we_go: "it was as good as done" }));
const QALL = [...new Map(RP.flatMap(r => r.calls.filter(c => c[2] && c[3] && QS[c[4]]).map(c => ({ who: r.n, d: c[0], n: c[1], f: c[2], t: c[3], s: c[4], ok: !!c[5] }))).map(q => [q.n + q.t, q])).values()];
const joined = q => QALL.find(x => x.n == q.n && x.ok && x.t != q.t)?.t;
const deal = () => {
  const mix = a => a.map(x => [Math.random(), x]).sort((a, b) => a[0] - b[0]).map(x => x[1]), seen = new Set();
  const take = (L, n) => mix(L).filter(q => !seen.has(q.n) && seen.add(q.n)).slice(0, n);
  const no = take(QALL.filter(q => !q.ok), 5);
  seen.clear(); no.forEach(q => seen.add(q.n));
  return mix([...no, ...take(QALL.filter(q => q.ok), 10 - no.length)]);
};
const score = () => Q.a.filter((a, i) => a == Q.L[i].ok).length;
const best = () => `${+me.best} out of ${+me.of || 10}`;      // a quiz is shorter when we have few checked calls
const keepBest = () => {
  fresh("tt-me", me);
  const n = Q.L.length, s = score(), of = me.of || 10, more = s / n - me.best / of;
  if (me.best == null || more > 0 || (more == 0 && n > of)) { me.best = s; me.of = n; }
  save("tt-me", me);
};
const quiz = () => {
  if (!Q) Q = { L: deal(), i: 0, a: [] };
  const n = Q.L.length;
  if (!n) return `<p class="lead">The quiz needs a few checked calls first. Come back soon.</p>`;
  const dots = `<div class="dots" aria-hidden="true">${Q.L.map((q, i) => `<i class="${i < Q.a.length ? (Q.a[i] == q.ok ? "y" : "n") : i == Q.i ? "c" : ""}"></i>`).join("")}</div>`;
  if (Q.i >= n) {
    const right = score(), no = Q.L.filter(q => !q.ok).length;
    return `${dots}<p class="score num">${right}/${n}</p><h2 style="margin-top:14px">${right >= n * .9 ? "You know a done deal when you see one." : right >= n * .6 ? "Good instincts." : "The rumours got you this time."}</h2><p class="lead">${me.best / (me.of || 10) > right / n ? `Your best is ${best()}. ` : ""}Every question was a real report, and ${count(no)} of the ${n} never happened.</p><div class="ask" style="margin-top:24px"><button class="btn" data-again>Play again</button><button class="chip" style="min-height:48px" data-copy>Copy my score</button><a class="linkb" href="#/trust">See who gets it right</a></div>`;
  }
  const q = Q.L[Q.i], a = Q.a[Q.i], alt = !q.ok && joined(q);
  return `${dots}<p class="g">${Q.i + 1} of ${n}. ${day(q.d, { year: "numeric" })}, ${esc(q.who)}</p><h2>${esc(q.who)} reported that ${QS[q.s]} for ${esc(q.n)} to go from ${esc(q.f)} to ${esc(q.t)}. Did he?</h2><div class="ans" aria-live="polite">${a == null
    ? `<div class="call" role="group" aria-label="Did it happen?"><button data-q="1">Yes, he did</button><button data-q="0">No</button></div>`
    : `<h3>${a == q.ok ? "Right." : "Not this time."} ${q.ok ? `He joined ${esc(q.t)}.` : "It never happened."}</h3><p>${q.ok ? `${esc(q.who)} had it before it was announced.` : alt ? `He joined ${esc(alt)} instead.` : "The report was real. The move wasn’t."}</p><button class="btn" data-qn>${Q.i + 1 < n ? "Next one" : "See my score"}</button>`}</div>`;
};

/* ---------- the scrolling story: each step carries what the picture and the meter show while you read it ---------- */
const stepAttr = o => `data-step data-pc="${o.pc ?? ""}" data-a="${esc(o.a)}" data-b="${esc(o.b)}"`;
const storyHTML = o => `<div class="st"><div class="w"><div class="stage"><div class="frames"><div class="on">${o.pic}</div></div><div class="meter"><i></i></div><div class="cap"><span><b data-ca></b><span class="sm" data-cb></span></span><span class="pc num" data-cp></span></div></div><div class="words"><div class="open" ${stepAttr(o.first)}>${o.back}<p class="kick">${o.kick}</p><h1>${o.q}</h1><p class="say">${o.d}</p>${o.extra || ""}</div>${o.steps.map(s =>
  `<article class="ch" ${stepAttr(s)}>${s.big ? `<p class="big num" style="margin-top:0"><b>${s.big[0]}</b><span class="sm">${s.big[1]}</span></p>` : s.day ? `<p class="when" style="margin-top:0">${day(s.day)}</p>` : ""}<h2>${s.h}</h2><p>${s.p}</p>${s.src?.[1] ? `<p class="src">Source: ${link(s.src[1], esc(s.src[0]))}</p>` : ""}</article>`).join("")}</div></div></div>`;
const WORTH = "This report, on our scale";
const STEPS_MAX = 6;    // a long saga keeps its newest reports here; the full list is further down the page
const autoSteps = p => p.reports.slice(0, STEPS_MAX).reverse().map(r => {
  const why = unused(p, r), club = r[6] && r[6] != p.from ? r[6] : "";
  return {
    h: `“${esc(tidy(r[2]).replace(/[“”]/g, m => m == "“" ? "‘" : "’"))}”`, p: why == "stay" ? "This one is about him staying, so it adds nothing to the chance of a move." : why ? "It doesn’t say which club, and he is linked with more than one, so we don’t count it." : (gossip(r) ? "This is a round-up repeating another outlet. " : "") + (SAID[r[3]] || ""),
    day: r[0], src: [byline(r), r[4]], pc: why ? "" : stage(r[3])[1], a: why == "stay" ? `Staying at ${p.from}` : club ? `${club}: ${low1(stage(r[3])[0])}` : stage(r[3])[0], b: why == "vague" ? "No club named, so not counted" : why ? "" : WORTH
  };
});
const toldSteps = s => s.c.map(([h, p, x]) => ({ h, p, ...x, pc: stage(x.on[1])[1], a: `${x.on[0]}: ${low1(stage(x.on[1])[0])}`, b: WORTH }));
function sync() {
  const S = $$("[data-step]"); if (!S.length) return;
  const st = $(".stage").getBoundingClientRect(), phone = innerWidth <= 860;
  const line = phone ? Math.min(innerHeight * .8, st.bottom + (innerHeight - st.bottom) * .35) : Math.min(innerHeight * .55, st.top + st.height * .6);
  let s = S[0]; for (const x of S) if (x.getBoundingClientRect().top <= line) s = x;
  if (s.classList.contains("live")) return;
  S.forEach(x => x.classList.toggle("live", x == s));
  const d = s.dataset;
  $("[data-ca]").textContent = d.a; $("[data-cb]").textContent = d.b; $("[data-cp]").textContent = d.pc === "" ? "" : d.pc + "%";
  $(".meter i").style.transform = `scaleX(${(+d.pc || 0) / 100})`;
}
const nextUp = href => {
  if (ALLST.length < 2) return "";
  const s = ALLST[(ALLST.findIndex(x => x.href == href) + 1) % ALLST.length];
  return `<a class="next" href="${s.href}"><span class="w"><span><span class="sm">Next story</span><h2>${esc(s.q)}</h2></span>${s.pic}</span></a>`;
};

/* ---------- how far a move has got ---------- */
const RUNG = [["Interested", 15], ["Talking", 35], ["Close", 60], ["Agreed", 80], ["Medical", 92], ["Confirmed", 99]];
const ladder = p => {
  const t = main(p), c = chance(t), out = off(p, t);
  const far = furthest(p, t);
  const text = out ? `The newest report rules it out, so it isn’t on the ladder.${c > 2 ? ` ${OURS} ${LATE ? "was" : "is"} still ${c}%, because it blends in what came before.` : ""} It would take a new report to put it back.`
    : `${far ? `“${RUNG.find(r => r[1] == far)[0]}” is the furthest any report has gone. ` : ""}${OURS} ${LATE ? "was" : "is"} ${c}%. It blends every report, and counts newer ones and reporters with better records for more.`;
  return `<section class="s w"><p class="g sm" style="margin-bottom:36px">${pic(p) ? credit(p.id) : ""}</p><h2>How far has it got?</h2><p class="lead" style="margin-top:12px">${text}</p><ul class="steps">${RUNG.map(([n, v]) => `<li class="${v == far ? "now" : v < far ? "p" : ""}"${v == far ? ' aria-current="step"' : ""}><b>${n}</b><span class="num">${v}%</span></li>`).join("")}</ul></section>`;
};

/* ---------- pages ---------- */
const page = (title, body, before = "") => `<section class="w page">${before}<h1>${title}</h1>${body}</section>`;
const V = dict(Object.entries({
  ""() {
    const cards = newest.filter(p => !LEAD.includes(p) && !p.review && !quiet(p) && pic(p)).slice(0, 3), nw = NW.filter(n => !nk || n.k).slice(0, 4), told = Object.entries(STORIES).pop();
    return `${LEAD.length ? `<div class="hero"><div class="w in" id="hero">${heroIn()}</div></div>` : page("It’s quiet out there", `<p class="lead" style="margin:18px 0 48px">No live rumours today. ${WINLINE}</p>`)}
${clubBox()}
<div class="w over">${cards.map(p => `<a class="card" href="${H("player", p.id)}">${photo(p)}<div><span class="g sm">${esc(byline(p.reports[0]))}, ${when(last(p))}</span><h3>${esc(p.n)}: ${chance(main(p))}% to ${esc(joins(p))}${gone(p)}</h3><p class="g sm">${esc(tidy(p.reports[0][2]))}</p></div></a>`).join("")}<div class="lst"><div class="hdr" style="margin:0"><h3 style="font-size:22px">Latest news</h3><a class="sm" href="#/news">All news</a></div><ul>${nw.map(n => `<li><span class="g sm">${esc(n.o)}, ${when(n.d)}</span>${link(n.u, esc(tidy(n.t)))}</li>`).join("")}</ul></div></div>
${PL.length ? `<section class="s w"><div class="hdr"><h2>Newest rumours</h2><span class="g sm upd ago">${UPDATED}</span><a href="#/rumours">All ${PL.length}</a></div>${rhead}<ul>${newest.slice(0, 6).map(p => row(p)).join("")}</ul></section>` : ""}
${busiest()}
<div class="play" id="play">${play()}</div>
<section class="s w"><div class="hdr"><h2>Did it really happen?</h2><a href="#/quiz">Take the quiz</a></div><p class="lead">Real reports from past windows, and some of them never came true. See if you can tell which.</p><p style="margin-top:20px"><a class="btn" href="#/quiz">${me.best != null ? `Beat your ${best()}` : "Start"}</a></p></section>
<section class="s w"><div class="hdr"><h2>Who to trust</h2><a href="#/trust">Every reporter</a></div><p class="lead">Each square is a move they reported before it was official. Red means it never happened. We have checked few failed moves so far, so treat these as early.</p><div class="tg">${RP.slice(0, 4).map(trow).join("")}</div></section>
<div class="feat solo"><div class="w"><a class="one pics" href="${H("story", told[0])}" tabindex="-1" aria-hidden="true"><img src="p/${told[0]}.jpg" alt="" loading="lazy"></a><div class="txt"><h2>${told[1].q}</h2><p>${told[1].d}</p><a class="btn" href="${H("story", told[0])}">How it happened</a></div></div></div>
${CLUBS.length ? `<section class="s w"><div class="hdr"><h2>Pick a club</h2><a href="#/clubs">All ${CLUBS.length}</a></div><div class="clubs">${CLUBS.slice(0, 8).map(clubA).join("")}</div></section>` : ""}
<section class="s w"><div class="hdr"><h2>Done deals</h2><a href="#/done">All ${DN.length}</a></div><ul class="done">${DN.filter(donePic).slice(0, 4).map(dcard).join("")}</ul></section>`;
  },
  stories: () => page("Stories", `<div class="sg">${ALLST.map(s => `<a class="sc" href="${s.href}">${s.pic}<h3>${esc(s.q)}</h3><p class="g">${esc(s.sub)}</p></a>`).join("")}</div>`),
  story(id) {
    const s = TOLD[id]; if (!s) return V.stories();
    return storyHTML({ pic: picture(id, s.n, !!PH[id], false), q: s.q, d: s.d, kick: `How it happened: ${s.n}`, back: `<a class="back" href="#/stories">All stories</a>`, first: { a: `${s.n}, ${s.f} to ${s.t}`, b: `Signed on ${day(s.day, { month: "long", year: "numeric" })}` }, steps: toldSteps(s) })
      + `<section class="s w"><p class="g sm" style="margin-bottom:36px">${credit(id)}</p><h2>Every report we logged</h2><p class="lead g" style="margin:12px 0 24px">Oldest first. The percentage is where each one sits on our scale.</p><ul class="rs">${s.h.map(r => rep(r)).join("")}</ul></section>${nextUp(H("story", id))}`;
  },
  rumours: () => page("Rumours", `<p class="g ago" style="margin-top:14px">${UPDATED}</p><div class="tools"><select class="chip" id="fc" aria-label="Club"><option value="">Every club</option>${clubNames.map(c => `<option${F.club == c ? " selected" : ""}>${esc(c)}</option>`).join("")}</select>${[["all", "All"], ["live", "Active"], ["off", "Ruled out"]].map(x => `<button class="chip" data-show="${x[0]}" aria-pressed="${F.show == x[0]}">${x[1]}</button>`).join("")}<select class="chip" id="fs" aria-label="Sort"><option value="new">Newest</option><option value="top"${F.sort == "top" ? " selected" : ""}>Most likely</option><option value="az"${F.sort == "az" ? " selected" : ""}>A to Z</option></select></div>${rhead}<ul id="rows">${rows().map(p => row(p)).join("") || `<li style="padding:30px 0">${PL.length ? "Nothing matches. Try another club or “All”." : `No live rumours today. ${WINLINE}`}</li>`}</ul>`),
  clubs: () => page("Clubs", CLUBS.length ? `<div class="clubs" style="margin-top:32px">${CLUBS.map(clubA).join("")}</div>` : `<p class="lead" style="margin-top:18px">No club has a live rumour today. ${WINLINE}</p>`),
  club(n) {
    n = clubNow(n);
    const c = CL[n]; if (!c) return V.clubs();
    const R = [...new Set([...c.in.map(x => x[0]), ...c.out])].flatMap(p => p.reports.filter(r => p.from == n || r[6] == null || r[6] == n).map(r => [r, p])).sort((a, b) => b[0][0].localeCompare(a[0][0])).slice(0, 12), mine = me.club == n;
    return page(esc(n), `<p class="lead" style="margin-top:14px">${clubLine(c)}.</p><p style="margin-top:18px"><button class="chip" data-club="${mine ? "" : esc(n)}" aria-pressed="${mine}">${mine ? "Your club" : "Make this my club"}</button></p>${c.in.length ? `<h2 style="margin:56px 0 22px">Could come in</h2><ul class="gp">${c.in.map(x => pcard(...x)).join("")}</ul>` : ""}${c.out.length ? `<h2 style="margin:64px 0 22px">Could leave</h2><ul class="gp">${c.out.map(p => pcard(p, main(p))).join("")}</ul>` : ""}${c.signed.length + c.sold.length ? `<h2 style="margin:64px 0 14px">Done deals</h2><ul>${[...c.signed.map(d => ["In", d]), ...c.sold.map(d => ["Out", d])].map(([k, d]) => `<li style="padding:12px 0;border-top:1px solid var(--line)"><b style="font-weight:500">${k}</b> &nbsp;${esc(d.n)}${k == "Out" ? `, to ${esc(d.t)}` : d.f ? `, from ${esc(d.f)}` : ""} <span class="g">${day(d.d)}</span></li>`).join("")}</ul>` : ""}<h2 style="margin:64px 0 14px">What’s been reported</h2><ul class="rs">${R.map(x => rep(...x)).join("")}</ul>`, `<a class="back" href="#/clubs">All clubs</a>`);
  },
  player(id) {
    const p = byId[id]; if (!p) return V.rumours();
    const t = main(p), c = chance(t), lead = LEAD.includes(p), club = t[0] && CL[t[0]];
    const also = (club ? club.in : p.from ? CL[p.from].out.map(x => [x, main(x)]) : []).filter(x => x[0] != p).slice(0, 6);
    return storyHTML({
      pic: photo(p, false), q: esc(ask(p)), d: esc(say(p)), kick: esc(p.from ? `${p.n}, ${p.from}` : p.n), back: `<a class="back" href="#/${lead ? "stories" : "rumours"}">All ${lead ? "stories" : "rumours"}</a>`,
      first: { pc: c, a: `To ${joins(p)}${gone(p)}`, b: OURS }, steps: autoSteps(p), extra: `<div class="ask"><span>Make your call</span>${callBtns(p)}</div><p class="vs" aria-live="polite">${yours(p)}</p>`
    }) + `${ladder(p)}
<section class="s w"><h2>Where he could be next</h2><p class="lead g" style="margin-top:12px">Going by reporters. Each club is judged on its own reports.</p><ul class="ds num">${p.to.map(d => `<li><b style="font-weight:500">${esc(d[0] || "Leaves, no club named")}${gone(p, d)}</b><span><i class="b" style="width:${chance(d)}%"></i></span><span>${chance(d)}%</span></li>`).join("")}</ul></section>
<section class="s w"><h2 style="margin-bottom:22px">Every report, and who said it</h2><ul class="rs">${p.reports.map(r => rep(r, p)).join("")}</ul></section>
${also.length ? `<section class="s w"><div class="hdr"><h2>${esc(club ? `Also linked with ${t[0]}` : `Also at ${p.from}`)}</h2><a href="${H("club", club ? t[0] : p.from)}">See the club</a></div><ul class="gp">${also.map(x => pcard(...x)).join("")}</ul></section>` : ""}${nextUp(H("player", id))}`;
  },
  trust: () => page("Who to trust", `<p class="lead" style="margin:18px 0 8px">We only count moves they reported before the announcement, then check what happened. Each square is one move. Red means it never happened.</p><p class="g" style="max-width:64ch">${HONEST}</p><div class="tg">${RP.map(trow).join("")}</div>`),
  reporter(n) {
    const r = rec(n); if (!r) return V.trust();
    const L = PL.flatMap(p => p.reports.filter(x => x[1] == n).map(r => [r, p])).sort((a, b) => b[0][0].localeCompare(a[0][0]));
    return page(esc(n), `<p class="v ${verdict(r)[1]}" style="font-size:22px;margin:18px 0 6px">${verdict(r)[0]}</p><p>${recLine(r)}. ${r.ann ? `Another ${pl(r.ann, "report")} only repeated an announcement, so ${r.ann == 1 ? "it doesn’t" : "they don’t"} count.` : ""}</p><p class="sq" style="margin-top:18px;max-width:620px" aria-hidden="true">${squares(r)}</p><h2 style="margin:56px 0 14px">Calls we have checked</h2><ul class="rs">${r.calls.map(c => `<li><span class="g sm">${day(c[0], { year: "numeric" })}</span><span>${esc(c[1])} to ${esc(c[3])}</span><span class="v ${c[5] ? "good" : "bad"}">${c[5] ? "Happened" : "Never happened"}</span></li>`).join("")}</ul>${L.length ? `<h2 style="margin:56px 0 14px">Saying now</h2><ul class="rs">${L.slice(0, 12).map(x => rep(...x)).join("")}</ul>` : ""}`, `<a class="back" href="#/trust">Every reporter</a>`);
  },
  news: () => page("News", `<div class="tools"><button class="chip" data-nk="1" aria-pressed="${nk == 1}">Transfers</button><button class="chip" data-nk="0" aria-pressed="${nk == 0}">All football</button></div><ul class="nw">${NW.filter(n => !nk || n.k).map(n => `<li><span class="g sm">${esc(n.o)}<br>${cap1(when(n.d))}</span><span>${link(n.u, esc(tidy(n.t)))}${n.s ? `<p class="g">${esc(tidy(n.s.replace(/ ?Continue reading\.\.\.$/, "")))}</p>` : ""}</span></li>`).join("") || `<li>No transfer stories right now.</li>`}</ul>`),
  done: () => page("Done deals", `<p class="lead" style="margin:18px 0 32px">${pl(DN.length, "finished move")}. We show the signing date only where we know it. ${WINLINE}</p><ul class="done">${DN.filter(donePic).map(dcard).join("")}</ul><ul style="margin-top:48px" class="clubs">${DN.filter(d => !donePic(d)).map(d => `<li><b>${esc(d.n)}</b><span class="g sm">${doneLine(d)}</span></li>`).join("")}</ul>`),
  quiz: () => page("Did it really happen?", `<div class="quiz" id="quiz">${quiz()}</div>`),
  calls() {
    const L = called(), E = ended();
    return `<section class="w page" style="padding-bottom:36px"><h1>Your page</h1><p class="lead" style="margin-top:16px">Your club, your calls and your quiz score. They stay in this browser, so nobody else sees them.</p></section>${clubBox()}<section class="s w"><h2>Your calls</h2><p class="lead" style="margin:12px 0 24px">${L.length ? `${pl(L.length, "call")} on live rumours. ${WINLINE}` : E.length ? "None on today’s live rumours." : "Nothing yet. Say yes or no to any rumour and it lands here."}</p>${L.length ? `${rhead}<ul class="mine">${L.map(([p, t]) => row(p, t)).join("")}</ul>` : ""}${E.length ? `<h3 style="margin:36px 0 14px">Calls no longer on today’s list</h3><ul class="rs">${E.map(e => `<li><span class="g sm">You said ${e.said}</span><span>${esc(e.n)}${e.c ? ` to ${esc(e.c)}` : " leaving"}</span><span class="sm">${esc(e.now)}</span></li>`).join("")}</ul>` : ""}</section><section class="s w"><h2>Your quiz score</h2><p class="lead" style="margin:12px 0 20px">${me.best != null ? `Your best is ${best()}.` : "You haven’t played yet."}</p><a class="btn" href="#/quiz">${me.best != null ? "Play again" : "Take the quiz"}</a></section><div class="play" id="play">${play()}</div>`;
  }
}));

/* ---------- drawing ---------- */
function draw(top) {
  let [, k = "", a = ""] = location.hash.split("/");
  try { a = decodeURIComponent(a); } catch { a = ""; }
  const known = V[k] ? k : "", nl = $("nav").scrollLeft;
  setAge(); $$("#ft .ago").forEach(x => x.textContent = UPDATED);
  $("#m").innerHTML = (LATE ? `<p class="w old late">${LATE}</p>` : "") + (unsaved.size ? `<p class="w old">This browser won’t let us save anything, so your club, calls or quiz score may be gone when you leave.</p>` : "") + V[known](a);
  const on = { club: "clubs", player: LEAD.includes(byId[a]) ? "stories" : "rumours", reporter: "trust", story: "stories" }[known] ?? known;
  $("nav").innerHTML = NAV.map(n => `<a href="#/${n[0]}"${n[0] == on ? ' aria-current="page"' : ""}>${n[1]}</a>`).join("");
  $("nav").scrollLeft = nl;
  $("#ft").classList.toggle("gap", !$("#m").lastElementChild.matches(".next,.play"));
  if (top) { scrollTo(0, history.state?.y ?? 0); const c = $("nav [aria-current]"); if (c) $("nav").scrollLeft = c.offsetLeft - $("nav").clientWidth / 3; }
  sync();
}
const redraw = () => { const y = scrollY; draw(); scrollTo(0, y); sync(); };
addEventListener("hashchange", () => { if ($("#dlg").open) $("#dlg").close(); draw(true); });
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  const was = !!LATE;
  setAge();
  if (was != !!LATE) redraw();
  $$(".ago").forEach(x => x.textContent = UPDATED); $$(".late").forEach(x => x.textContent = LATE);
});
// Back returns to where the reader was: each history entry remembers its own scroll position.
history.scrollRestoration = "manual";
let timer;
const keepPlace = () => { clearTimeout(timer); try { history.replaceState({ y: scrollY }, ""); } catch { } };
addEventListener("scroll", () => { sync(); clearTimeout(timer); timer = setTimeout(keepPlace, 150); }, { passive: true });
document.addEventListener("click", keepPlace, true);
addEventListener("resize", () => { $$(".live").forEach(x => x.classList.remove("live")); sync(); });

/* ---------- search ---------- */
const find = q => {
  q = plain(q.trim()); if (!q) return [];
  return [...PL.filter(p => plain(p.n).includes(q)).map(p => ({ href: H("player", p.id), n: p.n, s: p.from, p })),
    ...CLUBS.filter(c => plain(c.n).includes(q)).map(c => ({ href: H("club", c.n), n: c.n, s: clubLine(c) })),
    ...RP.filter(r => plain(r.n).includes(q)).map(r => ({ href: H("reporter", r.n), n: r.n, s: verdict(r)[0] }))].slice(0, 9);
};
const res = () => {
  $("#res").innerHTML = find($("#q").value).map(x => `<a href="${x.href}">${x.p ? face(x.p) : ""}<span><b>${esc(x.n)}</b><br><span class="g sm">${esc(x.s)}</span></span></a>`).join("")
    || `<p style="padding:20px" class="g">${$("#q").value ? "No match. Try a surname or a club." : "Type a surname, a club or a reporter."}</p>`;
};
$("#q").addEventListener("input", res);
$("#so").addEventListener("click", () => { $("#dlg").showModal(); $("#q").value = ""; res(); $("#q").focus(); });
$("#dlg").addEventListener("click", e => { if (e.target.id == "dlg" || e.target.closest("#res a")) $("#dlg").close(); });
$("#dlg form").addEventListener("submit", e => { if (document.activeElement == $("#q")) { e.preventDefault(); $("#res a")?.click(); } });

/* ---------- buttons and menus ---------- */
const setClub = n => { fresh("tt-me", me); if (n) me.club = n; else delete me.club; hi = leadFor(); save("tt-me", me); redraw(); };
document.addEventListener("change", e => {
  const { id, value } = e.target;
  if (id == "myc") { if (value) setClub(value); return; }
  if (id == "fc") F.club = value; else if (id == "fs") F.sort = value; else return;
  redraw(); $("#" + id).focus({ preventScroll: true });
});
document.addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  const d = b.dataset, focus = s => $(s)?.focus({ preventScroll: true });
  if (d.my) {
    const box = ["#play", "#hero", ".st"].find(s => b.closest(s)) || "#m";
    setCall(d.my, d.v);
    redraw(); focus(box == "#play" ? "#play button, #play a.btn" : `${box} [data-my="${CSS.escape(d.my)}"][data-v="${d.v}"]`);
  }
  else if (d.skip != null) { pi++; $("#play").innerHTML = play(); focus("[data-skip]"); }
  else if (d.hero) { const x = $(".rail").scrollLeft; hi = +d.hero; $("#hero").innerHTML = heroIn(); $(".rail").scrollLeft = x; focus(`[data-hero="${hi}"]`); }
  else if (d.club != null) { setClub(d.club); focus("[data-club]"); }
  else if (d.q) { Q.a[Q.i] = d.q == "1"; $("#quiz").innerHTML = quiz(); focus("[data-qn]"); }
  else if (d.qn != null) { Q.i++; if (Q.i >= Q.L.length) keepBest(); $("#quiz").innerHTML = quiz(); focus("#quiz button"); }
  else if (d.again != null) { Q = null; $("#quiz").innerHTML = quiz(); focus("#quiz button"); }
  else if (d.copy != null) navigator.clipboard.writeText(`I got ${score()} out of ${Q.L.length} on the Transfer Truth quiz: which rumours really happened?`).then(() => b.textContent = "Copied", () => b.textContent = "Couldn’t copy");
  else if (d.show) { F.show = d.show; redraw(); focus(`[data-show="${d.show}"]`); }
  else if (d.nk) { nk = +d.nk; redraw(); focus(`[data-nk="${nk}"]`); }
});

$("#ft").innerHTML = `${UPDATED ? `<p class="ago">${UPDATED}</p>` : ""}<p>Chances come from the reports themselves. Interest counts as 15%, talks 35%, close 60%, agreed 80%, ruled out 2%. We blend every report on a move, and count newer ones and reporters with better records for more.</p><details><summary>Photo credits</summary><p>Photos from Wikimedia Commons, cropped: ${Object.values(PH).map(c => `${esc(c[0])}, ${esc(c[1])} (<a href="https://creativecommons.org/${LICENCE[c[2]]}/">${c[2]}</a>)`).join("; ")}.</p></details>`;
hi = leadFor();
draw(true);
