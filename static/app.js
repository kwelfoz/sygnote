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
    checkbox.checked = Boolean(row.auto_selected) && allSelected;
    checkbox.disabled = !row.selectedVideoId;
    checkbox.dataset.index = String(row.index);
    checkbox.dataset.videoId = row.selectedVideoId || "";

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
    tag.className = "match-tag" + (row.auto_selected ? "" : " no");
    tag.textContent = row.auto_selected
      ? row.candidates[0].score + "% · AUTOMÁTICA"
      : row.candidates?.length ? (row.confidence === "possible" ? "A CONFIRMAR" : "SEM CORRESPONDÊNCIA FORTE") : "NÃO ENCONTRADA";

    const chooseCandidate = (candidate, label) => {
      row.selectedVideoId = candidate.video_id;
      checkbox.dataset.videoId = candidate.video_id;
      checkbox.disabled = false;
      checkbox.checked = true;
      tag.textContent = label || "SELECCIONADA MANUALMENTE";
      tag.className = "match-tag";
      updateCreateButton();
    };

    if (row.candidates?.length) {
      const details = document.createElement("details");
      details.className = "match-options";
      const summary = document.createElement("summary");
      summary.textContent = "Alterar versão (" + row.candidates.length + ")";
      const select = document.createElement("select");
      select.className = "candidate-select";
      select.setAttribute("aria-label", "Escolher outra versão para " + row.source.title);
      if (!row.auto_selected) {
        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = "Escolher uma correspondência…";
        select.append(placeholder);
      }
      row.candidates.forEach((candidate) => {
        const option = document.createElement("option");
        option.value = candidate.video_id;
        option.textContent = candidateLabel(candidate);
        select.append(option);
      });
      select.addEventListener("change", () => {
        const candidate = row.candidates.find((item) => item.video_id === select.value);
        if (candidate) chooseCandidate(candidate);
      });
      details.append(summary, select);
      controls.append(details);
    }

    const manual = document.createElement("details");
    manual.className = "manual-search";
    const manualSummary = document.createElement("summary");
    manualSummary.textContent = "Pesquisar manualmente / outras versões";
    const searchLine = document.createElement("div");
    searchLine.className = "manual-search-line";
    const query = document.createElement("input");
    query.type = "text";
    query.value = row.source.title + (row.source.artist ? " " + row.source.artist : "");
    query.placeholder = "Nome da música ou artista";
    const mode = document.createElement("select");
    mode.className = "candidate-select";
    [["songs","Músicas"],["videos","Videoclipes"],["lyrics","Pesquisar “lyrics”"]].forEach(([value,label]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      mode.append(option);
    });
    const searchButton = document.createElement("button");
    searchButton.type = "button";
    searchButton.className = "text-button";
    searchButton.textContent = "Pesquisar";
    const resultsBox = document.createElement("div");
    resultsBox.className = "manual-results";
    searchButton.addEventListener("click", async () => {
      searchButton.disabled = true;
      searchButton.textContent = "A pesquisar…";
      resultsBox.replaceChildren();
      try {
        const params = new URLSearchParams({ q: query.value, mode: mode.value });
        const result = await api("/api/search/" + encodeURIComponent(importId) + "/" + activePlaylistIndex + "/" + row.index + "?" + params);
        if (!result.candidates.length) {
          resultsBox.textContent = "Não apareceram resultados. Experimenta outra pesquisa.";
        } else {
          const resultSelect = document.createElement("select");
          resultSelect.className = "candidate-select";
          const placeholder = document.createElement("option");
          placeholder.value = "";
          placeholder.textContent = "Escolhe um resultado…";
          resultSelect.append(placeholder);
          result.candidates.forEach((candidate) => {
            const option = document.createElement("option");
            option.value = candidate.video_id;
            option.textContent = candidateLabel(candidate) + (candidate.result_type ? " · " + candidate.result_type : "");
            resultSelect.append(option);
          });
          resultSelect.addEventListener("change", () => {
            const candidate = result.candidates.find((item) => item.video_id === resultSelect.value);
            if (candidate) chooseCandidate(candidate, "ESCOLHIDA MANUALMENTE");
          });
          resultsBox.append(resultSelect);
        }
      } catch (error) {
        resultsBox.textContent = error.message;
      } finally {
        searchButton.disabled = false;
        searchButton.textContent = "Pesquisar";
      }
    });
    searchLine.append(query, mode, searchButton);
    manual.append(manualSummary, searchLine, resultsBox);
    controls.append(manual, tag);
    card.append(checkbox, main, controls);
    list.append(card);
  });
  updateCreateButton();
}
function destinationMode() {
  return document.querySelector('input[name="destination-mode"]:checked')?.value || "create";
}
function updateCreateButton() {
  const selected = document.querySelectorAll("#track-list input[type=checkbox]:checked").length;
  const updating = destinationMode() === "update";
  const hasTarget = !updating || $("target-playlist").value.trim().length > 0;
  $("create-button").disabled = selected === 0 || !hasTarget;
  $("create-button").textContent = (updating ? "Actualizar playlist · " : "Criar playlist privada · ") + selected;
}
function updateDestinationMode() {
  const updating = destinationMode() === "update";
  $("new-playlist-fields").classList.toggle("hidden", updating);
  $("update-playlist-fields").classList.toggle("hidden", !updating);
  $("destination-footnote").textContent = updating
    ? "O Sygnote só acrescenta faixas em falta. Não apaga nem reorganiza músicas que já estão na playlist."
    : "A nova playlist será criada como privada, com a descrição “Imported with Sygnote”. As faixas repetidas são preservadas.";
  updateCreateButton();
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
    trackRows = result.tracks.map((row) => ({
      ...row,
      selectedVideoId: row.auto_selected && row.candidates?.[0] ? row.candidates[0].video_id : ""
    }));
    allSelected = true;
    const automatic = trackRows.filter((row) => row.auto_selected).length;
    const toReview = trackRows.length - automatic;
    $("review-summary").textContent = automatic + " correspondências fortes automáticas · " + toReview + " para rever";
    $("match-count").textContent = automatic + " / " + result.total + " AUTOMÁTICAS";
    $("toggle-all").textContent = "Desseleccionar todas";
    renderTracks();
    $("review-panel").scrollIntoView({ behavior: "smooth", block: "start" });
    if (toReview) {
      notice(toReview + " faixas precisam de confirmação ou pesquisa manual antes de as adicionares.");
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
  const updating = destinationMode() === "update";
  button.disabled = true;
  button.textContent = updating ? "A actualizar playlist…" : "A criar playlist…";

  const payload = {
    import_id: importId,
    playlist_index: activePlaylistIndex,
    selected
  };
  if (updating) {
    payload.target_playlist = $("target-playlist").value.trim();
  } else {
    payload.name = $("playlist-name").value;
  }

  try {
    const result = await api(updating ? "/api/update" : "/api/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    if (updating) {
      notice("Playlist “" + result.name + "” actualizada: " + result.added +
        " faixas novas adicionadas; " + result.already_present + " já existiam.");
    } else {
      notice("Playlist privada criada com " + result.count + " músicas. ");
    }
    const link = document.createElement("a");
    link.href = result.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "Abrir playlist no YouTube Music";
    $("notice").append(link);
  } catch (error) {
    notice(error.message, true);
  } finally {
    updateCreateButton();
  }
});

document.querySelectorAll('input[name="destination-mode"]').forEach((radio) => {
  radio.addEventListener("change", updateDestinationMode);
});
$("target-playlist").addEventListener("input", updateCreateButton);
updateDestinationMode();
refreshStatus();
