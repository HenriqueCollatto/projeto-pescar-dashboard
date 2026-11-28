"""Localidades com chaves estáveis, contexto municipal e correções auditáveis."""
from __future__ import annotations

from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path
import re
import unicodedata

import pandas as pd


REFERENCE = Path(__file__).resolve().parents[2] / "data" / "reference"
LOCATION_COLUMNS = [
    "bairro_original", "cidade_original", "uf_original", "municipio_ibge",
    "status_bairro", "status_cidade", "chave_local",
]


def text_key(value: object) -> str:
    if pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def location_key(bairro: object, cidade: object, uf: object) -> str:
    return "|".join(text_key(value) for value in (bairro, cidade, uf))


@lru_cache(maxsize=1)
def municipalities() -> dict[tuple[str, str], tuple[str, str]]:
    path = REFERENCE / "municipios.csv"
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype="string")
    return {(text_key(row.cidade), text_key(row.uf)): (row.cidade, row.municipio_ibge)
            for row in table.itertuples(index=False)}


@lru_cache(maxsize=1)
def neighborhood_aliases() -> dict[tuple[str, str, str], str]:
    table = pd.read_csv(REFERENCE / "bairros_aliases.csv")
    aliases = {}
    for row in table.itertuples(index=False):
        aliases[(text_key(row.alias), text_key(row.cidade), text_key(row.uf))] = row.bairro
        aliases[(text_key(row.bairro), text_key(row.cidade), text_key(row.uf))] = row.bairro
    return aliases


def normalize_city(city: object, uf: object) -> tuple[object, object, str]:
    if pd.isna(city) or not str(city).strip():
        return pd.NA, pd.NA, "Não informado"
    key = text_key(city)
    if not re.search(r"[a-z]", key) or key in {"cidade", "nao sei", "nao informado"}:
        return pd.NA, pd.NA, "Inválido"
    match = municipalities().get((key, text_key(uf)))
    if match:
        return match[0], match[1], "Confirmado no IBGE"
    return str(city).strip(), pd.NA, "Município/UF não confirmado"


def normalize_neighborhood(neighborhood: object, city: object, uf: object) -> tuple[object, str]:
    if pd.isna(neighborhood) or not str(neighborhood).strip():
        return pd.NA, "Não informado"
    original = str(neighborhood).strip()
    text = re.sub(r"(?i)^bairro\b[\s:.,\-/]*", "", original).strip()
    key = text_key(text)
    if not re.search(r"[a-z]", key) or key in {
        "bairro", "nao", "nao sei", "nao informado", "nao tenho", "nenhum", "sem bairro", "teste",
    }:
        return pd.NA, "Inválido"
    alias = neighborhood_aliases().get((key, text_key(city), text_key(uf)))
    if alias:
        return alias, "Equivalência confirmada"
    # Pontuação separa palavras; a chave ignora acentos, mas a apresentação os preserva.
    text = re.sub(r"[^\w\sÀ-ÿ]", " ", text)
    text = re.sub(r"[_\s]+", " ", text).strip()
    words = text.lower().split()
    label = " ".join(word if word in {"de", "da", "do", "das", "dos", "e"} and i else word.capitalize()
                     for i, word in enumerate(words))
    return label, "Padronizado"


def normalize_locations(data: pd.DataFrame) -> pd.DataFrame:
    result = data.copy()
    for column in ["bairro", "cidade", "uf"]:
        original = f"{column}_original"
        if original not in result:
            result[original] = result[column]
        result[original] = result[original].astype("string")
    result["uf"] = result["uf_original"].str.strip().str.upper()
    cities = [normalize_city(city, uf) for city, uf in
              zip(result["cidade_original"], result["uf"])]
    result["cidade"] = pd.array([row[0] for row in cities], dtype="string")
    result["municipio_ibge"] = pd.array([row[1] for row in cities], dtype="string")
    result["status_cidade"] = [row[2] for row in cities]
    neighborhoods = [normalize_neighborhood(bairro, city, uf) for bairro, city, uf in
                     zip(result["bairro_original"], result["cidade"], result["uf"])]
    result["bairro"] = pd.array([row[0] for row in neighborhoods], dtype="string")
    result["status_bairro"] = [row[1] for row in neighborhoods]
    result["chave_local"] = [location_key(*values) for values in
                             result[["bairro", "cidade", "uf"]].itertuples(index=False, name=None)]
    # Uma grafia por chave dentro do município, compartilhada por base e uploads.
    valid = result.dropna(subset=["bairro", "cidade", "uf"])
    labels = {}
    for key, group in valid.groupby("chave_local", sort=True):
        counts = group["bairro"].value_counts()
        labels[key] = sorted(counts.index, key=lambda value: (-counts[value], value))[0]
    result["bairro"] = pd.array([labels.get(key, value) for key, value in
                                zip(result["chave_local"], result["bairro"])], dtype="string")
    return result


def location_audit(data: pd.DataFrame) -> pd.DataFrame:
    columns = ["uf", "cidade_original", "cidade", "bairro_original", "bairro", "status_cidade", "status_bairro"]
    return data.groupby(columns, dropna=False).size().reset_index(name="Inscrições").sort_values("Inscrições", ascending=False)


def review_suggestions(data: pd.DataFrame, limit: int = 50) -> pd.DataFrame:
    """A similaridade sugere revisão; nunca altera a base automaticamente."""
    rows = []
    for (city, uf), group in data.dropna(subset=["bairro", "cidade", "uf"]).groupby(["cidade", "uf"]):
        counts = group["bairro"].value_counts()
        common = counts[counts >= 5].index.tolist()
        keys = {text_key(label): label for label in common}
        for label, count in counts[counts <= 3].items():
            matches = get_close_matches(text_key(label), list(keys), n=1, cutoff=0.84)
            if matches and text_key(label) != matches[0]:
                rows.append({"Cidade": city, "UF": uf, "Bairro informado": label,
                             "Sugestão para revisão": keys[matches[0]], "Inscrições": int(count)})
    return pd.DataFrame(rows, columns=["Cidade", "UF", "Bairro informado", "Sugestão para revisão", "Inscrições"]).head(limit)
