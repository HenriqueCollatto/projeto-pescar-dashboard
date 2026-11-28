from io import BytesIO

import pandas as pd

from pescar.etl import (
    combine_incremental, infer_unit_year, load_dashboard_baseline,
    parse_experience, parse_nullable_boolean, process_uploaded_workbook,
)


def test_nullable_boolean_does_not_turn_blank_into_false():
    assert pd.isna(parse_nullable_boolean(pd.NA))
    assert pd.isna(parse_nullable_boolean("Se sim. Qual?"))
    assert parse_nullable_boolean("Sim") is True
    assert parse_nullable_boolean("Não") is False


def test_experience_requires_an_actual_answer():
    assert pd.isna(parse_experience("Se sim. Por quanto tempo?"))
    assert parse_experience("Se sim. Por quanto tempo? 6 meses") is True
    assert parse_experience("Não") is False


def test_filename_inference():
    assert infer_unit_year("Sede de Teste A 2027 - 2.xlsx") == ("Sede de Teste A", 2027)


def test_synthetic_base_roundtrip(private_data_dir, synthetic_baseline):
    loaded = load_dashboard_baseline(private_data_dir / "inscricoes_dashboard.csv")
    assert len(loaded) == len(synthetic_baseline)
    assert loaded.chave_registro.is_unique
    assert loaded.experiencia_informal.isna().sum() > 0
    assert loaded.experiencia_formal.notna().all()


def test_reupload_is_not_duplicated_without_using_a_real_workbook(monkeypatch):
    # Simula somente a leitura do Excel; validação, limpeza e integração são reais.
    raw = pd.DataFrame({
        "Código do candidato": ["FICTICIO-1", "FICTICIO-2"], "Idade": [17, 18],
        "Bairro": ["Centro", "Bairro São José"], "Cidade": ["Porto Alegre"] * 2,
        "Unidade federativa": ["RS"] * 2,
    })
    monkeypatch.setattr("pescar.etl._read_first_sheet", lambda file: (raw.copy(), "Teste"))
    file = BytesIO()
    file.name = "Sede de Teste A 2026.xlsx"
    first = process_uploaded_workbook(file, unit="Sede de Teste A", year=2026)
    second = process_uploaded_workbook(file, unit="Sede de Teste A", year=2026)
    combined, duplicates = combine_incremental(first.data, [second.data])
    assert duplicates == 2
    assert len(combined) == 2
    assert "codigo_candidato" not in combined
