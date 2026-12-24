from types import SimpleNamespace

import pytest

from pokerleague import recap


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_FILE", "ANTHROPIC_API_KEY_SECRET_ARN", "RECAP_PROVIDER", "RECAP_MODEL"):
        monkeypatch.delenv(var, raising=False)


FACTS = {
    "date": "2026-11-03", "players": 12, "prize_pool": 120.0,
    "finish": {"first": "Doug B", "second": "Corey L", "third": "Paul W", "fourth": "Dave B", "bubble": "John P", "first_out": "Heather B"},
    "winnings_including_any_bounty": {"Doug B": 51.0, "Corey L": 41.0, "Paul W": 18.0, "Dave B": 10.0},
    "bounty": {"target_last_weeks_winner": "Suzanne B", "collected_by": ["Corey L"], "worth": 10.0,
               "next_week_bounty_worth": 10.0, "next_week_target": "Doug B"},
    "season_top5": [{"rank": 1, "name": "Corey L", "points": 42}],
}


def test_key_from_file_and_placeholder_rejected(tmp_path, monkeypatch):
    f = tmp_path / "key"
    f.write_text("REPLACE_ME\n")
    monkeypatch.setenv("ANTHROPIC_API_KEY_FILE", str(f))
    assert recap._api_key()[0] is None
    f.write_text("sk-ant-test123\n")
    assert recap._api_key()[0] == "sk-ant-test123"


def test_no_key_uses_template():
    result = recap.generate_recap(FACTS)
    assert result["source"] == "template" and "no Anthropic API key" in result["reason"]
    assert "Doug B ($51)" in result["text"]


def test_anthropic_call_shape(monkeypatch):
    calls = {}

    class FakeMessages:
        def create(self, **kwargs):
            calls.update(kwargs)
            return SimpleNamespace(stop_reason="end_turn", model=kwargs["model"],
                                   content=[SimpleNamespace(type="text", text="Doug took it down.")])

    class FakeClient:
        def __init__(self, api_key):
            calls["api_key"] = api_key
            self.beta = SimpleNamespace(messages=FakeMessages())

    import anthropic
    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake")
    result = recap.generate_recap(FACTS)
    assert result == {"text": "Doug took it down.", "source": "claude", "model": "claude-opus-5-5"}
    assert calls["fallbacks"] == "default" and calls["betas"] == ["server-side-fallback-2026-07-01"]
    assert "Doug B" in calls["messages"][0]["content"] and "@" not in calls["messages"][0]["content"]


def test_by_street_says_who_was_ahead():
    streets = recap._by_street({"Paul W": ["3♥", "3♠"], "Doug B": ["6♣", "7♣"]}, ["5♥", "6♥", "9♠", "6♠", "10♦"])
    chance = {st: {p: int(v.split(", ")[1].split("%")[0]) for p, v in held.items()} for st, held in streets.items()}
    assert chance["flop"]["Doug B"] > 50 > chance["flop"]["Paul W"]
    assert streets["river"] == {"Paul W": "Two Pair, 0% to win", "Doug B": "Three of a Kind, 100% to win"}


def test_by_street_skipped_without_full_cards():
    assert recap._by_street({"Paul W": [], "Doug B": ["6♣", "7♣"]}, ["5♥", "6♥", "9♠", "6♠", "10♦"]) == {}
    assert recap._by_street({"Paul W": ["3♥", "3♠"], "Doug B": ["6♣", "7♣"]}, ["5♥", "6♥", "9♠"]) == {}


def test_facts_count_all_showdowns_not_just_the_selection():
    showdown = {"street": "preflop", "pot": 10, "board": [], "players": []}
    record = {"date": "2026-11-03", "season": 2026, "status": "draft", "placings": {}, "payouts": {}, "bounty": {},
              "allin_showdowns": [{**showdown, "suckout": i < 7} for i in range(23)]}
    facts = recap.build_facts(record, [], {})
    assert facts["allin_showdown_totals"] == {"showdowns": 23, "won_with_35_percent_chance_or_less": 7}
    assert len(facts["allin_showdowns_selected"]) == 6


def test_knockout_says_who_was_ahead_when_the_chips_went_in():
    record = {"date": "2026-11-03", "season": 2026, "status": "draft", "placings": {}, "payouts": {}, "bounty": {},
              "knockouts": [{"minute": 20, "victim": "h", "by": ["d"], "victim_cards": ["A♠", "Q♠"], "by_cards": {"d": ["8♦", "8♠"]},
                             "board": ["Q♥", "9♣", "A♦", "J♣", "10♠"], "winning_hand": "Straight, Q High", "hand": "log#23"}],
              "allin_showdowns": [{"hand": "log#23", "street": "preflop", "pot": 10, "board": [], "suckout": False,
                                   "players": [{"pid": "d", "cards": [], "equity": 0.521, "won": True},
                                               {"pid": "h", "cards": [], "equity": 0.479, "won": False}]}]}
    facts = recap.build_facts(record, [], {"h": "Heather B", "d": "Doug B"})
    assert facts["knockouts_in_order"][0]["when_all_in"] == {"showdown_number": 1, "street": "preflop", "chance_to_win": {"Doug B": "52%", "Heather B": "48%"}}
