const $ = (id) => document.getElementById(id);
let importId = null;
let trackRows = [];
let allSelected = true;

function notice(message, error = false) {
  const box = $("notice");
  box.textContent = message;
  box.className = "notice show" + (error ? " error" : "");
}
function clearNotice() {
  $("notice").className = "notice";
}
async function api(url, options = {}) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Ocorreu um erro inesperado.");
  return data;
}
async function refreshStatus() {
  try {
    const status = await api("/api/status");
    const el = $("connection-state");
    el.innerHTML = status.connected ? "<i></i> autenticado" : "<i></i> por configurar";
    el.classList.toggle("off", !status.connected);
  } catch {}
}
function formatDuration(ms) {
  if (!ms) return "";
  const total = Math.round(ms / 1000);
  return Math.floor(total / 60) + ":" + String(total % 60).padStart(2, "0");
}
function renderTracks() {
  const list = $("track-list");
  list.replaceChildren();
  trackRows.forEach((row) => {
    const label = document.createElement("label");
    label.className = "track";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = Boolean(row.matched) && allSelected;
    checkbox.disabled = !row.matched;
    checkbox.dataset.videoId = row.match?.video_id || "";
    const main = document.createElement("div");
    main.className = "track-main";
    const title = document.createElement("div");
    title.className = "track-title";
    title.textContent = row.match?.title || row.source.title;
    const sub = document.createElement("div");
    sub.className = "track-sub";
    const artist = row.match?.artists || row.source.artist || "Artista desconhecido";
    const duration = formatDuration(row.source.duration_ms);
    sub.textContent = artist + (duration ? " · " + duration : "");
    main.append(title, sub);
    const tag = document.createElement("span");
    tag.className = "match-tag" + (row.matched ? "" : " no");
    tag.textContent = row.matched ? row.match.score + "% MATCH" : "NÃO ENCONTRADA";
    label.append(checkbox, main, tag);
    list.append(label);
  });
  updateCreateButton();
}
function updateCreateButton() {
  const selected = document.querySelectorAll('#track-list input:checked').length;
  $("create-button").disabled = selected === 0;
  $("create-button").innerHTML = "Criar playlist privada <span>↗</span> · " + selected;
}
async function importFile(file) {
  if (!file) return;
  clearNotice();
  $("file-status").textContent = "A ler " + file.name + "…";
  const form = new FormData();
  form.append("file", file);
  try {
    const data = await api("/api/import", {method:"POST", body:form});
    importId = data.import_id;
    $("playlist-name").value = data.suggested_name.replace(/[_-]+/g, " ");
    $("file-status").textContent = data.count + " faixas importadas de " + file.name;
    $("review-panel").classList.remove("hidden");
    $("review-summary").textContent = "A pesquisar no YouTube Music…";
    $("track-list").replaceChildren();
    $("match-count").textContent = data.count + " FAIXAS";
    $("create-button").disabled = true;
    const result = await api("/api/preview/" + importId, {method:"POST"});
    trackRows = result.tracks;
    allSelected = true;
    $("review-summary").textContent = result.matched + " de " + result.total + " correspondências encontradas";
    $("match-count").textContent = result.matched + " / " + result.total + " MATCH";
    renderTracks();
    $("review-panel").scrollIntoView({behavior:"smooth", block:"start"});
    if (!result.matched) notice("Não foram encontradas correspondências. Confirma a ligação ao YouTube Music e tenta novamente.", true);
  } catch (error) {
    $("file-status").textContent = "";
    notice(error.message, true);
  }
}
$("file-input").addEventListener("change", (event) => importFile(event.target.files[0]));
const dropzone = $("dropzone");
["dragenter","dragover"].forEach(type => dropzone.addEventListener(type, event => {
  event.preventDefault(); dropzone.classList.add("drag");
}));
["dragleave","drop"].forEach(type => dropzone.addEventListener(type, event => {
  event.preventDefault(); dropzone.classList.remove("drag");
}));
dropzone.addEventListener("drop", event => importFile(event.dataTransfer.files[0]));
$("track-list").addEventListener("change", updateCreateButton);
$("toggle-all").addEventListener("click", () => {
  allSelected = !allSelected;
  document.querySelectorAll("#track-list input:not(:disabled)").forEach(box => box.checked = allSelected);
  $("toggle-all").textContent = allSelected ? "Desseleccionar todas" : "Seleccionar todas";
  updateCreateButton();
});
$("create-button").addEventListener("click", async () => {
  clearNotice();
  const selected = [...document.querySelectorAll("#track-list input:checked")].map(x => x.dataset.videoId);
  const button = $("create-button");
  button.disabled = true;
  button.textContent = "A criar playlist…";
  try {
    const result = await api("/api/create", {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({import_id:importId, name:$("playlist-name").value, selected})
    });
    notice("Playlist criada com " + result.count + " músicas. A abrir o YouTube Music…");
    const link = document.createElement("a");
    link.href = result.url;
    link.target = "_blank";
    link.rel = "noreferrer";
    link.textContent = " Abrir playlist";
    $("notice").append(link);
    window.open(result.url, "_blank", "noopener");
  } catch (error) {
    notice(error.message, true);
  } finally {
    button.innerHTML = "Criar playlist privada <span>↗</span>";
    updateCreateButton();
  }
});
refreshStatus();
