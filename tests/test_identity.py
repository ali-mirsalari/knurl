"""The names in data/ must match the constants the program uses."""
from pathlib import Path
from types import SimpleNamespace

from knurl import APP_ID, BUS_NAME

DATA = Path(__file__).parent.parent / "data"


def test_data_files_use_the_program_ids():
    assert f"\nIcon={APP_ID}\n" in (DATA / f"{APP_ID}.desktop").read_text()
    assert (DATA / f"{APP_ID}.svg").exists()
    assert f"\nName={BUS_NAME}\n" in (DATA / f"{BUS_NAME}.service").read_text()
    assert f"\nBusName={BUS_NAME}\n" in (DATA / "knurl.service").read_text()


def test_own_window_does_not_switch_profile():
    from knurl.agent import Agent
    seen = []
    agent = SimpleNamespace(engine=SimpleNamespace(set_app=None, submit=lambda _call, app: seen.append(app)))
    for app in (APP_ID, "knurl", "firefox"):
        Agent._window(agent, app)
    assert seen == ["firefox"]
