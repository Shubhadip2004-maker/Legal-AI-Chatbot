(function () {
  "use strict";
  var log = document.getElementById("log"), q = document.getElementById("q"), sendBtn = document.getElementById("send");
  var busy = false, CATS = [];

  function sessionId() {
    var id = null;
    try { id = localStorage.getItem("sla_sid"); } catch (e) {}
    if (!id) {
      id = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : "s" + Date.now() + Math.random().toString(36).slice(2, 10);
      try { localStorage.setItem("sla_sid", id); } catch (e) {}
    }
    return id;
  }
  var SID = sessionId();

  function api(path, body) {
    var ctl = new AbortController(), timer = setTimeout(function () { ctl.abort(); }, 12000);
    var opts = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: ctl.signal } : { signal: ctl.signal };
    return fetch(path, opts).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || "Request failed."); return j; });
    }).catch(function (e) {
      throw new Error(e.name === "AbortError" || e instanceof TypeError ? "Can’t reach the server. Check that it is running and try again." : e.message);
    }).finally(function () { clearTimeout(timer); });
  }

  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function list(tag, items) { var l = el(tag); items.forEach(function (i) { l.appendChild(el("li", null, i)); }); return l; }
  function scroll() { log.scrollTop = log.scrollHeight; }
  function row(side, bubble) { var r = el("div", "row " + side); r.appendChild(bubble); log.appendChild(r); scroll(); return r; }
  function bubble(wide) { return el("div", "bubble" + (wide ? " wide" : "")); }
  function chips(items, onclick) {
    var w = el("div", "chips");
    items.forEach(function (i) { var b = el("button", "chip", i.label); b.type = "button"; b.addEventListener("click", function () { onclick(i); }); w.appendChild(b); });
    return w;
  }
  function userMsg(t) { var b = bubble(); b.textContent = t; row("me", b); }
  function botText(t, extra) { var b = bubble(); b.textContent = t; if (extra) b.appendChild(extra); row("bot", b); }
  function catChips() { return chips(CATS.map(function (c) { return { label: c.name, q: c.example }; }), function (i) { ask(i.q); }); }

  function alertBox() { var a = el("div", "alert"); a.appendChild(el("strong", null, "If you are in immediate danger, call 112.")); return a; }

  function renderAnswer(p) {
    var t = p.topic, b = bubble(true), a = el("div", "ans");
    if (p.alert) b.appendChild(alertBox());
    a.appendChild(el("h2", null, t.title)); a.appendChild(el("span", "tag", t.cat));
    var m = el("div", "meter", "Match confidence "), bar = el("i"), fill = el("b");
    fill.style.width = p.confidence + "%"; bar.appendChild(fill); m.appendChild(bar); m.appendChild(document.createTextNode(" " + p.confidence + "%")); a.appendChild(m);
    a.appendChild(el("p", null, t.summary));
    a.appendChild(el("h3", null, "What to know")); a.appendChild(list("ul", t.know));
    a.appendChild(el("h3", null, "What you can do")); a.appendChild(list("ol", t.steps));
    var h = el("div", "help"); h.appendChild(el("h3", null, "Who can help")); h.appendChild(list("ul", t.help)); a.appendChild(h);
    if (p.alternative) {
      var alt = chips([{ label: p.alternative.title, id: p.alternative.id }], function (i) { pickTopic(i.id); });
      alt.insertBefore(el("span", null, "You may also mean:"), alt.firstChild); alt.firstChild.style.cssText = "font-size:13.5px;color:var(--muted);align-self:center";
      a.appendChild(alt);
    }
    a.appendChild(el("div", "next", "Ask next:"));
    var nx = chips([{ label: "Documents needed", f: "docs", q: "What documents do I need?" }, { label: "How long", f: "time", q: "How long will it take?" },
                    { label: "Cost", f: "cost", q: "Is it free or what will it cost?" }, { label: "Copy answer", copy: 1 }],
      function (i) { if (i.copy) { copy(a.innerText.split("Ask next:")[0]); } else ask(i.q, i.f); });
    nx.style.marginTop = "6px"; a.appendChild(nx); a.appendChild(feedback(p.message_id));
    b.appendChild(a); row("bot", b);
  }
  function feedback(id) {
    var f = el("div", "fb", "Was this helpful? ");
    [["Yes", true], ["No", false]].forEach(function (x) {
      var btn = el("button", null, x[0]); btn.type = "button";
      btn.addEventListener("click", function () {
        api("/api/feedback", { message_id: id, helpful: x[1] }).catch(function () {});
        f.textContent = x[1] ? "Thanks, glad it helped." : "Thanks for the feedback. Try adding more detail, or pick a topic.";
      }); f.appendChild(btn);
    });
    return f;
  }
  function render(p) {
    if (p.type === "answer") return renderAnswer(p);
    if (p.type === "followup") { var b = bubble(true), a = el("div", "ans"), h = el("h3", null, p.title); h.style.marginTop = "0"; a.appendChild(h); a.appendChild(el("p", null, p.text)); b.appendChild(a); return row("bot", b); }
    if (p.type === "unsure") { var w = bubble(); if (p.alert) w.appendChild(alertBox()); w.appendChild(document.createTextNode("I’m not sure I understood. Could you add a few more details, such as who is involved and what happened? Or pick a topic:")); w.appendChild(catChips()); return row("bot", w); }
    if (p.type === "safety") { var s = bubble(), al = el("div", "alert", p.text); s.appendChild(al); return row("bot", s); }
    if (p.type === "greeting") return botText(p.text, catChips());
    botText(p.text);
  }
  function copy(t) {
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).catch(function () {});
  }

  function typing() { var b = bubble(), d = el("span", "dots"); d.setAttribute("aria-label", "Typing"); d.innerHTML = "<span></span><span></span><span></span>"; b.appendChild(d); return row("bot", b); }
  function run(promise) {
    busy = true; sendBtn.disabled = true; var t = typing();
    return promise.then(function (p) { t.remove(); render(p); })
      .catch(function (e) { t.remove(); botText(e.message); })
      .finally(function () { busy = false; sendBtn.disabled = false; q.focus(); });
  }
  function ask(text, followup) {
    text = text.trim(); if (!text || busy) return;
    userMsg(text); q.value = ""; grow();
    run(api("/api/chat", { session_id: SID, message: text, followup: followup || null }));
  }
  function pickTopic(id) { if (busy) return; run(api("/api/topic", { session_id: SID, topic_id: id })); }
  function grow() { q.style.height = "auto"; q.style.height = Math.min(q.scrollHeight, 120) + "px"; }

  function welcome() {
    var b = bubble(); var s = el("strong", null, "Hello, I’m your legal information assistant."); b.appendChild(s); b.appendChild(el("br"));
    b.appendChild(document.createTextNode("Ask me about rent, shopping, family, work, police or property matters. I’ll explain your rights and the next steps in simple words. Tap a topic to try it, or type your own question."));
    b.appendChild(catChips()); row("bot", b);
  }
  function modelInfo() {
    api("/api/metrics").then(function (m) {
      var b = bubble(true), a = el("div", "ans"); a.appendChild(el("h3", null, "About the model")); a.style.marginTop = "0";
      a.appendChild(el("p", null, "Trained on " + m.n_train + " questions and tested on " + m.n_test + " unseen questions."));
      var u = el("ul"); m.models.forEach(function (x) { u.appendChild(el("li", null, x.model + ": accuracy " + x.accuracy + "%, macro F1 " + x.macro_f1 + "%")); });
      a.appendChild(u); a.appendChild(el("p", null, "The chatbot answers when its confidence is at least " + Math.round(m.threshold * 100) + "%, which happened for " + m.answered_pct + "% of test questions."));
      b.appendChild(a); row("bot", b);
    }).catch(function (e) { botText(e.message); });
  }

  sendBtn.addEventListener("click", function () { ask(q.value); });
  q.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(q.value); } });
  q.addEventListener("input", grow);
  document.getElementById("info").addEventListener("click", modelInfo);
  document.getElementById("reset").addEventListener("click", function () {
    SID = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : "s" + Date.now() + Math.random().toString(36).slice(2, 10);
    try { localStorage.setItem("sla_sid", SID); } catch (e) {}
    log.innerHTML = ""; welcome(); q.focus();
  });

  api("/api/topics").then(function (c) { CATS = c; }).catch(function () {
    CATS = [{ name: "Tenancy", example: "My landlord is not returning my deposit" }, { name: "Consumer", example: "The shop won’t refund a defective phone" },
            { name: "Family", example: "What are the steps to get a divorce?" }, { name: "Employment", example: "My employer hasn’t paid my salary for two months" },
            { name: "Criminal", example: "How do I file an FIR at the police station?" }, { name: "Property", example: "How can I check if a land title is clear?" }];
  }).then(function () { return api("/api/history?session_id=" + encodeURIComponent(SID)); }).then(function (h) {
    if (!h.length) return welcome();
    h.forEach(function (m) { if (m.role === "user") userMsg(m.text); else if (m.payload) render(m.payload); else botText(m.text); });
  }).catch(function () { welcome(); });
})();
