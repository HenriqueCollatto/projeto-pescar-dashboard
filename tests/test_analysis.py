import pandas as pd

from pescar.analysis import common_units, filter_records
from pescar.charts import age_small_multiples, income_household_box, unit_year_comparison


def test_crossfilter_context_preserves_other_filters_and_other_year_choices():
    data = pd.DataFrame({"ano_processo": [2025, 2026, 2026], "unidade": ["A", "A", "B"],
                         "fonte_dados": ["Base"] * 3, "tem_deficiencia": [False, True, True]})
    filters = {"ano_processo": [2026], "unidade": ["A"], "fonte_dados": ["Base"]}
    assert len(filter_records(data, filters)) == 1
    assert len(filter_records(data, filters, ignore="ano_processo")) == 2
    assert len(filter_records(data, filters, ignore="unidade")) == 2
    assert common_units(data, [2025, 2026]) == ["A"]


def test_empty_year_selection_means_no_records_and_missing_pcd_is_not_no():
    data = pd.DataFrame({"ano_processo": [2026] * 2, "tem_deficiencia": pd.array([False, pd.NA], dtype="boolean")})
    assert filter_records(data, {"ano_processo": []}).empty
    assert len(filter_records(data, {"tem_deficiencia": "Não"})) == 1
    assert len(filter_records(data, {"tem_deficiencia": "Sem resposta"})) == 1


def test_annual_chart_distinguishes_a_filtered_zero_from_an_unavailable_cycle():
    availability = pd.DataFrame({"unidade": ["A", "A", "B"], "ano_processo": [2025, 2026, 2026]})
    subset = availability.iloc[[1, 2]]
    fig = unit_year_comparison(subset, 2025, 2026, availability=availability)
    first = next(trace for trace in fig.data if trace.name == "2025")
    assert list(first.y) == ["A"]
    assert list(first.x) == [0]


def test_income_box_preserves_extreme_valid_incomes_and_large_households():
    data = pd.DataFrame({"pessoas_domicilio": [2] * 100 + [12], "renda_per_capita": list(range(100, 200)) + [25000]})
    figure = income_household_box(data)
    assert sum(len(trace.y) for trace in figure.data) == len(data)
    assert max(max(trace.y) for trace in figure.data) == 25000
    assert "10 ou mais" in figure.data[0].x
    assert figure.layout.yaxis.range[1] < 25000


def test_small_multiples_share_a_scale_that_contains_every_age_percentage():
    data = pd.DataFrame({"unidade": ["A"] * 10 + ["B"] * 5, "ano_processo": [2026] * 15,
                         "idade_cadastro": [17] * 8 + [18] * 2 + [17] * 5})
    figure = age_small_multiples(data, ["A", "B"])
    peak = max(max(trace.y) for trace in figure.data)
    assert peak == 100
    assert figure.layout.yaxis.range[1] >= peak
    assert figure.layout.yaxis2.range == figure.layout.yaxis.range
    assert figure.layout.yaxis.matches is None


def test_small_multiples_can_display_all_29_units_without_invalid_row_spacing():
    units = [f"Sede {index:02d}" for index in range(29)]
    data = pd.DataFrame({"unidade": units, "ano_processo": [2026] * 29,
                         "idade_cadastro": [17] * 29})
    figure = age_small_multiples(data, units)
    assert len(figure.data) == 29
    domains = [figure.layout[f"yaxis{index or ''}"].domain for index in [0, *range(2, 31)]]
    assert all(0 <= low < high <= 1 for low, high in domains)
