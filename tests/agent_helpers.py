from osrs_agent.agent import build_agent
from osrs_agent.prices import FIXTURE_DIR, FixturePriceSource


def wl_agent(model, tmp_path):
    wl = tmp_path / "watchlist.json"
    return build_agent(model, FixturePriceSource(FIXTURE_DIR), watchlist_path=wl), wl
