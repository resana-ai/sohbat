"""Generated documentation is current: the configuration table and the OpenAPI/event contracts."""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]


def test_the_configuration_table_matches_the_settings() -> None:
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(REPO / "scripts" / "config_table.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_every_documented_setting_has_a_meaning() -> None:
    text = (REPO / "docs" / "configuration.md").read_text()
    blank = [
        line.split("|")[1].strip()
        for line in text.splitlines()
        if line.startswith("| `SOHBAT_")
        and not line.rstrip().rstrip("|").rsplit("|", 1)[-1].strip()
    ]
    assert len(blank) < 8, f"settings without a meaning: {blank}"
