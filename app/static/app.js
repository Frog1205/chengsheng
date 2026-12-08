const state = {
  presetId: "talking",
  provider: "edge",
  voice: "",
  ratePct: -6,
  pitchHz: 2,
  volumePct: 0,
  style: "",
  format: "mp3",
  source: "",
  segments: [],
  focus: 0,
  dirty: false,
  result: null,
};

let meta = null;
let rendering = false;
const DRAFT = "chengsheng.draft.v1";

const $ = (id) => document.getElementById(id);

function preset() {
  return meta.presets.find((item) => item.id === state.presetId) || meta.presets[0];
}

function engine() {
  return meta.providers.find((item) => item.id === state.provider) || meta.providers[0];
}

function voiceMeta(id) {
  return (engine().voices || []).find((item) => item.id === id);
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

function when(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("zh-CN", { hour12: false, month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function clock(ms) {
  const total = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function speechChars() {
  return state.segments.reduce((sum, segment) => sum + (segment.type === "speech" ? segment.text.length : 0), 0);
}

function showError(message) {
  const banner = $("banner");
  if (!message) {
    banner.hidden = true;
    banner.textContent = "";
    return;
  }
  banner.hidden = false;
  banner.textContent = message;
}

async function readError(response) {
  try {
    const payload = await response.json();
    return payload.detail || "请求失败";
  } catch {
    return "请求失败";
  }
}

function saveDraft() {
  localStorage.setItem(DRAFT, JSON.stringify({
    presetId: state.presetId,
    provider: state.provider,
    voice: state.voice,
    ratePct: state.ratePct,
    pitchHz: state.pitchHz,
    volumePct: state.volumePct,
    style: state.style,
    format: state.format,
    source: state.source,
    segments: state.segments,
    dirty: state.dirty,
  }));
}

function payload(segments) {
  return {
    provider: state.provider,
    voice: state.voice,
    rate_pct: state.ratePct,
    pitch_hz: state.pitchHz,
    volume_pct: state.volumePct,
    style_instruction: state.style,
    preset_id: state.presetId,
    segments,
  };
}

function applyPreset(id, { replaceScript }) {
  const next = meta.presets.find((item) => item.id === id) || meta.presets[0];
  state.presetId = next.id;
  state.ratePct = next.ratePct;
  state.pitchHz = next.pitchHz;
  state.volumePct = next.volumePct;
  state.style = next.style;
  const recommended = next.voices[state.provider];
  if (recommended && voiceMeta(recommended)) state.voice = recommended;
  else if (!voiceMeta(state.voice)) state.voice = (engine().voices[0] || {}).id || "";
  if (replaceScript) {
    state.source = next.sample;
    state.dirty = false;
    return splitSource();
  }
  render();
  saveDraft();
}

async function splitSource() {
  showError("");
  const response = await fetch("/api/split", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: state.source }),
  });
  if (!response.ok) {
    showError(await readError(response));
    return;
  }
  const data = await response.json();
  state.segments = data.segments;
  state.focus = 0;
  render();
  saveDraft();
}

function render() {
  rendering = true;
  renderPresets();
  renderPaper();
  renderDesk();
  renderTransport();
  const hidden = meta.hidden.length ? `另外 ${meta.hidden.length} 个引擎未配置，说明在 README。` : "可选引擎都已配置。";
  $("engineNote").textContent = `${engine().label} · ${hidden}`;
  rendering = false;
}

function renderPresets() {
  $("presets").innerHTML = meta.presets.map((item) => `
    <button type="button" class="preset ${item.id === state.presetId ? "active" : ""}" data-action="preset" data-id="${esc(item.id)}">
      <small>${esc(item.kicker)}</small>
      <strong>${esc(item.name)}</strong>
      <span>${esc(item.summary)}</span>
    </button>
  `).join("");
}

function renderPaper() {
  const current = preset();
  $("paperTitle").textContent = current.name;
  $("source").value = state.source;
  $("tagHint").textContent = engine().tagNote;
  $("count").textContent = state.segments.length ? `${state.segments.filter((item) => item.type === "speech").length} 句 · ${speechChars()} 字` : "";
  $("tagTools").innerHTML = meta.tags.map((tag) => `
    <button type="button" data-action="tag" data-token="${esc(tag.token)}">${esc(tag.label)}</button>
  `).join("");
  let speechNo = 0;
  $("segments").innerHTML = state.segments.map((segment, index) => {
    if (segment.type === "pause") {
      const seconds = (segment.ms / 1000).toFixed(1);
      return `
        <div class="pause">
          <span>气口 ${seconds} 秒</span>
          <input type="range" min="200" max="2000" step="100" value="${segment.ms}" data-pause="${index}" aria-label="气口长度">
          <button type="button" class="text-btn" data-action="remove" data-index="${index}">删除</button>
        </div>`;
    }
    speechNo += 1;
    return `
      <article class="segment">
        <header>
          <b>${String(speechNo).padStart(2, "0")}</b>
          <div class="segment-actions">
            <button type="button" class="text-btn" data-action="preview" data-index="${index}">试听这句</button>
            <button type="button" class="text-btn" data-action="up" data-index="${index}">上移</button>
            <button type="button" class="text-btn" data-action="down" data-index="${index}">下移</button>
            <button type="button" class="text-btn" data-action="remove" data-index="${index}">删除</button>
          </div>
        </header>
        <textarea rows="2" data-speech="${index}">${esc(segment.text)}</textarea>
        ${segment.audioUrl ? `<audio controls src="${esc(segment.audioUrl)}"></audio>` : ""}
      </article>`;
  }).join("") || `<p class="empty">拆开之后，每一句都可以单独重录。</p>`;
}

function renderDesk() {
  const current = engine();
  $("provider").innerHTML = meta.providers.map((item) => `
    <option value="${esc(item.id)}" ${item.id === state.provider ? "selected" : ""}>${esc(item.label)}</option>
  `).join("");
  const voices = [...(current.voices || [])].sort((a, b) => {
    const ar = (a.recommended || []).includes(state.presetId) ? 0 : 1;
    const br = (b.recommended || []).includes(state.presetId) ? 0 : 1;
    if (ar !== br) return ar - br;
    if (a.gender !== b.gender) return a.gender === "女" ? -1 : 1;
    return 0;
  });
  $("voices").innerHTML = voices.map((item) => `
    <div class="voice ${item.id === state.voice ? "active" : ""}">
      <button type="button" data-action="voice" data-id="${esc(item.id)}">
        <b>${esc(item.name)}</b><i>${esc(item.gender)}</i>
      </button>
      <button type="button" class="icon-btn" data-action="audition" data-id="${esc(item.id)}">试听</button>
      <small>${esc(item.traits)}</small>
    </div>
  `).join("") || `<p class="hint light">${esc(current.label)} 已配置，但还没有可用音色。Breeze 需要设置 BREEZE_VOICE_ID。</p>`;
  $("rate").value = state.ratePct;
  $("pitch").value = state.pitchHz;
  $("volume").value = state.volumePct;
  $("rateValue").textContent = `${state.ratePct > 0 ? "+" : ""}${state.ratePct}%`;
  $("pitchValue").textContent = `${state.pitchHz > 0 ? "+" : ""}${state.pitchHz} Hz`;
  $("volumeValue").textContent = `${state.volumePct > 0 ? "+" : ""}${state.volumePct}%`;
  $("style").value = state.style;
  $("styleHint").textContent = current.instructionNote;
  document.querySelectorAll("[data-format]").forEach((button) => {
    button.classList.toggle("active", button.dataset.format === state.format);
  });
}

function renderTransport() {
  const result = state.result;
  $("playerMeta").textContent = result
    ? `${clock(result.durationMs)} · ${result.styleApplied ? "语气 " + result.styleApplied + " · " : ""}${(result.notes || []).join("")}`
    : "生成之后可以在这里听，再下载进剪辑软件。";
  if (result) $("player").src = result.audioUrl;
  $("downloads").innerHTML = result ? `
    <a href="${esc(result.audioUrl)}&download=1">下载 MP3</a>
    <a href="${esc(result.wavUrl)}&download=1">下载 WAV</a>
    <a href="${esc(result.srtUrl)}">下载 SRT</a>
  ` : "";
}

async function loadHistory() {
  const response = await fetch("/api/history");
  if (!response.ok) {
    $("history").innerHTML = `<p class="empty">记录暂时读不出来。</p>`;
    return;
  }
  const data = await response.json();
  if (!data.items.length) {
    $("history").innerHTML = `<p class="empty">还没有成片。上面生成一条，就会留在这台机器上。</p>`;
    return;
  }
  const names = Object.fromEntries(meta.presets.map((item) => [item.id, item.name]));
  $("history").innerHTML = `<div class="history-list">${data.items.map((item) => `
    <article class="job">
      <div>
        <strong>${esc(item.title)}</strong>
        <p>${esc(names[item.preset_id] || item.preset_id)} · ${esc(item.voice_name)} · ${clock(item.duration_ms)} · ${esc(when(item.created_at))}</p>
      </div>
      <div class="history-actions">
        <button type="button" class="text-btn" data-action="replay" data-id="${esc(item.id)}">播放</button>
        <a href="/api/history/${esc(item.id)}/audio?format=mp3&download=1">MP3</a>
        <a href="/api/history/${esc(item.id)}/audio?format=wav&download=1">WAV</a>
        <a href="/api/history/${esc(item.id)}/srt">SRT</a>
        <button type="button" class="text-btn" data-action="delete" data-id="${esc(item.id)}">删除</button>
      </div>
    </article>
  `).join("")}</div>`;
}

function insertToken(token) {
  const index = state.segments.findIndex((segment, position) => segment.type === "speech" && position >= state.focus);
  const target = index === -1 ? state.segments.findIndex((segment) => segment.type === "speech") : index;
  if (target === -1) {
    state.source = `${state.source}${state.source.endsWith("\n") || !state.source ? "" : ""}${token}`;
    $("source").value = state.source;
    return;
  }
  state.segments[target].text = `${state.segments[target].text}${token}`;
  state.dirty = true;
  renderPaper();
  saveDraft();
}

function move(index, direction) {
  const next = index + direction;
  if (next < 0 || next >= state.segments.length) return;
  const [item] = state.segments.splice(index, 1);
  state.segments.splice(next, 0, item);
  state.focus = next;
  state.dirty = true;
  renderPaper();
  saveDraft();
}

async function previewSegment(index, button) {
  const segment = state.segments[index];
  button.disabled = true;
  const previous = button.textContent;
  button.textContent = "正在念…";
  showError("");
  try {
    const response = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload([segment])),
    });
    if (!response.ok) throw new Error(await readError(response));
    const data = await response.json();
    state.segments[index].audioUrl = data.audioUrl;
    renderPaper();
    const audio = $("segments").querySelectorAll("audio");
    const last = audio[audio.length - 1];
    if (last) last.play().catch(() => {});
    if (data.notes && data.notes.length) $("playerMeta").textContent = data.notes.join("");
  } catch (error) {
    showError(error.message);
    button.disabled = false;
    button.textContent = previous;
  }
}

async function audition(voiceId, button) {
  state.voice = voiceId;
  renderDesk();
  button.disabled = true;
  showError("");
  try {
    const response = await fetch("/api/audition", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload([])),
    });
    if (!response.ok) throw new Error(await readError(response));
    const blob = await response.blob();
    $("player").src = URL.createObjectURL(blob);
    $("playerMeta").textContent = `${voiceMeta(voiceId)?.name || "这个音色"} 的试听。生成整段时会用同一套语速和音调。`;
    await $("player").play();
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
    saveDraft();
  }
}

async function generate(button) {
  button.disabled = true;
  const previous = button.textContent;
  button.textContent = "正在合成…";
  showError("");
  try {
    const response = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload(state.segments)),
    });
    if (!response.ok) throw new Error(await readError(response));
    state.result = await response.json();
    renderTransport();
    await $("player").play().catch(() => {});
    await loadHistory();
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
    button.textContent = previous;
  }
}

document.body.addEventListener("click", (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const action = button.dataset.action;
  if (action === "preset") {
    const replaceScript = !state.dirty;
    applyPreset(button.dataset.id, { replaceScript });
    if (!replaceScript) {
      $("playerMeta").textContent = "文稿留着，声线、语速和风格说明已换成这个场景。";
      saveDraft();
    }
  } else if (action === "sample") {
    applyPreset(state.presetId, { replaceScript: true });
  } else if (action === "split") {
    state.source = $("source").value;
    splitSource();
  } else if (action === "pause") {
    const at = Math.min(state.focus + 1, state.segments.length);
    state.segments.splice(at, 0, { type: "pause", ms: Number(button.dataset.ms) });
    state.focus = at;
    state.dirty = true;
    renderPaper();
    saveDraft();
  } else if (action === "tag") {
    insertToken(button.dataset.token);
  } else if (action === "remove") {
    state.segments.splice(Number(button.dataset.index), 1);
    state.dirty = true;
    renderPaper();
    saveDraft();
  } else if (action === "up") {
    move(Number(button.dataset.index), -1);
  } else if (action === "down") {
    move(Number(button.dataset.index), 1);
  } else if (action === "preview") {
    previewSegment(Number(button.dataset.index), button);
  } else if (action === "voice") {
    state.voice = button.dataset.id;
    renderDesk();
    saveDraft();
  } else if (action === "audition") {
    audition(button.dataset.id, button);
  } else if (action === "format") {
    state.format = button.dataset.format;
    renderDesk();
    saveDraft();
  } else if (action === "generate") {
    generate(button);
  } else if (action === "replay") {
    $("player").src = `/api/history/${button.dataset.id}/audio?format=mp3`;
    $("player").play().catch(() => {});
  } else if (action === "delete") {
    if (!confirm("删除这条成片？音频和字幕会一起去掉。")) return;
    fetch(`/api/history/${button.dataset.id}`, { method: "DELETE" }).then(() => loadHistory());
  }
});

document.body.addEventListener("input", (event) => {
  const target = event.target;
  if (target.id === "source") {
    state.source = target.value;
    state.dirty = true;
    saveDraft();
  } else if (target.dataset.speech != null) {
    state.segments[Number(target.dataset.speech)].text = target.value;
    state.focus = Number(target.dataset.speech);
    state.dirty = true;
    $("count").textContent = `${state.segments.filter((item) => item.type === "speech").length} 句 · ${speechChars()} 字`;
    saveDraft();
  } else if (target.dataset.pause != null) {
    state.segments[Number(target.dataset.pause)].ms = Number(target.value);
    target.parentElement.querySelector("span").textContent = `气口 ${(target.value / 1000).toFixed(1)} 秒`;
    state.dirty = true;
    saveDraft();
  } else if (target.id === "style") {
    state.style = target.value;
    saveDraft();
  } else if (target.id === "rate" || target.id === "pitch" || target.id === "volume") {
    state.ratePct = Number($("rate").value);
    state.pitchHz = Number($("pitch").value);
    state.volumePct = Number($("volume").value);
    $("rateValue").textContent = `${state.ratePct > 0 ? "+" : ""}${state.ratePct}%`;
    $("pitchValue").textContent = `${state.pitchHz > 0 ? "+" : ""}${state.pitchHz} Hz`;
    $("volumeValue").textContent = `${state.volumePct > 0 ? "+" : ""}${state.volumePct}%`;
    saveDraft();
  }
});

document.body.addEventListener("focusin", (event) => {
  if (event.target.dataset && event.target.dataset.speech != null) {
    state.focus = Number(event.target.dataset.speech);
  }
});

$("provider").addEventListener("change", () => {
  if (rendering) return;
  state.provider = $("provider").value;
  const recommended = preset().voices[state.provider];
  state.voice = voiceMeta(recommended) ? recommended : ((engine().voices[0] || {}).id || "");
  render();
  saveDraft();
});

async function boot() {
  const response = await fetch("/api/meta");
  if (!response.ok) {
    showError("配音台没有起来。");
    return;
  }
  meta = await response.json();
  let draft = null;
  try { draft = JSON.parse(localStorage.getItem(DRAFT) || "null"); } catch { draft = null; }
  const providerIds = new Set(meta.providers.map((item) => item.id));
  if (draft && providerIds.has(draft.provider) && Array.isArray(draft.segments)) {
    Object.assign(state, draft);
    if (!voiceMeta(state.voice)) state.voice = (engine().voices[0] || {}).id || "";
    render();
  } else {
    state.provider = providerIds.has("edge") ? "edge" : meta.providers[0].id;
    await applyPreset("talking", { replaceScript: true });
  }
  await loadHistory();
}

boot();
