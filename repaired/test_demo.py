"""The downloadable HTML must be reproducible without a private archive."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build_html
import data_paths
from update_data import TICKERS


class DemoTest(unittest.TestCase):
    def test_only_readers_fall_back_to_demo(self):
        with TemporaryDirectory() as tmp:
            archive = Path(tmp) / "data"
            with patch.multiple(data_paths, ARCHIVE=archive, STORE=Path(tmp) / "snapshots"):
                self.assertEqual(data_paths.get_analysis_dir(), data_paths.DEMO)
                self.assertEqual(data_paths.get_data_dir(), archive)
                archive.mkdir()
                self.assertEqual(data_paths.get_analysis_dir(), archive)

    def test_public_path_rejects_private_input(self):
        target = data_paths.DEMO.parent / "etf-lens.html"
        with self.assertRaises(ValueError), patch.object(build_html, "snapshot") as read:
            build_html.build(data_paths.ARCHIVE, target)
        read.assert_not_called()

    def test_missing_synthetic_label_is_rejected(self):
        with TemporaryDirectory() as tmp, patch.object(build_html, "DEMO", Path(tmp)):
            path = Path(tmp) / "sample.csv"
            path.write_text("title,source\nExample,unknown\n", encoding="utf8")
            with self.assertRaises(ValueError):
                list(build_html.read_csv(path))

    def test_demo_content_and_published_page(self):
        demo = data_paths.DEMO
        data = build_html.snapshot(demo)
        self.assertEqual(set(data["profiles"]), set(TICKERS))
        self.assertEqual(len(data["news"]), 255)
        self.assertTrue(all("[가상]" in text and not url and not original
                            for _, _, text, url, original in data["news"]))
        self.assertTrue(all(len(series) == 574 for series in data["prices"].values()))
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            target = Path(tmp) / "rebuilt.html"
            build_html.build(demo, target)
            self.assertEqual(target.read_text(encoding="utf8"),
                             (demo.parent / "etf-lens.html").read_text(encoding="utf8"))
