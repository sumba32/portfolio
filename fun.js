/* Admin -> More -> Fun (staff only): the robot league, the boss fight, the launch button and the terminal's secret codes.
   Loaded by loadFun() in index.html the first time an admin opens it. It only reads what Admin already has on screen: it never
   sends a command, trades, or changes an account. The one thing it saves is an admin's own league team (ME.league).
   League points come from showing up, trading when it's time and luck, never from who made the most money. */
window.funInit = app => {
  const {$, esc, today, niceDate, save, ajump, CALM, out} = app;   // the app's own helpers; app.ADM, app.ME and app.USER are always the current ones
  const css = document.createElement("style");
  css.textContent = `
.fgame{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:10px;align-items:center;padding:10px 0;border-top:1px solid var(--line);font-size:14px}
.fside{display:flex;align-items:center;gap:9px;min-width:0}.fside.far{flex-direction:row-reverse;text-align:right}.fside b{font-weight:600;overflow-wrap:anywhere}
.fside svg,.fav{flex:none;width:30px;height:30px;border-radius:7px;background:var(--soft)}
.fpts{font:750 19px/1 var(--display);font-variant-numeric:tabular-nums;white-space:nowrap}.fpts i{font-style:normal;font-weight:500;font-size:13px;color:var(--dim);margin:0 5px}
.fvs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:12px 0 4px}.fteam{border:1px solid var(--line);border-radius:14px;padding:14px;min-width:0}
.fteam h3{margin:0;overflow-wrap:anywhere}.fteam .big{font:760 38px/1.1 var(--display);font-variant-numeric:tabular-nums;margin:4px 0 8px}.fteam ul{list-style:none;margin:0;padding:0;font-size:13.5px}
.fteam li b{white-space:nowrap}.fteam li{display:flex;justify-content:space-between;gap:8px;padding:5px 0;border-top:1px solid var(--line)}
.ftalk{border-left:3px solid var(--cy);padding:2px 0 2px 12px;margin:12px 0;font-size:14.5px}
.fdraft{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px;margin-top:10px}
.fdraft button{display:flex;gap:9px;align-items:center;text-align:left;min-height:48px;padding:7px 10px;border:1px solid var(--line2,var(--line));border-radius:11px;background:none;color:var(--ink);font:550 13px/1.25 var(--head);cursor:pointer}
.fdraft button[aria-pressed=true]{border-color:var(--cy);box-shadow:inset 0 0 0 1px var(--cy)}.fdraft button:disabled{color:var(--dim);cursor:default}.fdraft small{display:block;color:var(--dim);font-weight:450}
#fboss canvas{display:block;width:100%;height:210px;border-radius:12px;background:#0a0f1f;image-rendering:pixelated;margin:10px 0}
.fhp{height:16px;border-radius:8px;background:var(--line);overflow:hidden}.fhp i{display:block;height:100%;width:0;background:#d8483e;transition:width .35s}
.fcase{position:relative;width:170px;height:170px;margin:18px auto;perspective:600px}
.fbig{position:absolute;inset:18px;border-radius:50%;border:0;background:radial-gradient(circle at 38% 30%,#ff8f7d,#d32b1e 48%,#8d120a);color:#fff;font:780 20px/1 var(--head);letter-spacing:.06em;box-shadow:0 9px 0 #5e0b05,0 16px 26px rgba(0,0,0,.35);cursor:pointer}
.fbig:active{transform:translateY(7px);box-shadow:0 2px 0 #5e0b05}.fbig:disabled{cursor:default}
.fcover{position:absolute;inset:0;border-radius:20px;border:3px solid #e2a63a;background:rgba(236,189,102,.32);color:var(--ink);font:650 15px/1.3 var(--head);cursor:pointer;transform-origin:50% 0;transition:transform .5s cubic-bezier(.3,1.4,.5,1),opacity .4s;padding-top:112px}
.fcover span{background:var(--panel);border-radius:6px;padding:3px 7px}.fcase.open .fcover{transform:rotateX(112deg);opacity:0;pointer-events:none}
dialog.ffx{position:fixed;inset:0;width:100vw;height:100vh;height:100dvh;max-width:none;max-height:none;margin:0;padding:0;border:0;background:#02050d;overflow:hidden;color:#fff}
dialog.ffx canvas{position:absolute;inset:0;width:100%;height:100%}
dialog.ffx button{position:absolute;right:max(16px,env(safe-area-inset-right));top:calc(16px + env(safe-area-inset-top,0px));min-height:44px;padding:0 16px;border-radius:10px;border:1px solid #8fa0c8;background:#0b1430;color:#fff;font:600 14px var(--head);cursor:pointer}
dialog.ffx p{position:absolute;left:20px;right:20px;top:44%;margin:0;text-align:center;text-shadow:0 2px 18px #02050d,0 0 5px #02050d;transition:top .3s;font:760 clamp(30px,6vw,64px)/1.1 var(--display)}
@media(max-width:560px){.fvs{gap:8px}.fteam{padding:11px}.fteam .big{font-size:30px}.fgame{font-size:13px;gap:7px}.fside svg{width:26px;height:26px}}
@media(prefers-reduced-motion:reduce){.fcover,.fhp i{transition:none}}`;
  document.head.append(css);

  /* ---------- helpers */
  const hash = str => { let h = 2166136261; for (const c of String(str)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } h ^= h >>> 13; h = Math.imul(h, 0x5bd1e995); return ((h ^ h >>> 15) >>> 0) / 4294967296; };
  const pick = (L, seed) => L[Math.floor(hash(seed) * L.length)], clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const utc = d => Date.parse(d + "T00:00:00Z"), iso = ms => new Date(ms).toISOString().slice(0, 10), DAY = 864e5;
  const monday = d => iso(utc(d) - (new Date(utc(d)).getUTCDay() + 6) % 7 * DAY), weekNo = m => Math.round((utc(m) - utc("2026-01-05")) / (7 * DAY));
  const robots = () => app.ADM.ports.filter(p => p.id.startsWith("test_robot_")).sort((a, b) => a.id < b.id ? -1 : 1);
  const nm = p => String(p.label || p.id).replace(/^Robot: /, "");
  // a little pixel face, the same one every time for the same robot
  function face(id) {
    const hue = Math.floor(hash(id + "hue") * 360); let r = "";
    for (let y = 0; y < 7; y++) for (let x = 0; x < 4; x++) if (y === 0 || y === 6 ? hash(id + x + "." + y) > .45 : true) for (const X of new Set([x, 6 - x])) r += `<rect x="${X + .5}" y="${y + .5}" width="1.04" height="1.04"/>`;
    const eye = 2 + Math.floor(hash(id + "eye") * 2), wide = hash(id + "mouth") > .5;
    return `<svg viewBox="0 0 8 8" aria-hidden="true"><g fill="hsl(${hue} 58% 58%)">${r}</g><g fill="#10172b"><rect x="1.6" y="${eye + .4}" width="1.4" height="1.4"/><rect x="5" y="${eye + .4}" width="1.4" height="1.4"/><rect x="${wide ? 2 : 3}" y="5.4" width="${wide ? 4 : 2}" height=".8"/></g></svg>`;
  }

  /* ---------- robot league */
  const LUCK = [["found $20 in an old jacket", 4], ["slept through the alarm", -2], ["helped a neighbor move a couch", 3], ["dropped a phone in the sink", -3], ["got a five-star review", 5], ["ate gas station sushi", -3],
    ["finally cleaned the garage", 2], ["lost the car keys twice", -1], ["got a birthday card from grandma", 6], ["burned dinner", -1], ["parallel parked on the first try", 4], ["sat in traffic for an hour", -2],
    ["won the office raffle", 8], ["went to the wrong meeting", -1], ["fixed the sink without calling anyone", 5], ["replied all by accident", -4]];
  const TALK = ["I've seen sturdier plans on a napkin.", "Tell your twin I said hi. He's the smart one.", "I don't trash talk. I rebalance.", "You check your account at red lights. We all know.", "My cash cushion has a cushion.",
    "See you Monday. Bring a snack, it'll be a long week.", "I was built for this. Literally. Last week.", "You're ten points off plan and it shows.", "I'd say good luck, but you used yours already.", "I approve this beatdown."];
  function score(p, mon) {
    const s = p.snapshot || {}, end = iso(utc(mon) + 7 * DAY), day = x => String(x || "").slice(0, 10), tw = (s.twin || []).filter(x => +x.bot > 0 && +x.twin > 0);
    const rows = tw.filter(x => day(x.date) >= mon && day(x.date) < end), out = {pts: 0, why: []};
    if (!rows.length) return out;
    const add = (n, w) => { if (n) { out.pts += n; out.why.push(`${w} ${n > 0 ? "+" : ""}${Math.round(n * 10) / 10}`); } };
    add(Math.min(5, rows.length) * 2, "showed up");
    add(Math.min(6, 3 * new Set((s.trades || []).map(t => day(t.time)).filter(d => d >= mon && d < end)).size), "made its trades");
    const base = tw.filter(x => day(x.date) < mon).pop() || rows[0], last = rows[rows.length - 1], edge = last.bot / last.twin / (base.bot / base.twin) - 1;
    add(edge > 5e-5 ? 4 : edge < -5e-5 ? 0 : 2, edge > 5e-5 ? "beat its twin" : "tied its twin");
    const [ev, n] = pick(LUCK, p.id + mon); out.luck = ev; add(n + Math.floor(hash(mon + p.id) * 10) / 10, ev);
    if (s.paused && mon === monday(today())) add(-4, "paused");
    out.pts = Math.round(out.pts * 10) / 10; return out;
  }
  function games(R, mon) {   // everyone plays someone new each week (circle method)
    const L = R.slice(); if (L.length % 2) L.push(null); const n = L.length, k = ((weekNo(mon) % (n - 1)) + n - 1) % (n - 1), rot = L.slice(1), ring = [L[0], ...rot.slice(k), ...rot.slice(0, k)];
    return Array.from({length: n / 2}, (_, i) => [ring[i], ring[n - 1 - i]]).filter(x => x[0] && x[1]);
  }
  function weeks(R) {        // this quarter's weeks that have checks in them, oldest first
    const t = today(), q = t.slice(0, 5) + String(Math.floor((+t.slice(5, 7) - 1) / 3) * 3 + 1).padStart(2, "0") + "-01", W = new Set();
    R.forEach(p => ((p.snapshot || {}).twin || []).forEach(x => { const d = String(x.date).slice(0, 10); if (/^\d{4}-\d\d-\d\d$/.test(d) && d >= q && d <= t) W.add(monday(d)); }));
    return [...W].sort();
  }
  const TEAM = 5;
  function teams(R) {        // each admin's own picks; if two picked the same robot, whoever picked first keeps it
    const staff = app.ADM.people.filter(p => p.role !== "client"), all = staff.map(p => ({uid: p.id, who: p.full_name || p.email, L: (app.USER && p.id === app.USER.id ? app.ME.league : (app.ADM.cdata[p.id] || {}).league) || {}}));
    all.forEach(t => { t.picks = (Array.isArray(t.L.picks) ? t.L.picks : []).filter(x => x && R.some(r => r.id === x.id) && !all.some(o => o !== t && (Array.isArray(o.L.picks) ? o.L.picks : []).some(y => y && y.id === x.id && (String(y.at) < String(x.at) || (y.at === x.at && o.uid < t.uid))))).slice(0, TEAM); });
    return all;
  }
  function league() {
    const box = $("#flg"); if (!box) return; const R = robots();
    if (R.length < 2) { box.innerHTML = `<h2>Robot league</h2><p>The league is your 20 robot testers, and there aren't any yet.</p><button class="btn go" id="fgo" type="button">Go add the robots</button>`; $("#fgo").onclick = () => ajump("bots", "tres"); return; }
    const now = monday(today()), W = weeks(R), memo = {}, sc = (p, w) => memo[p.id + w] || (memo[p.id + w] = score(p, w));
    const rec = Object.fromEntries(R.map(p => [p.id, {p, w: 0, l: 0, t: 0, pts: 0}]));
    W.forEach(w => { R.forEach(p => rec[p.id].pts += sc(p, w).pts); if (w !== now) games(R, w).forEach(([a, b]) => { const x = sc(a, w).pts, y = sc(b, w).pts; if (x === y) { rec[a.id].t++; rec[b.id].t++; } else { rec[x > y ? a.id : b.id].w++; rec[x > y ? b.id : a.id].l++; } }); });
    const table = Object.values(rec).sort((a, b) => b.w - a.w || a.l - b.l || b.pts - a.pts || a.p.id.localeCompare(b.p.id));
    const G = games(R, now), prev = W.filter(w => w !== now).pop(), champ = prev && R.map(p => [p, sc(p, prev)]).sort((a, b) => b[1].pts - a[1].pts)[0];
    const T = teams(R), me = T.find(t => app.USER && t.uid === app.USER.id) || {picks: [], L: {}, who: "You"}, taken = new Set(T.flatMap(t => t.picks.map(x => x.id)));
    let foe = T.filter(t => t !== me && t.picks.length).sort((a, b) => b.picks.length - a.picks.length)[0];
    if (!foe) foe = {who: "The House", house: true, L: {}, picks: R.filter(p => !taken.has(p.id)).sort((a, b) => hash(a.id + now.slice(0, 7)) - hash(b.id + now.slice(0, 7))).slice(0, TEAM).map(p => ({id: p.id, at: ""}))};
    const by = id => R.find(p => p.id === id), sum = (t, w) => Math.round(t.picks.reduce((a, x) => a + sc(by(x.id), w).pts, 0) * 10) / 10;
    const tname = t => esc(String(t.L.name || (t.house ? "The House" : (t.who || "Admin").split(/[ @]/)[0] + "'s team")).slice(0, 24));
    // the head-to-head only counts weeks after both teams were picked, so nobody drafts last week's winners
    const since = [...me.picks, ...foe.picks].map(x => String(x.at || "").slice(0, 10)).sort().pop() || "9999"; let hw = 0, hl = 0;
    if (me.picks.length) W.filter(w => w !== now && w >= since).forEach(w => { const a = sum(me, w), b = sum(foe, w); if (a > b) hw++; else if (b > a) hl++; });
    const teamBox = t => `<div class="fteam"><h3>${tname(t)}</h3><div class="big">${sum(t, now).toFixed(1)}</div><ul>${t.picks.map(x => { const p = by(x.id), q = sc(p, now); return `<li><span>${esc(nm(p))}</span><b class="mono">${q.pts.toFixed(1)}</b></li>`; }).join("") || `<li class="dim">No robots picked yet</li>`}</ul></div>`;
    const g0 = G[Math.floor(hash(now + "talk") * G.length)], open = box.querySelector("#fdr")?.open, typed = document.activeElement && document.activeElement.id === "fname" ? document.activeElement.value : null;
    box.innerHTML = `<h2>Robot league</h2><p class="dim" style="font-size:14px;margin:0">Week of ${esc(niceDate(now))}. Your robots play each other every week. Points come from showing up, trading when it's time and pure luck, not from who made the most.</p>
      ${champ ? `<p style="margin:12px 0 0"><b>🏆 Last week's trophy:</b> ${esc(nm(champ[0]))}, ${champ[1].pts.toFixed(1)} points${champ[1].luck ? ` (${esc(champ[1].luck)})` : ""}</p>` : ""}
      <div class="fvs">${teamBox(me)}${teamBox(foe)}</div>
      <p class="dim" style="font-size:13.5px;margin:0">${me.picks.length < TEAM ? `Pick ${TEAM - me.picks.length} more robot${TEAM - me.picks.length === 1 ? "" : "s"} for your team below.` : `Your record: ${hw} won, ${hl} lost. ${foe.house ? "You're playing The House until another admin drafts a team." : "Loser buys lunch."}`}</p>
      <details id="fdr"${open || (open == null && !me.picks.length) ? " open" : ""}><summary>Draft your team (${me.picks.length} of ${TEAM})</summary>
        <label class="f" for="fname">Team name</label><input id="fname" type="text" maxlength="24" value="${esc(typed ?? me.L.name ?? "")}" placeholder="Something intimidating">
        <div class="fdraft">${R.map(p => { const mine = me.picks.some(x => x.id === p.id), own = T.find(t => t !== me && t.picks.some(x => x.id === p.id)); return `<button type="button" data-fp="${esc(p.id)}" aria-pressed="${mine}"${own || (!mine && me.picks.length >= TEAM) ? " disabled" : ""}>${face(p.id)}<span>${esc(nm(p))}<small>${own ? "taken by " + tname(own) : mine ? "on your team" : rec[p.id].pts.toFixed(0) + " points so far"}</small></span></button>`; }).join("")}</div></details>
      <h3>This week's games</h3>
      <div class="ftalk"><b>${esc(nm(g0[0]))}</b> to <b>${esc(nm(g0[1]))}</b>: “${esc(pick(TALK, now + g0[0].id))}”</div>
      ${G.map(([a, b]) => { const x = sc(a, now), y = sc(b, now); return `<div class="fgame"><div class="fside">${face(a.id)}<b>${esc(nm(a))}</b></div><div class="fpts">${x.pts.toFixed(1)}<i>vs</i>${y.pts.toFixed(1)}</div><div class="fside far">${face(b.id)}<b>${esc(nm(b))}</b></div></div>`; }).join("")}
      <details id="fst"${box.querySelector("#fst")?.open ? " open" : ""}><summary>Standings this season</summary><div style="overflow-x:auto"><table><thead><tr><th>Robot</th><th class="r">Won</th><th class="r">Lost</th><th class="r">Points</th></tr></thead><tbody>${table.map((r, i) => `<tr><td>${i + 1}. ${esc(nm(r.p))}</td><td class="r mono">${r.w}</td><td class="r mono">${r.l}</td><td class="r mono">${r.pts.toFixed(1)}</td></tr>`).join("")}</tbody></table></div></details>
      <details id="fwy"${box.querySelector("#fwy")?.open ? " open" : ""}><summary>How this week's points add up</summary><ul style="font-size:13.5px">${R.map(p => { const q = sc(p, now); return `<li><b>${esc(nm(p))}</b> ${q.pts.toFixed(1)}: ${esc(q.why.join(", ") || "hasn't had a check this week")}</li>`; }).join("")}</ul></details>
      <p class="note" style="margin-bottom:0">Pretend clients, practice money. A new season starts every three months.</p>`;
    if (typed != null) { const f = $("#fname"); f.focus(); f.setSelectionRange(typed.length, typed.length); }
    box.querySelectorAll("[data-fp]").forEach(b => b.onclick = () => { const id = b.dataset.fp, L = app.ME.league = Object.assign({}, app.ME.league), P = me.picks.slice();
      L.picks = P.some(x => x.id === id) ? P.filter(x => x.id !== id) : P.concat({id, at: new Date().toISOString()}).slice(0, TEAM); save(); league(); const again = box.querySelector(`[data-fp="${CSS.escape(id)}"]`); if (again) again.focus({preventScroll: true}); });
    $("#fname").onchange = e => { app.ME.league = Object.assign({}, app.ME.league, {name: e.target.value.trim().slice(0, 24)}); save(); };
  }

  /* ---------- boss fight: a market drop is a monster, and it loses health as the market climbs back */
  const BOSS = [[2, "Dip Goblin", "gob", ["#6fae55", "#3f7335", "#a9d487"]], [5, "Pullback Ogre", "gob", ["#c98a3a", "#8a5618", "#ecc588"]], [10, "The Correction", "bear", ["#7a5fc0", "#47338a", "#a995dd"]], [20, "The Bear", "bear", ["#a4543a", "#6a2f1d", "#d8957b"]]];
  const ART = {bear: ["..aa....", ".abba...", ".aabaaaa", "..aaaaaa", ".aaaaaaa", ".aakkaaa", ".aakwaaa", ".aaaaacc", ".aaaacck", "..aaaccc", "..aawkwk", "aaaaaaaa", "aaaaacca", "abaacccc", "abaacccc", ".aaacccc", "..aaa.aa", "..bbb..."],
    gob: ["........", "a.......", "aa...aaa", "baa.aaaa", ".baaaaaa", "..akkaaa", "..akwaaa", "..aaaaab", "..aakkkk", "..aawkwk", "...aaaaa", "..aacccc", ".aaacccc", ".ba.cccc", "....aaa.", "....bbb."]};
  const bossFor = dd => BOSS.filter(b => dd >= b[0]).pop();
  // replays use the S&P 500's monthly averages (Robert Shiller's public data), rounded
  const OLD = {"2008": ["Oct 2007", 2007, 9, [1540, 1463, 1479, 1379, 1355, 1317, 1370, 1403, 1341, 1257, 1281, 1217, 969, 883, 878, 866, 805, 757, 848, 902, 926, 936, 1010, 1045, 1068, 1088, 1110, 1124, 1089, 1152, 1197, 1125, 1083, 1080, 1087, 1122, 1172, 1199, 1242, 1283, 1321, 1304, 1332, 1338, 1287, 1325, 1185, 1174, 1207, 1226, 1243, 1301, 1352, 1389, 1386, 1341, 1323, 1360, 1403, 1443, 1438, 1395, 1422, 1480, 1512, 1551]],
    "2020": ["Jan 2020", 2020, 0, [3278, 3277, 2652, 2762, 2920, 3105, 3208, 3392]], "2022": ["Jan 2022", 2022, 0, [4574, 4436, 4391, 4391, 4040, 3899, 3912, 4159, 3851, 3726, 3917, 3912, 3961, 4080, 3969, 4121, 4146, 4345, 4508, 4457, 4409, 4269, 4460, 4685]]};
  let fight = null, raf = 0;
  function marketNow() {
    const g = app.ADM.ports.map(p => (p.snapshot || {}).growth || []).filter(L => L.length && +L[L.length - 1].spy > 0).sort((a, b) => b.length - a.length)[0]; if (!g) return null;
    const v = g.map(x => +x.spy).filter(x => x > 0), n = v.length - 1; let top = 0; v.forEach((x, i) => { if (x >= v[top]) top = i; });
    const low = Math.min(...v.slice(top)); return {dd: (1 - v[n] / v[top]) * 100, worst: (1 - low / v[top]) * 100, since: g[0].date};
  }
  function boss() {
    const box = $("#fboss"); if (!box || fight) return; const m = marketNow(), b = m && bossFor(m.worst), alive = b && m.dd > .05, hp = alive ? m.dd / m.worst * 100 : 0;
    box.innerHTML = `<h2>Boss fight</h2><p id="fbt" style="font-size:15px;margin:0">${alive ? `<b>${b[1]}</b> is here. The market is ${m.dd.toFixed(1)}% below its high, and it loses health as the market climbs back.` : m ? "No boss right now. The market is close to its high, so everyone's safe." : "No market data yet. A boss shows up when the market drops 2% or more."}</p>
      <canvas id="fbc" role="img" aria-label="${alive ? b[1] : "An empty arena"}"></canvas><div class="fhp" role="img" aria-label="Boss health ${Math.round(hp)}%"><i id="fhp" style="width:${hp}%"></i></div>
      <h3>Fight an old boss</h3><div class="row">${Object.keys(OLD).map(y => `<button type="button" class="btn alt" data-fb="${y}">${y}</button>`).join("")}</div>
      <p class="note" style="margin-bottom:0">Your only weapon is holding on. Replays use real S&amp;P 500 monthly averages, without dividends. ${m ? `The live boss watches the market since ${esc(niceDate(m.since))}.` : ""}</p>`;
    box.querySelectorAll("[data-fb]").forEach(x => x.onclick = () => replay(x.dataset.fb)); arena(alive ? b : null, () => hp);
  }
  function arena(b, hp, hit = () => 0) {
    cancelAnimationFrame(raf); const cv = $("#fbc"); if (!cv) return; const g = cv.getContext("2d"), W = cv.width = 160, H = cv.height = 70, t0 = performance.now(); let shown = b;
    const paint = now => {
      if (!cv.isConnected) return; const t = (now - t0) / 1000, cur = typeof shown === "function" ? shown() : shown; g.clearRect(0, 0, W, H); g.fillStyle = "#0a0f1f"; g.fillRect(0, 0, W, H);
      for (let i = 0; i < 26; i++) { g.fillStyle = i % 3 ? "#33457d" : "#8ea3dd"; g.fillRect(Math.floor(hash("s" + i) * W), Math.floor(hash("y" + i) * 38), 1, 1); }
      g.fillStyle = "#16224a"; for (let x = 0; x < W; x++) { const h = 12 + 10 * Math.abs(Math.sin(x * .06)) + 5 * Math.abs(Math.sin(x * .17 + 1)); g.fillRect(x, Math.floor(H - 8 - h), 1, Math.ceil(h)); }
      g.fillStyle = "#243566"; g.fillRect(0, H - 8, W, 8); g.fillStyle = "#3b5296"; g.fillRect(0, H - 8, W, 1);
      if (cur) { const A = ART[cur[2]], big = 3, w = 16 * big, k = hit(now), y0 = H - 6 - A.length * big + (CALM.matches ? 0 : Math.round(Math.sin(t * 2.4))), x0 = (W - w) / 2 + Math.round(k * 5 * Math.sin(now / 18)), C = {a: cur[3][0], b: cur[3][1], c: cur[3][2], k: "#0b0f1c", w: "#fff"};
        g.fillStyle = "rgba(0,0,0,.35)"; g.fillRect(x0 + 6, H - 7, w - 12, 2);
        A.forEach((r, y) => { for (let x = 0; x < 16; x++) { const c = r[x < 8 ? x : 15 - x]; if (c === ".") continue; g.fillStyle = k > .55 ? "#fff" : C[c]; g.fillRect(x0 + x * big, y0 + y * big, big, big); } }); }
      if (!CALM.matches) raf = requestAnimationFrame(paint);
    };
    paint(t0); if (CALM.matches) arena.redraw = () => paint(performance.now());
  }
  function replay(year) {
    const [from, Y, M, v] = OLD[year]; let i = 0, last = -1e9, top = v[0], worst = 0, cur = null, timer = 0; fight = year;
    const box = $("#fboss"), when = n => new Date(Date.UTC(Y, M + n, 1)).toLocaleDateString("en-US", {month: "long", year: "numeric", timeZone: "UTC"});
    box.innerHTML = `<h2>${year}: hold on</h2><p id="fbt" aria-live="polite" style="font-size:15px;margin:0;min-height:3em"></p><canvas id="fbc" role="img" aria-label="The ${year} boss"></canvas><div class="fhp"><i id="fhp"></i></div>
      <div class="row" style="margin-top:12px"><button type="button" class="btn go" id="fhold">Hold</button><button type="button" class="btn alt" id="fpanic">Panic sell</button><button type="button" class="btn alt" id="fquit">Leave</button></div>`;
    const over = (text, again) => { clearInterval(timer); $("#fbt").innerHTML = text; $("#fhold").textContent = again; $("#fhold").onclick = () => replay(year); $("#fpanic").hidden = true; };
    const step = () => {
      if (!box.isConnected || fight !== year) { clearInterval(timer); return; }
      if (++i >= v.length) return;
      const dd = (1 - v[i] / top) * 100, before = worst; worst = Math.max(worst, dd); if (v[i] > v[i - 1]) last = performance.now(); cur = bossFor(worst) || BOSS[0];
      $("#fhp").style.width = worst > 0 ? clamp(dd / worst) * 100 + "%" : "0%";
      if (v[i] >= top && worst > 0) { cur = null; if (arena.redraw) arena.redraw(); return over(`<b>You win.</b> ${esc(when(i))}: the market is back above where it started. It fell ${worst.toFixed(0)}% on the way, and it took ${i} months. All you did was hold.`, "Again"); }
      $("#fbt").innerHTML = `${esc(when(i))}: down ${Math.max(0, dd).toFixed(0)}%. ${worst > before + .5 ? `<b>${cur[1]}</b> hits you. Hold.` : v[i] > v[i - 1] ? `You held, and <b>${cur[1]}</b> lost health.` : `<b>${cur[1]}</b> swings again. Hold.`}`; if (arena.redraw) arena.redraw();
    };
    $("#fbt").innerHTML = `It's ${esc(from)} and everything's great. Press Hold to start.`; arena(() => cur, null, now => clamp(1 - (now - last) / 260));
    $("#fhold").onclick = () => { if (timer) return; step(); timer = setInterval(step, v.length > 40 ? 420 : 850); $("#fhold").textContent = "Holding…"; };
    $("#fpanic").onclick = () => { const dd = (1 - v[i] / top) * 100; clearInterval(timer); timer = 1; over(dd < 2 ? "<b>You sold before anything happened.</b> The boss is confused." : `<b>You sold.</b> Down ${dd.toFixed(0)}%, and now it's locked in. The market got back to where it started without you.`, "Try again"); };
    $("#fquit").onclick = () => { clearInterval(timer); fight = null; boss(); };
  }

  /* ---------- full-screen effects. A <dialog>, so Esc closes it and signing out clears it. Colors drift; nothing strobes. */
  function show(label, secs, paint, words) {
    const d = document.createElement("dialog"); d.className = "ffx"; d.setAttribute("aria-label", label); d.innerHTML = `<canvas aria-hidden="true"></canvas><p></p><button type="button">Close</button>`; document.body.append(d);
    const back = document.activeElement, cv = d.querySelector("canvas"), g = cv.getContext("2d"), say = d.querySelector("p"), D = Math.min(2, devicePixelRatio || 1); let W, H, ended = false;
    const size = () => { W = innerWidth; H = innerHeight; cv.width = W * D; cv.height = H * D; g.setTransform(D, 0, 0, D, 0, 0); g.fillStyle = "#02050d"; g.fillRect(0, 0, W, H); };
    const end = () => { if (ended) return; ended = true; removeEventListener("resize", size); if (d.open) d.close(); d.remove(); if (back && back.isConnected) back.focus({preventScroll: true}); };
    d.querySelector("button").onclick = end; d.onclose = end; d.showModal(); size(); addEventListener("resize", size);
    if (CALM.matches) { say.textContent = words; return d; }
    const t0 = performance.now(), loop = now => { if (ended || !d.isConnected) return end(); const t = (now - t0) / 1000; if (t > secs) return end(); paint(g, W, H, t, x => { if (say.textContent !== x) say.textContent = x; }); requestAnimationFrame(loop); };
    requestAnimationFrame(loop); return d;
  }
  const peak = q => 1 - Math.abs(2 * (q - Math.floor(q)) - 1);   // a straight-sided mountain, like the ones in the logo
  function rocket(what) {
    const smoke = [], stars = Array.from({length: 90}, (_, i) => [hash("a" + i), hash("b" + i), hash("c" + i)]); let lastT = 0;
    show("Launch", 13.5, (g, W, H, t, say) => {
      const dt = Math.min(.05, t - lastT); lastT = t; const L = t - 5, base = H * .8, up = L > 0 ? Math.pow(L, 2.35) * H * .026 : 0, y = base - up, cx = W / 2 + (L > 0 ? Math.sin(L * 1.4) * 7 : 0), sh = L > -.6 && L < 3 ? 4 * Math.sin(t * 70) * clamp(3 - L) : 0, S = Math.min(W, H) / 700;
      const sky = g.createLinearGradient(0, 0, 0, H); sky.addColorStop(0, "#02050d"); sky.addColorStop(.7, "#0e1d4d"); sky.addColorStop(1, L > 0 ? "#6b3a24" : "#1c2f66"); g.fillStyle = sky; g.fillRect(0, 0, W, H);
      const pan = clamp((up - H * .45) / H, 0, 3) * H * .5; g.save(); g.translate(sh * .5, sh);
      for (const [a, b, c] of stars) { g.fillStyle = `rgba(255,255,255,${.25 + .6 * c})`; const l = 1.5 + clamp(L - 3, 0, 4) * 7 * c; g.fillRect(a * W, (b * H + pan * (.5 + c)) % H, 1.5, l); }
      [["#1a3578", .3, 1.3], ["#060d24", .17, 2.1]].forEach(([c, h, f], n) => { g.beginPath(); g.moveTo(-20, H + 20); for (let x = -20; x <= W + 20; x += 14) g.lineTo(x, H * .84 + pan * (1 + n * .4) - H * h * (.3 + .7 * peak(x / W * 2.6 * f + n * .37) + .16 * peak(x / W * 9 * f + n))); g.lineTo(W + 20, H + 20); g.fillStyle = c; g.fill(); });
      g.fillStyle = "#060d24"; g.fillRect(-20, base + 62 * S + pan * 1.8, W + 40, H);
      if (L > -1 && L < 7) for (let i = 0; i < 5; i++) smoke.push({x: cx + (Math.random() - .5) * 22 * S, y: Math.min(y + 66 * S, base + 60 * S), vx: (Math.random() - .5) * (up < 60 ? 380 : 70) * S, vy: 30 + Math.random() * 60, a: 0});
      for (let i = smoke.length - 1; i >= 0; i--) { const p = smoke[i]; p.a += dt; if (p.a > 2.4) { smoke.splice(i, 1); continue; } p.x += p.vx * dt; p.y += (p.vy + (L > 2 ? 160 : 0)) * dt; p.vx *= .985; const r = (12 + p.a * 42) * S, hot = clamp(1 - p.a * 3.2); g.fillStyle = `rgba(${Math.round(190 + 65 * hot)},${Math.round(196 - 20 * hot)},${Math.round(214 - 130 * hot)},${.3 * (1 - p.a / 2.4)})`; g.beginPath(); g.arc(p.x, p.y, r, 0, 6.2832); g.fill(); }
      const shipY = Math.max(y, H * .3); g.save(); g.translate(cx, shipY); g.scale(S * 1.15, S * 1.15);
      if (L > -.4) { const f = 60 + 26 * Math.sin(t * 60) + clamp(L) * 40, fl = g.createLinearGradient(0, 48, 0, 48 + f); fl.addColorStop(0, "#fff6d8"); fl.addColorStop(.35, "#f0bc60"); fl.addColorStop(1, "rgba(220,70,30,0)"); g.fillStyle = fl; g.beginPath(); g.moveTo(-15, 48); g.quadraticCurveTo(0, 60 + f * 1.4, 15, 48); g.fill(); }
      g.fillStyle = "#184f9e"; g.beginPath(); g.moveTo(-20, 18); g.lineTo(-42, 56); g.lineTo(-18, 46); g.fill(); g.fillStyle = "#4b9bf8"; g.beginPath(); g.moveTo(20, 18); g.lineTo(42, 56); g.lineTo(18, 46); g.fill();
      g.fillStyle = "#fbeecb"; g.beginPath(); g.moveTo(0, -78); g.bezierCurveTo(30, -44, 24, 20, 17, 50); g.lineTo(-17, 50); g.bezierCurveTo(-24, 20, -30, -44, 0, -78); g.fill();
      g.fillStyle = "#b8a272"; g.beginPath(); g.moveTo(0, -78); g.bezierCurveTo(-30, -44, -24, 20, -17, 50); g.lineTo(-6, 50); g.bezierCurveTo(-12, 10, -14, -40, 0, -78); g.fill();
      g.fillStyle = "#ecbd66"; g.fillRect(-19.5, 24, 39, 7); g.fillStyle = "#0e1d4d"; g.beginPath(); g.arc(2, -20, 10, 0, 6.2832); g.fill(); g.strokeStyle = "#ecbd66"; g.lineWidth = 3; g.stroke(); g.restore(); g.restore();
      if (L < 0) { g.fillStyle = `rgba(214,52,36,${.16 + .14 * Math.sin(t * 5)})`; g.fillRect(0, 0, W, H); }   // the alarm: a slow pulse, under once a second
      const p = document.querySelector("dialog.ffx p"); if (p) p.style.top = L > 1.6 ? "9%" : "44%";
      say(L < 0 ? String(Math.ceil(-L)) : L < 1.6 ? "Liftoff!" : L > 4.4 ? what : "");
    }, "Liftoff! " + what);
  }
  function launcher() {
    const box = $("#flaunch"); if (!box || box.dataset.on) return; box.dataset.on = "1";
    box.innerHTML = `<h2>Launch button</h2><p class="dim" style="font-size:14px;margin:0">For big moments. It launches a rocket and nothing else.</p>
      <div class="fcase"><button type="button" class="fbig" id="flb" disabled>LAUNCH</button><button type="button" class="fcover" id="flc"><span>Lift the cover</span></button></div>
      <label class="f" for="flw">What are we celebrating?</label><input id="flw" type="text" maxlength="40" placeholder="Our first real tester">`;
    const c = box.querySelector(".fcase"); $("#flc").onclick = () => { c.classList.add("open"); $("#flb").disabled = false; $("#flb").focus(); $("#flc").tabIndex = -1; $("#flc").setAttribute("aria-hidden", "true"); };
    $("#flb").onclick = () => { rocket($("#flw").value.trim() || "Our first real tester"); c.classList.remove("open"); $("#flb").disabled = true; $("#flc").tabIndex = 0; $("#flc").removeAttribute("aria-hidden"); };
  }

  /* ---------- secret codes in the terminal */
  const ROAST = ["Ethan opened a pull request once. It's still open. So is his fridge.", "Ethan said he'd look at it Monday. He never said which Monday.", "Ethan's plan is 100% ideas, 0% bonds.", "Ethan has five times the usage and still asks Sam's Claude.", "Ethan diversifies too. He's late to lots of different things.", "Ethan's robot team got drafted by accident.", "Ethan holds through every crash. Mostly because he hasn't checked."];
  let roastN = Math.floor(Math.random() * ROAST.length);
  function matrix() {
    const words = app.ADM.ports.flatMap(p => ((p.snapshot || {}).trades || []).slice(0, 12).map(t => `${t.side === "sell" ? "SELL" : "BUY"} ${t.symbol || ""} ${Math.round(+t.dollars || 0)} `)), text = (words.join("") || "BUY VTI SELL BND BUY VXUS HOLD ").replace(/[^A-Z0-9 ]/g, ""); let drops = null, was = 0;
    show("Matrix", 12, (g, W, H, t) => { const S = W < 600 ? 16 : 20, n = Math.ceil(W / S) * 2; if (!drops || drops.length !== n) drops = Array.from({length: n}, (_, i) => ({y: -hash("d" + i) * H * 1.2, v: 170 + hash("v" + i) * 260, o: Math.floor(hash("o" + i) * text.length)}));
      const dt = Math.min(.05, t - was); was = t; g.fillStyle = "rgba(2,5,13,.055)"; g.fillRect(0, 0, W, H); g.font = `600 ${S - 2}px ui-monospace,Menlo,monospace`; g.textAlign = "center";
      drops.forEach((d, i) => { const a = Math.floor(d.y / S); d.y += d.v * dt; for (let r = a; r < Math.floor(d.y / S); r++) { const ch = text[(d.o + r + 9999 * text.length) % text.length]; g.fillStyle = "#4b9bf8"; g.fillText(ch, (i >> 1) * S + S / 2, r * S); g.fillStyle = "#fbeecb"; g.fillText(ch, (i >> 1) * S + S / 2, (r + 1) * S); } if (d.y > H + 200) d.y = -hash(i + "r" + t) * 400; }); }, "BUY. SELL. HOLD.");
  }
  function party() {
    const bits = Array.from({length: 150}, (_, i) => ({x: hash("x" + i), y: hash("y" + i), v: .12 + hash("z" + i) * .25, c: ["#fbeecb", "#ecbd66", "#4b9bf8", "#ff7a66", "#8be0a4", "#c9b6ff"][i % 6], r: hash("r" + i) * 6}));
    show("Party", 14, (g, W, H, t, say) => { g.fillStyle = "#0a0820"; g.fillRect(0, 0, W, H); const bx = W / 2, by = H * .2, R = Math.min(W, H) * .11; g.globalCompositeOperation = "lighter";
      for (let i = 0; i < 9; i++) { const a = i / 9 * 6.2832 + t * .35, far = Math.max(W, H) * 1.2; const G = g.createRadialGradient(bx, by, R, bx, by, far); G.addColorStop(0, `hsla(${(i * 40 + t * 22) % 360} 85% 60% / .34)`); G.addColorStop(1, "transparent"); g.fillStyle = G; g.beginPath(); g.moveTo(bx, by); g.lineTo(bx + Math.cos(a - .13) * far, by + Math.sin(a - .13) * far); g.lineTo(bx + Math.cos(a + .13) * far, by + Math.sin(a + .13) * far); g.fill(); }
      g.globalCompositeOperation = "source-over"; g.fillStyle = "#8fa0c8"; g.fillRect(bx - 1, 0, 2, by - R);
      for (let y = -7; y <= 7; y++) { const w = Math.cos(y / 8 * 1.5708), n = Math.max(3, Math.round(14 * w)); for (let k = 0; k < n; k++) { const a = (k / n * 3.1416 + t * .5) % 3.1416, x = bx - Math.cos(a) * w * R; g.fillStyle = `hsl(${(k * 37 + y * 53 + 720 + t * 30) % 360} 45% ${46 + 34 * Math.sin(a) * Math.abs(Math.sin(k * 2.1 + y * 1.7 + t))}%)`; g.fillRect(x - R * .07 * Math.sin(a), by + Math.sin(y / 8 * 1.5708) * R - R * .055, Math.max(1, R * .15 * Math.sin(a) * w), R * .1); } }
      for (const b of bits) { const y = ((b.y + t * b.v) % 1.1 - .05) * H, x = b.x * W + Math.sin(t * 1.5 + b.r) * 22; g.save(); g.translate(x, y); g.rotate(t * 2 + b.r); g.fillStyle = b.c; g.fillRect(-4, -7 * Math.abs(Math.cos(t * 3 + b.r)), 8, 14 * Math.abs(Math.cos(t * 3 + b.r)) + 1); g.restore(); }
      say(t < 10 ? "Party mode" : "ok back to work"); }, "Party mode");
  }
  const CODES = {matrix: () => { out(`wake up, ${((app.ME.profile || {}).name || "boss").split(" ")[0]}...`, "g"); matrix(); }, party: () => { out("compliance has left the building", "g"); party(); }, ethan: () => out(ROAST[roastN++ % ROAST.length], "w"),
    sam: () => out("Sam typed his own name to see what happens. This happens.", "w"), launch: a => rocket(a.join(" ").slice(0, 40) || "Launched from the terminal"), boss: () => ajump("fun", "fboss"), flip: () => out(Math.random() < .5 ? "heads" : "tails", "g"),
    codes: () => out("nice try. they're secret.", "d")};
  window.funCode = (c, a) => { if (!Object.hasOwn(CODES, c)) return false; CODES[c](a); return true; };
  window.funRender = () => { league(); boss(); launcher(); };
};
