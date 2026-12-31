// In-memory stand-in for supabase-js, for testing the app's flows without the network.
(function(){
const S = JSON.parse(localStorage.getItem("MOCKDB") || "null") || {users: [], profiles: [], client_data: [], portfolios: [], commands: [], requests: [], audit: [], session: null, factors: {}, seq: 1,
  app_settings: [{key: "runner", value: "cloud"}, {key: "trading_paused", value: false}, {key: "announcement", value: {text: "", active: false}}, {key: "signup_mode", value: "open"}],
  alerts: [], bot_runs: [{id: 1, started_at: new Date(Date.now() - 6e5).toISOString(), finished_at: new Date().toISOString(), runner: "cloud", ok: true, checks: 1, trades: 0, summary: "1 check(s), 0 trade(s)"}], invites: []};
["reviews", "complaints", "email_log", "waitlist", "client_notes", "signatures", "legal_holds", "app_errors"].forEach(t => { S[t] = S[t] || []; });
const persist = () => localStorage.setItem("MOCKDB", JSON.stringify(S));
if (!S.portfolios.length && window.__SNAP) { S.portfolios.push({id: "dad_practice", label: "Practice portfolio", is_demo: true, snapshot: window.__SNAP, heartbeat: new Date().toISOString(), updated_at: new Date().toISOString()}); persist(); }
const me = () => S.session && S.users.find(u => u.id === S.session.uid);
const prof = () => me() && S.profiles.find(p => p.id === me().id);
const admin = () => prof() && ["admin","owner"].includes(prof().role) && S.session.aal === "aal2";
const canSee = (t, r) => { const u = me(); if (!u) return false;
  if (t === "profiles") return r.id === u.id || admin(); if (t === "client_data") return r.user_id === u.id || admin();
  if (t === "portfolios") return r.is_demo || r.client === u.id || admin(); if (t === "commands") return admin() || r.requested_by === u.id; if (t === "audit") return admin(); if (t === "requests") return r.user_id === u.id || admin();
  if (t === "app_settings") return true; if (t === "alerts") return r.client === u.id || admin(); if (t === "bot_runs" || t === "invites" || t === "app_errors" || t === "reviews" || t === "complaints" || t === "waitlist" || t === "client_notes" || t === "legal_holds") return admin(); if (t === "signatures") return r.client === u.id || admin(); if (t === "email_log") return admin() || r.client === u.id; return false; };
window.__mockAlert = (email, title, level) => { const u = S.users.find(x => x.email === email); S.alerts.push({id: S.seq++, created_at: new Date().toISOString(), portfolio_id: "client_x", client: u ? u.id : null, level: level || "info", title, body: "test body", seen: false}); persist(); };
window.__mockDB = () => S;
const audit = (action, target, detail) => S.audit.push({id: S.seq++, at: new Date().toISOString(), actor_email: me() && me().email, action, target, detail});
// Like the real database since #268, every change to a client's record gets a new updated_at, also a test editing it
// here directly (that stands for another device or the bot). Without that, the app would rightly write over the edit.
const seen = new Map();
function stampEdits(r) { const j = JSON.stringify(r.data); if (seen.has(r.user_id) && seen.get(r.user_id) !== j) r.updated_at = new Date().toISOString(); seen.set(r.user_id, j); }
function Q(t) { this.t = t; this.f = []; this.op = "select"; this.single = false; this.lim = 1e9; this.ord = null; }
Q.prototype.select = function(){ if (this.op !== "select") this.ret = true; return this; };   // after a write: return the written rows
window.__mockAddClientPortfolio = (email) => { const u = S.users.find(x => x.email === email); const snap = JSON.parse(JSON.stringify(window.__SNAP)); snap.plan.status = "pending approval"; snap.plan.made = new Date().toISOString().slice(0, 19); snap.plan.orders = [{side: "buy", symbol: "VTI", dollars: 8800, reason: "Invest cash: US stocks is underweight"}]; snap.plan.equity = 20000; snap.last = {deposits: 20000, equity: 20000}; snap.growth = []; snap.trades = [];
  S.portfolios.push({id: "client_x", label: "Practice account", is_demo: false, client: u.id, snapshot: snap, heartbeat: new Date().toISOString(), updated_at: new Date().toISOString()}); persist(); };
Q.prototype.eq = function(k, v){ this.f.push(r => r[k] === v); return this; };
Q.prototype.is = function(k, v){ this.f.push(r => (r[k] ?? null) === v); return this; };
Q.prototype.order = function(k, o){ this.ord = [k, !o || o.ascending !== false]; return this; };
Q.prototype.limit = function(n){ this.lim = n; return this; };
Q.prototype.in = function(k, vs){ this.f.push(r => vs.includes(r[k])); return this; };
Q.prototype.delete = function(){ this.op = "delete"; return this; };
Q.prototype.maybeSingle = function(){ this.single = true; return this; };
Q.prototype.upsert = function(row){ this.op = "upsert"; this.row = row; return this; };
Q.prototype.insert = function(row){ this.op = "insert"; this.row = row; return this; };
Q.prototype.update = function(row){ this.op = "update"; this.row = row; return this; };
// tests can make saves slow (window.__slow = ms) or lose the answer after the row is saved (window.__loseAnswer = how many)
Q.prototype.then = function(res, rej){
  let out = this.run(); const save = this.op === "insert";
  if (save && window.__loseAnswer > 0) { window.__loseAnswer--; out = {data: null, error: {message: "TypeError: Failed to fetch", details: "", code: ""}}; }
  return (save && window.__slow ? new Promise(r => setTimeout(() => r(out), window.__slow)) : Promise.resolve(out)).then(res, rej); };
Q.prototype.run = function(){
  const T = S[this.t], u = me();
  if (this.op === "insert" && this.t === "waitlist") {   // anyone may join (bot/supabase_waitlist.sql); one entry per email
    const em = String(this.row.email || "").toLowerCase(); if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(em)) return {error: {message: "new row violates check constraint"}};
    const kind = this.row.kind || "person", row = this.row;   // bot/supabase_crews.sql: one entry per email per list, crew fields checked
    if (!["person", "crew"].includes(kind) || (row.crew_size != null && !(row.crew_size >= 1 && row.crew_size <= 500)) || (row.has_plan != null && !["none", "calsavers", "plan", "unsure"].includes(row.has_plan)) || (row.business && row.business.length > 120)) return {error: {message: "new row violates check constraint \"waitlist_crew_fields\""}};
    if (T.some(r => r.email.toLowerCase() === em && (r.kind || "person") === kind)) return {error: {code: "23505", message: "duplicate key value violates unique constraint \"waitlist_email_kind_once\""}};
    T.push({id: S.seq++, email: em, name: row.name || null, created_at: new Date().toISOString(), kind, business: row.business || null, crew_size: row.crew_size ?? null, has_plan: row.has_plan || null}); persist(); return {data: null, error: null}; }
  if (!u) return {data: null, error: {message: "not signed in"}};
  if (this.t === "client_data") T.forEach(stampEdits);
  if (this.t === "client_data" && (this.op === "update" || this.op === "insert")) {   // #268: a client writes only their own record
    if (window.__failData > 0) { window.__failData--; return {data: null, error: {message: "TypeError: Failed to fetch", details: "", code: ""}}; }
    const row = JSON.parse(JSON.stringify(this.row));
    if (this.op === "insert") { if (row.user_id !== u.id) return {error: {message: "new row violates row-level security policy"}};
      if (T.some(r => r.user_id === row.user_id)) return {data: null, error: {code: "23505", message: "duplicate key value violates unique constraint \"client_data_pkey\""}};
      T.push(row); seen.set(row.user_id, JSON.stringify(row.data)); audit("client update", u.id, ""); persist(); return {data: this.ret ? [{updated_at: row.updated_at}] : null, error: null}; }
    const hit = T.filter(r => (r.user_id === u.id || admin()) && this.f.every(f => f(r)));   // the filters include "still the copy I read"
    hit.forEach(r => { Object.assign(r, row); seen.set(r.user_id, JSON.stringify(r.data)); }); if (hit.length) { audit("client update", u.id, ""); persist(); }
    return {data: this.ret ? hit.map(r => ({updated_at: r.updated_at})) : null, error: null}; }
  if (this.op === "upsert") { if (this.row.user_id !== u.id) return {error: {message: "new row violates row-level security policy"}}; const i = T.findIndex(r => r.user_id === this.row.user_id), row = JSON.parse(JSON.stringify(this.row)); if (i >= 0) T[i] = row; else T.push(row); seen.set(row.user_id, JSON.stringify(row.data)); audit("client update", u.id, ""); persist(); return {data: null, error: null}; }   // a copy, like the network (#268)
  if (this.op === "insert") {
    if (["commands", "requests"].includes(this.t) && this.row.request_id) {   // bot/supabase_request_ids.sql: each ID only once
      if (window.__noRequestIds) return {error: {code: "PGRST204", message: `Could not find the 'request_id' column of '${this.t}' in the schema cache`}};
      if (T.some(r => r.request_id === this.row.request_id)) return {error: {code: "23505", message: `duplicate key value violates unique constraint "${this.t}_request_id_once"`}}; }
    if (this.t === "commands") { const own = (["approve","reject"].includes(this.row.action) && S.portfolios.some(p => p.id === this.row.portfolio_id && p.client === u.id))
        || (this.row.portfolio_id === "_push_test" && this.row.value === "push:test")   // bot/supabase_push_test.sql
        || (this.row.action === "add_cash" && /^[0-9]{1,6}(\.[0-9]{1,2})?$/.test(this.row.value || "") && +this.row.value >= 1 && +this.row.value <= 100000
            && S.portfolios.some(p => p.id === this.row.portfolio_id && p.client === u.id));   // bot/supabase_payday.sql
      if (!admin() && !own) return {error: {message: "new row violates row-level security policy for table \"commands\""}}; T.push(Object.assign({id: S.seq++, status: "pending", requested_by: u.id, requested_email: u.email, requested_at: new Date().toISOString()}, this.row)); audit("command " + this.row.action, this.row.portfolio_id, this.row.value || ""); }
    else if (this.t === "reviews" || this.t === "complaints") { if (!admin()) return {error: {message: "new row violates row-level security policy"}};
      if (this.t === "reviews" && T.some(r => r.kind === this.row.kind && r.day === this.row.day)) return {error: {message: "duplicate key value violates unique constraint"}};
      T.push(Object.assign({id: S.seq++, reviewer_email: u.email, reviewed_at: new Date().toISOString(), created_at: new Date().toISOString(), received_on: new Date().toISOString().slice(0, 10), status: "open"}, this.row)); audit(this.t, "", ""); }
    else if (this.t === "signatures") { (Array.isArray(this.row) ? this.row : [this.row]).forEach(r => T.push(Object.assign({}, r, {id: S.seq++, client: u.id, signed_at: new Date().toISOString()}))); }   // bot/supabase_records.sql: the database stamps who and when
    else if (this.t === "legal_holds") { if (!admin()) return {error: {message: "new row violates row-level security policy for table \"legal_holds\""}};
      T.push({id: S.seq++, client: this.row.client, reason: this.row.reason, placed_by_email: u.email, placed_at: new Date().toISOString(), released_at: null, release_note: null}); audit("legal hold placed", this.row.client, this.row.reason); }
    else if (this.t === "client_notes") { if (!admin()) return {error: {message: "new row violates row-level security policy"}};   // bot/supabase_records.sql
      T.push({id: S.seq++, client: this.row.client, note: this.row.note, author_email: u.email, at: new Date().toISOString()}); audit("note added", this.row.client, this.row.note.slice(0, 200)); }
    else if (this.t === "requests") T.push(Object.assign({id: S.seq++, user_id: u.id, status: "pending", created_at: new Date().toISOString()}, this.row));
    else if (this.t === "invites") { if (!admin()) return {error: {message: "new row violates row-level security policy for table \"invites\""}}; T.push(Object.assign({created_at: new Date().toISOString(), created_by: u.email}, this.row)); audit("invite insert", this.row.code, this.row.note || ""); }
    persist(); return {data: null, error: null}; }
  if ((this.op === "delete" || this.op === "update") && this.t === "signatures") return {error: {message: "permission denied for table signatures"}};
  if (this.op === "update" && this.t === "legal_holds") { if (!admin()) return {error: {message: "rls"}}; const h = T.find(r => this.f.every(f => f(r)));
    if (!h || h.released_at) return {error: {message: "A legal hold can only be released once, with a note."}}; h.released_at = new Date().toISOString(); h.release_note = this.row.release_note; audit("legal hold released", h.client, h.release_note || ""); persist(); return {data: null, error: null}; }
  if ((this.op === "delete" || this.op === "update") && this.t === "client_notes") return {error: {message: "permission denied for table client_notes"}};
  if (this.op === "delete") { if (!admin()) return {error: {message: "rls"}}; S[this.t] = T.filter(r => !this.f.every(f => f(r))); persist(); return {data: null, error: null}; }
  if (this.op === "update" && this.t === "alerts" && !admin()) { T.filter(r => r.client === u.id && this.f.every(f => f(r))).forEach(r => Object.assign(r, {seen: !!this.row.seen})); persist(); return {data: null, error: null}; }
  if (this.op === "update" && this.t === "app_settings" && admin()) { T.filter(r => this.f.every(f => f(r))).forEach(r => { r.value = this.row.value; audit("setting", r.key, JSON.stringify(r.value)); }); persist(); return {data: null, error: null}; }
  if (this.op === "update") { if (!admin()) return {error: {message: "rls"}}; T.filter(r => this.f.every(f => f(r))).forEach(r => Object.assign(r, this.row)); persist(); return {data: null, error: null}; }
  let rows = T.filter(r => canSee(this.t, r) && this.f.every(f => f(r)));
  if (this.ord) { const [k, asc] = this.ord; rows = rows.slice().sort((a, b) => (a[k] > b[k] ? 1 : -1) * (asc ? 1 : -1)); }
  rows = rows.slice(0, this.lim);
  if (this.t === "client_data") rows = JSON.parse(JSON.stringify(rows));   // a copy, like the network: the app can't change the database by editing what it read
  return {data: this.single ? rows[0] || null : rows, error: null};
};
const listeners = [];
const client = {
  from: t => new Q(t),
  rpc: async (fn, a) => {
    if (fn === "report_app_error") { const E = S.app_errors = S.app_errors || [], x = E.find(r => r.message === a.p_message && r.page === a.p_page);   // bot/supabase_app_errors.sql
      if (x) { x.times++; x.fixed = false; } else E.push({id: E.length + 1, message: a.p_message, page: a.p_page, place: a.p_place, device: a.p_device, times: 1, first_at: new Date().toISOString(), last_at: new Date().toISOString(), fixed: false});
      persist(); return {data: null, error: null}; }
    if (fn === "fix_app_error") { if (!admin()) return {error: {message: "Only staff"}}; S.app_errors.find(r => r.id === a.p_id).fixed = true; persist(); return {data: null, error: null}; }
    if (["site_lock_state", "open_site", "set_site_lock"].includes(fn)) {   // bot/supabase_site_lock.sql
      const L = S.sitelock = S.sitelock || {locked: false, version: 1, code: null};
      const state = () => L.locked && L.code ? L.version : 0;
      if (fn === "open_site") return {data: state() && String(a.p_code).trim().toLowerCase() === L.code ? L.version : 0, error: null};
      if (fn === "set_site_lock") { if (!admin()) return {error: {message: "Only staff with their two-step code can do this."}};
        const c = String(a.p_code || "").trim().toLowerCase(); if (c && c.length < 6) return {error: {message: "Use 6 to 64 characters."}};
        if (c) { L.code = c; L.version++; } if (a.p_locked && !L.code) return {error: {message: "Choose a passcode first."}};
        L.locked = a.p_locked; audit("website lock", a.p_locked ? "on" : "off", c ? "new passcode" : ""); persist(); }
      return {data: state(), error: null}; }
    if (fn === "access_review") { if (!admin()) return {data: [], error: null};
      return {data: S.profiles.filter(p => ["admin", "owner"].includes(p.role)).map(p => ({email: p.email, role: p.role, two_step: (S.factors[p.id] || []).some(x => x.status === "verified"), last_sign_in: new Date().toISOString(), joined: p.created_at})), error: null}; }
    if (fn === "log_view_as") { if (!admin()) return {error: {message: "Only staff"}}; audit("viewed as client", a.uid, "read-only preview of their Home screen"); persist(); return {data: null, error: null}; }
    if (fn === "admin_account_info" || fn === "admin_account_action") {   // bot/supabase_records.sql part 4
      const t = S.profiles.find(p => p.id === a.uid), my = prof();
      if (!admin()) return {error: {message: "Only staff with their two-step code can do this."}};
      if (!t) return {error: {message: "No account with that id."}};
      if (fn === "admin_account_action" && t.id === me().id) return {error: {message: "You can't do this to your own account."}};
      if (t.role === "owner" && t.id !== me().id) return {error: {message: "Nobody can change the owner's account from the app."}};
      if (t.role === "admin" && my.role !== "owner") return {error: {message: "Only the owner can change another staff account."}};
      S.acct = S.acct || {}; const st = S.acct[t.id] = S.acct[t.id] || {locked: false, sessions: [{created_at: new Date().toISOString(), user_agent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Safari", ip: "203.0.113.7", aal: "aal1"}]};
      if (fn === "admin_account_info") return {data: {email: t.email, created_at: t.created_at, last_sign_in_at: new Date().toISOString(), email_confirmed_at: t.created_at, locked: st.locked,
        factors: (S.factors[t.id] || []).map(x => ({type: "totp", status: x.status})), sessions: st.sessions, events: [{at: new Date().toISOString(), action: "login", ip: "203.0.113.7"}]}, error: null};
      if (String(a.reason || "").trim().length < 5) return {error: {message: "Write the reason (at least a few words)."}};
      let msg = "";
      if (a.act === "signout") { msg = `Signed out of ${st.sessions.length} device(s).`; st.sessions = []; }
      else if (a.act === "lock") { st.locked = true; msg = `Locked. Signed out of ${st.sessions.length} device(s); they can't sign in until unlocked.`; st.sessions = []; }
      else if (a.act === "unlock") { st.locked = false; msg = "Unlocked. They can sign in again."; }
      else if (a.act === "reset_2fa") { const n = (S.factors[t.id] || []).length; S.factors[t.id] = []; st.sessions = []; msg = `Removed ${n} two-step code(s) and signed them out.`; }
      else return {error: {message: "Unknown action."}};
      audit("account " + a.act, t.id, a.reason + " -> " + msg); persist(); return {data: msg, error: null}; }
    if (["my_referral_code", "claim_referral", "my_rewards", "rewards_for"].includes(fn)) {   // bot/supabase_rewards.sql
      const u = me(); if (!u) return {error: {message: "permission denied"}};
      S.refcodes = S.refcodes || {}; S.referrals = S.referrals || [];
      if (fn === "my_referral_code") { if (!S.refcodes[u.id]) S.refcodes[u.id] = ("ABCDEF01" + S.seq++).slice(-8).replace(/[^A-F0-9]/g, "0"); persist(); return {data: S.refcodes[u.id], error: null}; }
      const done = id => { const d = (S.client_data.find(r => r.user_id === id) || {}).data || {}; return !!(d.agreed && d.funded); };
      if (fn === "claim_referral") { if (S.referrals.some(r => r.friend === u.id)) return {data: "already", error: null};
        const who = Object.keys(S.refcodes).find(k => S.refcodes[k] === String(a.ref_code || "").toUpperCase());
        if (!who) return {data: "unknown code", error: null}; if (who === u.id) return {data: "own code", error: null};
        S.referrals.push({friend: u.id, referrer: who}); audit("joined with invite", who, a.ref_code); persist(); return {data: "ok", error: null}; }
      const uid = fn === "my_rewards" ? u.id : a.uid; if (uid !== u.id && !admin()) return {error: {message: "Only your own rewards"}};
      const mine = S.referrals.filter(r => r.referrer === uid), fin = mine.filter(r => done(r.friend)).length, inv = S.referrals.find(r => r.friend === uid);
      const by = inv ? ((S.profiles.find(p => p.id === inv.referrer) || {}).full_name || "a friend").split(" ")[0] : null;
      // same rules as rewards_for: smaller from 2027-01-15, older ones keep the old amounts (finish date = today here)
      const old = new Date().toISOString().slice(0, 10) < "2027-01-15", course = ((S.client_data.find(r => r.user_id === uid) || {}).data || {}).learn?.course;
      const lessons = course ? (String(course) < "2027-01-15" ? 3 : 1) : 0, fromInv = old ? Math.min(6 * fin, 12) : Math.min(fin, 6), bonus = inv && done(uid) ? (old ? 6 : 1) : 0;
      return {data: {joined: mine.length, finished: fin, from_invites: fromInv, invited_by: by, invited_bonus: bonus, lessons, months: fromInv + bonus + lessons}, error: null}; }
    if (fn !== "set_role") return {error: {message: "no fn"}};
    if (!(prof() && prof().role === "owner" && S.session.aal === "aal2")) return {error: {message: "Only the owner, signed in with a two-step code, can change roles."}};
    const p = S.profiles.find(x => x.email.toLowerCase() === a.p_email.toLowerCase()); if (!p) return {error: {message: "No account with that email yet. They need to sign up first."}};
    if (p.id === me().id) return {error: {message: "You cannot change your own role."}}; p.role = a.p_role; audit("set role", a.p_email, a.p_role); persist(); return {data: "ok", error: null}; },
  auth: {
    getSession: async () => ({data: {session: S.session ? {user: me()} : null}}),
    signUp: async ({email, password, options}) => { if (window.__confirmEmail) return {data: {session: null, user: null}, error: null};   // the live site: an email link first, and the same answer when the email already has an account
      if (S.users.find(u => u.email === email)) return {error: {message: "User already registered"}};
      const mode = (S.app_settings.find(r => r.key === "signup_mode") || {}).value || "open";
      if (email !== "owner@example.com" && mode !== "open") { const iv = S.invites.find(i => i.code === (options.data.invite || "") && i.uses_left > 0);
        if (mode === "closed" || !iv) return {data: {}, error: {message: "Database error saving new user"}}; iv.uses_left -= 1; }
      const u = {id: "u" + (S.seq++), email, user_metadata: options.data}; S.users.push(u);
      S.profiles.push({id: u.id, email, full_name: options.data.full_name, role: email === "owner@example.com" ? "owner" : "client", created_at: new Date().toISOString()});
      S.session = {uid: u.id, aal: "aal1"}; persist(); return {data: {session: {user: u}, user: u}, error: null}; },
    signInWithOAuth: async ({provider, options}) => { S.lastOAuth = {provider, redirectTo: options && options.redirectTo}; persist(); return {data: {provider, url: "about:blank"}, error: null}; },   // the real one leaves for Google
    signInWithPassword: async ({email}) => { const u = S.users.find(x => x.email === email); if (!u) return {error: {message: "Invalid login credentials"}}; S.session = {uid: u.id, aal: "aal1"}; persist(); listeners.forEach(f => f("SIGNED_IN")); return {data: {}, error: null}; },
    signOut: async options => { S.lastScope = options?.scope || "global"; S.session = null; persist(); return {error: null}; },
    resetPasswordForEmail: async () => ({error: null}), updateUser: async () => ({error: null}),
    onAuthStateChange: f => { listeners.push(f); return {data: {subscription: {unsubscribe(){}}}}; },
    mfa: {
      getAuthenticatorAssuranceLevel: async () => ({data: {currentLevel: S.session ? S.session.aal : null, nextLevel: S.session && (S.factors[S.session.uid] || []).some(f => f.status === "verified") ? "aal2" : "aal1"}}),
      listFactors: async () => { const f = S.factors[S.session.uid] || []; return {data: {all: f, totp: f.filter(x => x.status === "verified")}}; },
      enroll: async () => { const f = {id: "f" + (S.seq++), status: "unverified"}; (S.factors[S.session.uid] = S.factors[S.session.uid] || []).push(f); persist();
        return {data: {id: f.id, totp: {qr_code: "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'/>", secret: "JBSWY3DPEHPK3PXP"}}}; },
      unenroll: async ({factorId}) => { S.factors[S.session.uid] = (S.factors[S.session.uid] || []).filter(f => f.id !== factorId); persist(); return {}; },
      challengeAndVerify: async ({factorId, code}) => { if (code !== "123456") return {error: {message: "Invalid TOTP code"}}; const f = (S.factors[S.session.uid] || []).find(x => x.id === factorId); f.status = "verified"; S.session.aal = "aal2"; persist(); return {data: {}, error: null}; },
    }}};
window.supabase = {createClient: () => client};
})();
