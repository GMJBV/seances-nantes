import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from seances.config import charger_config  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return charger_config()


@pytest.fixture
def paris(cfg):
    def _dt(texte: str) -> datetime:
        return datetime.fromisoformat(texte).replace(tzinfo=cfg.fuseau)
    return _dt
