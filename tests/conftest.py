"""Dados inteiramente fictícios; nenhum registro vem das planilhas do projeto."""
from pathlib import Path

import pandas as pd
import pytest

from pescar.etl import clean_records


@pytest.fixture
def synthetic_baseline():
    records = []
    for year in [2025, 2026]:
        for unit in ["Sede de Teste A", "Sede de Teste B"]:
            for index in range(12):
                records.append({
                    "id_registro": f"FICTICIO-{year}-{unit}-{index}",
                    "arquivo_origem": "arquivo-ficticio.xlsx", "linha_origem": index + 2,
                    "unidade": unit, "ano_processo": year, "respondeu_socioeconomico": True,
                    "idade_cadastro": 15 + index % 5, "sexo": "Feminino" if index % 2 else "Masculino",
                    "tem_deficiencia": index % 4 == 0,
                    "tipo_deficiencia": "Visual" if index % 4 == 0 else pd.NA,
                    "raca": "Não informada", "como_conheceu": "Exemplo fictício",
                    "bairro": "Centro" if index % 2 else "Bairro São José",
                    "cidade": "Porto Alegre", "uf": "RS",
                    "pessoas_domicilio": 2 + index % 4, "pessoas_com_renda": 1,
                    "renda_familiar": 1500 + 100 * index, "situacao_moradia": "Alugada",
                    "estuda_atualmente": True, "escolaridade": "Ensino médio", "turno_aula": "Manhã",
                    "trabalhou_formal_ou_estagio": "Sim" if index % 3 == 0 else "Não",
                    "teve_trabalho_informal": pd.NA if index % 3 == 0 else "Não",
                    "foi_jovem_aprendiz": index % 5 == 0,
                })
    return clean_records(pd.DataFrame(records), source_label="Base histórica")


@pytest.fixture
def private_data_dir(tmp_path, synthetic_baseline):
    synthetic_baseline.to_csv(tmp_path / "inscricoes_dashboard.csv", index=False)
    return tmp_path


@pytest.fixture
def app_path():
    return str(Path(__file__).resolve().parents[1] / "app.py")
