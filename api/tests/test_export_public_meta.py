"""packages/meta/meta.json and the schema are current with the API's model (T6.1)."""

import json

from scripts import export_public_meta


def test_committed_meta_matches_the_model():
    """The committed meta.json is exactly what the model produces now."""
    committed = export_public_meta.META_FILE.read_text(encoding="utf-8")
    assert committed == export_public_meta.meta_text()


def test_committed_schema_matches_the_api():
    """The committed OpenAPI schema is exactly what the app produces now."""
    committed = export_public_meta.OPENAPI_FILE.read_text(encoding="utf-8")
    assert committed == export_public_meta.openapi_text()


def test_check_mode_reports_a_stale_file(tmp_path, monkeypatch, capsys):
    """--check fails and names the file when it differs, and writes nothing."""
    stale = tmp_path / "meta.json"
    stale.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(export_public_meta, "META_FILE", stale)
    monkeypatch.setattr(export_public_meta.config, "ROOT", tmp_path)
    monkeypatch.setattr(export_public_meta, "OPENAPI_FILE", tmp_path / "openapi.json")
    (tmp_path / "openapi.json").write_text(export_public_meta.openapi_text(), encoding="utf-8")
    assert export_public_meta.main(["--check"]) == 1
    assert "OUT OF DATE meta.json" in capsys.readouterr().out
    assert stale.read_text(encoding="utf-8") == "{}\n"


def test_meta_holds_only_public_texts():
    """meta.json has exactly the public fields: no settings, keys or URLs with parameters."""
    meta = json.loads(export_public_meta.meta_text())
    assert set(meta) == {"version", "ai_notice", "ai_badge", "ai_warning", "attributions"}
    assert "?" not in json.dumps(meta)
