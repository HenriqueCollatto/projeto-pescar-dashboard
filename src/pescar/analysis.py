"""Filtros coordenados e denominadores usados pelas visualizações."""
from __future__ import annotations

import pandas as pd


def filter_records(data: pd.DataFrame, filters: dict, *, ignore: str | None = None) -> pd.DataFrame:
    mask = pd.Series(True, index=data.index)
    for field in ["fonte_dados", "ano_processo", "unidade", "uf", "cidade", "bairro", "chave_local", "sexo", "raca", "tipo_deficiencia"]:
        values = filters.get(field, [])
        if field == ignore or not values:
            # Ano e fonte vazios significam nenhum selecionado; os demais significam todos.
            if field in {"ano_processo", "fonte_dados"} and field in filters and field != ignore:
                mask &= False
            continue
        if field == "tipo_deficiencia":
            mask &= data["tem_deficiencia"].eq(True).fillna(False) & data[field].fillna("Tipo não informado").isin(values)
        else:
            mask &= data[field].isin(values)
    for field in ["idade_cadastro", "renda_per_capita"]:
        interval = filters.get(field)
        if interval:
            selected = data[field].between(*interval)
            valid = data[field].dropna()
            if valid.empty or (interval[0] <= valid.min() and interval[1] >= valid.max()):
                selected |= data[field].isna()
            mask &= selected.fillna(False)
    pcd = filters.get("tem_deficiencia", "Todos")
    if pcd in {"Sim", "Não"}:
        mask &= data["tem_deficiencia"].eq(pcd == "Sim").fillna(False)
    elif pcd == "Sem resposta":
        mask &= data["tem_deficiencia"].isna()
    return data.loc[mask].copy()


def common_units(data: pd.DataFrame, years: list[int]) -> list[str]:
    if not years:
        return []
    counts = data[data["ano_processo"].isin(years)].groupby("unidade")["ano_processo"].nunique()
    return sorted(counts[counts.eq(len(set(years)))].index)


def annual_summary(data: pd.DataFrame, years: list[int]) -> pd.DataFrame:
    rows = []
    for year in years:
        group = data[data["ano_processo"].eq(year)]
        valid = group["tem_deficiencia"].notna().sum()
        rows.append({"Ano": int(year), "Inscrições": len(group), "Sedes": group["unidade"].nunique(),
                     "Idade mediana": group["idade_cadastro"].median(),
                     "Renda per capita mediana (R$)": group["renda_per_capita"].median(),
                     "Moradores (mediana)": group["pessoas_domicilio"].median(),
                     "PCD (%)": 100 * group["tem_deficiencia"].eq(True).sum() / valid if valid else float("nan")})
    return pd.DataFrame(rows)
