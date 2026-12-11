from bkabrechnung import updater


def test_versionen():
    assert updater.version_aus_tag("v0.3.0-build7") == ((0, 3, 0), 7)
    assert updater.version_aus_tag("build-7") is None
    assert ((0, 3, 0), 7) > ((0, 2, 0), 9) and ((0, 2, 0), 5) > ((0, 2, 0), 4)
    assert updater.version_text(((0, 3, 0), 7)) == "0.3.0 (Build 7)"


def test_token_lokal(tmp_path):
    from bkabrechnung.db import DB
    db = DB(tmp_path / "t.sqlite")
    updater.token_speichern(db, "github_pat_abc")
    assert "github_pat_abc" not in db.einstellung("update_token")
    assert updater.token_laden(db) == "github_pat_abc"
