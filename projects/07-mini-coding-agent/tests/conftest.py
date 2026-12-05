import shutil
from pathlib import Path

import pytest

from workspace import Workspace

SAMPLE_REPO = Path(__file__).resolve().parent.parent / "sample_repo"


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    root = tmp_path / "ws"
    shutil.copytree(SAMPLE_REPO, root)
    return Workspace(root)
