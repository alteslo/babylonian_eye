import pytest


@pytest.fixture(autouse=True)
def _clear_babylonian_eye_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BABYLONIAN_EYE_HOME", raising=False)
