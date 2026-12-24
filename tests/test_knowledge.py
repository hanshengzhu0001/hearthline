from wechat_ai.knowledge import Knowledge


def make(tmp_path):
    (tmp_path / "JEPA/local-records").mkdir(parents=True)
    (tmp_path / "JEPA/a.md").write_text("latent alignment between world models")
    (tmp_path / "JEPA/local-records/b.md").write_text("latent secret")
    (tmp_path / "JEPA/Offer Letter - X.txt").write_text("latent salary")
    return Knowledge(tmp_path / "k.db", tmp_path, ("JEPA",))


def test_private_paths_are_excluded(tmp_path):
    k = make(tmp_path)
    assert k.refresh()["files"] == 1
    assert [h["path"] for h in k.search("latent")] == ["JEPA/a.md"]


def test_changed_and_deleted_files(tmp_path):
    k = make(tmp_path)
    k.refresh()
    assert k.refresh()["updated"] == 0
    (tmp_path / "JEPA/a.md").unlink()
    k.refresh()
    assert k.search("latent") == []


def test_query_syntax_is_harmless(tmp_path):
    k = make(tmp_path)
    k.refresh()
    assert k.search('"latent" OR (NEAR') and k.search("a") == []
