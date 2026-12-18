import polars as pl
import pytest

from analysis.demo_parser import opening_balances
from analysis.research import economic_decisions


def match(buys, *, winners=None, enemy=None, start=5, cut=None):
    rounds = [{"round": i, "winner": winners[i - start] if winners else "B", "teams": {
        "A": {"buy": buy, "equipment": 1500},
        "B": {"buy": enemy or "full", "equipment": i * 1000}}} for i, buy in enumerate(buys, start)]
    numbers = [r["round"] for r in rounds]
    return {"rounds": rounds, "sections": [{"rounds": n} for n in
            ([numbers] if cut is None else [numbers[:cut], numbers[cut:]])]}


def choices(game, cash=None, team="A"):
    return economic_decisions(game, team, cash or {})["segments"]


@pytest.mark.parametrize("first", ["full", "force", "half", "pistol"])
def test_transition_anchors_the_loss_and_does_not_repeat(first):
    game = match([first, "eco", "eco", "half"])
    seq, = choices(game)
    assert seq["rows"] == [{"round": 5, "eco_end": 7}]
    assert seq["priority"] == 2
    assert not choices(match([first, "eco"], cut=1))
    assert not choices(match([first, "force"]))
    assert not choices(match([first, None, "eco"], winners=["B", None, "A"], enemy="half"))
    assert not choices(match([first, "eco"], winners=[None, "B"]))
    assert choices(match([first, "eco", "full"]))[0]["rows"][0]["eco_end"] == 6


def test_nonconsecutive_and_overtime():
    game = match(["full", "eco"], start=27, cut=1)
    assert choices(game) == []
    game["sections"] = [{"rounds": [27, 29]}]
    game["rounds"][1]["round"] = 29
    assert choices(game) == []


def test_opposing_views_and_secondary_reasons():
    game = match(["full", "eco"], enemy="force")
    row, = choices(game)[0]["rows"]
    assert (row["round"], row["upset"], row["eco_end"]) == (5, "B", 6)
    assert choices(game, team="B")[0]["rows"][0]["upset"] == "B"
    game = match(["pistol", "eco"], winners="BA", start=13)
    seq, = choices(game)
    assert [r["round"] for r in seq["rows"]] == [13, 14]
    assert seq["priority"] == 1
    assert choices(match(["half"], winners="A")) == []


@pytest.mark.parametrize("buy", ["half", "force"])
@pytest.mark.parametrize("amount,yes", [(2499, False), (2499.8, False), (2500, True), (3500, True), (3500.2, False), (3501, False)])
def test_cash_uses_raw_amount_without_a_savings_threshold(buy, amount, yes):
    game = match([buy])
    result = choices(game, {5: (round(amount * 5), 2000, 5)})
    assert bool(result) == yes
    if yes:
        assert result[0]["rows"][0]["left"] == 400
    assert economic_decisions(game, "A", {})["cash_missing"] == [5]


def test_featured_order_and_same_round_reasons():
    data = match(["eco", "full", "force", "full", "eco", "full", "eco"], winners="ABABABA")
    result = choices(data, {7: (14500, 10000, 5)})
    assert [s["rows"][-1]["round"] for s in result if s["featured"]] == [7, 9, 11]
    assert result[1]["rows"][-1]["cash"] == 2900


def test_missing_or_ambiguous_opening_balance_only_affects_own_team():
    roster = pl.DataFrame({"round_num": [5, 5, 5], "steam_id": ["1", "2", "3"]})
    money = pl.DataFrame({"tick": [100] * 3, "steamid": [1, 1, 3], "money": [500, 600, 3000]})
    assert opening_balances(money, {5: 100}, roster, {"1": "A", "2": "A", "3": "B"}) == {
        (5, "A"): None, (5, "B"): 3000,
    }
