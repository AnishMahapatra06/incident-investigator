import pytest

from app.detector import detect
from app.simulate import simulate

@pytest.mark.parametrize("fault", ["bad_deploy", "traffic_spike"])
def test_finds_sudden_fault(fault):
    assert any(390 <= i["start"] <= 460 for i in detect(simulate(fault)))