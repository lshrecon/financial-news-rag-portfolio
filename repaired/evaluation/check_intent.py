"""Compare Korean questions and explicit controls using freshly generated synthetic data."""
from contextlib import chdir
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "demo"))
import app
import data_paths
from generate import write_sample


def compare(dataset):
    suite = json.loads(Path(__file__).with_name("intent_cases.json").read_text(encoding="utf8"))
    if len(suite["cases"]) != 16:
        raise AssertionError("Expected 16 demo questions")

    def run(question, days, horizon):
        app.clear_result_cache()
        return app.analyze(dict(question=question, lookbackDays=days, horizon=horizon,
                                newsDate=suite["newsDate"], priceDate=suite["priceDate"],
                                mode="fast", version=dataset.name))

    empty = 0
    for case in suite["cases"]:
        actual = run(case["question"], case.get("initialDays", 7), 3)
        expected = run(case["query"], case["lookbackDays"], case["horizon"])
        if actual != expected or bool(actual["hits"]) != case["expectHits"]:
            raise AssertionError(case["question"])
        empty += not actual["hits"]
        print(case["question"], "→", len(actual["hits"]), flush=True)
    if not 0 < empty < len(suite["cases"]):
        raise AssertionError("The demo must exercise both matches and empty results")
    print(dataset.name, "matched", len(suite["cases"]), "empty", empty)


if __name__ == "__main__":
    with chdir(ROOT), TemporaryDirectory() as tmp:
        dataset = Path(tmp) / "synthetic"
        write_sample(dataset)
        # Both the server and notebook select a dataset. Never consult a personal archive.
        with patch.object(app, "get_data_dir", return_value=dataset), \
                patch.object(data_paths, "get_analysis_dir", return_value=dataset):
            compare(dataset)
