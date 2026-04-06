/* ================================================================
   GATE LMS — Frontend JavaScript
   Auth, API calls, UI helpers, page logic
================================================================ */

// ── Auth helpers ─────────────────────────────────────────────────
const Auth = {
  getToken()   { return localStorage.getItem("access_token"); },
  getRefresh() { return localStorage.getItem("refresh_token"); },
  getUser()    { try { return JSON.parse(localStorage.getItem("user") || "null"); } catch { return null; } },
  getRole()    { const u = this.getUser(); return u ? u.role : null; },

  save(data) {
    localStorage.setItem("access_token",  data.access_token);
    localStorage.setItem("refresh_token", data.refresh_token);
    localStorage.setItem("user", JSON.stringify(data.user));
  },

  clear() {
    ["access_token","refresh_token","user"].forEach(k => localStorage.removeItem(k));
  },

  isLoggedIn() { return !!this.getToken(); },

  requireAuth(redirectTo="/login") {
    if (!this.isLoggedIn()) { window.location.href = redirectTo; return false; }
    return true;
  },

  requireRole(allowed, redirectTo="/dashboard") {
    const role = this.getRole();
    if (!allowed.includes(role)) { window.location.href = redirectTo; return false; }
    return true;
  },
};

// ── API client ───────────────────────────────────────────────────
const API = {
  base: "/api",

  async request(method, path, body, skipAuth=false) {
    const headers = { "Content-Type": "application/json" };
    if (!skipAuth) {
      const tok = Auth.getToken();
      if (tok) headers["Authorization"] = `Bearer ${tok}`;
    }
    const opts = { method, headers };
    if (body && method !== "GET") opts.body = JSON.stringify(body);

    let res = await fetch(this.base + path, opts);

    // Auto-refresh token on 401
    if (res.status === 401 && Auth.getRefresh()) {
      const rr = await fetch(this.base + "/auth/refresh", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({ refresh_token: Auth.getRefresh() })
      });
      if (rr.ok) {
        const rd = await rr.json();
        const user = Auth.getUser();
        Auth.save({ ...rd, user });
        headers["Authorization"] = `Bearer ${rd.access_token}`;
        res = await fetch(this.base + path, { ...opts, headers });
      } else {
        Auth.clear(); window.location.href = "/login"; return;
      }
    }

    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw { status: res.status, message: data.error || "Request failed", data };
    return data;
  },

  get(path)         { return this.request("GET",    path); },
  post(path, body)  { return this.request("POST",   path, body); },
  patch(path, body) { return this.request("PATCH",  path, body); },
  delete(path)      { return this.request("DELETE", path); },

  // Auth
  signup(d)         { return this.request("POST", "/auth/signup",  d, true); },
  login(d)          { return this.request("POST", "/auth/login",   d, true); },
  me()              { return this.get("/auth/me"); },

  // Content
  subjects()                        { return this.get("/content/subjects"); },
  chapters(sid)                     { return this.get(`/content/subjects/${sid}/chapters`); },
  subchapters(sid,cid)              { return this.get(`/content/subjects/${sid}/chapters/${cid}/subchapters`); },
  topics(sid,cid,sub)               { return this.get(`/content/subjects/${sid}/chapters/${cid}/subchapters/${sub}/topics`); },
  topic(sid,cid,sub,tid)            { return this.get(`/content/subjects/${sid}/chapters/${cid}/subchapters/${sub}/topics/${tid}`); },

  createChapter(sid,d)              { return this.post(`/content/subjects/${sid}/chapters`, d); },
  createSubchapter(sid,cid,d)       { return this.post(`/content/subjects/${sid}/chapters/${cid}/subchapters`, d); },
  createTopic(sid,cid,sub,d)        { return this.post(`/content/subjects/${sid}/chapters/${cid}/subchapters/${sub}/topics`, d); },
  updateTopic(sid,cid,sub,tid,d)    { return this.patch(`/content/subjects/${sid}/chapters/${cid}/subchapters/${sub}/topics/${tid}`, d); },
  uploadUrl(d)                      { return this.post("/content/upload-url", d); },

  // Tests
  getTest(id)                { return this.get(`/tests/${id}`); },
  getQuestions(id)           { return this.get(`/tests/${id}/questions`); },
  startAttempt(id)           { return this.post(`/tests/${id}/start`, {}); },
  submitAttempt(tid,aid,ans) { return this.post(`/tests/${tid}/attempts/${aid}/submit`, { answers: ans }); },
  getResults(tid,aid)        { return this.get(`/tests/${tid}/attempts/${aid}/results`); },
  myAttempts()               { return this.get("/tests/my-attempts"); },

  createTest(d)              { return this.post("/tests/", d); },
  addQuestion(tid,d)         { return this.post(`/tests/${tid}/questions`, d); },
  updateTest(tid,d)          { return this.patch(`/tests/${tid}`, d); },
  deleteTest(tid)            { return this.delete(`/tests/${tid}`); },

  // Features
  getBookmarks()             { return this.get("/features/bookmarks"); },
  removeBookmark(id)         { return this.delete(`/features/bookmarks/${id}`); },
  getNote(tid)               { return this.get(`/features/notes/${tid}`); },
  getStreak()                { return this.get("/features/streak"); },
  getLeaderboard()           { return this.get("/features/leaderboard"); },
  getNotifications()         { return this.get("/features/notifications"); },
  getExamDate()              { return this.get("/features/exam-date"); },
  getLiveClasses()           { return this.get("/features/live-classes"); },
  getCertificates()          { return this.get("/features/certificates"); },
  getVideoProgress(tid)      { return this.get(`/features/video-progress/${tid}`); },

  // Admin
  adminStudents()            { return this.get("/admin/students"); },
  adminSMEs()                { return this.get("/admin/sme"); },
  adminResults()             { return this.get("/admin/results"); },
  adminAnalytics()           { return this.get("/admin/analytics"); },
  createSME(d)               { return this.post("/admin/sme", d); },
  createAdmin(d)             { return this.post("/admin/admins", d); },

  // Payment
  createOrder(plan)          { return this.post("/payment/create-order", { plan }); },
  verifyPayment(d)           { return this.post("/payment/verify", d); },
};

// ── Toast ─────────────────────────────────────────────────────────
function toast(msg, type="info", duration=3500) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = msg;
  el.className = `toast ${type} show`;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.remove("show"), duration);
}

// ── Loading state ─────────────────────────────────────────────────
function setLoading(btn, loading) {
  if (!btn) return;
  if (loading) {
    btn._orig = btn.innerHTML;
    btn.innerHTML = '<span class="spinner"></span>';
    btn.disabled = true;
  } else {
    btn.innerHTML = btn._orig || btn.innerHTML;
    btn.disabled = false;
  }
}

// ── Logout ────────────────────────────────────────────────────────
async function logout() {
  try { await API.post("/auth/logout", {}); } catch {}
  Auth.clear();
  window.location.href = "/login";
}

// ── Nav username display ──────────────────────────────────────────
function initNavUser() {
  const el = document.getElementById("nav-user-name");
  if (!el) return;
  const user = Auth.getUser();
  if (user) el.textContent = user.name;
}

// ── Active sidebar link ───────────────────────────────────────────
function initSidebar() {
  const path = window.location.pathname;
  document.querySelectorAll(".sidebar-item").forEach(item => {
    const href = item.getAttribute("href") || item.dataset.href;
    if (href && path === href) item.classList.add("active");
  });
}

// ── Counter animation ─────────────────────────────────────────────
function animateCounters() {
  document.querySelectorAll("[data-count]").forEach(el => {
    const target = parseInt(el.dataset.count);
    const suffix = el.dataset.suffix || "";
    let current  = 0;
    const step   = target / 60;
    const timer  = setInterval(() => {
      current = Math.min(current + step, target);
      el.textContent = Math.floor(current) + suffix;
      if (current >= target) { el.textContent = target + suffix; clearInterval(timer); }
    }, 16);
  });
}

// ── Progress bar animation ────────────────────────────────────────
function animateProgressBars() {
  document.querySelectorAll(".progress-fill[data-width]").forEach(el => {
    setTimeout(() => { el.style.width = el.dataset.width + "%"; }, 100);
  });
}

// ── Timer ─────────────────────────────────────────────────────────
let _timerInterval = null;
function startTimer(seconds, onTick, onEnd) {
  let left = seconds;
  onTick(left);
  _timerInterval = setInterval(() => {
    left--;
    onTick(left);
    if (left <= 0) { clearInterval(_timerInterval); onEnd && onEnd(); }
  }, 1000);
}
function stopTimer() { clearInterval(_timerInterval); }
function fmtTime(s) {
  const m = Math.floor(s / 60); const sec = s % 60;
  return `${String(m).padStart(2,"0")}:${String(sec).padStart(2,"0")}`;
}

// ── Local storage helpers ─────────────────────────────────────────
const Store = {
  get(k, def=null)  { try { return JSON.parse(localStorage.getItem(k)) ?? def; } catch { return def; } },
  set(k, v)         { localStorage.setItem(k, JSON.stringify(v)); },
  del(k)            { localStorage.removeItem(k); },
};

// ── DOM helpers ───────────────────────────────────────────────────
const $ = id => document.getElementById(id);
function el(tag, attrs={}, children=[]) {
  const e = document.createElement(tag);
  Object.entries(attrs).forEach(([k,v]) => {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e[k] = v;
    else e.setAttribute(k, v);
  });
  children.forEach(c => e.append(typeof c === "string" ? c : c));
  return e;
}
function html(el, markup) { el.innerHTML = markup; }
function show(el) { el && el.classList.remove("hidden"); }
function hide(el) { el && el.classList.add("hidden"); }

// ── Init on every page ────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  initNavUser();
  initSidebar();
  animateProgressBars();
});