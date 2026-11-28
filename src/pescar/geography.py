"""Conexões agregadas e distâncias aproximadas, com cobertura explícita."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .locations import location_key, normalize_locations, text_key


def read_neighborhood_coordinates(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["chave_local", "latitude", "longitude", "precisao"])
    cache = pd.read_csv(path)
    cache = normalize_locations(cache)
    # Uma correspondência no município não representa o bairro.
    cache["rank"] = cache["precisao"].map({"bairro": 0, "município": 1}).fillna(2)
    return cache.sort_values("rank").drop_duplicates("chave_local").drop(columns="rank")


def build_unit_addresses(path: Path, aliases_path: Path, units: list[str]) -> pd.DataFrame:
    addresses = pd.read_excel(path).drop_duplicates()
    addresses["nome_chave"] = addresses["Nome da Unidade"].map(text_key)
    aliases = pd.read_csv(aliases_path).set_index("unidade")["nome_endereco"].to_dict()
    rows = []
    for unit in units:
        selected = addresses[addresses["nome_chave"].eq(text_key(aliases.get(unit, unit)))]
        if len(selected) != 1:
            rows.append({"unidade": unit, "status_endereco": "Sem correspondência confirmada"})
            continue
        row = selected.iloc[0]
        parts = [row["Tipo"], row["Logradouro"], row["Número"]]
        street = " ".join(str(part).strip() for part in parts if pd.notna(part))
        street = street.replace("Avenida Avenida", "Avenida").replace("Rua Rua", "Rua")
        rows.append({"unidade": unit, "endereco": street, "cidade_sede": str(row["Cidade"]).strip(),
                     "uf_sede": str(row["Estado"]).strip(), "bairro_sede": row["Bairro"],
                     "numero": row["Número"], "status_endereco": "Endereço fornecido"})
    return pd.DataFrame(rows)


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = [np.radians(np.asarray(value, dtype=float)) for value in (lat1, lon1, lat2, lon2)]
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def aggregate_flows(data: pd.DataFrame, neighborhoods: pd.DataFrame, units: pd.DataFrame,
                    level: str = "Bairro", cities: pd.DataFrame | None = None) -> pd.DataFrame:
    subset = data.dropna(subset=["cidade", "uf", "unidade"]).copy()
    if level == "Bairro":
        subset = subset.dropna(subset=["bairro"])
        subset["origem"] = subset["bairro"] + " — " + subset["cidade"] + "/" + subset["uf"]
    else:
        subset["origem"] = subset["cidade"] + "/" + subset["uf"]
    grouped = subset.groupby(["origem", "chave_local", "cidade", "uf", "unidade"], dropna=False).size().reset_index(name="inscricoes")
    if level == "Bairro":
        coord = neighborhoods[["chave_local", "latitude", "longitude", "precisao"]].copy()
        grouped = grouped.merge(coord, on="chave_local", how="left", validate="many_to_one")
    else:
        grouped = grouped.groupby(["origem", "cidade", "uf", "unidade"], as_index=False)["inscricoes"].sum()
        if cities is not None and not cities.empty:
            grouped = grouped.merge(cities[["cidade", "uf", "latitude", "longitude"]], on=["cidade", "uf"], how="left", validate="many_to_one")
        else:
            grouped["latitude"] = np.nan
            grouped["longitude"] = np.nan
        grouped["precisao"] = "município"
    unit_columns = ["unidade", "latitude", "longitude", "precisao_sede"]
    if units.empty:
        units = pd.DataFrame(columns=unit_columns)
    grouped = grouped.merge(units.reindex(columns=unit_columns).rename(columns={"latitude": "latitude_sede", "longitude": "longitude_sede"}),
                            on="unidade", how="left", validate="many_to_one")
    for col in ["latitude", "longitude", "latitude_sede", "longitude_sede"]:
        grouped[col] = pd.to_numeric(grouped[col], errors="coerce")
    valid = (grouped["precisao"].eq("bairro") & grouped["precisao_sede"].eq("endereço")
             & grouped[["latitude", "longitude", "latitude_sede", "longitude_sede"]].notna().all(axis=1))
    grouped["distancia_km"] = np.nan
    grouped.loc[valid, "distancia_km"] = haversine_km(
        grouped.loc[valid, "latitude"], grouped.loc[valid, "longitude"],
        grouped.loc[valid, "latitude_sede"], grouped.loc[valid, "longitude_sede"],
    )
    return grouped


def weighted_quantile(values, weights, q: float) -> float:
    """Mesmo resultado da interpolação linear em uma amostra expandida por inscrição."""
    values, weights = np.asarray(values, dtype=float), np.asarray(weights, dtype=int)
    order = np.argsort(values)
    values, weights = values[order], weights[order]
    total = weights.sum()
    if total == 0:
        return float("nan")
    position = (total - 1) * q
    cumulative = np.cumsum(weights)
    lower = values[np.searchsorted(cumulative, np.floor(position), side="right")]
    upper = values[np.searchsorted(cumulative, np.ceil(position), side="right")]
    return float(lower + (upper - lower) * (position % 1))


def distance_summary(flows: pd.DataFrame, data: pd.DataFrame) -> pd.DataFrame:
    totals = data["unidade"].value_counts()
    rows = []
    for unit, total in totals.items():
        valid = flows[flows["unidade"].eq(unit) & flows["distancia_km"].notna()]
        weights = valid["inscricoes"]
        covered = int(weights.sum())
        rows.append({"Sede": unit, "Inscrições": int(total), "Com distância": covered,
                     "Cobertura (%)": 100 * covered / total if total else 0,
                     "Média (km)": float(np.average(valid["distancia_km"], weights=weights)) if covered else np.nan,
                     "Mediana (km)": weighted_quantile(valid["distancia_km"], weights, .5),
                     "Q1 (km)": weighted_quantile(valid["distancia_km"], weights, .25),
                     "Q3 (km)": weighted_quantile(valid["distancia_km"], weights, .75)})
    return pd.DataFrame(rows, columns=["Sede", "Inscrições", "Com distância", "Cobertura (%)", "Média (km)", "Mediana (km)", "Q1 (km)", "Q3 (km)"])
