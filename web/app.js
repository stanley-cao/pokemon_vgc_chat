"use strict";

const $ = (id) => document.getElementById(id);
const messagesEl = $("messages");
const inputEl = $("input");
const sendEl = $("send");
const teamPanel = $("team-panel");
const teamEl = $("team");
const teamToggle = $("team-toggle");

const STORE_KEY = "vgc-coach-v1";
const TYPE_COLORS = {
  Normal: "#8a8a6e", Fire: "#d9642a", Water: "#4a7fd6", Electric: "#c9a400", Grass: "#5a9e3f",
  Ice: "#4fa9a7", Fighting: "#a8322b", Poison: "#8e3f93", Ground: "#b08f3f", Flying: "#7c6ed0",
  Psychic: "#d94a79", Bug: "#8a9a1c", Rock: "#9a8530", Ghost: "#5d4a80", Dragon: "#5a2fd6",
  Dark: "#5a4a40", Steel: "#7f7f99", Fairy: "#c9709a",
};
const STAT_LABELS = { hp: "HP", atk: "Atk", def: "Def", spa: "SpA", spd: "SpD", spe: "Spe" };

let history = [];   // [{role, content}] — text only; this is what the server receives
let team = null;    // last validated team
let busy = false;

// ── Persistence (best effort) ────────────────────────────────────────────────
function save() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify({ history, team })); } catch { /* ignore */ }
}
function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    if (saved && Array.isArray(saved.history)) {
      history = saved.history;
      team = saved.team || null;
    }
  } catch { /* ignore */ }
}

// ── Rendering ────────────────────────────────────────────────────────────────
function renderMarkdown(text) {
  if (window.marked && window.DOMPurify) {
    return DOMPurify.sanitize(marked.parse(text, { breaks: true }));
  }
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML.replace(/\n/g, "<br>");
}

function addMessage(role, text) {
  $("welcome")?.remove();
  const row = document.createElement("div");
  row.className = `msg ${role}`;
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  if (role === "user") bubble.textContent = text;
  else bubble.innerHTML = renderMarkdown(text);
  row.appendChild(bubble);
  messagesEl.appendChild(row);
  return bubble;
}

function nearBottom() {
  return messagesEl.scrollHeight - messagesEl.scrollTop - messagesEl.clientHeight < 120;
}
function scrollDown(force) {
  if (force || nearBottom()) messagesEl.scrollTop = messagesEl.scrollHeight;
}

function spriteUrl(name) {
  const flat = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, "");
  const noForm = ["Kommo-o", "Porygon-Z", "Mr. Rime"];
  const i = name.indexOf("-");
  const id = i < 0 || noForm.includes(name) ? flat(name) : `${flat(name.slice(0, i))}-${flat(name.slice(i))}`;
  return `https://play.pokemonshowdown.com/sprites/gen5/${id}.png`;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function typeBadges(types) {
  const wrap = el("div", "types");
  for (const t of types) {
    const badge = el("span", "type", t);
    badge.style.background = TYPE_COLORS[t] || "#777";
    wrap.appendChild(badge);
  }
  return wrap;
}

function pointsText(points) {
  const parts = Object.entries(STAT_LABELS)
    .filter(([key]) => points[key] > 0)
    .map(([key, label]) => `${points[key]} ${label}`);
  return parts.join(" / ") || "none";
}

function renderTeam() {
  teamEl.replaceChildren();
  const has = Array.isArray(team) && team.length > 0;
  teamPanel.hidden = !has;
  teamToggle.hidden = !has;
  if (!has) return;
  teamToggle.textContent = `Team (${team.length})`;

  for (const mon of team) {
    const card = el("article", "card");

    const top = el("div", "card-top");
    const img = el("img");
    img.alt = "";
    img.loading = "lazy";
    img.src = spriteUrl(mon.species);
    img.onerror = () => img.remove();
    const title = el("div", "card-title");
    title.append(el("strong", "", mon.species), el("span", "", `@ ${mon.item || "no item"}`), typeBadges(mon.types));
    top.append(img, title);
    card.appendChild(top);

    if (mon.role) card.appendChild(el("p", "role", mon.role));

    const info = el("p", "kv");
    info.append(el("b", "", "Ability "), mon.ability, " · ", el("b", "", "Nature "), mon.nature);
    card.appendChild(info);
    const pts = el("p", "kv");
    pts.append(el("b", "", "Stat Points "), pointsText(mon.stat_points));
    card.appendChild(pts);

    const moves = el("ul", "moves");
    for (const mv of mon.moves) moves.appendChild(el("li", "", mv));
    card.appendChild(moves);

    const stats = el("div", "statline");
    for (const [key, label] of Object.entries(STAT_LABELS)) {
      const cell = el("div", mon.stat_points[key] > 0 ? "invested" : "");
      cell.append(el("b", "", String(mon.stats[key])), label);
      stats.appendChild(cell);
    }
    card.appendChild(stats);

    if (mon.mega) {
      const s = mon.mega.stats;
      card.appendChild(el("div", "mega",
        `Mega: ${mon.mega.types.join("/")} · ${mon.mega.ability} · ` +
        `${s.hp}/${s.atk}/${s.def}/${s.spa}/${s.spd}/${s.spe}`));
    }
    teamEl.appendChild(card);
  }
}

function exportText() {
  return team.map((mon) => [
    `${mon.species} @ ${mon.item}`,
    `Ability: ${mon.ability}`,
    "Level: 50",
    `EVs: ${pointsText(mon.stat_points)}`,   // Showdown's Champions formats read Stat Points from this line
    `${mon.nature} Nature`,
    ...mon.moves.map((mv) => `- ${mv}`),
  ].join("\n")).join("\n\n");
}

// ── Chat ─────────────────────────────────────────────────────────────────────
function setBusy(value) {
  busy = value;
  sendEl.disabled = value;
}

async function send(text) {
  text = text.trim();
  if (!text || busy) return;
  setBusy(true);
  inputEl.value = "";
  autosize();

  addMessage("user", text);
  history.push({ role: "user", content: text });
  save();

  const bubble = addMessage("assistant", "");
  const status = el("div", "status", "Thinking…");
  bubble.parentElement.style.flexDirection = "column";
  bubble.after(status);
  scrollDown(true);

  let reply = "";
  let pending = false;
  const paint = () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      bubble.innerHTML = renderMarkdown(reply);
      scrollDown(false);
    });
  };
  const fail = (message) => {
    status.className = "error";
    status.textContent = message;
  };

  const handle = (event) => {
    if (event.type === "text") {
      reply += event.text;
      status.textContent = "Writing…";
      paint();
    } else if (event.type === "tool") {
      status.textContent = `${event.label}…`;
      // Separate text written before and after a tool call.
      if (reply && !reply.endsWith("\n\n")) reply += "\n\n";
    } else if (event.type === "reset") {
      reply = "";   // the backend is redoing its answer (e.g. the team failed the legality check)
      paint();
      status.textContent = `${event.label}…`;
    } else if (event.type === "status") {
      status.textContent = `${event.label}…`;
    } else if (event.type === "team") {
      team = event.team;
      renderTeam();
    } else if (event.type === "error") {
      fail(event.message);
    } else if (event.type === "done") {
      status.remove();
    }
  };

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: history }),
    });
    if (!resp.ok || !resp.body) {
      const detail = await resp.json().then((j) => j.detail, () => null);
      throw new Error(typeof detail === "string" ? detail : "Something went wrong. Please try again.");
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const line = buffer.slice(0, cut);
        buffer = buffer.slice(cut + 2);
        if (line.startsWith("data: ")) handle(JSON.parse(line.slice(6)));
      }
    }
    if (status.isConnected && status.className === "status") fail("The connection dropped before the reply finished.");
  } catch (err) {
    fail(err.message || "Something went wrong. Please try again.");
  }

  reply = reply.trim();
  if (reply) {
    bubble.innerHTML = renderMarkdown(reply);
    history.push({ role: "assistant", content: reply });
  } else {
    bubble.remove();
    history.pop();          // drop the unanswered question so the next request stays well-formed
    inputEl.value = text;   // and give it back to the user to retry
    autosize();
  }
  save();
  setBusy(false);
  inputEl.focus();
}

function autosize() {
  inputEl.style.height = "auto";
  inputEl.style.height = `${Math.min(inputEl.scrollHeight, 180)}px`;
}

// ── Wiring ───────────────────────────────────────────────────────────────────
$("composer").addEventListener("submit", (e) => { e.preventDefault(); send(inputEl.value); });
inputEl.addEventListener("input", autosize);
inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(inputEl.value); }
});
$("starters").addEventListener("click", (e) => {
  if (e.target.tagName === "BUTTON") send(e.target.textContent);
});
$("new-chat").addEventListener("click", () => {
  if (busy) return;
  try { localStorage.removeItem(STORE_KEY); } catch { /* ignore */ }
  location.reload();
});
teamToggle.addEventListener("click", () => teamPanel.classList.toggle("open"));
$("export").addEventListener("click", async () => {
  const button = $("export");
  try {
    await navigator.clipboard.writeText(exportText());
    button.textContent = "Copied!";
  } catch {
    button.textContent = "Copy failed";
  }
  setTimeout(() => { button.textContent = "Copy export"; }, 1500);
});

fetch("/api/info").then((r) => r.json()).then((info) => {
  $("format-line").textContent =
    `${info.format.game} · ${info.format.name} · ${info.counts.pokemon} Pokémon, ${info.counts.megas} Megas`;
}).catch(() => { $("format-line").textContent = "Pokémon Champions VGC"; });

load();
for (const m of history) addMessage(m.role, m.content);
renderTeam();
scrollDown(true);
inputEl.focus();
