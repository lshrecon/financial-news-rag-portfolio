"""Select an immutable local dataset shared by the notebook, server and HTML builder."""
from pathlib import Path
import re
import shutil
import tempfile
from datetime import datetime, timezone
from uuid import uuid4

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "data"
DEMO = HERE.parent / "demo" / "synthetic"
STORE = HERE / "snapshots"
FILES = ("naver_economy_news_clean.csv", "price_long_3y.csv", "etf_profile.csv")


def get_data_dir():
    marker = STORE / "current.txt"
    if not marker.exists():
        return ARCHIVE
    name = marker.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{12}", name):
        raise ValueError("갱신된 자료의 버전 정보를 읽을 수 없습니다.")
    active = STORE / name
    if not all((active / f).is_file() for f in FILES):
        raise FileNotFoundError("갱신된 자료에서 필요한 CSV 파일이 누락되었습니다.")
    return active


def get_analysis_dir():
    """Only readers may fall back to the demo. Collectors always use get_data_dir."""
    selected = get_data_dir()
    if selected == ARCHIVE and not ARCHIVE.exists():
        return DEMO
    return selected


def publish_snapshot(stage: Path):
    """Call while holding the update lock. Preserve the last working files on errors."""
    from build_html import build, OUTPUT

    STORE.mkdir(exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:12]
    marker = STORE / "current.txt"
    previous = marker.read_bytes() if marker.exists() else None
    with tempfile.TemporaryDirectory(dir=STORE) as scratch:
        folder = Path(scratch)
        target = folder / name
        target.mkdir()
        for filename in FILES:
            shutil.copyfile(stage / filename, target / filename)
        page = folder / OUTPUT.name
        build(target, page)
        pointer = folder / "current.txt"
        pointer.write_text(name, encoding="ascii")
        target.replace(STORE / name)
        pointer.replace(marker)
        try:
            page.replace(OUTPUT)
        except OSError:
            if previous is None:
                marker.replace(pointer)
            else:
                pointer.write_bytes(previous)
                pointer.replace(marker)
            raise
