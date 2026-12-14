"""Run the public regression suite from the repository root, without external APIs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CODE = ROOT / "repaired"


def verify_manifest():
    manifest = json.loads((ROOT / "MANIFEST.json").read_text(encoding="utf8"))
    for name, expected in manifest["sha256"].items():
        data = (ROOT / name).read_bytes()
        if not name.endswith(".png") and not name.startswith("legacy/"):
            data = data.replace(b"\r\n", b"\n")
        if sha256(data).hexdigest() != expected:
            raise SystemExit(f"Unexpected file contents: {name}")
    print(f"SHA-256 verified for {len(manifest['sha256'])} files", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="also compare with release hashes")
    if parser.parse_args().verify:
        verify_manifest()
    python = [sys.executable, "-B", "-X", "utf8"]
    subprocess.run([*python, "demo/generate.py"], cwd=ROOT, check=True)
    subprocess.run([*python, "-m", "unittest", "discover", "-s", "."], cwd=CODE, check=True)
    for suite in sorted(CODE.glob("test_*.js")):
        subprocess.run(["node", suite.name], cwd=CODE, check=True)
