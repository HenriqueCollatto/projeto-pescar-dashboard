import pandas as pd

from pescar.locations import location_key, normalize_locations


def test_location_variants_merge_only_within_their_municipality():
    original = pd.DataFrame({"bairro": ["Bairro São José", "Sao Jose", "São José", "Aparecida - intersul", "aparecida / intersul", "Elza", "Vila Elza"],
                             "cidade": ["Porto Alegre", "Porto Alegre", "Canoas", "Alvorada", "Alvorada", "Viamão", "Alvorada"], "uf": ["RS"] * 7})
    clean = normalize_locations(original)
    assert clean.loc[0, "chave_local"] == clean.loc[1, "chave_local"]
    assert clean.loc[0, "chave_local"] != clean.loc[2, "chave_local"]
    assert clean.loc[3, "bairro"] == clean.loc[4, "bairro"] == "Aparecida / Intersul"
    assert clean.loc[5, "bairro"] == "Elsa"
    assert clean.loc[6, "bairro"] == "Vila Elza"
    assert clean.loc[0, "bairro_original"] == "Bairro São José"
    pd.testing.assert_frame_equal(clean, normalize_locations(clean))


def test_invalid_neighborhood_is_missing_without_deleting_the_registration():
    data = pd.DataFrame({"bairro": ["????????", "BAIRRO", "12345", "Centro"], "cidade": ["Porto Alegre"] * 4, "uf": ["RS"] * 4})
    clean = normalize_locations(data)
    assert len(clean) == 4
    assert clean.bairro.isna().sum() == 3
    assert clean.loc[0, "status_bairro"] == "Inválido"
    assert clean.loc[0, "bairro_original"] == "????????"


def test_city_name_is_checked_against_uf_not_guessed_from_the_destination():
    data = pd.DataFrame({"bairro": ["Centro"] * 3, "cidade": ["porto alegre", "Porto Alegre", "Porto Alegre do Norte"], "uf": ["RS", "MT", "MT"]})
    clean = normalize_locations(data)
    assert clean.loc[0, "municipio_ibge"] == "4314902"
    assert pd.isna(clean.loc[1, "municipio_ibge"])
    assert clean.loc[1, "cidade"] == "Porto Alegre"
    assert clean.loc[2, "cidade"] == "Porto Alegre do Norte"
    assert location_key("Bairro", "Cidade", "RS") == "bairro|cidade|rs"
