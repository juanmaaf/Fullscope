"""Own-transfer matching (#137): pairs, ties, entry legs, pairs by hand. Pure; fake data."""

from datetime import date, timedelta

from fullscope.imports.match import Leg, Matches, by_name, match, pairs_for, words_named

A, B, C = 1, 2, 3
START = date(2026, 3, 2)
_ids = iter(range(1, 10_000))


def row(account: int, day: int, amount: int, currency: str = "EUR", label: str = "X") -> Leg:
    on = START + timedelta(days=day)
    return Leg(next(_ids), None, account, currency, on, amount, label)


def entry_leg(account: int, day: int, amount: int, pair_account: int) -> Leg:
    """The side of a transfer entry a row of `pair_account` would pair with."""
    on = START + timedelta(days=day)
    return Leg(None, next(_ids), account, "EUR", on, amount, None, pair_account)


def paired(matches: Matches, a: Leg, b: Leg) -> bool:
    return matches.pairs.get(a) == b and matches.pairs.get(b) == a


# 1. Same amount, other account, same currency, 0 to 4 days later
def test_an_outflow_pairs_with_an_inflow_0_to_4_days_later() -> None:
    for days in range(5):
        out, into = row(A, 0, -5000), row(B, days, 5000)
        assert paired(match([out, into]), out, into)


def test_a_five_day_gap_a_different_amount_the_same_account_or_currency_gives_no_pair() -> None:
    out = row(A, 0, -5000)
    for into in (
        row(B, 5, 5000),
        row(B, 1, 4999),
        row(A, 1, 5000),
        row(B, 1, 5000, currency="USD"),
    ):
        assert match([out, into]).pairs == {}


# 2. The inflow can't come first
def test_an_inflow_dated_before_the_outflow_does_not_pair() -> None:
    assert match([row(A, 1, -5000), row(B, 0, 5000)]).pairs == {}


# 3. Nearest date wins; a tie at the nearest gap leaves the user to choose
def test_the_nearest_date_wins() -> None:
    out, near, far = row(A, 0, -5000), row(B, 1, 5000), row(C, 3, 5000)
    matches = match([out, far, near])
    assert paired(matches, out, near)
    assert far not in matches.pairs


def test_two_candidates_at_the_same_gap_give_a_tie_and_other_legs_still_pair() -> None:
    out, b, c = row(A, 0, -5000), row(B, 1, 5000), row(C, 1, 5000)
    other_out, other_in = row(A, 0, -700), row(B, 0, 700)
    matches = match([out, b, c, other_out, other_in])
    assert matches.ties == {out, b, c}
    assert out not in matches.pairs
    assert paired(matches, other_out, other_in)


# 4. One to one
def test_two_equal_outflows_and_one_inflow_make_one_pair() -> None:
    early, late, into = row(A, 0, -5000), row(A, 1, -5000), row(B, 2, 5000)
    matches = match([early, late, into])
    assert paired(matches, late, into)
    assert early not in matches.pairs
    assert early not in matches.ties


# 5. Existing transfer entries
def test_a_row_matches_a_transfer_entry_whose_side_on_its_account_is_free() -> None:
    # A transfer A -> B entered by hand; B's side has no imported row yet.
    leg, into = entry_leg(A, 0, -5000, pair_account=B), row(B, 2, 5000)
    assert paired(match([leg, into]), leg, into)


def test_an_entry_leg_pairs_only_with_a_row_of_its_free_account() -> None:
    assert match([entry_leg(A, 0, -5000, pair_account=B), row(C, 1, 5000)]).pairs == {}


def test_two_entry_legs_never_pair() -> None:
    a, b = entry_leg(A, 0, -5000, pair_account=B), entry_leg(B, 0, 5000, pair_account=A)
    assert match([a, b]).pairs == {}


def test_bizum_rows_are_never_matched() -> None:
    assert match([row(A, 0, -5000, label="BIZUM ANA"), row(B, 0, 5000)]).pairs == {}


# 10. Pairing by hand
def test_pairs_by_hand_list_any_date_nearest_first_same_currency_only() -> None:
    out = row(A, 0, -5000)
    far, near, before = row(B, 30, 5000), row(C, 2, 5000), row(B, -10, 5000)
    others = [row(B, 1, 5000, currency="USD"), row(B, 1, 4000), row(A, 1, 5000)]
    assert pairs_for(out, [out, far, near, before, *others]) == [near, before, far]


def test_pairs_by_hand_list_at_most_10() -> None:
    out = row(A, 0, -5000)
    candidates = [row(B, day, 5000) for day in range(12)]
    assert pairs_for(out, [out, *candidates]) == candidates[:10]


# Review of #146: a transfer already in the journal wins over pairing its two rows
def test_rows_link_to_an_entry_before_pairing_with_each_other() -> None:
    for day in (0, 1):  # the rows on the entry's day, or a day after it
        # A transfer A -> B entered by hand on day 0; both sides are free.
        a_side = entry_leg(A, 0, -5000, pair_account=B)
        b_side = entry_leg(B, 0, 5000, pair_account=A)
        out, into = row(A, day, -5000), row(B, day, 5000)
        matches = match([out, into, a_side, b_side])
        assert paired(matches, out, b_side)
        assert paired(matches, into, a_side)
        assert matches.ties == frozenset()


def test_pairs_by_hand_list_an_entry_before_a_row_at_the_same_gap() -> None:
    out, leg, into = row(A, 0, -5000), entry_leg(A, 0, -5000, pair_account=B), row(B, 0, 5000)
    assert pairs_for(into, [out, leg]) == [leg, out]


# 4. Runs of equal transfers pair in date order (#196)
def test_equal_entries_and_rows_pair_in_date_order() -> None:
    outs = [entry_leg(A, d, -4000, B) for d in (4, 5, 5, 8, 10)]
    ins = [row(B, d, 4000) for d in (3, 4, 4, 7, 9)]
    matches = match(outs + ins)
    assert matches.ties == frozenset()
    assert all(paired(matches, o, i) for o, i in zip(outs, ins, strict=True))


def test_equal_rows_on_both_sides_pair_in_date_order() -> None:
    outs = [row(A, d, -4000) for d in (4, 4, 7, 9)]
    ins = [row(B, d, 4000) for d in (5, 5, 8, 10)]
    matches = match(outs + ins)
    assert matches.ties == frozenset()
    assert all(paired(matches, o, i) for o, i in zip(outs, ins, strict=True))


def test_equal_legs_in_different_numbers_stay_ties() -> None:
    legs = [row(A, 0, -4000) for _ in range(3)] + [row(B, 1, 4000) for _ in range(2)]
    matches = match(legs)
    assert matches.pairs == {} and matches.ties == frozenset(legs)


def test_equal_legs_across_different_account_pairs_stay_ties() -> None:
    legs = [row(A, 0, -4000), row(C, 0, -4000), row(B, 0, 4000), row(B, 0, 4000)]
    matches = match(legs)
    assert matches.pairs == {} and matches.ties == frozenset(legs)


def test_equal_legs_whose_date_order_pairs_two_entries_stay_ties() -> None:
    legs = [row(A, 0, -4000), row(A, 0, -4000), entry_leg(A, 0, -4000, B)]
    legs += [row(B, 0, 4000), row(B, 0, 4000), entry_leg(B, 0, 4000, A)]
    matches = match(legs)
    assert matches.pairs == {} and matches.ties == frozenset(legs)


# Fund buys and their cash rows (#204, ADR-0026): the name breaks ties
def test_words_named_ignores_case_accents_and_missing_words() -> None:
    fund = "EXAMPLE GLOBAL ÍNDICE FUND"
    assert words_named(fund, "Compra Example global indice") == 3
    assert words_named(fund, "COMPRA GLOBALES") == 0


def test_a_lone_option_needs_no_name() -> None:
    assert by_name({(1, 10): 0}) == {1: 10}


def test_the_best_name_wins_and_the_rest_follow() -> None:
    # Row 20 names buy 2 better; row 10 fits both until then.
    assert by_name({(1, 10): 3, (1, 20): 3, (2, 10): 3, (2, 20): 4}) == {1: 10, 2: 20}


def test_equal_names_are_a_tie() -> None:
    assert by_name({(1, 10): 2, (1, 20): 2, (2, 10): 2, (2, 20): 2}) == {}
    assert by_name({(1, 10): 2, (1, 20): 2}) == {}  # one buy, two rows
    assert by_name({(1, 10): 2, (2, 10): 2}) == {}  # two buys, one row
