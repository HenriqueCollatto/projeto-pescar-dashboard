import numpy as np
import pandas as pd
import pytest

from pescar.geography import aggregate_flows, distance_summary, haversine_km, weighted_quantile


def test_weighted_distance_matches_registrations_instead_of_counting_each_neighborhood_once():
    flows = pd.DataFrame({"unidade": ["A", "A", "A"], "distancia_km": [0., 10., np.nan], "inscricoes": [1, 3, 2]})
    data = pd.DataFrame({"unidade": ["A"] * 6 + ["B"]})
    summary = distance_summary(flows, data).set_index("Sede")
    assert summary.loc["A", "Média (km)"] == 7.5
    assert summary.loc["A", "Mediana (km)"] == 10
    assert summary.loc["A", "Cobertura (%)"] == pytest.approx(100 * 4 / 6)
    assert pd.isna(summary.loc["B", "Média (km)"])
    for q in [0, .25, .5, .75, 1]:
        assert weighted_quantile([0, 10], [1, 3], q) == np.quantile([0, 10, 10, 10], q)


def test_city_fallback_and_street_only_coordinates_do_not_enter_neighborhood_distance():
    data = pd.DataFrame({"bairro": ["Centro"] * 3, "cidade": ["Porto Alegre"] * 3, "uf": ["RS"] * 3,
                         "unidade": ["A", "B", "C"], "chave_local": ["a", "b", "c"]})
    coords = pd.DataFrame({"chave_local": ["a", "b", "c"], "latitude": [-30.] * 3, "longitude": [-51.] * 3,
                           "precisao": ["bairro", "município", "bairro"]})
    units = pd.DataFrame({"unidade": ["A", "B", "C"], "latitude": [-30.1] * 3, "longitude": [-51.] * 3,
                          "precisao_sede": ["endereço", "endereço", "logradouro"]})
    flows = aggregate_flows(data, coords, units)
    assert flows.distancia_km.notna().sum() == 1
    assert flows.loc[flows.unidade.eq("A"), "distancia_km"].iloc[0] == pytest.approx(11.1195, abs=.001)
    assert haversine_km(-30, -51, -30, -51) == 0


def test_city_mode_preserves_counts_and_does_not_pretend_city_points_are_neighborhoods():
    data = pd.DataFrame({"bairro": ["X", "Y", None], "cidade": ["Porto Alegre"] * 3, "uf": ["RS"] * 3,
                         "unidade": ["A"] * 3, "chave_local": ["x", "y", "z"]})
    cities = pd.DataFrame({"cidade": ["Porto Alegre"], "uf": ["RS"], "latitude": [-30.], "longitude": [-51.]})
    flows = aggregate_flows(data, pd.DataFrame(), pd.DataFrame(), level="Cidade", cities=cities)
    assert len(flows) == 1
    assert flows.inscricoes.iloc[0] == 3
    assert flows.precisao.iloc[0] == "município"
    assert flows.distancia_km.isna().all()
