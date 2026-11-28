import json
from urllib.error import HTTPError, URLError

import pytest

from pescar import private_data


SHA = "a" * 40
TOKEN = "credencial-ficticia-para-teste"
REPOSITORY = "conta-de-teste/repositorio-de-teste"


def test_all_files_use_one_commit_and_complete_snapshots_are_reused(monkeypatch, tmp_path):
    calls = []

    def request(url, token, *, raw=False):
        assert token == TOKEN
        calls.append((url, raw))
        if url.endswith(REPOSITORY):
            return json.dumps({"private": True}).encode()
        if "/commits/" in url:
            return json.dumps({"sha": SHA}).encode()
        assert raw
        assert url.endswith(f"?ref={SHA}")
        return b"campo_ficticio\nvalor_ficticio\n"

    monkeypatch.setattr(private_data, "_request", request)
    snapshot = private_data.fetch_private_snapshot(REPOSITORY, "main", TOKEN, tmp_path)
    assert snapshot.name == SHA
    assert {path.name for path in snapshot.iterdir()} == set(private_data.FILES)
    assert len(calls) == 6
    private_data.fetch_private_snapshot(REPOSITORY, "main", TOKEN, tmp_path)
    assert len(calls) == 8  # Revalida privacidade e commit, sem baixar novamente.


def test_repository_must_stay_private(monkeypatch, tmp_path):
    monkeypatch.setattr(private_data, "_request", lambda *args, **kwargs: b'{"private": false}')
    with pytest.raises(private_data.PrivateDataError, match="precisa ser privado"):
        private_data.fetch_private_snapshot(REPOSITORY, "main", TOKEN, tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("repository,ref,token", [("https://outro-host/repo", "main", TOKEN),
                                               (REPOSITORY, "", TOKEN), (REPOSITORY, "main", "")])
def test_invalid_config_is_rejected_without_network(monkeypatch, tmp_path, repository, ref, token):
    monkeypatch.setattr(private_data, "_request", lambda *args, **kwargs: pytest.fail("Não deve acessar rede"))
    with pytest.raises(private_data.PrivateDataError):
        private_data.fetch_private_snapshot(repository, ref, token, tmp_path)


def test_failed_download_never_exposes_partial_snapshot(monkeypatch, tmp_path):
    def request(url, token, *, raw=False):
        if url.endswith(REPOSITORY):
            return b'{"private": true}'
        if "/commits/" in url:
            return json.dumps({"sha": SHA}).encode()
        if private_data.FILES[1] in url:
            raise private_data.PrivateDataError("Falha simulada")
        return b"coluna_ficticia\nvalor_ficticio\n"

    monkeypatch.setattr(private_data, "_request", request)
    with pytest.raises(private_data.PrivateDataError):
        private_data.fetch_private_snapshot(REPOSITORY, "main", TOKEN, tmp_path)
    assert not (tmp_path / SHA).exists()
    assert list(tmp_path.iterdir()) == []


def test_requests_use_authorization_header_and_errors_hide_credentials(monkeypatch):
    class FailingOpener:
        def open(self, request, timeout):
            assert request.get_header("Authorization") == f"Bearer {TOKEN}"
            assert TOKEN not in request.full_url
            assert timeout == 30
            raise URLError(f"Mensagem externa com {TOKEN}")

    monkeypatch.setattr(private_data, "build_opener", lambda *args: FailingOpener())
    with pytest.raises(private_data.PrivateDataError) as captured:
        private_data._request("https://api.github.com/repos/conta/repositorio", TOKEN)
    assert TOKEN not in str(captured.value)
    assert "Mensagem externa" not in str(captured.value)


def test_redirects_cannot_forward_the_token():
    from urllib.request import Request

    request = Request("https://api.github.com/repos/conta/repositorio")
    with pytest.raises(HTTPError):
        private_data._NoRedirects().redirect_request(request, None, 302, "redirect", {}, "https://outro-host/")


def test_remote_data_is_not_requested_before_login(monkeypatch, app_path, tmp_path):
    from streamlit.testing.v1 import AppTest

    monkeypatch.delenv("PESCAR_REQUIRE_AUTH", raising=False)
    monkeypatch.setenv("PESCAR_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(private_data, "fetch_private_snapshot", lambda *args: pytest.fail("Rede antes do login"))
    app = AppTest.from_file(app_path, default_timeout=40)
    app.secrets["APP_PASSWORD"] = "senha-ficticia-apenas-do-teste"
    app.secrets["private_data"] = {"repository": REPOSITORY, "ref": "main", "token": TOKEN}
    app.run()
    assert not app.exception
    assert app.text_input[0].label == "Senha"
    assert len(app.metric) == 0


def test_private_snapshot_loads_only_after_successful_login(monkeypatch, app_path, private_data_dir, tmp_path):
    from streamlit.testing.v1 import AppTest

    calls = []

    def fetch(repository, ref, token, destination):
        calls.append((repository, ref))
        assert token == TOKEN
        return private_data_dir

    monkeypatch.delenv("PESCAR_REQUIRE_AUTH", raising=False)
    monkeypatch.setenv("PESCAR_DATA_DIR", str(tmp_path / "cloud-ficticio"))
    monkeypatch.setattr(private_data, "fetch_private_snapshot", fetch)
    app = AppTest.from_file(app_path, default_timeout=40)
    app.secrets["APP_PASSWORD"] = "senha-ficticia-apenas-do-teste"
    app.secrets["private_data"] = {"repository": REPOSITORY, "ref": "main", "token": TOKEN}
    app.run()
    assert not calls
    app.text_input[0].set_value("senha-ficticia-apenas-do-teste")
    app.button[0].click().run()
    assert not app.exception
    assert calls == [(REPOSITORY, "main")]
    assert app.metric[0].value == "48"
