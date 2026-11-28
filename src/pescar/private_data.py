"""Lê somente os quatro arquivos autorizados de um repositório GitHub privado."""
from __future__ import annotations

from pathlib import Path
import json
import os
import re
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


FILES = (
    "inscricoes_dashboard.csv",
    "geocodificacao_bairros_validada.csv",
    "geocodificacao_unidades.csv",
    "geocodificacao_cidades.csv",
)
MAX_FILE_BYTES = 25 * 1024 * 1024


class PrivateDataError(ValueError):
    """Mensagem sanitizada, sem credenciais ou respostas com dados individuais."""


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        # Nunca encaminhar o cabeçalho de autenticação para outro endereço.
        raise HTTPError(request.full_url, code, "Redirecionamento bloqueado", headers, response)


def _request(url: str, token: str, *, raw: bool = False) -> bytes:
    request = Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "projeto-pescar-dashboard",
    })
    try:
        with build_opener(_NoRedirects()).open(request, timeout=30) as response:
            content = response.read(MAX_FILE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        raise PrivateDataError("Não foi possível acessar a base privada. Verifique o token, a permissão de leitura, o repositório e a referência configurada nos Secrets.") from None
    if len(content) > MAX_FILE_BYTES:
        raise PrivateDataError("Um arquivo privado excede o limite de leitura do aplicativo.")
    return content


def _metadata(url: str, token: str) -> dict:
    content = _request(url, token)
    try:
        payload = json.loads(content)
    except (ValueError, UnicodeError):
        raise PrivateDataError("O serviço de dados privados retornou metadados inválidos.") from None
    if not isinstance(payload, dict):
        raise PrivateDataError("O serviço de dados privados retornou metadados inválidos.")
    return payload


def fetch_private_snapshot(repository: str, ref: str, token: str, destination: Path) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise PrivateDataError("Configure private_data.repository no formato conta/repositorio.")
    if not token.strip() or not ref.strip():
        raise PrivateDataError("Configure private_data.token e private_data.ref nos Secrets.")
    base_url = f"https://api.github.com/repos/{repository}"
    if _metadata(base_url, token).get("private") is not True:
        raise PrivateDataError("A leitura foi bloqueada: o repositório de dados precisa ser privado.")
    sha = _metadata(f"{base_url}/commits/{quote(ref, safe='')}", token).get("sha", "")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise PrivateDataError("A referência da base privada não corresponde a um commit válido.")

    destination.mkdir(parents=True, exist_ok=True, mode=0o700)
    snapshot = destination / sha
    if all((snapshot / name).is_file() for name in FILES):
        return snapshot
    with tempfile.TemporaryDirectory(prefix="snapshot-", dir=destination) as staging:
        stage = Path(staging) / "data"
        stage.mkdir(mode=0o700)
        for name in FILES:
            content = _request(f"{base_url}/contents/data/{name}?{urlencode({'ref': sha})}", token, raw=True)
            if not content:
                raise PrivateDataError("Um dos arquivos privados está vazio. Revise a base antes de publicar uma atualização.")
            target = stage / name
            target.write_bytes(content)
            target.chmod(0o600)
        # Só disponibiliza o diretório depois que todos os arquivos foram obtidos.
        os.replace(stage, snapshot)
    return snapshot
