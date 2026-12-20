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


def test_create_request_preserves_selected_duplicate_rows(monkeypatch):
    import app as sygnote

    class FakeYTMusic:
        def __init__(self):
            self.created = None
            self.batches = []

        def create_playlist(self, title, description, privacy_status):
            self.created = (title, description, privacy_status)
            return "PL_test"

        def add_playlist_items(self, playlist_id, video_ids, duplicates):
            self.batches.append((playlist_id, video_ids, duplicates))
            return "STATUS_SUCCEEDED"

    fake = FakeYTMusic()
    import_id = "test-import"

    monkeypatch.setitem(
        sygnote.imports,
        import_id,
        [{"name": "Repeat test", "tracks": [{}, {}]}],
    )
    monkeypatch.setitem(
        sygnote.matches,
        import_id,
        {
            0: [
                {"candidates": [{"video_id": "same-video"}]},
                {"candidates": [{"video_id": "same-video"}]},
            ]
        },
    )
    monkeypatch.setattr(sygnote, "get_ytmusic", lambda: fake)

    request = sygnote.CreateRequest(
        import_id=import_id,
        playlist_index=0,
        name="Repeat test",
        selected=[
            {"index": 0, "video_id": "same-video"},
            {"index": 1, "video_id": "same-video"},
        ],
    )
    result = sygnote.create_playlist(request)

    assert fake.created == ("Repeat test", "Imported with Sygnote", "PRIVATE")
    assert fake.batches == [("PL_test", ["same-video", "same-video"], True)]
    assert result["count"] == 2
    assert result["privacy"] == "PRIVATE"



def test_update_adds_only_missing_tracks_and_respects_duplicate_counts(monkeypatch):
    import app as sygnote

    class FakeYTMusic:
        def __init__(self):
            self.batches = []

        def get_playlist(self, playlist_id, limit):
            assert playlist_id == "PL_test123"
            assert limit is None
            return {"title": "My existing list", "tracks": [{"videoId": "video-b"}]}

        def add_playlist_items(self, playlist_id, video_ids, duplicates):
            self.batches.append((playlist_id, video_ids, duplicates))
            return "STATUS_SUCCEEDED"

    fake = FakeYTMusic()
    import_id = "update-import"
    monkeypatch.setitem(sygnote.imports, import_id, [{"name": "Source", "tracks": [{}, {}, {}]}])
    monkeypatch.setitem(
        sygnote.matches,
        import_id,
        {
            0: [
                {"candidates": [{"video_id": "video-a"}]},
                {"candidates": [{"video_id": "video-b"}]},
                {"candidates": [{"video_id": "video-b"}]},
            ]
        },
    )
    monkeypatch.setattr(sygnote, "get_ytmusic", lambda: fake)

    request = sygnote.UpdateRequest(
        import_id=import_id,
        playlist_index=0,
        target_playlist="https://music.youtube.com/playlist?list=PL_test123",
        selected=[
            {"index": 0, "video_id": "video-a"},
            {"index": 1, "video_id": "video-b"},
            {"index": 2, "video_id": "video-b"},
        ],
    )
    result = sygnote.update_existing_playlist(request)

    assert fake.batches == [("PL_test123", ["video-a", "video-b"], True)]
    assert result["added"] == 2
    assert result["already_present"] == 1
    assert result["name"] == "My existing list"


def test_update_does_not_add_tracks_that_are_already_present(monkeypatch):
    import app as sygnote

    class FakeYTMusic:
        def __init__(self):
            self.add_called = False

        def get_playlist(self, playlist_id, limit):
            return {"title": "Already current", "tracks": [{"videoId": "video-a"}]}

        def add_playlist_items(self, playlist_id, video_ids, duplicates):
            self.add_called = True
            return "STATUS_SUCCEEDED"

    fake = FakeYTMusic()
    import_id = "no-change-import"
    monkeypatch.setitem(sygnote.imports, import_id, [{"name": "Source", "tracks": [{}]}])
    monkeypatch.setitem(
        sygnote.matches,
        import_id,
        {0: [{"candidates": [{"video_id": "video-a"}]}]},
    )
    monkeypatch.setattr(sygnote, "get_ytmusic", lambda: fake)

    request = sygnote.UpdateRequest(
        import_id=import_id,
        target_playlist="PL_test123",
        selected=[{"index": 0, "video_id": "video-a"}],
    )
    result = sygnote.update_existing_playlist(request)

    assert fake.add_called is False
    assert result["added"] == 0
    assert result["already_present"] == 1


def test_playlist_id_accepts_only_youtube_playlist_links_or_ids():
    import pytest
    from fastapi import HTTPException
    from app import extract_playlist_id

    assert extract_playlist_id("https://music.youtube.com/playlist?list=PL_test123&si=abc") == "PL_test123"
    assert extract_playlist_id("PL_test123") == "PL_test123"
    with pytest.raises(HTTPException):
        extract_playlist_id("https://example.com/playlist?list=PL_test123")
