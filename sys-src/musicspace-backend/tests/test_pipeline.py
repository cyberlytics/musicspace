import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
from main import *
from gensim.models import Word2Vec
import pandas

class PlaylistCorpusMock():
    def __iter__(self):
        for mock_playlist in [["test1","test2"],["test","test3"],["test", "test4"]]:
            yield [mock_track for mock_track in mock_playlist]


def test_train_embedding_model():
    model = train_embedding_model(PlaylistCorpusMock(), save_model = False)
    assert isinstance(model, Word2Vec)

def test_compute_umap():
    model = train_embedding_model(PlaylistCorpusMock(), save_model = False)
    df = compute_umap(model)
    assert len(df.index) == 5

def test_process_file(monkeypatch, tmp_path):
    data = {"playlists": [{"tracks": [
        {"track_uri": "spotify:track:test1", "track_name": "Song A",
         "artist_name": "Artist", "artist_uri": "spotify:artist:x",
         "album_uri": "spotify:album:y"}
    ]}]}
    f = tmp_path / "slice.json"
    f.write_text(json.dumps(data))
    monkeypatch.setattr("main.CACHE_PATH", str(tmp_path))

    model = train_embedding_model(PlaylistCorpusMock(), save_model=False)
    coords_df = pd.DataFrame({"track_uri": ["test1"], "x": [0.1], "y": [0.2]})
    result = process_file("slice.json", coords_df, model)

    assert "track_uri" in result.columns
    assert "embedding" in result.columns
    assert result["track_uri"].iloc[0] == "test1"

def test_save_to_db(mocker):
    mock_insert = mocker.patch("main.insert_track")
    mock_db = mocker.MagicMock()
    songs = pd.DataFrame([{
        "track_uri": "abc", "track_name": "Song", "artist_name": "Artist",
        "artist_uri": "x", "album_uri": "y", "popularity": 5,
        "x": 0.1, "y": 0.2, "embedding": [0.1] * 40
    }])
    save_to_db(mock_db, songs)
    assert mock_insert.call_count == 1

def test_download_skips_if_exists(monkeypatch, tmp_path):
    (tmp_path / "file.json").touch()
    monkeypatch.setattr("main.CACHE_PATH", str(tmp_path))
    mock_download = monkeypatch.setattr("main.kagglehub.dataset_download", lambda x: None)
    download_dataset()  # shouldn't call kagglehub