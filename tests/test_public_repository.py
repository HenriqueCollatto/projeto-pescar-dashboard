from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def test_only_reviewed_reference_tables_can_be_tracked_as_data():
    result = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True)
    paths = [path for path in result.stdout.decode().split("\0") if path]
    assert paths, "A auditoria exige um repositório com arquivos adicionados ao índice."
    allowed_data = {"data/reference/municipios.csv", "data/reference/bairros_aliases.csv"}
    forbidden_suffixes = {".xlsx", ".xls", ".xlsm", ".parquet", ".ipynb", ".html", ".pdf"}
    for name in paths:
        path = Path(name)
        assert path.suffix.lower() not in forbidden_suffixes, name
        if path.suffix.lower() == ".csv" or name.startswith("data/"):
            assert name in allowed_data, name
        assert name not in {".env", ".streamlit/secrets.toml"}, name
        assert not any(part in {".aws", ".codex", ".agents"} for part in path.parts), name
