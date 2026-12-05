from main import main


def test_demo_runs_offline(capsys, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    for mode in ("bm25", "vector", "hybrid", "agentic"):
        main(["--mode", mode, "What is reciprocal rank fusion?"])
    out = capsys.readouterr().out
    assert "Citations: retrieval#" in out
