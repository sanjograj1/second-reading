import pytest

from second_reading import company
from second_reading.cli import KNOWN
from second_reading.interpreters import SavedInterpreter
from second_reading.service import SecondReading
from second_reading.warehouse import Warehouse


@pytest.fixture(scope="session")
def warehouse(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "tandem.db"
    company.build(path)
    return Warehouse(path)


@pytest.fixture
def service(warehouse):
    return SecondReading(warehouse, SavedInterpreter(), KNOWN)
