"""This service does not start in production with a missing or a development secret."""

from pathlib import Path

import pytest

from sohbat_conductor.settings import Settings

BASE = {"platform_client_secret": "x" * 40}


@pytest.mark.parametrize("env", ["staging", "prod"])
@pytest.mark.parametrize("value", ["", "dev-only-secret", "change-me-now", "sohbat-api-dev-secret"])
def test_a_missing_or_development_secret_is_refused(env: str, value: str) -> None:
    given = {**BASE, "platform_client_secret": value}
    with pytest.raises(ValueError, match="platform_client_secret") as refused:
        Settings(_env_file=None, env=env, **given)  # type: ignore[call-arg, arg-type]
    assert not value or value not in str(refused.value)
    assert Settings(_env_file=None, env="dev", **given).env == "dev"  # type: ignore[call-arg, arg-type]


def test_real_secrets_are_accepted() -> None:
    assert Settings(_env_file=None, env="prod", **BASE).env == "prod"  # type: ignore[call-arg, arg-type]


def test_production_does_not_start_without_the_prompt_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(
        "SOHBAT_PROMPTS_DIR", str(tmp_path)
    )  # an image or a copy that lost the folder
    with pytest.raises(ValueError, match="SOHBAT_PROMPTS_DIR has no file for the prompts"):
        Settings(_env_file=None, env="prod", **BASE)  # type: ignore[call-arg, arg-type]
    assert Settings(_env_file=None, env="dev", **BASE).env == "dev"  # type: ignore[call-arg, arg-type]
