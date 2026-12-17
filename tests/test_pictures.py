from pathlib import Path

from PIL import Image

from factflow import cartoon, pictures


def _payload(name, licence="CC BY-SA 4.0", mime="image/jpeg"):
    return {"query": {"pages": {"1": {"title": name, "imageinfo": [{
        "mime": mime, "thumburl": "https://upload.wikimedia.org/x/pic.jpg", "descriptionurl": "https://commons.wikimedia.org/wiki/" + name,
        "extmetadata": {"LicenseShortName": {"value": licence}, "Artist": {"value": "A. Photographer"}}}]}}}}


SCRIPT = {"chapters": [{"id": "hook", "beats": [
    {"narration": "x", "visual": {"type": "scene", "picture": {"query": "Ripon Falls"}}},
    {"narration": "y", "visual": {"type": "scene"}}]}]}


def _jpeg(tmp_path):
    p = tmp_path / "src.jpg"
    Image.new("RGB", (800, 500), (200, 120, 60)).save(p)
    return p.read_bytes()


def test_fetch_downloads_credits_and_skips_beats_without_query(tmp_path):
    out = pictures.fetch_pictures(SCRIPT, tmp_path, fetcher=lambda u: _payload("File:A.jpg"), downloader=lambda u: _jpeg(tmp_path))
    assert list(out["pictures"]) == ["0:0"]
    entry = out["pictures"]["0:0"]
    assert "CC-BY-SA-4.0" in entry["credit"] and entry["review_status"] == "candidate_requires_human_check"
    assert Path(entry["path"]).exists() and pictures.load_manifest(tmp_path)["0:0"]["title"] == "File:A.jpg"


def test_disallowed_licence_gives_no_picture(tmp_path):
    out = pictures.fetch_pictures(SCRIPT, tmp_path, fetcher=lambda u: _payload("File:A.jpg", licence="All rights reserved"), downloader=lambda u: b"")
    assert out["pictures"] == {} and out["missing"]


def test_network_failure_is_reported_not_hidden(tmp_path):
    def boom(url):
        raise OSError("blocked")
    out = pictures.fetch_pictures(SCRIPT, tmp_path, fetcher=boom)
    assert out["pictures"] == {} and "blocked" in out["missing"][0]


def test_picture_scene_renders_and_differs_from_icon_scene(tmp_path):
    img = tmp_path / "p.img"
    img.write_bytes(_jpeg(tmp_path))
    manifest = {"0:0": {"path": str(img), "credit": "A, Wikimedia Commons, CC-BY-SA-4.0"}}
    scenes = cartoon.scenes_from_script(SCRIPT, manifest)
    assert scenes[0]["picture"] and scenes[0]["credit"].startswith("A,") and "picture" not in scenes[1]
    with_pic = cartoon.render_scene(scenes[0], 1.0, (540, 960))
    without = cartoon.render_scene({**scenes[0], "picture": None}, 1.0, (540, 960))
    assert with_pic.tobytes() != without.tobytes()
