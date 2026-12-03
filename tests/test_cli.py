from __future__ import annotations

import json

import pytest

from ipl_sentiment_trading.cli import main


def test_eval_auto_without_jev_key_stays_offline(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["eval", "74", "--sentiment", "auto"])
    assert exc.value.code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["sentiment_source"] == "vader"
    assert "ab" not in payload


def test_explicit_jev_without_key_is_actionable_error(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["analyze", "74", "--sentiment", "jev"])
    assert exc.value.code == 2
    assert "requires TYPESAFE_API_KEY or JEV_API_KEY" in capsys.readouterr().err


def test_trade_gate_without_key_is_actionable_error(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["analyze", "74", "--sentiment", "vader", "--trade-gate"])
    assert exc.value.code == 2
    assert "trade-gate requires" in capsys.readouterr().err


def test_reproducibility_metadata_records_data_override(tmp_path, monkeypatch):
    from pathlib import Path

    from ipl_sentiment_trading.cli import _git_reproducibility_metadata

    monkeypatch.setenv("IPL_DATA_DIR", str(tmp_path))
    metadata = _git_reproducibility_metadata(
        output_dir=Path("research-output"),
        data_dir=tmp_path,
    )
    assert metadata["data_dir"] == str(tmp_path)
    assert metadata["data_dir_env"] == str(tmp_path)
    assert metadata["output_dir"] == "research-output"
    assert metadata["git_dirty_scope"] == "worktree excluding experiment output directory"



def test_reproducibility_metadata_does_not_mask_overlapping_corpus(tmp_path):
    from pathlib import Path

    from ipl_sentiment_trading.cli import _git_reproducibility_metadata

    corpus = Path("data")
    output = corpus / "generated-reports"
    metadata = _git_reproducibility_metadata(output_dir=output, data_dir=corpus)
    assert metadata["git_dirty_scope"] == (
        "worktree including output directory because it overlaps the corpus"
    )

    nested_output = Path("research-output")
    nested_data = nested_output / "data"
    metadata = _git_reproducibility_metadata(output_dir=nested_output, data_dir=nested_data)
    assert metadata["git_dirty_scope"] == (
        "worktree including output directory because it overlaps the corpus"
    )
