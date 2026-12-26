import pytest

from sohbat_conductor.engine import Engine
from sohbat_conductor.probes import RuleSelector
from sohbat_conductor.testing import ScriptedSelector, make_config


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def engine() -> Engine:
    return Engine(make_config(), ScriptedSelector())


@pytest.fixture
def rules_engine() -> Engine:
    return Engine(make_config(), RuleSelector())
