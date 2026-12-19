import io
import json
import zipfile

from app import parse_duration, parse_upload


def spotify_track(title, artist, album="Album", duration=183000):
    return {
        "track": {
            "trackName": title,
            "artistName": artist,
            "albumName": album,
            "duration_ms": duration,
            "trackUri": "spotify:track:example",
        }
    }


def test_exportify_csv_parses_metadata_and_keeps_duplicates():
    csv_data = (
        "Track Name,Artist Name(s),Album Name,Duration (ms),Track URI\n"
        "Night Drive,Artist One,After Hours,183000,spotify:track:one\n"
        "Night Drive,Artist One,After Hours,183000,spotify:track:one\n"
    ).encode()

    playlists = parse_upload("export.csv", csv_data)

    assert len(playlists) == 1
    assert playlists[0]["name"] == "export"
    assert len(playlists[0]["tracks"]) == 2
    assert playlists[0]["tracks"][0]["title"] == "Night Drive"
    assert playlists[0]["tracks"][0]["artist"] == "Artist One"
    assert playlists[0]["tracks"][0]["duration_ms"] == 183000


def test_spotify_json_can_contain_multiple_playlists():
    payload = {
        "playlists": [
            {"name": "First list", "items": [spotify_track("Song A", "Artist A")]},
            {"name": "Second list", "items": [spotify_track("Song B", "Artist B")]},
        ]
    }

    playlists = parse_upload("MyData.json", json.dumps(payload).encode())

    assert [playlist["name"] for playlist in playlists] == ["First list", "Second list"]
    assert playlists[0]["tracks"][0]["title"] == "Song A"
    assert playlists[1]["tracks"][0]["title"] == "Song B"


def test_plain_spotify_json_uses_playlist_name():
    payload = {
        "name": "Late night",
        "items": [
            spotify_track("Track A", "Artist A"),
            spotify_track("Track B", "Artist B"),
        ],
    }

    playlists = parse_upload("Playlist1.json", json.dumps(payload).encode())

    assert len(playlists) == 1
    assert playlists[0]["name"] == "Late night"
    assert len(playlists[0]["tracks"]) == 2


def test_zip_keeps_playlists_separate():
    first = {"name": "Drive", "items": [spotify_track("Song A", "Artist A")]}
    second = {"name": "Focus", "items": [spotify_track("Song B", "Artist B")]}
    stream = io.BytesIO()

    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("MyData/Playlist1.json", json.dumps(first))
        archive.writestr("MyData/Playlist2.json", json.dumps(second))

    playlists = parse_upload("spotify-export.zip", stream.getvalue())

    assert [playlist["name"] for playlist in playlists] == ["Drive", "Focus"]
    assert playlists[0]["tracks"][0]["title"] == "Song A"
    assert playlists[1]["tracks"][0]["title"] == "Song B"


def test_duration_parser_accepts_milliseconds_and_clock_values():
    assert parse_duration("183000") == 183000
    assert parse_duration("3:03") == 183000
    assert parse_duration(183) == 183000
    assert parse_duration("") is None
