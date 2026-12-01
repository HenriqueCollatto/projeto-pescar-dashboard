from __future__ import annotations

from pathlib import Path
from hmac import compare_digest
import os
import sys

import numpy as np
import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from pescar.charts import (  # noqa: E402
    age_small_multiples,
    age_income_heatmap,
    unit_year_comparison,
    household_year_heatmap,
    income_year_box,
    pcd_by_unit,
    pcd_treemap,
    experience_age_heatmap,
    distance_chart,
    flow_map,
    flow_sankey,
    experience_coverage,
    housing_distribution,
    income_household_box,
    under_16_experience,
    volume_by_unit,
    volume_by_year_source,
)
from pescar.analysis import annual_summary, common_units, filter_records  # noqa: E402
from pescar.geography import aggregate_flows, distance_summary, read_neighborhood_coordinates  # noqa: E402
from pescar.locations import location_audit, review_suggestions  # noqa: E402
from pescar.private_data import PrivateDataError, fetch_private_snapshot  # noqa: E402
from pescar.etl import (  # noqa: E402
    SpreadsheetValidationError,
    combine_incremental,
    infer_unit_year,
    load_dashboard_baseline,
    process_uploaded_workbook,
)


DATA_DIR = Path(os.environ.get("PESCAR_DATA_DIR", str(ROOT / "data" / "private"))).expanduser().resolve()
BASELINE_PATH = DATA_DIR / "inscricoes_dashboard.csv"
GEOCODES_PATH = DATA_DIR / "geocodificacao_bairros_validada.csv"
LOGO = ROOT / "assets" / "pescar-50-anos.png"


st.set_page_config(
    page_title="Projeto Pescar | Inscrições",
    page_icon=str(LOGO) if LOGO.exists() else "📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


def authenticate() -> bool:
    try:
        expected = st.secrets.get("APP_PASSWORD")
    except FileNotFoundError:
        expected = None
    if not expected:
        if os.environ.get("PESCAR_REQUIRE_AUTH", "true").lower() == "false":
            return True
        st.error("Acesso bloqueado: configure APP_PASSWORD nos segredos do aplicativo.")
        return False
    if st.session_state.get("authenticated"):
        return True
    if LOGO.exists():
        st.image(str(LOGO), width=380)
    st.title("Dashboard de inscrições")
    st.caption("Acesso restrito à equipe do Projeto Pescar.")
    password = st.text_input("Senha", type="password")
    if st.button("Entrar", type="primary"):
        if compare_digest(password.encode("utf-8"), str(expected).encode("utf-8")):
            st.session_state["authenticated"] = True
            st.rerun()
        st.error("Senha incorreta.")
    return False


@st.cache_data(show_spinner="Carregando a base histórica...")
def load_base(path: str, version: int) -> pd.DataFrame:
    return load_dashboard_baseline(path)


@st.cache_data
def load_geocodes(path: str, version: int) -> pd.DataFrame:
    return read_neighborhood_coordinates(Path(path))


@st.cache_data
def load_geo_table(path: str, version: int) -> pd.DataFrame:
    path = Path(path)
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


@st.cache_resource(ttl=900, show_spinner="Carregando a base privada...")
def load_private_snapshot(repository: str, ref: str, token: str, destination: str) -> Path:
    return fetch_private_snapshot(repository, ref, token, Path(destination))


def format_int(value: float | int) -> str:
    return f"{int(value):,}".replace(",", ".")


def format_currency(value: float) -> str:
    if pd.isna(value):
        return "n.d."
    return "R$ " + f"{value:,.0f}".replace(",", ".")


def integrate_uploads(base: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    st.sidebar.subheader("Adicionar planilhas")
    files = st.sidebar.file_uploader(
        "Planilhas de inscritos",
        type=["xlsx"],
        accept_multiple_files=True,
        help="Os arquivos são processados apenas na sessão atual e não são gravados pelo dashboard.",
    )
    messages: list[str] = []
    if not files:
        st.session_state.pop("uploaded_frames", None)
        return base, messages

    existing_units = sorted(base["unidade"].dropna().unique())
    configurations = []
    with st.sidebar.expander("Configurar arquivos", expanded=True):
        for index, file in enumerate(files):
            inferred_unit, inferred_year = infer_unit_year(file.name)
            options = existing_units + ["Nova sede..."]
            default = existing_units.index(inferred_unit) if inferred_unit in existing_units else len(options) - 1
            selected = st.selectbox(
                f"Sede — {file.name}",
                options,
                index=default,
                key=f"unit_{index}_{file.name}",
            )
            if selected == "Nova sede...":
                selected = st.text_input(
                    "Nome da nova sede",
                    value=inferred_unit or "",
                    key=f"new_unit_{index}_{file.name}",
                ).strip()
            year = st.number_input(
                "Ano do processo",
                min_value=2020,
                max_value=2100,
                value=inferred_year or 2026,
                step=1,
                key=f"year_{index}_{file.name}",
            )
            configurations.append((file, selected, int(year)))

    if st.sidebar.button("Integrar arquivos", type="primary", width="stretch"):
        processed = []
        with st.spinner("Validando e integrando planilhas..."):
            for file, unit, year in configurations:
                if not unit:
                    messages.append(f"{file.name}: informe uma sede.")
                    continue
                try:
                    result = process_uploaded_workbook(file, unit=unit, year=year)
                    processed.append(result.data)
                    messages.extend(f"{file.name}: {warning}" for warning in result.warnings)
                except SpreadsheetValidationError as error:
                    messages.append(f"{file.name}: {error}")
        st.session_state["uploaded_frames"] = processed

    uploads = st.session_state.get("uploaded_frames", [])
    combined, duplicates = combine_incremental(base, uploads)
    if duplicates:
        messages.append(f"{duplicates} registro(s) já existentes na base histórica não foram duplicados.")
    return combined, messages


def reset_chart_selections() -> None:
    st.session_state["chart_epoch"] = st.session_state.get("chart_epoch", 0) + 1


def clear_filters(data: pd.DataFrame) -> None:
    ages = data["idade_cadastro"].dropna()
    age_min, age_max = (int(ages.min()), int(ages.max())) if not ages.empty else (10, 30)
    if age_min == age_max:
        age_min, age_max = age_min - 1, age_max + 1
    income = data["renda_per_capita"].dropna()
    income_max = max(100, int(np.ceil(income.max() / 100) * 100)) if not income.empty else 5000
    defaults = {
        "filter_source": sorted(data.fonte_dados.unique()),
        "filter_year": sorted(int(year) for year in data.ano_processo.dropna().unique()),
        "filter_unit": [], "filter_age": (age_min, age_max), "filter_income": (0, income_max),
        "filter_city": [], "filter_uf": [], "filter_sex": [], "filter_race": [],
        "filter_neighborhood": [], "filter_pcd": "Todos", "filter_pcd_type": [],
        "age_facets": data.unidade.value_counts().head(6).index.tolist(),
    }
    st.session_state.update(defaults)
    reset_chart_selections()


def preserve_geo_mode() -> None:
    selected = st.session_state.get("geo_mode")
    if selected is None:
        st.session_state["geo_mode"] = st.session_state.get("last_geo_mode", "Por sede")
    else:
        st.session_state["last_geo_mode"] = selected


def select_from_chart(key: str, target: str, kind: str = "plotly") -> None:
    state = st.session_state.get(key, {})
    selection = state.get("selection", {})
    if kind == "altair":
        points = selection.get("tipo_pcd", [])
        values = [point["tipo_deficiencia"] for point in points if "tipo_deficiencia" in point]
        st.session_state["filter_pcd"] = "Sim" if values else "Todos"
    else:
        points = selection.get("points", [])
        values = list(dict.fromkeys(point["customdata"][0] for point in points if point.get("customdata")))
        if target == "filter_year":
            values = [int(value) for value in values]
    if values or kind == "altair":
        st.session_state[target] = values
        reset_chart_selections()


def coordinated_plot(figure, name: str, target: str) -> None:
    key = f"chart_{name}_{st.session_state.get('chart_epoch', 0)}"
    st.plotly_chart(figure, width="stretch", key=key, selection_mode="points",
                    on_select=lambda: select_from_chart(key, target), theme=None)


def apply_filters(data: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    st.sidebar.divider()
    st.sidebar.subheader("Filtros globais")
    st.sidebar.button("Limpar filtros", on_click=lambda: clear_filters(data), width="stretch")

    def multiple(label, column, key, default=None, values=None):
        options = values if values is not None else sorted(data[column].dropna().unique())
        if key in st.session_state:
            st.session_state[key] = [value for value in st.session_state[key] if value in options]
            default = None
        return st.sidebar.multiselect(label, options, default=default, key=key, on_change=reset_chart_selections)

    sources = sorted(data["fonte_dados"].unique())
    years = sorted(int(value) for value in data["ano_processo"].dropna().unique())
    filters = {
        "fonte_dados": multiple("Fonte", "fonte_dados", "filter_source", sources),
        "ano_processo": multiple("Ano", "ano_processo", "filter_year", years, values=years),
        "unidade": multiple("Sede", "unidade", "filter_unit", []),
    }
    valid_age = data["idade_cadastro"].dropna()
    age_min, age_max = (int(valid_age.min()), int(valid_age.max())) if not valid_age.empty else (10, 30)
    if age_min == age_max:
        age_min, age_max = age_min - 1, age_max + 1
    filters["idade_cadastro"] = st.sidebar.slider("Idade", age_min, age_max, (age_min, age_max), key="filter_age", on_change=reset_chart_selections)
    valid_income = data["renda_per_capita"].dropna()
    income_max = max(100, int(np.ceil(valid_income.max() / 100) * 100)) if not valid_income.empty else 5000
    filters["renda_per_capita"] = st.sidebar.slider("Renda per capita (R$)", 0, income_max, (0, income_max), step=100, key="filter_income", on_change=reset_chart_selections)
    with st.sidebar.expander("Mais filtros"):
        for label, column, key in [("UF", "uf", "filter_uf"), ("Cidade", "cidade", "filter_city"),
                                    ("Sexo", "sexo", "filter_sex"), ("Raça/cor", "raca", "filter_race")]:
            filters[column] = st.multiselect(label, sorted(data[column].dropna().unique()), key=key, on_change=reset_chart_selections)
        neighborhood_labels = data.dropna(subset=["bairro", "cidade", "uf"]).drop_duplicates("chave_local").copy()
        label_map = dict(zip(neighborhood_labels["chave_local"], neighborhood_labels["bairro"] + " — " + neighborhood_labels["cidade"] + "/" + neighborhood_labels["uf"]))
        filters["chave_local"] = st.multiselect("Bairro e município", sorted(label_map, key=label_map.get),
                                                format_func=label_map.get, key="filter_neighborhood", on_change=reset_chart_selections)
        filters["tem_deficiencia"] = st.selectbox("PCD", ["Todos", "Sim", "Não", "Sem resposta"], key="filter_pcd", on_change=reset_chart_selections)
        disability_types = sorted(data.loc[data["tem_deficiencia"].eq(True), "tipo_deficiencia"].fillna("Tipo não informado").unique())
        filters["tipo_deficiencia"] = st.multiselect("Tipo de deficiência", disability_types, key="filter_pcd_type", on_change=reset_chart_selections)
    return filter_records(data, filters), filters


def coverage_table(data: pd.DataFrame) -> pd.DataFrame:
    columns = {
        "idade_cadastro": "Idade",
        "renda_per_capita": "Renda per capita",
        "bairro": "Bairro",
        "cidade": "Cidade",
        "tem_deficiencia": "PCD",
        "experiencia_formal": "Trabalho formal/estágio",
        "experiencia_informal": "Trabalho informal",
        "experiencia_jovem_aprendiz": "Jovem Aprendiz",
    }
    rows = []
    for column, label in columns.items():
        valid = int(data[column].notna().sum())
        rows.append({"Campo": label, "Respostas válidas": valid, "Cobertura (%)": round(valid / len(data) * 100, 1) if len(data) else 0})
    return pd.DataFrame(rows)


if not authenticate():
    st.stop()

try:
    private_settings = st.secrets.get("private_data")
except FileNotFoundError:
    private_settings = None
if private_settings is not None:
    try:
        DATA_DIR = load_private_snapshot(
            str(private_settings.get("repository", "")), str(private_settings.get("ref", "main")),
            str(private_settings.get("token", "")), str(DATA_DIR / "snapshots"),
        )
    except PrivateDataError as error:
        st.error(str(error))
        st.stop()
    BASELINE_PATH = DATA_DIR / "inscricoes_dashboard.csv"
    GEOCODES_PATH = DATA_DIR / "geocodificacao_bairros_validada.csv"

if not BASELINE_PATH.exists():
    st.info("Nenhuma base privada configurada. Consulte o README e defina PESCAR_DATA_DIR no servidor. Os dados reais não fazem parte deste repositório público.")
    st.stop()

base = load_base(str(BASELINE_PATH), BASELINE_PATH.stat().st_mtime_ns)
data, upload_messages = integrate_uploads(base)
filtered, filters = apply_filters(data)

if LOGO.exists():
    title_column, logo_column = st.columns([3, 1], vertical_alignment="center")
    with title_column:
        st.title("Quem se inscreve no Projeto Pescar?")
    with logo_column:
        st.image(str(LOGO), width=240)
else:
    st.title("Quem se inscreve no Projeto Pescar?")
st.caption("Explore o perfil dos inscritos, compare sedes e ciclos e acompanhe as origens das inscrições.")
active = []
if filters["unidade"]:
    active.append("Sedes: " + ", ".join(filters["unidade"]))
active.append("Anos: " + ", ".join(str(year) for year in filters["ano_processo"]))
if filters["tipo_deficiencia"]:
    active.append("Tipo PCD: " + ", ".join(filters["tipo_deficiencia"]))
st.caption(" · ".join(active))

for message in upload_messages:
    st.warning(message)

if filtered.empty:
    st.warning("Nenhum registro corresponde aos filtros selecionados.")
    st.stop()

def numeric_median(column: str, suffix: str = "") -> str:
    value = filtered[column].median()
    return f"{value:g}{suffix}" if pd.notna(value) else "n.d."


valid_pcd = int(filtered["tem_deficiencia"].notna().sum())
pcd_yes = int(filtered["tem_deficiencia"].eq(True).sum())
top = st.columns(3)
top[0].metric("Inscrições", format_int(len(filtered)), help="Registros de inscrição; uma pessoa pode se inscrever em mais de uma sede ou ciclo.")
top[1].metric("Sedes", format_int(filtered["unidade"].nunique()))
top[2].metric("Renda per capita mediana", format_currency(filtered["renda_per_capita"].median()),
              help=f"{format_int(filtered['renda_per_capita'].notna().sum())} respostas válidas")
bottom = st.columns(3)
bottom[0].metric("Idade mediana", numeric_median("idade_cadastro", " anos"))
bottom[1].metric("Moradores por domicílio", numeric_median("pessoas_domicilio"), help="Mediana entre respostas válidas.")
bottom[2].metric("Inscrições PCD", f"{100 * pcd_yes / valid_pcd:.1f}%" if valid_pcd else "n.d.",
                 help=f"{format_int(pcd_yes)} Sim entre {format_int(valid_pcd)} respostas válidas")

overview_tab, units_tab, geography_tab, profile_tab, inclusion_tab, quality_tab = st.tabs(
    ["Visão geral", "Sedes e evolução", "Origem e sedes", "Perfil socioeconômico", "Experiência e inclusão", "Qualidade dos dados"]
)

with overview_tab:
    st.subheader("Volume, alcance e perfil das inscrições")
    st.caption("Clique em um ano ou uma sede para filtrar todo o dashboard. Os dois gráficos mantêm as alternativas disponíveis para você mudar a seleção.")
    left, right = st.columns([1, 1.3])
    with left:
        coordinated_plot(volume_by_year_source(filter_records(data, filters, ignore="ano_processo")), "year", "filter_year")
    with right:
        unit_context = filter_records(data, filters, ignore="unidade")
        unit_limit = st.select_slider("Sedes no gráfico", options=[10, 15, 30, 60], value=15)
        coordinated_plot(volume_by_unit(unit_context, limit=unit_limit), "unit", "filter_unit")
    years = sorted(filters["ano_processo"])
    summary = annual_summary(filtered, years)
    st.subheader("Leitura do recorte")
    if len(years) >= 2:
        first, last = years[0], years[-1]
        before, after = len(filtered[filtered.ano_processo.eq(first)]), len(filtered[filtered.ano_processo.eq(last)])
        if before:
            change = 100 * (after - before) / before
            st.write(f"Entre {first} e {last}, o volume passou de **{format_int(before)}** para **{format_int(after)}** inscrições ({change:+.1f}%). Compare também as sedes presentes nos dois ciclos na aba ‘Sedes e evolução’.")
    joint = filtered[["idade_cadastro", "renda_per_capita"]].notna().all(axis=1).sum()
    st.plotly_chart(age_income_heatmap(filtered), width="stretch", theme=None)
    st.caption(f"Idade e renda disponíveis em conjunto: {format_int(joint)} de {format_int(len(filtered))} inscrições ({joint / len(filtered):.1%}). As células mostram proporções, não correlações ou efeitos causais.")
    st.dataframe(summary, hide_index=True, width="stretch",
                 column_config={"Ano": st.column_config.NumberColumn(format="%d"), "PCD (%)": st.column_config.NumberColumn(format="%.1f")})

with units_tab:
    st.subheader("O que mudou entre os ciclos e entre as sedes?")
    common = common_units(data[data.fonte_dados.isin(filters["fonte_dados"])], years)
    scope = st.radio("Comparar ciclos", ["Todas as sedes", "Somente sedes presentes em todos os anos selecionados"], horizontal=True)
    comparable = filtered[filtered.unidade.isin(common)] if scope.startswith("Somente") else filtered
    st.caption(f"{len(common)} sedes possuem inscrições nos {len(years)} ano(s) selecionado(s). Ausência de uma sede em um ciclo não é apresentada como zero inscrições.")
    if len(years) >= 2:
        st.plotly_chart(unit_year_comparison(comparable, years[0], years[-1], availability=data[data.fonte_dados.isin(filters["fonte_dados"])]), width="stretch", theme=None)
        totals = [len(comparable[comparable.ano_processo.eq(year)]) for year in [years[0], years[-1]]]
        if totals[0]:
            st.caption(f"Neste conjunto de sedes: {format_int(totals[0])} → {format_int(totals[1])} inscrições ({100 * (totals[1] / totals[0] - 1):+.1f}%).")
    st.plotly_chart(household_year_heatmap(comparable), width="stretch", theme=None)
    st.caption("Cada coluna representa um ano e soma 100% das respostas válidas sobre moradores. Azul mais escuro indica maior percentual; a última faixa reúne domicílios com 6 ou mais pessoas.")
    st.plotly_chart(income_year_box(comparable), width="stretch", theme=None)
    st.caption("Renda: pontos indicam outliers; escala inicial até o percentil 99, com todos os valores válidos nas estatísticas. Reduza o zoom para ver os extremos.")
    available_units = sorted(comparable.unidade.unique())
    defaults = comparable.unidade.value_counts().head(6).index.tolist()
    chosen_units = st.multiselect("Sedes para comparar o perfil etário", available_units, default=defaults, key="age_facets")
    if chosen_units:
        st.plotly_chart(age_small_multiples(comparable, chosen_units), width="stretch", theme=None)
        st.caption("Small multiples com as mesmas escalas. Cada curva usa as idades válidas da respectiva sede e ano; as áreas dos anos são sobrepostas.")

with geography_tab:
    st.subheader("De onde vêm as inscrições e para quais sedes vão?")
    st.caption("Os controles desta aba detalham o recorte dos filtros globais. As conexões representam inscrições, não trajetos observados.")
    mode = st.segmented_control("Explorar conexões", ["Por origem", "Por sede"], default="Por sede", selection_mode="single", key="geo_mode", on_change=preserve_geo_mode)
    level = st.radio("Agrupar origens por", ["Bairro", "Cidade"], horizontal=True, key="geo_level")
    geo_data = filtered.copy()
    if mode == "Por origem":
        eligible = filtered.dropna(subset=["cidade", "uf"])
        if level == "Bairro":
            eligible = eligible.dropna(subset=["bairro"])
            origin_labels = dict(zip(eligible.chave_local, eligible.bairro + " — " + eligible.cidade + "/" + eligible.uf))
            keys = eligible.chave_local.value_counts().index.tolist()
            if keys:
                chosen_origin = st.selectbox("Bairro de origem", keys, format_func=origin_labels.get, key="geo_origin_neighborhood")
                geo_data = filtered[filtered.chave_local.eq(chosen_origin)]
            else:
                geo_data = filtered.iloc[:0]
        else:
            labels = eligible.cidade + "/" + eligible.uf
            options = labels.value_counts().index.tolist()
            if options:
                chosen_city = st.selectbox("Cidade de origem", options, key="geo_origin_city")
                geo_data = filtered[(filtered.cidade + "/" + filtered.uf).eq(chosen_city)]
            else:
                geo_data = filtered.iloc[:0]
    else:
        chosen_unit = st.selectbox("Sede de destino", ["Todas as sedes"] + sorted(filtered.unidade.unique()), key="geo_destination")
        if chosen_unit != "Todas as sedes":
            geo_data = filtered[filtered.unidade.eq(chosen_unit)]

    geocodes = load_geocodes(str(GEOCODES_PATH), GEOCODES_PATH.stat().st_mtime_ns if GEOCODES_PATH.exists() else 0)
    unit_path = DATA_DIR / "geocodificacao_unidades.csv"
    city_path = DATA_DIR / "geocodificacao_cidades.csv"
    unit_coords = load_geo_table(str(unit_path), unit_path.stat().st_mtime_ns if unit_path.exists() else 0)
    city_coords = load_geo_table(str(city_path), city_path.stat().st_mtime_ns if city_path.exists() else 0)
    flows = aggregate_flows(geo_data, geocodes, unit_coords, level=level, cities=city_coords)
    if flows.empty:
        st.info("Não há localidades válidas neste recorte. Os registros continuam disponíveis nas demais análises.")
    else:
        grouped = flows.groupby(["origem", "unidade"], as_index=False)["inscricoes"].sum().sort_values("inscricoes", ascending=False)
        maximum = len(grouped)
        limit = st.slider("Quantidade máxima de conexões", 1, max(2, maximum), min(20, maximum), key=f"geo_connections_{mode}_{level}")
        chosen_pairs = grouped.head(limit)[["origem", "unidade"]]
        visible_flows = flows.merge(chosen_pairs, on=["origem", "unidade"], how="inner")
        fit_all = st.toggle("Enquadrar todas as localizações exibidas", value=False)
        origin_covered = int(flows.loc[flows.latitude.notna(), "inscricoes"].sum())
        connected = flows[["latitude", "longitude", "latitude_sede", "longitude_sede"]].notna().all(axis=1)
        link_covered = int(flows.loc[connected, "inscricoes"].sum())
        st.caption(f"Recorte geográfico: {format_int(len(geo_data))} inscrições. Origens localizadas: {origin_covered / len(geo_data):.1%}; conexões com ambos os pontos: {link_covered / len(geo_data):.1%}. Exibindo {min(limit, maximum)} de {maximum} conexões ({int(visible_flows.inscricoes.sum()) / len(geo_data):.1%} das inscrições).")
        st.plotly_chart(flow_map(visible_flows, fit_all=fit_all), width="stretch", theme=None)
        st.plotly_chart(flow_sankey(visible_flows), width="stretch", theme=None)
        st.caption("O Sankey inclui conexões sem coordenadas. No mapa, pontos azuis são origens e laranjas são sedes; a espessura das linhas representa o volume de inscrições. Consulte a precisão no ponto: sedes localizadas apenas na rua são aproximadas e não entram no cálculo de distância.")
        display = grouped.rename(columns={"origem": "Origem", "unidade": "Sede", "inscricoes": "Inscrições"})
        with st.expander("Ver todas as conexões do recorte"):
            st.dataframe(display, hide_index=True, width="stretch")
    st.subheader("Distância aproximada até a sede")
    neighborhood_flows = aggregate_flows(geo_data, geocodes, unit_coords, level="Bairro")
    distances = distance_summary(neighborhood_flows, geo_data)
    st.plotly_chart(distance_chart(distances), width="stretch", theme=None)
    st.caption("Linha reta entre o ponto representativo do bairro e o endereço da sede. Média, mediana e quartis são ponderados pelo número de inscrições. Traço cinza: intervalo Q1–Q3. Não representa distância de viagem ou tempo de transporte. A seleção Bairro/Cidade e o limite de conexões não alteram esse método.")
    if not distances.empty:
        low = distances[(distances["Cobertura (%)"] < 50) & (distances["Com distância"] > 0)]
        if not low.empty:
            st.warning("A distância representa menos de metade das inscrições em: " + ", ".join(low["Sede"]) + ". Consulte a cobertura antes de comparar.")
        st.dataframe(distances, hide_index=True, width="stretch",
                     column_config={"Cobertura (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
                                    **{column: st.column_config.NumberColumn(format="%.1f") for column in ["Média (km)", "Mediana (km)", "Q1 (km)", "Q3 (km)"]}})
    st.caption("Bairros não confirmados, coordenadas apenas municipais e sedes sem endereço preciso não entram no cálculo. Os endereços fornecidos não têm vigência histórica informada.")

with profile_tab:
    st.subheader("Qual é o perfil socioeconômico dos inscritos?")
    left, right = st.columns([1.2, 1])
    with left:
        st.plotly_chart(income_household_box(filtered), width="stretch", theme=None)
    with right:
        st.plotly_chart(housing_distribution(filtered), width="stretch", theme=None)
    st.caption("A renda per capita já divide a renda pelo número de moradores. O gráfico descreve distribuições; não estabelece que o tamanho da família cause a diferença de renda.")

with inclusion_tab:
    st.subheader("Qual experiência profissional os inscritos declaram?")
    st.caption("Percentuais calculados entre respostas válidas. Campo vazio permanece ausente; idade inferior a 16 anos não define o tipo de experiência.")
    st.plotly_chart(experience_age_heatmap(filtered), width="stretch", theme=None)
    coverage = experience_coverage(filtered)
    st.dataframe(coverage, hide_index=True, width="stretch",
                 column_config={"Cobertura": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
                                "Sim entre respostas válidas": st.column_config.NumberColumn(format="%.1f%%")})
    low_coverage = coverage.loc[coverage["Cobertura"] < 50, "Experiência"].tolist()
    if low_coverage:
        st.warning("Cobertura inferior a 50% para: " + ", ".join(low_coverage) + ". O percentual descreve os respondentes, não toda a base.")
    st.plotly_chart(under_16_experience(filtered), width="stretch", theme=None)

    st.subheader("Como as inscrições PCD se distribuem entre as sedes?")
    st.plotly_chart(pcd_by_unit(filtered), width="stretch", theme=None)
    st.caption("Cada ponto mostra a proporção entre as respostas válidas da sede. Passe o cursor para ver quantidade e denominador; percentuais com poucas respostas exigem cuidado.")
    pcd_context = filter_records(data, filters, ignore="tipo_deficiencia")
    treemap = pcd_treemap(pcd_context)
    if treemap is not None:
        key = f"chart_pcd_{st.session_state.get('chart_epoch', 0)}"
        st.altair_chart(treemap, width="stretch", key=key, on_select=lambda: select_from_chart(key, "filter_pcd_type", "altair"), selection_mode="tipo_pcd", theme=None)
        st.caption("A área corresponde ao número de inscrições PCD de cada tipo. A seleção atualiza os filtros globais; use ‘Limpar filtros’ para voltar ao conjunto completo.")
    else:
        st.info("Não há inscrições PCD no recorte para detalhar os tipos.")

with quality_tab:
    st.subheader("Quanto dos dados sustenta cada análise?")
    st.dataframe(coverage_table(filtered), width="stretch", hide_index=True,
                 column_config={"Cobertura (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%")})
    st.subheader("Tratamento de bairros e municípios")
    audit = location_audit(filtered)
    st.caption("Cada linha reúne nomes de localidades e quantidade de inscrições. Valores inválidos são mantidos na auditoria como origem e ficam ausentes nas análises geográficas.")
    st.dataframe(audit.rename(columns={"bairro_original": "Bairro informado", "bairro": "Bairro padronizado", "cidade_original": "Cidade informada", "cidade": "Cidade padronizada", "uf": "UF", "status_cidade": "Validação do município", "status_bairro": "Tratamento do bairro"}), hide_index=True, width="stretch")
    st.download_button("Baixar auditoria agregada de localidades", audit.to_csv(index=False).encode("utf-8-sig"), file_name="auditoria_localidades.csv", mime="text/csv")
    with st.expander("Sugestões de grafia para revisão — não aplicadas automaticamente"):
        suggestions = review_suggestions(filtered)
        st.dataframe(suggestions, hide_index=True, width="stretch")
    with st.expander("Endereços e precisão das sedes"):
        if not unit_coords.empty:
            st.dataframe(unit_coords.reindex(columns=["unidade", "endereco", "cidade_sede", "uf_sede", "status_endereco", "precisao_sede"]), hide_index=True, width="stretch")
    st.subheader("Origem dos registros")
    source_summary = filtered.groupby(["fonte_dados", "ano_processo"]).size().rename("Inscrições").reset_index()
    st.dataframe(source_summary, width="stretch", hide_index=True)
    st.caption("Uploads são processados em memória nesta sessão. A contagem é de inscrições, não de pessoas únicas. As comparações disponíveis são anuais; não há data de inscrição para analisar sazonalidade diária ou mensal.")
