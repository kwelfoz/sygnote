const $ = (id) => document.getElementById(id);

let importId = null;
let importedPlaylists = [];
let activePlaylistIndex = 0;
let trackRows = [];
let allSelected = true;

function notice(message, error = false) {
  const box = $("notice");
  box.replaceChildren(document.createTextNode(message));
  box.className = "notice show" + (error ? " error" : "");
}
function clearNotice() {
  $("notice").className = "notice";
  $("notice").replaceChildren();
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
    el.textContent = status.connected ? "configurado" : "por configurar";
    el.classList.toggle("off", !status.connected);
  } catch {
    $("connection-state").textContent = "indisponível";
    $("connection-state").classList.add("off");
  }
}
function formatDuration(ms) {
  if (!ms) return "";
  const total = Math.round(ms / 1000);
  return Math.floor(total / 60) + ":" + String(total % 60).padStart(2, "0");
}
function candidateLabel(candidate) {
  const artist = candidate.artists || "Artista desconhecido";
  const duration = candidate.duration ? " · " + candidate.duration : "";
  return candidate.title + " — " + artist + " · " + candidate.score + "%" + duration;
}
function renderTracks() {
  const list = $("track-list");
  list.replaceChildren();

  trackRows.forEach((row) => {
    const card = document.createElement("div");
    card.className = "track";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = Boolean(row.matched) && allSelected;
    checkbox.disabled = !row.candidates?.length;
    checkbox.dataset.index = String(row.index);
    checkbox.dataset.videoId = row.candidates?.[0]?.video_id || "";

    const main = document.createElement("div");
    main.className = "track-main";

    const title = document.createElement("div");
    title.className = "track-title";
    title.textContent = row.source.title;

    const sub = document.createElement("div");
    sub.className = "track-sub";
    const duration = formatDuration(row.source.duration_ms);
    sub.textContent = (row.source.artist || "Artista desconhecido") + (duration ? " · " + duration : "");

    main.append(title, sub);

    const controls = document.createElement("div");
    controls.className = "track-controls";

    const tag = document.createElement("span");
    tag.className = "match-tag" + (row.matched ? "" : " no");
    tag.textContent = row.matched
      ? row.candidates[0].score + "% MATCH"
      : row.candidates?.length ? "A CONFIRMAR" : "NÃO ENCONTRADA";

    if (row.candidates?.length) {
      const select = document.createElement("select");
      select.className = "candidate-select";
      select.setAttribute("aria-label", "Escolher correspondência para " + row.source.title);

      row.candidates.forEach((candidate) => {
        const option = document.createElement("option");
        option.value = candidate.video_id;
        option.textContent = candidateLabel(candidate);
        select.append(option);
      });

      select.addEventListener("change", () => {
        checkbox.dataset.videoId = select.value;
        checkbox.disabled = false;
        checkbox.checked = true;
        tag.textContent = "SELECCIONADA";
        tag.className = "match-tag";
        updateCreateButton();
      });
      controls.append(select);
    }

    controls.append(tag);
    card.append(checkbox, main, controls);
    list.append(card);
  });

  updateCreateButton();
}
function updateCreateButton() {
  const selected = document.querySelectorAll("#track-list input[type=checkbox]:checked").length;
  $("create-button").disabled = selected === 0;
  $("create-button").textContent = "Criar playlist privada · " + selected;
}
async function previewPlaylist(index) {
  if (!importId || !importedPlaylists[index]) return;
  activePlaylistIndex = index;
  const playlist = importedPlaylists[index];
  $("playlist-name").value = playlist.name;
  $("review-panel").classList.remove("hidden");
  $("review-summary").textContent = "A pesquisar no YouTube Music…";
  $("track-list").replaceChildren();
  $("match-count").textContent = playlist.count + " FAIXAS";
  $("create-button").disabled = true;
  clearNotice();

  try {
    const result = await api(
      "/api/preview/" + encodeURIComponent(importId) + "?playlist_index=" + index,
      { method: "POST" }
    );
    trackRows = result.tracks;
    allSelected = true;
    $("review-summary").textContent = result.matched + " de " + result.total + " correspondências encontradas";
    $("match-count").textContent = result.matched + " / " + result.total + " MATCH";
    $("toggle-all").textContent = "Desseleccionar todas";
    renderTracks();
    $("review-panel").scrollIntoView({ behavior: "smooth", block: "start" });
    if (!result.matched) {
      notice("Não foram encontradas correspondências automáticas. Confirma a ligação e tenta pesquisar novamente.", true);
    }
  } catch (error) {
    trackRows = [];
    $("review-summary").textContent = "Não foi possível pesquisar as faixas.";
    notice(error.message, true);
  }
}
async function importFile(file) {
  if (!file) return;
  clearNotice();
  $("file-status").textContent = "A ler " + file.name + "…";
  $("review-panel").classList.add("hidden");
  $("playlist-picker").classList.add("hidden");
  const form = new FormData();
  form.append("file", file);

  try {
    const data = await api("/api/import", { method: "POST", body: form });
    importId = data.import_id;
    importedPlaylists = data.playlists || [];

    if (!importedPlaylists.length) {
      throw new Error("Não encontrei playlists válidas neste ficheiro.");
    }

    const total = importedPlaylists.reduce((sum, playlist) => sum + playlist.count, 0);
    $("file-status").textContent = total + " faixas encontradas em " +
      importedPlaylists.length + (importedPlaylists.length === 1 ? " playlist" : " playlists") +
      " · " + file.name;

    if (importedPlaylists.length > 1) {
      const select = $("playlist-choice");
      select.replaceChildren();
      importedPlaylists.forEach((playlist) => {
        const option = document.createElement("option");
        option.value = String(playlist.index);
        option.textContent = playlist.name + " · " + playlist.count + " faixas";
        select.append(option);
      });
      $("playlist-picker").classList.remove("hidden");
      $("playlist-picker").scrollIntoView({ behavior: "smooth", block: "center" });
    } else {
      await previewPlaylist(0);
    }
  } catch (error) {
    $("file-status").textContent = "";
    notice(error.message, true);
  } finally {
    $("file-input").value = "";
  }
}

$("file-input").addEventListener("change", (event) => importFile(event.target.files[0]));
const dropzone = $("dropzone");
["dragenter", "dragover"].forEach((type) => dropzone.addEventListener(type, (event) => {
  event.preventDefault();
  dropzone.classList.add("drag");
}));
["dragleave", "drop"].forEach((type) => dropzone.addEventListener(type, (event) => {
  event.preventDefault();
  dropzone.classList.remove("drag");
}));
dropzone.addEventListener("drop", (event) => importFile(event.dataTransfer.files[0]));

$("load-playlist").addEventListener("click", () => {
  previewPlaylist(Number($("playlist-choice").value));
});
$("track-list").addEventListener("change", (event) => {
  if (event.target.matches('input[type="checkbox"]')) updateCreateButton();
});
$("toggle-all").addEventListener("click", () => {
  allSelected = !allSelected;
  document.querySelectorAll("#track-list input[type=checkbox]:not(:disabled)").forEach((box) => {
    box.checked = allSelected;
  });
  $("toggle-all").textContent = allSelected ? "Desseleccionar todas" : "Seleccionar todas";
  updateCreateButton();
});

$("create-button").addEventListener("click", async () => {
  clearNotice();
  const selected = [...document.querySelectorAll("#track-list input[type=checkbox]:checked")]
    .filter((input) => input.dataset.videoId)
    .map((input) => ({
      index: Number(input.dataset.index),
      video_id: input.dataset.videoId
    }));
  const button = $("create-button");
  button.disabled = true;
  button.textContent = "A criar playlist…";

  try {
    const result = await api("/api/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        import_id: importId,
        playlist_index: activePlaylistIndex,
        name: $("playlist-name").value,
        selected
      })
    });

    notice("Playlist privada criada com " + result.count + " músicas. ");
    const link = document.createElement("a");
    link.href = result.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "Abrir playlist no YouTube Music";
    $("notice").append(link);
  } catch (error) {
    notice(error.message, true);
  } finally {
    button.textContent = "Criar playlist privada";
    updateCreateButton();
  }
});

refreshStatus();
