from __future__ import annotations

import csv
import io
import json
import re
import time
import uuid
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from rapidfuzz import fuzz
from starlette.middleware.trustedhost import TrustedHostMiddleware
from ytmusicapi import YTMusic

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
AUTH_FILE = ROOT / "browser.json"
MAX_UPLOAD = 20 * 1024 * 1024
MAX_UNCOMPRESSED = 40 * 1024 * 1024
MAX_TRACKS = 300
MAX_ACTIVE_IMPORTS = 12

app = FastAPI(title="Sygnote", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.mount("/static", StaticFiles(directory=STATIC), name="static")

# The uploaded tracks and match results live only in this process's memory.
imports: dict[str, list[dict[str, Any]]] = {}
matches: dict[str, dict[int, list[dict[str, Any]]]] = {}


def clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(clean(x) for x in value if x)
    if isinstance(value, dict):
        return clean(value.get("name") or value.get("title") or "")
    return str(value).strip()


def normalized_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").casefold())


def first(item: dict[str, Any], *keys: str) -> str:
    wanted = {normalized_key(key) for key in keys}
    for key, value in item.items():
        if normalized_key(key) in wanted and value not in (None, ""):
            return clean(value)
    return ""


def parse_duration(value: Any) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if number <= 0:
            return None
        # Spotify exports normally use milliseconds; some JSON exports use seconds.
        return int(number if number > 10_000 else number * 1000)
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
        if number > 0:
            return int(number if number > 10_000 else number * 1000)
    except ValueError:
        pass
    parts = text.split(":")
    try:
        seconds = sum(int(part) * (60 ** (len(parts) - i - 1)) for i, part in enumerate(parts))
        return seconds * 1000 if seconds > 0 else None
    except ValueError:
        return None


def normalize_artist(value: Any) -> str:
    if isinstance(value, list):
        names = []
        for artist in value:
            if isinstance(artist, dict):
                name = clean(artist.get("name") or artist.get("artistName"))
            else:
                name = clean(artist)
            if name:
                names.append(name)
        return ", ".join(names)
    if isinstance(value, dict):
        return clean(value.get("name") or value.get("artistName"))
    return clean(value)


def make_track(title: Any, artist: Any = "", album: Any = "", duration: Any = "", uri: Any = "") -> dict[str, Any] | None:
    clean_title = clean(title)
    if not clean_title:
        return None
    if isinstance(album, dict):
        album = album.get("name") or album.get("albumName") or ""
    return {
        "title": clean_title,
        "artist": normalize_artist(artist),
        "album": clean(album),
        "duration_ms": parse_duration(duration),
        "uri": clean(uri),
    }


def extract_track(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    candidate = value
    for wrapper in ("track", "item"):
        nested = value.get(wrapper)
        if isinstance(nested, dict):
            candidate = nested
            break

    artist = (
        candidate.get("artists")
        or candidate.get("artistName")
        or candidate.get("artist_name")
        or candidate.get("artist")
        or candidate.get("Artist Name(s)")
        or ""
    )
    title = first(candidate, "trackName", "track_name", "Track Name", "title")
    if not title:
        # A plain "name" is only a track title when artist metadata is also present.
        if artist:
            title = first(candidate, "name")
    if not title:
        return None

    album = candidate.get("albumName") or candidate.get("album_name") or candidate.get("album") or ""
    duration = (
        candidate.get("duration_ms")
        or candidate.get("durationMs")
        or candidate.get("trackDurationMs")
        or candidate.get("duration")
    )
    uri = candidate.get("trackUri") or candidate.get("track_uri") or candidate.get("uri") or ""
    return make_track(title, artist, album, duration, uri)


def collect_tracks(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            parsed = extract_track(node)
            if parsed:
                found.append(parsed)
                return
            for child in node.values():
                if isinstance(child, (dict, list)):
                    walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(value)
    return found


def playlist_name(value: Any, fallback: str) -> str:
    if isinstance(value, dict):
        return first(value, "playlistName", "playlist_name", "name", "title") or fallback
    return fallback


def parse_csv_bytes(data: bytes, fallback_name: str) -> list[dict[str, Any]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")

    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel

    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows: list[dict[str, Any]] = []
    for raw in reader:
        row = {str(key or "").strip(): value for key, value in raw.items()}
        parsed = make_track(
            first(row, "Track Name", "Track", "Title", "Song Name", "Name"),
            first(row, "Artist Name(s)", "Artist Names", "Artist", "Artists", "Artist Name"),
            first(row, "Album Name", "Album"),
            first(row, "Track Duration (ms)", "Duration (ms)", "Duration", "Length"),
            first(row, "Track URI", "Spotify Track URI", "URI"),
        )
        if parsed:
            rows.append(parsed)
    return rows


def parse_json_playlists(data: bytes, fallback_name: str) -> list[dict[str, Any]]:
    try:
        payload = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return []

    raw_playlists: list[Any]
    if isinstance(payload, dict) and isinstance(payload.get("playlists"), list):
        raw_playlists = payload["playlists"]
    elif isinstance(payload, dict) and isinstance(payload.get("playlist"), dict):
        raw_playlists = [payload["playlist"]]
    else:
        raw_playlists = [payload]

    parsed_playlists: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_playlists, start=1):
        rows = collect_tracks(raw)
        if rows:
            name = playlist_name(raw, fallback_name if len(raw_playlists) == 1 else f"{fallback_name} {index}")
            parsed_playlists.append({"name": name, "tracks": rows})
    return parsed_playlists


def parse_upload(filename: str, data: bytes) -> list[dict[str, Any]]:
    suffix = Path(filename).suffix.casefold()
    fallback_name = Path(filename).stem.replace("_", " ").strip() or "Playlist"

    if suffix == ".csv":
        rows = parse_csv_bytes(data, fallback_name)
        return [{"name": fallback_name, "tracks": rows}] if rows else []

    if suffix == ".json":
        return parse_json_playlists(data, fallback_name)

    if suffix == ".zip" or data[:2] == b"PK":
        playlists: list[dict[str, Any]] = []
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                total_uncompressed = 0
                for info in archive.infolist():
                    if info.is_dir():
                        continue
                    member_suffix = Path(info.filename).suffix.casefold()
                    if member_suffix not in {".json", ".csv"}:
                        continue
                    if "playlist" not in Path(info.filename).name.casefold():
                        continue
                    total_uncompressed += info.file_size
                    if info.file_size > MAX_UPLOAD or total_uncompressed > MAX_UNCOMPRESSED:
                        raise HTTPException(413, "O conteúdo descomprimido do ZIP excede o limite de segurança.")
                    member_data = archive.read(info)
                    member_name = Path(info.filename).stem.replace("_", " ").strip() or fallback_name
                    if member_suffix == ".csv":
                        rows = parse_csv_bytes(member_data, member_name)
                        if rows:
                            playlists.append({"name": member_name, "tracks": rows})
                    else:
                        playlists.extend(parse_json_playlists(member_data, member_name))
        except zipfile.BadZipFile as exc:
            raise HTTPException(400, "O ZIP não parece ser válido.") from exc
        return playlists

    raise HTTPException(415, "Formato não suportado. Usa CSV, JSON ou ZIP.")


def get_ytmusic() -> YTMusic:
    if not AUTH_FILE.is_file():
        raise HTTPException(
            409,
            "Falta configurar a ligação ao YouTube Music. Consulta «Como ligar a minha conta» na página.",
        )
    try:
        return YTMusic(str(AUTH_FILE))
    except Exception as exc:
        raise HTTPException(502, "Não foi possível ler browser.json. Volta a configurar a autenticação.") from exc


class SelectedTrack(BaseModel):
    index: int = Field(ge=0, lt=MAX_TRACKS)
    video_id: str = Field(min_length=1, max_length=64)


class CreateRequest(BaseModel):
    import_id: str
    playlist_index: int = Field(default=0, ge=0)
    name: str = Field(min_length=1, max_length=100)
    selected: list[SelectedTrack] = Field(default_factory=list)


class UpdateRequest(BaseModel):
    import_id: str
    playlist_index: int = Field(default=0, ge=0)
    target_playlist: str = Field(min_length=5, max_length=512)
    selected: list[SelectedTrack] = Field(default_factory=list)


def selected_video_ids(import_id: str, playlist_index: int, selected: list[SelectedTrack]) -> list[str]:
    imported = imports.get(import_id)
    playlist_matches = matches.get(import_id, {}).get(playlist_index)
    if imported is None or playlist_matches is None:
        raise HTTPException(409, "Primeiro tens de analisar as correspondências desta playlist.")
    if playlist_index >= len(imported):
        raise HTTPException(400, "A playlist seleccionada já não está disponível.")

    selected_by_index = {item.index: item.video_id for item in selected}
    video_ids: list[str] = []
    for index, item in enumerate(playlist_matches):
        chosen_id = selected_by_index.get(index)
        if chosen_id and any(candidate["video_id"] == chosen_id for candidate in item["candidates"]):
            video_ids.append(chosen_id)

    if not video_ids:
        raise HTTPException(400, "Não há músicas seleccionadas para adicionar.")
    return video_ids


def extract_playlist_id(value: str) -> str:
    raw = value.strip()
    if "://" in raw:
        parsed = urlparse(raw)
        allowed_hosts = {"music.youtube.com", "youtube.com", "www.youtube.com", "m.youtube.com"}
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in allowed_hosts:
            raise HTTPException(400, "Usa um link do YouTube Music/YouTube ou o ID da playlist.")
        raw = parse_qs(parsed.query).get("list", [""])[0]

    if not re.fullmatch(r"[A-Za-z0-9_-]{5,128}", raw):
        raise HTTPException(400, "Não consegui reconhecer o ID. Cola o link da playlist ou apenas o valor depois de «list=».")
    return raw


def check_playlist_action(result: Any) -> None:
    if isinstance(result, dict):
        status_text = clean(result.get("status")).upper()
        if result.get("error") or "ERROR" in status_text or "FAIL" in status_text:
            raise RuntimeError("O YouTube Music devolveu um erro ao actualizar a playlist.")
    elif isinstance(result, str):
        status_text = result.upper()
        if "ERROR" in status_text or "FAIL" in status_text or "UNAUTHORIZED" in status_text:
            raise RuntimeError("O YouTube Music devolveu um erro ao actualizar a playlist.")


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    return {"connected": AUTH_FILE.is_file()}


@app.post("/api/import")
async def import_playlist(file: UploadFile = File(...)):
    filename = file.filename or "playlist"
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "O ficheiro excede o limite de 20 MB.")

    playlists = parse_upload(filename, data)
    if not playlists:
        raise HTTPException(
            400,
            "Não encontrei músicas neste ficheiro. Confirma se exportaste uma playlist e tenta CSV ou JSON.",
        )

    for playlist in playlists:
        if len(playlist["tracks"]) > MAX_TRACKS:
            raise HTTPException(
                413,
                f'A playlist «{playlist["name"]}» excede o limite de {MAX_TRACKS} faixas nesta versão.',
            )

    import_id = str(uuid.uuid4())
    imports[import_id] = playlists
    matches.pop(import_id, None)

    while len(imports) > MAX_ACTIVE_IMPORTS:
        oldest_id = next(iter(imports))
        imports.pop(oldest_id, None)
        matches.pop(oldest_id, None)

    return {
        "import_id": import_id,
        "playlists": [
            {"index": index, "name": playlist["name"], "count": len(playlist["tracks"])}
            for index, playlist in enumerate(playlists)
        ],
    }


@app.post("/api/preview/{import_id}")
def preview(import_id: str, playlist_index: int = 0):
    imported = imports.get(import_id)
    if imported is None:
        raise HTTPException(404, "Importação não encontrada. Importa o ficheiro novamente.")
    if playlist_index < 0 or playlist_index >= len(imported):
        raise HTTPException(400, "A playlist seleccionada não existe neste ficheiro.")

    yt = get_ytmusic()
    try:
        yt.get_library_playlists(limit=1)
    except Exception as exc:
        raise HTTPException(
            502,
            "A ligação ao YouTube Music falhou. Volta a configurar browser.json e confirma que a sessão continua válida.",
        ) from exc

    rows = imported[playlist_index]["tracks"]
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        query = " ".join(part for part in (row["title"], row["artist"]) if part)
        try:
            results = yt.search(query, filter="songs", limit=8)
        except Exception as exc:
            raise HTTPException(
                502,
                f'A pesquisa falhou na faixa «{row["title"]}». Confirma a ligação e tenta novamente.',
            ) from exc

        candidates: list[dict[str, Any]] = []
        for candidate in results or []:
            video_id = candidate.get("videoId")
            if not video_id:
                continue
            candidate_title = clean(candidate.get("title"))
            candidate_artists = normalize_artist(candidate.get("artists") or candidate.get("artist") or "")
            title_score = fuzz.token_set_ratio(row["title"], candidate_title)
            artist_score = fuzz.token_set_ratio(row["artist"], candidate_artists) if row["artist"] else 70
            score = title_score * 0.72 + artist_score * 0.28

            candidate_duration = candidate.get("duration_seconds")
            if row["duration_ms"] and candidate_duration:
                delta = abs(row["duration_ms"] / 1000 - float(candidate_duration))
                score -= min(delta * 0.8, 15)

            candidates.append({
                "title": candidate_title,
                "artists": candidate_artists,
                "video_id": str(video_id),
                "score": max(0, min(100, round(score))),
                "duration": clean(candidate.get("duration")),
            })

        candidates.sort(key=lambda item: item["score"], reverse=True)
        best = candidates[0] if candidates else None
        confidence = "high" if best and best["score"] >= 90 else "possible" if best and best["score"] >= 75 else "low"
        auto_selected = confidence == "high"
        output.append({
            "index": index,
            "source": row,
            "candidates": candidates[:5],
            "match": best if auto_selected else None,
            "matched": auto_selected,
            "auto_selected": auto_selected,
            "confidence": confidence,
        })
        time.sleep(0.08)

    matches.setdefault(import_id, {})[playlist_index] = output
    return {
        "tracks": output,
        "matched": sum(1 for item in output if item["matched"]),
        "total": len(output),
    }


@app.get("/api/search/{import_id}/{playlist_index}/{track_index}")
def manual_search(import_id: str, playlist_index: int, track_index: int, q: str = "", mode: str = "songs"):
    imported = imports.get(import_id)
    if imported is None:
        raise HTTPException(404, "Importação não encontrada. Importa o ficheiro novamente.")
    if playlist_index < 0 or playlist_index >= len(imported):
        raise HTTPException(400, "A playlist seleccionada não existe.")
    rows = imported[playlist_index]["tracks"]
    if track_index < 0 or track_index >= len(rows):
        raise HTTPException(400, "A faixa seleccionada não existe.")

    source = rows[track_index]
    query = q.strip() or " ".join(part for part in (source["title"], source["artist"]) if part)
    filters = {"songs": ("songs", query), "videos": ("videos", query), "lyrics": ("songs", query + " lyrics")}
    if mode not in filters:
        raise HTTPException(400, "Tipo de pesquisa inválido.")
    search_filter, search_query = filters[mode]

    try:
        yt = get_ytmusic()
        results = yt.search(search_query, filter=search_filter, limit=10)
    except Exception as exc:
        raise HTTPException(502, "A pesquisa manual falhou. Confirma a ligação ao YouTube Music.") from exc

    candidates = []
    for candidate in results or []:
        video_id = candidate.get("videoId")
        if not video_id:
            continue
        title = clean(candidate.get("title"))
        artists = normalize_artist(candidate.get("artists") or candidate.get("artist") or "")
        score = fuzz.token_set_ratio(source["title"], title) * 0.72
        score += (fuzz.token_set_ratio(source["artist"], artists) if source["artist"] else 70) * 0.28
        duration = candidate.get("duration_seconds")
        if source["duration_ms"] and duration:
            score -= min(abs(source["duration_ms"] / 1000 - float(duration)) * 0.8, 15)
        candidates.append({
            "title": title,
            "artists": artists,
            "video_id": str(video_id),
            "score": max(0, min(100, round(score))),
            "duration": clean(candidate.get("duration")),
            "result_type": clean(candidate.get("resultType")) or ("Vídeoclipe" if mode == "videos" else "Resultado"),
        })
    candidates.sort(key=lambda item: item["score"], reverse=True)
    visible = candidates[:10]
    # Permit the user-selected manual result in the playlist creation endpoint.
    playlist_matches = matches.setdefault(import_id, {}).setdefault(playlist_index, [])
    while len(playlist_matches) <= track_index:
        playlist_matches.append({"index": len(playlist_matches), "candidates": []})
    allowed = playlist_matches[track_index].setdefault("candidates", [])
    known_ids = {item["video_id"] for item in allowed}
    allowed.extend(item for item in visible if item["video_id"] not in known_ids)
    return {"query": search_query, "mode": mode, "candidates": visible}


@app.post("/api/create")
def create_playlist(request: CreateRequest):
    imported = imports.get(request.import_id)
    playlist_matches = matches.get(request.import_id, {}).get(request.playlist_index)
    if imported is None or playlist_matches is None:
        raise HTTPException(409, "Primeiro tens de analisar as correspondências desta playlist.")
    if request.playlist_index >= len(imported):
        raise HTTPException(400, "A playlist seleccionada já não está disponível.")

    name = request.name.strip()
    if not name:
        raise HTTPException(400, "Dá um nome à playlist.")

    if len(request.selected) > MAX_TRACKS:
        raise HTTPException(400, f"Não podes seleccionar mais de {MAX_TRACKS} faixas de uma vez.")

    video_ids = selected_video_ids(request.import_id, request.playlist_index, request.selected)

    yt = get_ytmusic()
    try:
        playlist_id = yt.create_playlist(name, "Imported with Sygnote", privacy_status="PRIVATE")
        if not isinstance(playlist_id, str) or not playlist_id:
            raise RuntimeError("O YouTube Music não devolveu um ID de playlist válido.")

        added = 0
        for start in range(0, len(video_ids), 50):
            batch = video_ids[start : start + 50]
            result = yt.add_playlist_items(playlist_id, batch, duplicates=True)
            if isinstance(result, dict):
                status_text = clean(result.get("status")).upper()
                if result.get("error") or "ERROR" in status_text or "FAIL" in status_text:
                    raise RuntimeError("O YouTube Music devolveu um erro ao adicionar um grupo de músicas.")
            elif isinstance(result, str):
                status_text = result.upper()
                if "ERROR" in status_text or "FAIL" in status_text or "UNAUTHORIZED" in status_text:
                    raise RuntimeError("O YouTube Music devolveu um erro ao adicionar um grupo de músicas.")
            added += len(batch)
    except Exception as exc:
        if "playlist_id" in locals() and isinstance(playlist_id, str) and playlist_id:
            url = f"https://music.youtube.com/playlist?list={playlist_id}"
            raise HTTPException(
                502,
                f"A playlist foi criada, mas ocorreu um erro ao adicionar as músicas. Abre {url} e confirma o conteúdo.",
            ) from exc
        raise HTTPException(502, "O YouTube Music não conseguiu criar a playlist. Confirma a ligação e tenta novamente.") from exc

    return {
        "url": f"https://music.youtube.com/playlist?list={playlist_id}",
        "count": added,
        "name": name,
        "privacy": "PRIVATE",
        "description": "Imported with Sygnote",
    }


@app.post("/api/update")
def update_existing_playlist(request: UpdateRequest):
    if len(request.selected) > MAX_TRACKS:
        raise HTTPException(400, f"Não podes seleccionar mais de {MAX_TRACKS} faixas de uma vez.")

    video_ids = selected_video_ids(request.import_id, request.playlist_index, request.selected)
    playlist_id = extract_playlist_id(request.target_playlist)
    yt = get_ytmusic()
    added = 0

    try:
        current = yt.get_playlist(playlist_id, limit=None)
        if not isinstance(current, dict) or not isinstance(current.get("tracks"), list):
            raise RuntimeError("Não foi possível ler as faixas da playlist. Confirma o link e as permissões da conta.")

        existing_counts = Counter(
            track.get("videoId")
            for track in current["tracks"]
            if isinstance(track, dict) and track.get("videoId")
        )

        requested_counts: Counter[str] = Counter()
        missing_ids: list[str] = []
        for video_id in video_ids:
            requested_counts[video_id] += 1
            if requested_counts[video_id] > existing_counts[video_id]:
                missing_ids.append(video_id)

        for start in range(0, len(missing_ids), 50):
            batch = missing_ids[start : start + 50]
            result = yt.add_playlist_items(playlist_id, batch, duplicates=True)
            check_playlist_action(result)
            added += len(batch)

    except Exception as exc:
        url = f"https://music.youtube.com/playlist?list={playlist_id}"
        if added:
            raise HTTPException(
                502,
                f"A playlist foi parcialmente actualizada: foram adicionadas {added} faixas. Abre {url} e confirma o conteúdo.",
            ) from exc
        raise HTTPException(
            502,
            "Não foi possível actualizar a playlist. Confirma que o link está correcto, que tens permissão para a editar e que a sessão continua válida.",
        ) from exc

    return {
        "url": f"https://music.youtube.com/playlist?list={playlist_id}",
        "name": clean(current.get("title")) or "Playlist existente",
        "added": added,
        "already_present": len(video_ids) - added,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
