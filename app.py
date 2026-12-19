from __future__ import annotations

import csv
import io
import json
import re
import uuid
import zipfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from rapidfuzz import fuzz
from ytmusicapi import YTMusic

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
AUTH_FILE = ROOT / "browser.json"
MAX_UPLOAD = 20 * 1024 * 1024

app = FastAPI(title="Sygnote", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
imports: dict[str, list[dict[str, Any]]] = {}
matches: dict[str, list[dict[str, Any]]] = {}


def clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(str(x) for x in value if x)
    return str(value).strip()


def first(item: dict, *keys: str) -> str:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return clean(value)
    return ""


def track(title: Any, artist: Any = "", album: Any = "", duration: Any = "", uri: Any = "") -> dict:
    return {
        "title": clean(title),
        "artist": clean(artist),
        "album": clean(album),
        "duration_ms": parse_duration(duration),
        "uri": clean(uri),
    }


def parse_duration(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        n = int(float(value))
        return n if n > 0 else None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    parts = text.split(":")
    try:
        seconds = sum(int(part) * (60 ** (len(parts) - i - 1)) for i, part in enumerate(parts))
        return seconds * 1000 if seconds > 0 else None
    except ValueError:
        return None


def normalize_csv(text: str) -> list[dict]:
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows = []
    for raw in reader:
        row = {str(k or "").strip().lower(): v for k, v in raw.items()}
        title = first(row, "track name", "track", "title", "song name", "name")
        artist = first(row, "artist name(s)", "artist names", "artist", "artists", "artist name")
        if title and title.lower() not in {"track name", "title"}:
            rows.append(track(title, artist, first(row, "album name", "album"), first(row, "duration (ms)", "duration", "length"), first(row, "track uri", "uri", "spotify track uri")))
    return rows


def walk_json(value: Any, found: list[dict]) -> None:
    if isinstance(value, dict):
        # Spotify account-data playlist export format
        title = first(value, "trackName", "track_name", "name") if any(k in value for k in ("trackName", "track_name")) else ""
        artist = first(value, "artistName", "artist_name", "artist")
        if title and (artist or "trackUri" in value or "track_uri" in value):
            found.append(track(title, artist, first(value, "albumName", "album_name", "album"), first(value, "duration", "durationMs", "duration_ms"), first(value, "trackUri", "track_uri")))
        # Export formats that wrap a track object
        for key in ("track", "item"):
            child = value.get(key)
            if isinstance(child, dict):
                title2 = first(child, "name", "title", "trackName")
                if title2:
                    artists = child.get("artists") or child.get("artist") or child.get("artistName")
                    if isinstance(artists, list):
                        artists = [a.get("name", "") if isinstance(a, dict) else a for a in artists]
                    album = child.get("album", "")
                    if isinstance(album, dict):
                        album = album.get("name", "")
                    found.append(track(title2, artists, album, child.get("duration_ms") or child.get("durationMs"), child.get("uri")))
        for child in value.values():
            if isinstance(child, (dict, list)):
                walk_json(child, found)
    elif isinstance(value, list):
        for child in value:
            walk_json(child, found)


def parse_json_bytes(data: bytes) -> list[dict]:
    try:
        payload = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return []
    found: list[dict] = []
    walk_json(payload, found)
    return found


def parse_upload(filename: str, data: bytes) -> list[dict]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        try:
            return normalize_csv(data.decode("utf-8-sig"))
        except UnicodeDecodeError:
            return normalize_csv(data.decode("cp1252", errors="replace"))
    if suffix == ".json":
        return parse_json_bytes(data)
    if suffix == ".zip" or data[:2] == b"PK":
        all_tracks: list[dict] = []
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                total_uncompressed = 0
                for info in archive.infolist():
                    # Only inspect JSON playlist exports; never extract archive paths.
                    if info.is_dir() or not info.filename.lower().endswith(".json"):
                        continue
                    name = Path(info.filename).name.lower()
                    if "playlist" not in name:
                        continue
                    total_uncompressed += info.file_size
                    # Protect against ZIP bombs and unexpectedly large archives.
                    if info.file_size > MAX_UPLOAD or total_uncompressed > 40 * 1024 * 1024:
                        raise HTTPException(413, "O conteúdo descomprimido do ZIP excede o limite de segurança.")
                    all_tracks.extend(parse_json_bytes(archive.read(info)))
        except zipfile.BadZipFile:
            raise HTTPException(400, "O ZIP não parece ser válido.")
        return all_tracks
    raise HTTPException(415, "Formato não suportado. Usa CSV, JSON ou ZIP.")


def dedupe(rows: list[dict]) -> list[dict]:
    result, seen = [], set()
    for row in rows:
        key = (row["title"].casefold(), row["artist"].casefold(), row["album"].casefold())
        if row["title"] and key not in seen:
            seen.add(key)
            result.append(row)
    return result


def get_ytmusic() -> YTMusic:
    if not AUTH_FILE.exists():
        raise HTTPException(409, "Falta configurar a ligação ao YouTube Music. Consulta a secção Ligar à conta.")
    try:
        return YTMusic(str(AUTH_FILE))
    except Exception as exc:
        raise HTTPException(502, f"Não foi possível autenticar no YouTube Music: {exc}") from exc


class CreateRequest(BaseModel):
    import_id: str
    name: str
    selected: list[str]


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    return {"connected": AUTH_FILE.exists()}


@app.post("/api/import")
async def import_playlist(file: UploadFile = File(...)):
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "O ficheiro excede o limite de 20 MB.")
    rows = dedupe(parse_upload(file.filename or "playlist", data))
    if not rows:
        raise HTTPException(400, "Não encontrei músicas neste ficheiro. Confirma se exportaste uma playlist e tenta CSV ou JSON.")
    import_id = str(uuid.uuid4())
    imports[import_id] = rows
    return {"import_id": import_id, "count": len(rows), "tracks": rows[:5], "suggested_name": Path(file.filename or "Playlist").stem}


@app.post("/api/preview/{import_id}")
def preview(import_id: str):
    rows = imports.get(import_id)
    if rows is None:
        raise HTTPException(404, "Importação não encontrada. Importa o ficheiro novamente.")
    yt = get_ytmusic()
    output = []
    for index, row in enumerate(rows):
        query = " ".join(x for x in (row["title"], row["artist"]) if x)
        try:
            results = yt.search(query, filter="songs", limit=8)
        except Exception:
            results = []
        best, best_score = None, 0
        for candidate in results:
            candidate_title = clean(candidate.get("title"))
            candidate_artists = ", ".join(a.get("name", "") for a in candidate.get("artists", []) if isinstance(a, dict))
            title_score = fuzz.token_set_ratio(row["title"], candidate_title)
            artist_score = fuzz.token_set_ratio(row["artist"], candidate_artists) if row["artist"] else 70
            score = title_score * 0.72 + artist_score * 0.28
            if row["duration_ms"] and candidate.get("duration_seconds"):
                delta = abs(row["duration_ms"] / 1000 - candidate["duration_seconds"])
                score -= min(delta * 0.8, 15)
            if score > best_score:
                best, best_score = candidate, score
        if best and best_score >= 48:
            output.append({
                "index": index,
                "source": row,
                "match": {
                    "title": best.get("title", ""),
                    "artists": ", ".join(a.get("name", "") for a in best.get("artists", []) if isinstance(a, dict)),
                    "video_id": best.get("videoId"),
                    "score": round(best_score),
                },
                "matched": bool(best.get("videoId")),
            })
        else:
            output.append({"index": index, "source": row, "match": None, "matched": False})
    matches[import_id] = output
    return {"tracks": output, "matched": sum(1 for x in output if x["matched"]), "total": len(output)}


@app.post("/api/create")
def create_playlist(request: CreateRequest):
    if request.import_id not in matches:
        raise HTTPException(409, "Primeiro tens de analisar as correspondências.")
    name = request.name.strip()
    if not name:
        raise HTTPException(400, "Dá um nome à playlist.")
    selected = set(request.selected)
    video_ids = []
    for item in matches[request.import_id]:
        if item["matched"] and item["match"] and item["match"]["video_id"] in selected:
            video_ids.append(item["match"]["video_id"])
    if not video_ids:
        raise HTTPException(400, "Não há músicas seleccionadas para adicionar.")
    yt = get_ytmusic()
    try:
        playlist_id = yt.create_playlist(name, "Imported with Sygnote", privacy_status="PRIVATE")
        yt.add_playlist_items(playlist_id, video_ids)
    except Exception as exc:
        raise HTTPException(502, f"O YouTube Music não conseguiu criar a playlist: {exc}") from exc
    return {"url": f"https://music.youtube.com/playlist?list={playlist_id}", "count": len(video_ids), "name": name}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
