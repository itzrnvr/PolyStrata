// serve/web/chat.js - the Chat tab: same-origin POST /v1/chat/completions, streaming (SSE) with the full
// conversation sent each turn. No framework and no network beyond this server. Uses the page's api-key setting
// (app.js's `apiKey`/`headers`), the UI kit's chat bubbles/composer/collapsible, and i18n.js.
"use strict";
(function () {
  const byId = (id) => document.getElementById(id);
  const log = byId("chat-log");
  const form = byId("chat-form");
  if (!log || !form) return;

  const empty = byId("chat-empty");
  const input = byId("chat-input");
  const sendBtn = byId("chat-send");
  const stopBtn = byId("chat-stop");
  const newBtn = byId("chat-new");
  const maxEl = byId("chat-max");
  const tempEl = byId("chat-temp");
  const unlimitedEl = byId("chat-unlimited");
  const statusEl = byId("chat-status");

  const state = {history: [], busy: false, controller: null, stopped: false};

  // settings: kept in this browser, like the API key and language
  const savedMax = Number(store.get("chat.max", 1024));
  const savedTemp = Number(store.get("chat.temp", 0));
  maxEl.value = String(Number.isFinite(savedMax) && savedMax >= 64 ? Math.min(savedMax, 32768) : 1024);
  tempEl.value = String(Number.isFinite(savedTemp) && savedTemp >= 0 ? Math.min(savedTemp, 2) : 0);
  function setUnlimited(on) {
    unlimitedEl.checked = !!on;
    maxEl.disabled = !!on;
  }
  setUnlimited(true);                                  // the page loads and every new chat starts Unlimited
  unlimitedEl.addEventListener("change", () => {
    setUnlimited(unlimitedEl.checked);
    maxEl.focus();
  });
  maxEl.addEventListener("change", () => {
    const n = Math.max(64, Math.min(32768, Math.round(Number(maxEl.value) || 1024)));
    maxEl.value = String(n);
    store.set("chat.max", n);
  });
  tempEl.addEventListener("change", () => {
    const n = Math.max(0, Math.min(2, Number(tempEl.value) || 0));
    tempEl.value = String(n);
    store.set("chat.temp", n);
  });

  function setStatus(text) {
    statusEl.textContent = text || "";
  }

  function nearBottom() {
    return log.scrollHeight - log.scrollTop - log.clientHeight < 100;
  }

  function scrollDown(force) {
    if (force || nearBottom()) log.scrollTop = log.scrollHeight;
  }

  function updateEmpty() {
    if (empty) empty.hidden = !!log.querySelector(".st-msg, .msg-error");
  }

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function icon(name, cls) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", cls || "st-icon st-icon--sm");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", "web/sprite.svg#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  function addUser(text) {
    const root = el("div", "st-msg st-msg--user");
    const meta = el("div", "st-msg__meta", tr("chat.you", "You"));
    const bubble = el("div", "st-bubble", text);
    root.append(meta, bubble);
    log.appendChild(root);
    if (empty) empty.hidden = true;
    scrollDown(true);
    return root;
  }

  function addAssistant() {
    const root = el("div", "st-msg st-msg--assistant");
    const meta = el("div", "st-msg__meta", tr("chat.assistant", "Assistant"));
    const details = el("details", "st-collapse chat-thinking");
    details.hidden = true;
    const summary = el("summary");
    summary.append(icon("thinking"), el("span", "", tr("chat.thinking", "Thinking")));
    const body = el("div", "st-collapse__body");
    details.append(summary, body);
    const bubble = el("div", "st-bubble");
    const typing = el("span", "chat-typing");
    typing.setAttribute("aria-label", tr("chat.waiting", "Thinking…"));
    typing.append(el("span"), el("span"), el("span"));
    bubble.appendChild(typing);
    const note = el("div", "chat-note muted small");
    note.hidden = true;
    root.append(meta, details, bubble, note);
    log.appendChild(root);
    if (empty) empty.hidden = true;
    scrollDown(true);
    return {root, meta, details, body, bubble, typing, note, answer: "", reasoning: "", saw: false};
  }

  function paint(assistant) {
    if (assistant.reasoning) {
      assistant.details.hidden = false;
      assistant.body.textContent = assistant.reasoning;
    }
    if (assistant.answer) {
      if (assistant.typing.parentNode) assistant.typing.remove();
      assistant.bubble.textContent = assistant.answer;
    }
    scrollDown(false);
  }

  function finishAssistant(assistant, seconds) {
    if (assistant.typing.parentNode) assistant.typing.remove();
    if (!assistant.answer) {
      assistant.bubble.textContent = tr("chat.emptyAnswer", "(No answer text)");
      if (assistant.reasoning) {
        assistant.note.textContent = tr("chat.reasoningOnly",
          "The token budget was used by the model's reasoning before a final answer. Raise Max tokens.");
        assistant.note.hidden = false;
      }
    }
    if (seconds != null) assistant.meta.textContent =
      tr("chat.assistant", "Assistant") + " · " + seconds.toFixed(1) + "s";
  }

  function showError(message) {
    const box = el("div", "msg-error", message);
    box.setAttribute("role", "alert");
    log.appendChild(box);
    if (empty) empty.hidden = true;
    scrollDown(true);
  }

  function removeNode(node) {
    if (node && node.parentNode) node.parentNode.removeChild(node);
  }

  function setBusy(busy) {
    state.busy = busy;
    sendBtn.disabled = busy;
    stopBtn.hidden = !busy;
    if (!busy) setStatus("");
    updateEmpty();
  }

  function errorText(e) {
    const msg = e && e.message ? String(e.message) : String(e || "");
    return msg || tr("chat.error", "The request failed");
  }

  // Read an SSE body. Returns the assistant's final content/reasoning, and updates its bubble as chunks arrive.
  async function readStream(res, assistant) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let done = false;
    const handle = (block) => {
      for (const line of block.split("\n")) {
        if (!line.startsWith("data:")) continue;                 // comments/keep-alives start with ':'
        const data = line.slice(5).trim();
        if (!data) continue;
        if (data === "[DONE]") { done = true; return; }
        let obj;
        try { obj = JSON.parse(data); } catch (e) { continue; }
        if (obj.error) throw new Error((obj.error && obj.error.message) || "stream error");
        const choice = (obj.choices && obj.choices[0]) || {};
        const delta = choice.delta || choice.message || {};
        if (typeof delta.reasoning_content === "string" && delta.reasoning_content) {
          assistant.reasoning += delta.reasoning_content;
          assistant.saw = true;
          paint(assistant);
        }
        if (typeof delta.content === "string" && delta.content) {
          assistant.answer += delta.content;
          assistant.saw = true;
          paint(assistant);
        }
      }
    };
    while (!done) {
      const next = await reader.read();
      if (next.done) break;
      buffer += decoder.decode(next.value, {stream: true}).replace(/\r\n/g, "\n");
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        handle(block);
        if (done) break;
      }
    }
    buffer += decoder.decode();
    if (!done && buffer.trim()) handle(buffer.replace(/\r\n/g, "\n"));
    return assistant;
  }

  async function readJson(res, assistant) {
    const j = await res.json();
    const msg = (((j.choices || [])[0] || {}).message) || {};
    if (typeof msg.reasoning_content === "string") assistant.reasoning = msg.reasoning_content;
    if (typeof msg.content === "string") assistant.answer = msg.content;
    assistant.saw = !!(assistant.reasoning || assistant.answer);
    paint(assistant);
    return assistant;
  }

  async function request(outgoing, assistant) {
    const headersObj = headers(true);
    headersObj.Accept = "text/event-stream";
    const maxTokens = Math.max(64, Math.min(32768, Math.round(Number(maxEl.value) || 1024)));
    const temperature = Math.max(0, Math.min(2, Number(tempEl.value) || 0));
    const body = {
      model: "x",
      messages: outgoing,
      temperature,
      stream: true,
    };
    if (!unlimitedEl.checked) body.max_tokens = maxTokens;   // Unlimited omits the cap: the server uses the context's room
    const res = await fetch("v1/chat/completions", {
      method: "POST",
      headers: headersObj,
      signal: state.controller.signal,
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let message = "HTTP " + res.status;
      try {
        const j = await res.json();
        message = ((j.error || {}).message) || message;
      } catch (e) {
        try { message = (await res.text()) || message; } catch (e2) { /* keep the status */ }
      }
      throw new Error(message);
    }
    const type = (res.headers.get("content-type") || "").toLowerCase();
    if (!res.body || type.indexOf("application/json") >= 0) return readJson(res, assistant);
    return readStream(res, assistant);
  }

  async function send() {
    const text = input.value.trim();
    if (!text || state.busy) return;
    if (!apiKey) {
      showError(tr("chat.keyNeeded", "This server needs an API key: add it under About > Settings."));
      return;
    }
    const outgoing = state.history.concat([{role: "user", content: text}]);
    const userNode = addUser(text);
    const assistant = addAssistant();
    const started = performance.now();
    state.controller = new AbortController();
    state.stopped = false;
    setBusy(true);
    setStatus(tr("chat.sending", "Sending…"));
    input.value = "";
    input.style.height = "auto";
    try {
      await request(outgoing, assistant);
      state.history = outgoing;
      if (assistant.answer) state.history = state.history.concat([{role: "assistant", content: assistant.answer}]);
      finishAssistant(assistant, (performance.now() - started) / 1000);
    } catch (e) {
      const aborted = e && (e.name === "AbortError" || state.stopped);
      if (aborted) {
        state.history = outgoing;
        if (assistant.answer) state.history = state.history.concat([{role: "assistant", content: assistant.answer}]);
        finishAssistant(assistant, (performance.now() - started) / 1000);
        assistant.note.textContent = tr("chat.stopped", "Stopped");
        assistant.note.hidden = false;
      } else if (!assistant.saw) {
        removeNode(assistant.root);
        removeNode(userNode);
        if (!input.value) input.value = text;
        showError(errorText(e));
      } else {
        state.history = outgoing;
        if (assistant.answer) state.history = state.history.concat([{role: "assistant", content: assistant.answer}]);
        finishAssistant(assistant, (performance.now() - started) / 1000);
        showError(errorText(e));
      }
    } finally {
      state.controller = null;
      setBusy(false);
      updateEmpty();
      input.focus();
      scrollDown(false);
    }
  }

  function newChat() {
    if (state.busy && state.controller) {
      state.stopped = true;
      state.controller.abort();
    }
    if (log.querySelector(".st-msg") && !confirm(tr("chat.newConfirm", "Clear this conversation?"))) return;
    state.history = [];
    for (const n of Array.from(log.querySelectorAll(".st-msg, .msg-error"))) n.remove();
    if (empty) empty.hidden = false;
    setStatus("");
    setUnlimited(true);                                  // a new chat starts Unlimited again
    input.value = "";
    input.style.height = "auto";
    input.focus();
  }

  function grow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 200) + "px";
  }

  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    send();
  });
  input.addEventListener("input", grow);
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
      ev.preventDefault();
      form.requestSubmit();
    }
  });
  stopBtn.addEventListener("click", () => {
    state.stopped = true;
    if (state.controller) state.controller.abort();
  });
  newBtn.addEventListener("click", newChat);

  function activate() {
    grow();
    input.focus();
    scrollDown(true);
  }

  window.StrataChat = {activate};
  updateEmpty();
  if (byId("tab-btn-chat") && byId("tab-btn-chat").getAttribute("aria-selected") === "true") activate();
})();
