from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import html
import re
import unicodedata

import numpy as np
import pandas as pd

from .locations import LOCATION_COLUMNS, normalize_locations


class SpreadsheetValidationError(ValueError):
    """Erro que pode ser apresentado diretamente ao usuário do upload."""


@dataclass(frozen=True)
class UploadResult:
    data: pd.DataFrame
    warnings: tuple[str, ...]
    ignored_columns: tuple[str, ...]


FINAL_COLUMNS = [
    "chave_registro",
    "arquivo_origem",
    "linha_origem",
    "unidade",
    "ano_processo",
    "fonte_dados",
    "respondeu_socioeconomico",
    "idade_cadastro",
    "sexo",
    "tem_deficiencia",
    "tipo_deficiencia",
    "raca",
    "como_conheceu",
    "bairro",
    "cidade",
    "uf",
    "pessoas_domicilio",
    "pessoas_com_renda",
    "renda_familiar",
    "renda_per_capita",
    "situacao_moradia",
    "estuda_atualmente",
    "escolaridade",
    "turno_aula",
    "experiencia_formal",
    "experiencia_informal",
    "experiencia_jovem_aprendiz",
] + LOCATION_COLUMNS


TEXT_COLUMNS = [
    "sexo",
    "tipo_deficiencia",
    "raca",
    "como_conheceu",
    "bairro",
    "cidade",
    "uf",
    "situacao_moradia",
    "escolaridade",
    "turno_aula",
    "trabalhou_formal_ou_estagio",
    "teve_trabalho_informal",
]

BOOLEAN_COLUMNS = [
    "respondeu_socioeconomico",
    "tem_deficiencia",
    "estuda_atualmente",
    "foi_jovem_aprendiz",
]

NUMERIC_COLUMNS = [
    "idade_cadastro",
    "pessoas_domicilio",
    "pessoas_com_renda",
    "renda_familiar",
]

REQUIRED_UPLOAD_COLUMNS = {
    "codigo_candidato",
    "idade_cadastro",
    "bairro",
    "cidade",
    "uf",
}


def normalize(value: object) -> str:
    if pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().lower()


def clean_text(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    text = html.unescape(str(value)).strip()
    text = re.sub(r"\s+", " ", text)
    return text if text else pd.NA


def canonical_column(header: object) -> str | None:
    h = normalize(header)
    if h.startswith("coluna") or "telefone" in h or "email" in h or "e-mail" in h:
        return None
    exact = {
        "idade": "idade_cadastro",
        "sexo": "sexo",
        "raca": "raca",
        "bairro": "bairro",
        "cidade": "cidade",
    }
    if h in exact:
        return exact[h]
    rules = [
        ("respondeu socioeconomico", "respondeu_socioeconomico"),
        ("codigo do candidato", "codigo_candidato"),
        ("data nascimento", "data_nascimento"),
        ("tem deficiencia", "tem_deficiencia"),
        ("tipo deficiencia", "tipo_deficiencia"),
        ("como voce conheceu", "como_conheceu"),
        ("unidade federativa", "uf"),
        ("quantas pessoas moram", "pessoas_domicilio"),
        ("quantas pessoas trabalham na sua casa", "pessoas_com_renda"),
        ("quantas pessoas trabalham?", "pessoas_com_renda"),
        ("renda familiar mensal", "renda_familiar"),
        ("qual o tipo de sua moradia", "situacao_moradia"),
        ("a moradia e", "situacao_moradia"),
        ("vida escolar", "estuda_atualmente"),
        ("ate que ano", "escolaridade"),
        ("horario das aulas", "turno_aula"),
        ("ja trabalhou com carteira", "trabalhou_formal_ou_estagio"),
        ("trabalho informal", "teve_trabalho_informal"),
        ("ja foi jovem aprendiz", "foi_jovem_aprendiz"),
    ]
    return next((target for fragment, target in rules if fragment in h), None)


def infer_unit_year(filename: str) -> tuple[str | None, int | None]:
    match = re.search(r"\b(20\d{2})\b", filename)
    year = int(match.group(1)) if match else None
    unit = re.sub(r"\s+20\d{2}(?:\s*-\s*\d+)?\.xlsx$", "", filename, flags=re.IGNORECASE)
    unit = clean_text(unit)
    return (str(unit) if not pd.isna(unit) else None, year)


def _read_first_sheet(file: object) -> tuple[pd.DataFrame, str]:
    if hasattr(file, "getvalue"):
        source = BytesIO(file.getvalue())
    else:
        source = file
    workbook = pd.ExcelFile(source)
    for sheet_name in workbook.sheet_names:
        frame = pd.read_excel(workbook, sheet_name=sheet_name)
        if not frame.dropna(how="all").empty:
            return frame, sheet_name
    raise SpreadsheetValidationError("A planilha não possui uma aba preenchida.")


def parse_number(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float(value)
    text = str(value).strip().replace("R$", "").replace(" ", "")
    if re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+", text):
        text = text.replace(".", "")
    elif "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return pd.NA


def parse_nullable_boolean(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    key = normalize(value)
    if key in {"sim", "s", "true", "1"}:
        return True
    if key in {"nao", "n", "false", "0"}:
        return False
    if key.startswith("se sim"):
        detail = re.sub(r"^se sim\b.*?\?", "", str(value), flags=re.IGNORECASE).strip()
        return True if detail else pd.NA
    return pd.NA


def parse_experience(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    key = normalize(value)
    if key in {"nao", "n"} or key.startswith("nao "):
        return False
    if key in {"sim", "s"} or key.startswith("sim "):
        return True
    if key.startswith("se sim"):
        detail = re.sub(r"^se sim\b.*?\?", "", str(value), flags=re.IGNORECASE).strip()
        return True if detail else pd.NA
    return pd.NA


def _stable_record_key(unit: object, year: object, candidate_code: object, fallback: object) -> str:
    fallback_text = str(fallback)
    raw = f"{normalize(unit)}|{year}|{normalize(fallback_text)}"
    return sha256(raw.encode("utf-8")).hexdigest()


def clean_records(frame: pd.DataFrame, *, source_label: str) -> pd.DataFrame:
    result = frame.copy()
    for column in TEXT_COLUMNS:
        if column in result:
            result[column] = result[column].map(clean_text).astype("string")

    for column in BOOLEAN_COLUMNS:
        if column in result:
            result[column] = result[column].map(parse_nullable_boolean).astype("boolean")

    for column in NUMERIC_COLUMNS:
        if column in result:
            result[column] = result[column].map(parse_number).astype("Float64")

    bounds = {
        "idade_cadastro": (10, 30),
        "pessoas_domicilio": (1, 30),
        "pessoas_com_renda": (0, 30),
        "renda_familiar": (0, 50_000),
    }
    for column, (minimum, maximum) in bounds.items():
        if column in result:
            invalid = result[column].notna() & ~result[column].between(minimum, maximum)
            result.loc[invalid, column] = pd.NA

    if "uf" in result:
        result["uf"] = result["uf"].str.upper()
        result.loc[~result["uf"].fillna("").str.fullmatch(r"[A-Z]{2}"), "uf"] = pd.NA

    if "tipo_deficiencia" in result:
        disability_map = {
            "fisica": "Física",
            "fisico": "Física",
            "fisisco": "Física",
            "visual": "Visual",
            "visao": "Visual",
            "vicual": "Visual",
            "auditivo": "Auditiva",
            "auditiva": "Auditiva",
            "audicao": "Auditiva",
            "intelectual": "Intelectual",
        }
        result["tipo_deficiencia"] = result["tipo_deficiencia"].map(
            lambda value: disability_map.get(normalize(value), value) if not pd.isna(value) else pd.NA
        )

    result["renda_per_capita"] = (
        result.get("renda_familiar", pd.Series(pd.NA, index=result.index, dtype="Float64"))
        / result.get("pessoas_domicilio", pd.Series(pd.NA, index=result.index, dtype="Float64"))
    ).where(result.get("pessoas_domicilio", pd.Series(pd.NA, index=result.index)) > 0)

    result["experiencia_formal"] = result.get(
        "trabalhou_formal_ou_estagio", pd.Series(pd.NA, index=result.index)
    ).map(parse_experience).astype("boolean")
    result["experiencia_informal"] = result.get(
        "teve_trabalho_informal", pd.Series(pd.NA, index=result.index)
    ).map(parse_nullable_boolean).astype("boolean")
    result["experiencia_jovem_aprendiz"] = result.get(
        "foi_jovem_aprendiz", pd.Series(pd.NA, index=result.index)
    ).map(parse_nullable_boolean).astype("boolean")

    result["fonte_dados"] = source_label
    if "chave_registro" not in result:
        result["chave_registro"] = [
            _stable_record_key(unit, year, code, fallback)
            for unit, year, code, fallback in zip(
                result["unidade"],
                result["ano_processo"],
                result.get("codigo_candidato", pd.Series(pd.NA, index=result.index)),
                result.get("id_registro", result.index.astype(str)),
            )
        ]
    return normalize_locations(result).reindex(columns=FINAL_COLUMNS)


def process_uploaded_workbook(
    file: object,
    *,
    unit: str,
    year: int,
    source_label: str = "Upload da sessão",
) -> UploadResult:
    frame, _ = _read_first_sheet(file)
    original_columns = list(frame.columns)
    extra_columns = [column for column in original_columns if normalize(column).startswith("coluna")]
    if extra_columns:
        overflow = frame[extra_columns].notna().any(axis=1)
        if overflow.any():
            lines = ", ".join(str(index + 2) for index in frame.index[overflow][:10])
            raise SpreadsheetValidationError(
                "Há respostas deslocadas para colunas extras nas linhas "
                f"{lines}. O arquivo precisa de revisão antes de ser integrado."
            )

    mapping: dict[object, str] = {}
    ignored: list[str] = []
    for column in original_columns:
        target = canonical_column(column)
        if target and target not in mapping.values():
            mapping[column] = target
        elif not target and not normalize(column).startswith("coluna"):
            ignored.append(str(column))

    recognized = set(mapping.values())
    missing_required = sorted(REQUIRED_UPLOAD_COLUMNS - recognized)
    if missing_required:
        raise SpreadsheetValidationError(
            "Campos obrigatórios não reconhecidos: " + ", ".join(missing_required)
        )

    records = frame[list(mapping)].rename(columns=mapping).copy()
    filename = getattr(file, "name", "upload.xlsx")
    records["arquivo_origem"] = filename
    records["linha_origem"] = records.index + 2
    records["id_registro"] = [f"{Path(filename).stem}::L{line}" for line in records["linha_origem"]]
    records["unidade"] = unit.strip()
    records["ano_processo"] = int(year)
    cleaned = clean_records(records, source_label=source_label)

    warnings: list[str] = []
    if ignored:
        warnings.append(f"{len(ignored)} coluna(s) não utilizadas foram ignoradas.")
    invalid_age = cleaned["idade_cadastro"].isna().sum()
    if invalid_age:
        warnings.append(f"{invalid_age} registro(s) ficaram sem idade válida.")
    return UploadResult(cleaned, tuple(warnings), tuple(ignored))


def load_dashboard_baseline(path: str | Path) -> pd.DataFrame:
    data = pd.read_csv(path, low_memory=False)
    for column in [
        "respondeu_socioeconomico",
        "tem_deficiencia",
        "estuda_atualmente",
        "experiencia_formal",
        "experiencia_informal",
        "experiencia_jovem_aprendiz",
    ]:
        if column in data:
            data[column] = data[column].map(parse_nullable_boolean).astype("boolean")
    for column in ["idade_cadastro", "pessoas_domicilio", "pessoas_com_renda", "renda_familiar", "renda_per_capita"]:
        if column in data:
            data[column] = pd.to_numeric(data[column], errors="coerce").astype("Float64")
    return normalize_locations(data).reindex(columns=FINAL_COLUMNS)


def combine_incremental(base: pd.DataFrame, uploads: list[pd.DataFrame]) -> tuple[pd.DataFrame, int]:
    if not uploads:
        return base.copy(), 0
    uploaded = pd.concat(uploads, ignore_index=True)
    duplicate_mask = uploaded["chave_registro"].isin(set(base["chave_registro"]))
    duplicate_count = int(duplicate_mask.sum())
    uploaded = uploaded.loc[~duplicate_mask].drop_duplicates("chave_registro", keep="last")
    return normalize_locations(pd.concat([base, uploaded], ignore_index=True)), duplicate_count
