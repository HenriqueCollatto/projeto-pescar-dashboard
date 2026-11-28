from streamlit.testing.v1 import AppTest


def test_access_is_blocked_without_configured_password(monkeypatch, app_path, private_data_dir):
    monkeypatch.delenv("PESCAR_REQUIRE_AUTH", raising=False)
    monkeypatch.setenv("PESCAR_DATA_DIR", str(private_data_dir))
    app = AppTest.from_file(app_path, default_timeout=40)
    app.secrets["APP_PASSWORD"] = ""
    app.run()
    assert not app.exception
    assert "Acesso bloqueado" in app.error[0].value
    assert len(app.metric) == 0


def test_private_baseline_is_not_required_until_after_authentication(monkeypatch, app_path, tmp_path):
    monkeypatch.setenv("PESCAR_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("PESCAR_REQUIRE_AUTH", raising=False)
    app = AppTest.from_file(app_path, default_timeout=40)
    app.secrets["APP_PASSWORD"] = "senha-exclusiva-do-teste"
    app.run()
    assert not app.exception
    assert app.text_input[0].label == "Senha"
    app.text_input[0].set_value("incorreta")
    app.button[0].click().run()
    assert app.error[0].value == "Senha incorreta."
    app.text_input[0].set_value("senha-exclusiva-do-teste")
    app.button[0].click().run()
    assert not app.exception
    assert "Nenhuma base privada" in app.info[0].value


def test_filters_reset_and_geography_work_without_private_coordinate_caches(monkeypatch, app_path, private_data_dir):
    monkeypatch.setenv("PESCAR_REQUIRE_AUTH", "false")
    monkeypatch.setenv("PESCAR_DATA_DIR", str(private_data_dir))
    app = AppTest.from_file(app_path, default_timeout=40)
    app.secrets["APP_PASSWORD"] = ""
    app.run()
    assert not app.exception
    assert app.metric[0].value == "48"
    app.multiselect(key="filter_year").set_value([2026]).run()
    app.multiselect(key="filter_unit").set_value(["Sede de Teste A"]).run()
    assert not app.exception
    assert app.metric[0].value == "12"
    next(button for button in app.button if button.label == "Limpar filtros").click().run()
    assert app.metric[0].value == "48"
    app.session_state["geo_mode"] = "Por origem"
    app.run()
    assert not app.exception
    app.radio(key="geo_level").set_value("Cidade").run()
    assert not app.exception
    app.session_state["geo_mode"] = "Por sede"
    app.run()
    assert not app.exception
