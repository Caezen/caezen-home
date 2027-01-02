"""Tests for caezen_prices: API list prices per model, and the price-weighted value of a message's tokens."""
import pytest

from caezen_prices import PRICES, price_for, usage_key, weighted_value


@pytest.mark.parametrize("model, row", [
    ("claude-fable-5-2", "fable-5-2"),
    ("claude-mythos-5-2", "fable-5-2"),
    ("claude-fable-5-1", "fable-5-1"),
    ("claude-mythos-5-1", "fable-5-1"),
    ("claude-fable-5", "fable-5"),
    ("claude-mythos-5", "fable-5"),
    ("claude-opus-5-6", "opus-5-6"),
    ("claude-opus-5-5", "opus-5-5"),
    ("claude-opus-5", "opus-5"),
    ("claude-opus-4-8", "opus-5"),
    ("claude-opus-4-7", "opus-5"),
    ("claude-opus-4-6", "opus-5"),
    ("claude-opus-4-1", "opus-5"),
    ("claude-sonnet-5-6", "sonnet-5-6"),
    ("claude-sonnet-5-5", "sonnet-5-5"),
    ("claude-sonnet-5", "sonnet-5"),
    ("claude-sonnet-4-6", "sonnet-4"),
    ("claude-sonnet-4-5", "sonnet-4"),
    ("claude-haiku-5-5", "haiku-5-5"),
    ("claude-haiku-4-5", "haiku"),
    ("claude-haiku-3-5", "haiku"),
    ("claude-haiku-3", "haiku"),
])
def test_each_model_id_maps_to_its_price_row(model, row):
    prices, estimated = price_for(model)
    assert prices == PRICES[row]
    assert estimated is False


def test_the_table_matches_the_prices_brief():
    assert PRICES["fable-5-2"] == {"in": 8, "out": 40, "cw": 10, "cr": 0.20}
    assert PRICES["fable-5-1"] == {"in": 10, "out": 50, "cw": 12.5, "cr": 0.25}
    assert PRICES["fable-5"] == {"in": 10, "out": 50, "cw": 12.5, "cr": 1.00}
    assert PRICES["opus-5-6"] == {"in": 4, "out": 20, "cw": 5, "cr": 0.20}
    assert PRICES["opus-5-5"] == {"in": 4, "out": 20, "cw": 5, "cr": 0.20}
    assert PRICES["opus-5"] == {"in": 5, "out": 25, "cw": 6.25, "cr": 0.50}
    assert PRICES["sonnet-5-6"] == {"in": 2, "out": 10, "cw": 2.5, "cr": 0.10}
    assert PRICES["sonnet-5-5"] == {"in": 2, "out": 10, "cw": 2.5, "cr": 0.10}
    assert PRICES["sonnet-5"] == {"in": 2, "out": 10, "cw": 2.5, "cr": 0.20}
    assert PRICES["sonnet-4"] == {"in": 3, "out": 15, "cw": 3.75, "cr": 0.30}
    assert PRICES["haiku-5-5"] == {"in": 0.10, "out": 0.50, "cw": 0.125, "cr": 0.01}
    assert PRICES["haiku-5-5-long"] == {"in": 0.50, "out": 2.50, "cw": 0.625, "cr": 0.05}
    assert PRICES["haiku"] == {"in": 1, "out": 5, "cw": 1.25, "cr": 0.10}


@pytest.mark.parametrize("model, row", [
    ("claude-opus-5-5-20260101", "opus-5-5"),  # a dated id takes the longer row, not claude-opus-5
    ("claude-opus-5-5[1m]", "opus-5-5"),       # a context suffix
    ("claude-sonnet-5-5[1m]", "sonnet-5-5"),
    ("claude-haiku-5-5-20261001", "haiku-5-5"),
    ("claude-opus-5-6-20270101", "opus-5-6"),
    ("claude-opus-5-6[1m]", "opus-5-6"),
    ("claude-sonnet-5-6[1m]", "sonnet-5-6"),
    ("claude-fable-5-1[1m]", "fable-5-1"),
    ("claude-fable-5-20260101", "fable-5"),
    ("claude-opus-5-20260101", "opus-5"),
    ("claude-sonnet-5-20260101", "sonnet-5"),
    ("claude-opus-4-20250514", "opus-5"),      # a previous generation: dated, with and without a minor version
    ("claude-sonnet-4-5-20250929", "sonnet-4"),
    ("claude-haiku-4-5-20251001", "haiku"),
])
def test_suffixes_and_dates_still_match_the_longest_prefix(model, row):
    assert price_for(model) == (PRICES[row], False)


@pytest.mark.parametrize("model, row", [
    ("claude-mythos-9", "fable-5-2"),   # unknown fable/mythos -> fable row
    ("claude-fable-9-0", "fable-5-2"),
    ("claude-opus-9-1", "opus-5-6"),
    ("claude-sonnet-9-1", "sonnet-5-6"),
    ("claude-opus-5-7", "opus-5-6"),     # a point release the table does not have is not priced as its x.0
    ("claude-opus-5-60", "opus-5-6"),
    ("claude-opus-5-7-20270301", "opus-5-6"),
    ("claude-opus-5-7[1m]", "opus-5-6"),
    ("claude-sonnet-5-7", "sonnet-5-6"),
    ("claude-fable-5-3", "fable-5-2"),
    ("claude-mythos-5-3", "fable-5-2"),
    ("claude-haiku-5-6", "haiku-5-5"),
    ("claude-haiku-6", "haiku-5-5"),
])
def test_an_unknown_model_falls_back_by_family_word_and_is_flagged(model, row):
    prices, estimated = price_for(model)
    assert prices == PRICES[row]
    assert estimated is True


def test_other_haiku_ids_are_a_known_row_not_a_fallback():
    assert price_for("claude-haiku-4-9") == (PRICES["haiku"], False)  # any minor of a previous generation


@pytest.mark.parametrize("model, prompt, row", [
    ("claude-haiku-5-5", 100_000, "haiku-5-5"),           # "up to 100,000" is the lower tier
    ("claude-haiku-5-5", 100_001, "haiku-5-5-long"),
    ("claude-haiku-5-5-20261001", 150_000, "haiku-5-5-long"),
    ("claude-haiku-4-5", 150_000, "haiku"),               # no tier on other models
    ("claude-opus-5-5", 900_000, "opus-5-5"),
])
def test_a_request_with_a_long_prompt_takes_the_higher_tier_where_the_model_has_one(model, prompt, row):
    assert price_for(usage_key(model, prompt))[0] == PRICES[row]


def test_a_model_with_no_family_word_is_priced_as_sonnet_and_flagged():
    prices, estimated = price_for("gpt-something")
    assert prices == PRICES["sonnet-5-6"] and estimated is True


def test_weighted_value_is_each_token_type_times_its_price_per_million():
    # 1M input at opus-5-5 ($4) + 1M output ($20) + 1M cache write ($5) + 1M cache read ($0.20)
    value = weighted_value("claude-opus-5-5", 1_000_000, 1_000_000, 1_000_000, 1_000_000)
    assert value == pytest.approx(4 + 20 + 5 + 0.20)


def test_opus_5_6_cache_reads_are_not_priced_at_the_opus_5_rate():
    assert weighted_value("claude-opus-5-6", 0, 0, 0, 1_000_000) == pytest.approx(0.20)
    assert price_for("claude-opus-5-6")[1] is False


def test_haiku_heavy_tokens_can_weigh_less_than_opus_heavy_tokens_of_the_same_count():
    haiku = weighted_value("claude-haiku-5-5", 100_000, 50_000, 0, 0)
    opus = weighted_value("claude-opus-5-5", 100_000, 50_000, 0, 0)
    assert haiku < opus
    assert haiku == pytest.approx(0.10 * 0.1 + 0.50 * 0.05)  # 0.1M in + 0.05M out at haiku-5-5
