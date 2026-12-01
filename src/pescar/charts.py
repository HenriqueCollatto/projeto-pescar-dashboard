from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import altair as alt


COLORS = {
    "primary": "#004E89",
    "secondary": "#EC720A",
    "dark": "#17324D",
    "light": "#D8E7F4",
    "muted": "#7D8A96",
    "base": "#004E89",
    "upload": "#EC720A",
}

YEAR_COLORS = [COLORS["primary"], COLORS["secondary"], "#7546A3", "#23836B"]


def empty_figure(message: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(text=message, x=.5, y=.5, xref="paper", yref="paper", showarrow=False)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _layout(fig, height=300)


def _layout(fig: go.Figure, *, height: int = 430) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=30, r=35, t=65, b=45),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COLORS["dark"]),
        legend_title_text="",
        hoverlabel=dict(bgcolor="white"),
        colorway=YEAR_COLORS,
        modebar_remove=["lasso2d", "select2d"],
    )
    fig.update_xaxes(automargin=True, title_standoff=12)
    fig.update_yaxes(automargin=True, title_standoff=12)
    return fig


def volume_by_year_source(data: pd.DataFrame) -> go.Figure:
    grouped = (
        data.groupby(["ano_processo", "fonte_dados"], dropna=False)
        .size()
        .rename("Inscrições")
        .reset_index()
    )
    fig = px.bar(
        grouped,
        x="ano_processo",
        y="Inscrições",
        color="fonte_dados",
        barmode="group",
        text_auto=True,
        color_discrete_map={"Base histórica": COLORS["base"], "Upload da sessão": COLORS["upload"]},
        labels={"ano_processo": "Ano", "fonte_dados": "Fonte"},
        title="Volume de inscrições por ano",
    )
    fig.update_xaxes(type="category")
    for trace in fig.data:
        trace.customdata = [[int(year)] for year in trace.x]
    fig.update_layout(clickmode="event+select")
    return _layout(fig)


def volume_by_unit(data: pd.DataFrame, limit: int = 15) -> go.Figure:
    counts = data["unidade"].value_counts().head(limit).sort_values().rename_axis("Unidade").reset_index(name="Inscrições")
    fig = px.bar(
        counts,
        x="Inscrições",
        y="Unidade",
        orientation="h",
        text_auto=True,
        color_discrete_sequence=[COLORS["primary"]],
        title=f"Unidades com maior volume (até {limit})",
        custom_data=["Unidade"],
    )
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(clickmode="event+select")
    fig.update_yaxes(title="")
    return _layout(fig, height=480)


def age_unit_heatmap(data: pd.DataFrame, limit: int = 20) -> go.Figure:
    subset = data.dropna(subset=["idade_cadastro", "unidade"]).copy()
    top_units = subset["unidade"].value_counts().head(limit).index
    subset = subset[subset["unidade"].isin(top_units)]
    table = pd.crosstab(subset["unidade"], subset["idade_cadastro"], normalize="index").mul(100)
    table = table.reindex(top_units).sort_index(axis=1)
    fig = go.Figure(
        go.Heatmap(
            z=table.values,
            x=[int(value) for value in table.columns],
            y=table.index,
            colorscale=[[0, "#F1F7F8"], [1, COLORS["primary"]]],
            colorbar=dict(title="% da unidade"),
            hovertemplate="Unidade: %{y}<br>Idade: %{x}<br>Percentual: %{z:.1f}%<extra></extra>",
        )
    )
    fig.update_layout(title=f"Distribuição de idade por unidade (até {limit})")
    fig.update_xaxes(title="Idade")
    fig.update_yaxes(title="")
    return _layout(fig, height=max(450, 25 * len(table) + 160))


def income_household_box(data: pd.DataFrame) -> go.Figure:
    subset = data.dropna(subset=["pessoas_domicilio", "renda_per_capita"]).copy()
    upper = subset["renda_per_capita"].quantile(0.99) if not subset.empty else 0
    visible = subset.copy()
    visible["Pessoas no domicílio"] = visible["pessoas_domicilio"].map(lambda value: str(int(value)) if value < 10 else "10 ou mais")
    fig = px.box(
        visible,
        x="Pessoas no domicílio",
        y="renda_per_capita",
        points="outliers",
        color_discrete_sequence=[COLORS["primary"]],
        labels={"renda_per_capita": "Renda per capita (R$)"},
        title="Renda per capita por tamanho do domicílio",
    )
    fig.add_annotation(
        text="Pontos: outliers. Escala inicial até o percentil 99; reduza o zoom para ver os extremos.<br>As estatísticas usam todos os valores válidos.",
        xref="paper",
        yref="paper",
        x=0,
        y=-0.22,
        showarrow=False,
        font=dict(size=11, color=COLORS["muted"]),
    )
    fig.update_traces(marker=dict(size=4, opacity=.65))
    if upper > 0:
        fig.update_yaxes(range=[0, float(upper)])
    fig.update_xaxes(categoryorder="array", categoryarray=[str(i) for i in range(1, 10)] + ["10 ou mais"])
    return _layout(fig, height=480).update_layout(margin_b=100)


def housing_distribution(data: pd.DataFrame) -> go.Figure:
    valid = data.dropna(subset=["situacao_moradia"])
    counts = valid["situacao_moradia"].value_counts(normalize=True).mul(100).sort_values().reset_index()
    counts.columns = ["Situação da moradia", "Percentual"]
    fig = px.bar(
        counts,
        x="Percentual",
        y="Situação da moradia",
        orientation="h",
        text_auto=".1f",
        color_discrete_sequence=[COLORS["secondary"]],
        title="Situação da moradia entre respostas válidas",
    )
    fig.update_traces(texttemplate="%{x:.1f}%")
    return _layout(fig)


def pcd_distribution(data: pd.DataFrame) -> go.Figure:
    valid = data.dropna(subset=["tem_deficiencia"])
    yes = valid[valid["tem_deficiencia"].eq(True)]
    types = yes["tipo_deficiencia"].fillna("Tipo não informado").value_counts().sort_values().reset_index()
    types.columns = ["Tipo", "Candidatos"]
    fig = px.bar(
        types,
        x="Candidatos",
        y="Tipo",
        orientation="h",
        text_auto=True,
        color_discrete_sequence=[COLORS["primary"]],
        title="Tipos de deficiência declarados",
    )
    return _layout(fig)


EXPERIENCE_LABELS = {
    "experiencia_formal": "Trabalho formal ou estágio",
    "experiencia_informal": "Trabalho informal",
    "experiencia_jovem_aprendiz": "Jovem Aprendiz",
}


def experience_coverage(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    total = len(data)
    for column, label in EXPERIENCE_LABELS.items():
        valid = data[column].notna().sum()
        yes = data[column].eq(True).sum()
        rows.append(
            {
                "Experiência": label,
                "Respostas válidas": int(valid),
                "Cobertura": valid / total * 100 if total else 0,
                "Sim entre respostas válidas": yes / valid * 100 if valid else np.nan,
            }
        )
    return pd.DataFrame(rows)


def experience_chart(data: pd.DataFrame) -> go.Figure:
    coverage = experience_coverage(data)
    fig = px.bar(
        coverage,
        y="Experiência",
        x="Sim entre respostas válidas",
        orientation="h",
        text_auto=".1f",
        color="Cobertura",
        color_continuous_scale=[[0, "#E7ECEF"], [1, COLORS["primary"]]],
        range_color=[0, 100],
        labels={"Sim entre respostas válidas": "Percentual de Sim", "Cobertura": "Cobertura (%)"},
        title="Experiência declarada e cobertura das perguntas",
    )
    fig.update_traces(texttemplate="%{x:.1f}%")
    return _layout(fig)


def under_16_experience(data: pd.DataFrame) -> go.Figure:
    subset = data[data["idade_cadastro"].lt(16)].copy()
    rows = []
    for column, label in EXPERIENCE_LABELS.items():
        valid = subset[column].notna().sum()
        rows.append(
            {
                "Experiência": label,
                "Sim": int(subset[column].eq(True).sum()),
                "Não": int(subset[column].eq(False).sum()),
                "Sem resposta/pergunta": int(len(subset) - valid),
            }
        )
    long = pd.DataFrame(rows).melt(id_vars="Experiência", var_name="Resposta", value_name="Candidatos")
    fig = px.bar(
        long,
        y="Experiência",
        x="Candidatos",
        color="Resposta",
        orientation="h",
        barmode="stack",
        color_discrete_map={"Sim": COLORS["primary"], "Não": "#B8C4CC", "Sem resposta/pergunta": "#E9ECEF"},
        title="Experiência declarada por candidatos com menos de 16 anos",
    )
    return _layout(fig)


def neighborhood_unit_sankey(data: pd.DataFrame, limit: int = 18) -> go.Figure:
    subset = data.dropna(subset=["bairro", "unidade"]).copy()
    subset["Origem"] = subset["bairro"] + " — " + subset["cidade"].fillna("cidade não informada")
    top_origins = subset["Origem"].value_counts().head(limit).index
    flows = (
        subset[subset["Origem"].isin(top_origins)]
        .groupby(["Origem", "unidade"])
        .size()
        .rename("Inscrições")
        .reset_index()
    )
    origins = list(flows["Origem"].drop_duplicates())
    units = list(flows["unidade"].drop_duplicates())
    labels = origins + units
    index = {label: position for position, label in enumerate(labels)}
    fig = go.Figure(
        go.Sankey(
            arrangement="snap",
            node=dict(
                label=labels,
                pad=14,
                thickness=16,
                color=[COLORS["light"]] * len(origins) + [COLORS["primary"]] * len(units),
            ),
            link=dict(
                source=[index[value] for value in flows["Origem"]],
                target=[index[value] for value in flows["unidade"]],
                value=flows["Inscrições"],
                color="rgba(11,114,133,0.22)",
                hovertemplate="%{source.label} → %{target.label}<br>%{value} inscrições<extra></extra>",
            ),
        )
    )
    fig.update_layout(title=f"Bairros de origem e unidades escolhidas (até {limit} origens)")
    return _layout(fig, height=650)


def origin_map(data: pd.DataFrame, geocodes: pd.DataFrame) -> tuple[go.Figure, float]:
    subset = data.dropna(subset=["bairro", "cidade", "uf"]).copy()
    subset["chave_local"] = (
        subset["bairro"].str.lower().str.strip()
        + "|"
        + subset["cidade"].str.lower().str.strip()
        + "|"
        + subset["uf"].str.lower().str.strip()
    )
    counts = (
        subset.groupby(["chave_local", "bairro", "cidade", "uf"])
        .size()
        .rename("Inscrições")
        .reset_index()
    )
    mapped = counts.merge(
        geocodes[["chave_local", "latitude", "longitude", "precisao"]],
        on="chave_local",
        how="left",
    )
    coverage = mapped.loc[mapped["latitude"].notna(), "Inscrições"].sum() / mapped["Inscrições"].sum() if mapped["Inscrições"].sum() else 0
    mapped = mapped.dropna(subset=["latitude", "longitude"])
    fig = px.scatter_map(
        mapped,
        lat="latitude",
        lon="longitude",
        size="Inscrições",
        color="Inscrições",
        hover_name="bairro",
        hover_data={"cidade": True, "uf": True, "precisao": True, "latitude": False, "longitude": False},
        color_continuous_scale=["#CBE6E9", COLORS["primary"]],
        size_max=28,
        zoom=4.8,
        center={"lat": -29.5, "lon": -53.0},
        map_style="open-street-map",
        title="Origem geográfica dos inscritos",
    )
    return _layout(fig, height=610), float(coverage)


def unit_year_comparison(data: pd.DataFrame, first: int, last: int, availability: pd.DataFrame | None = None) -> go.Figure:
    if first == last:
        return empty_figure("Selecione pelo menos dois anos para comparar as sedes.")
    table = data.groupby(["unidade", "ano_processo"]).size().unstack()
    for year in [first, last]:
        if year not in table:
            table[year] = np.nan
        if availability is not None:
            present = availability.loc[availability.ano_processo.eq(year), "unidade"].unique()
            fill = table.index.isin(present) & table[year].isna()
            table.loc[fill, year] = 0
    table = table[[first, last]].sort_values(last, na_position="first")
    fig = go.Figure()
    for unit, row in table.dropna().iterrows():
        fig.add_trace(go.Scatter(x=[row[first], row[last]], y=[unit, unit], mode="lines",
                                 line=dict(color="#AAB8C6", width=2), showlegend=False, hoverinfo="skip"))
    for index, year in enumerate([first, last]):
        valid = table[year].dropna()
        fig.add_trace(go.Scatter(x=valid, y=valid.index, mode="markers", name=str(year),
                                 marker=dict(color=YEAR_COLORS[index], size=11, symbol=["circle", "diamond"][index]),
                                 hovertemplate=f"%{{y}}<br>{year}: %{{x}} inscrições<extra></extra>"))
    fig.update_layout(title=f"Volume por sede: {first} e {last}")
    fig.update_xaxes(title="Inscrições", rangemode="tozero")
    fig.update_yaxes(title="")
    return _layout(fig, height=max(440, len(table) * 24 + 120))


def age_small_multiples(data: pd.DataFrame, units: list[str]) -> go.Figure:
    subset = data[data["unidade"].isin(units)].dropna(subset=["idade_cadastro", "ano_processo"]).copy()
    if subset.empty:
        return empty_figure("Sem idades válidas para as sedes selecionadas.")
    ages = list(range(10, 31))
    rows = []
    for (unit, year), group in subset.groupby(["unidade", "ano_processo"]):
        counts = group["idade_cadastro"].value_counts()
        for age in ages:
            rows.append({"Sede": unit, "Ano": str(int(year)), "Idade": age,
                         "Percentual": 100 * counts.get(age, 0) / len(group), "Respostas válidas": len(group)})
    facet_rows = max(1, int(np.ceil(len(units) / 3)))
    fig = px.area(pd.DataFrame(rows), x="Idade", y="Percentual", color="Ano", facet_col="Sede", facet_col_wrap=3,
                  facet_row_spacing=min(.14, .28 / facet_rows), color_discrete_sequence=YEAR_COLORS,
                  category_orders={"Sede": units}, hover_data=["Respostas válidas"],
                  title="Perfil etário por sede — mesma escala, percentual de respostas válidas")
    fig.for_each_annotation(lambda annotation: annotation.update(text=annotation.text.replace("Sede=", "")))
    # Áreas sobrepostas, não somadas: cada ano possui seu próprio denominador.
    fig.update_traces(stackgroup=None, fill="tozeroy", opacity=.6)
    fig.update_xaxes(range=[10, 30], dtick=5, title="Idade")
    upper = max(10, int(np.ceil(max(row["Percentual"] for row in rows) / 10) * 10))
    fig.update_yaxes(title="%", range=[0, upper], matches="y", dtick=max(5, upper // 5))
    fig.layout.yaxis.matches = None
    return _layout(fig, height=max(420, int(np.ceil(len(units) / 3)) * 240 + 120))


def household_year_heatmap(data: pd.DataFrame) -> go.Figure:
    subset = data.dropna(subset=["pessoas_domicilio", "ano_processo"]).copy()
    if subset.empty:
        return empty_figure("Sem número de moradores válido neste recorte.")
    subset["Tamanho"] = subset["pessoas_domicilio"].map(lambda value: str(int(value)) if value < 6 else "6 ou mais")
    counts = pd.crosstab(subset["Tamanho"], subset["ano_processo"]).reindex(["1", "2", "3", "4", "5", "6 ou mais"], fill_value=0)
    percentages = counts.div(counts.sum(axis=0), axis=1) * 100
    labels = percentages.map(lambda value: f"{value:.1f}%".replace(".", ","))
    fig = go.Figure(go.Heatmap(z=percentages.to_numpy(), x=[str(int(year)) for year in counts.columns], y=counts.index,
                               customdata=counts.to_numpy(), colorscale=[[0, "#EDF3FA"], [1, COLORS["primary"]]],
                               zmin=0, xgap=3, ygap=3, text=labels.to_numpy(), texttemplate="%{text}",
                               textfont=dict(size=14), colorbar=dict(title="% no ano", ticksuffix="%", thickness=16),
                               hovertemplate="Ano: %{x}<br>%{y} moradores<br>%{customdata} inscrições<br>%{text} das respostas válidas<extra></extra>"))
    fig.update_layout(title="Número de moradores por domicílio, por ano")
    fig.update_xaxes(title="Ano", type="category", showgrid=False, tickfont=dict(size=13))
    # Os rótulos numéricos e "6 ou mais" devem ocupar faixas categóricas iguais.
    fig.update_yaxes(title="Pessoas no domicílio", type="category", categoryorder="array",
                     categoryarray=counts.index.tolist(), autorange="reversed", showgrid=False,
                     tickmode="array", tickvals=counts.index.tolist(), tickfont=dict(size=13))
    return _layout(fig, height=380)


def income_year_box(data: pd.DataFrame) -> go.Figure:
    subset = data.dropna(subset=["renda_per_capita", "ano_processo"]).copy()
    if subset.empty:
        return empty_figure("Sem renda válida neste recorte.")
    subset["Ano"] = subset["ano_processo"].astype(int).astype(str)
    fig = px.box(subset, x="Ano", y="renda_per_capita", color="Ano", points="outliers",
                 color_discrete_sequence=YEAR_COLORS, labels={"renda_per_capita": "Renda per capita (R$)"},
                 title="Distribuição da renda entre os anos")
    fig.update_traces(marker=dict(size=4, opacity=.65))
    upper = float(subset["renda_per_capita"].quantile(.99))
    if upper > 0:
        fig.update_yaxes(range=[0, upper])
    return _layout(fig)


def age_income_heatmap(data: pd.DataFrame) -> go.Figure:
    subset = data.dropna(subset=["idade_cadastro", "renda_per_capita"]).copy()
    if subset.empty:
        return empty_figure("Sem idade e renda válidas em conjunto neste recorte.")
    age_labels = ["Até 15", "16–17", "18–19", "20–24", "25–30"]
    income_labels = ["Até R$ 250", "250–500", "500–1.000", "1.000–2.000", "2.000–5.000", "Acima de 5.000"]
    subset["Faixa etária"] = pd.cut(subset["idade_cadastro"], [9, 15, 17, 19, 24, 30], labels=age_labels)
    subset["Renda"] = pd.cut(subset["renda_per_capita"], [0, 250, 500, 1000, 2000, 5000, np.inf], labels=income_labels, include_lowest=True)
    counts = pd.crosstab(subset["Renda"], subset["Faixa etária"])
    counts = counts.reindex(index=income_labels, columns=age_labels, fill_value=0)
    fig = go.Figure(go.Heatmap(z=counts.to_numpy() / len(subset) * 100, x=counts.columns, y=counts.index,
                               customdata=counts.to_numpy(), texttemplate="%{z:.1f}%",
                               colorscale=[[0, "#EDF3FA"], [1, COLORS["primary"]]], colorbar=dict(title="% do recorte"),
                               hovertemplate="%{x} anos<br>Renda per capita: %{y}<br>%{customdata} inscrições<br>%{z:.1f}% das respostas conjuntas<extra></extra>"))
    fig.update_layout(title="Como idade e renda per capita se distribuem em conjunto")
    fig.update_xaxes(title="Idade (anos)")
    fig.update_yaxes(title="Renda per capita (R$)", autorange="reversed")
    return _layout(fig)


def pcd_by_unit(data: pd.DataFrame) -> go.Figure:
    valid = data.dropna(subset=["tem_deficiencia"])
    if valid.empty:
        return empty_figure("Sem respostas válidas de PCD neste recorte.")
    table = valid.groupby("unidade")["tem_deficiencia"].agg(["sum", "count"])
    table["percentual"] = 100 * table["sum"] / table["count"]
    table = table.sort_values("percentual")
    fig = go.Figure(go.Scatter(x=table["percentual"], y=table.index, mode="markers",
                               marker=dict(size=11, color=COLORS["primary"]), customdata=table[["sum", "count"]].to_numpy(),
                               hovertemplate="%{y}<br>PCD: %{customdata[0]} de %{customdata[1]} respostas válidas<br>%{x:.1f}%<extra></extra>"))
    fig.update_layout(title="Representatividade PCD por sede")
    fig.update_xaxes(title="PCD entre respostas válidas (%)", rangemode="tozero")
    return _layout(fig, height=max(420, len(table) * 24 + 120))


def pcd_treemap(data: pd.DataFrame) -> alt.Chart | None:
    yes = data[data["tem_deficiencia"].eq(True)]
    if yes.empty:
        return None
    counts = yes["tipo_deficiencia"].fillna("Tipo não informado").value_counts()
    rectangles = []

    def partition(items, x, y, width, height):
        if len(items) == 1:
            label, count = items[0]
            rectangles.append({"tipo_deficiencia": label, "Inscrições": int(count), "Percentual": float(count / len(yes)),
                               "x": x, "x2": x + width, "y": y, "y2": y + height,
                               "cx": x + width / 2, "cy": y + height / 2, "label": f"{label}: {count}"})
            return
        total = sum(item[1] for item in items)
        cut = min(range(1, len(items)), key=lambda i: abs(sum(item[1] for item in items[:i]) - total / 2))
        share = sum(item[1] for item in items[:cut]) / total
        if width >= height:
            partition(items[:cut], x, y, width * share, height)
            partition(items[cut:], x + width * share, y, width * (1 - share), height)
        else:
            partition(items[:cut], x, y, width, height * share)
            partition(items[cut:], x, y + height * share, width, height * (1 - share))

    partition(list(counts.items()), 0, 0, 100, 65)
    table = pd.DataFrame(rectangles)
    selection = alt.selection_point(name="tipo_pcd", fields=["tipo_deficiencia"], toggle=False, clear="dblclick")
    base = alt.Chart(table)
    tiles = base.mark_rect(stroke="white", strokeWidth=3, cursor="pointer").encode(
        x=alt.X("x:Q", axis=None, scale=alt.Scale(domain=[0, 100])), x2="x2:Q",
        y=alt.Y("y:Q", axis=None, scale=alt.Scale(domain=[0, 65])), y2="y2:Q",
        color=alt.Color("tipo_deficiencia:N", scale=alt.Scale(range=["#004E89", "#A94700", "#7546A3", "#23785D", "#566679"]), legend=None),
        opacity=alt.condition(selection, alt.value(1), alt.value(.45)),
        tooltip=[alt.Tooltip("tipo_deficiencia:N", title="Tipo"), "Inscrições:Q", alt.Tooltip("Percentual:Q", format=".1%")],
    ).add_params(selection)
    labels = base.mark_text(color="white", fontSize=13, fontWeight="bold").encode(x="cx:Q", y="cy:Q", text="label:N")
    return (tiles + labels).properties(height=330, title="Tipos declarados entre inscrições PCD — clique para filtrar").configure_view(strokeWidth=0)


def experience_age_heatmap(data: pd.DataFrame) -> go.Figure:
    subset = data.dropna(subset=["idade_cadastro"]).copy()
    if subset.empty:
        return empty_figure("Sem idade válida para analisar experiência.")
    ages = sorted(subset["idade_cadastro"].astype(int).unique())
    values, details = [], []
    for column in EXPERIENCE_LABELS:
        row, info = [], []
        for age in ages:
            group = subset[subset["idade_cadastro"].eq(age)]
            valid, yes = group[column].notna().sum(), group[column].eq(True).sum()
            row.append(100 * yes / valid if valid else None)
            info.append([int(yes), int(valid), 100 * valid / len(group)])
        values.append(row)
        details.append(info)
    fig = go.Figure(go.Heatmap(z=values, x=ages, y=list(EXPERIENCE_LABELS.values()), customdata=details,
                               colorscale=[[0, "#EDF3FA"], [1, COLORS["primary"]]], zmin=0, zmax=100,
                               colorbar=dict(title="% de Sim"), hoverongaps=False,
                               hovertemplate="%{y}<br>Idade: %{x}<br>%{customdata[0]} Sim de %{customdata[1]} respostas válidas<br>%{z:.1f}% Sim<br>Cobertura: %{customdata[2]:.1f}%<extra></extra>"))
    fig.update_layout(title="Experiência declarada por idade")
    fig.update_xaxes(title="Idade (anos)", dtick=1)
    return _layout(fig, height=350)


def distance_chart(summary: pd.DataFrame) -> go.Figure:
    table = summary.dropna(subset=["Média (km)"]).sort_values("Média (km)")
    if table.empty:
        return empty_figure("Aguardando coordenadas de bairro e endereço de sede confirmados.")
    fig = go.Figure()
    for row in table.to_dict("records"):
        fig.add_trace(go.Scatter(x=[row["Q1 (km)"], row["Q3 (km)"]], y=[row["Sede"]] * 2,
                                 mode="lines", line=dict(color="#B1BFCC", width=5), hoverinfo="skip", showlegend=False))
    for label, symbol, color in [("Média (km)", "circle", COLORS["primary"]), ("Mediana (km)", "diamond", COLORS["secondary"])]:
        fig.add_trace(go.Scatter(x=table[label], y=table["Sede"], mode="markers", name=label,
                                 marker=dict(size=11, symbol=symbol, color=color),
                                 customdata=table[["Com distância", "Inscrições", "Cobertura (%)", "Q1 (km)", "Q3 (km)"]].to_numpy(),
                                 hovertemplate="%{y}<br>%{x:.1f} km<br>%{customdata[0]} de %{customdata[1]} inscrições<br>Cobertura: %{customdata[2]:.1f}%<br>Q1–Q3: %{customdata[3]:.1f}–%{customdata[4]:.1f} km<extra></extra>"))
    fig.update_layout(title="Distância aproximada dos bairros até a sede")
    fig.update_xaxes(title="Distância em linha reta (km)", rangemode="tozero")
    return _layout(fig, height=max(420, len(table) * 28 + 130))


def flow_map(flows: pd.DataFrame, fit_all: bool = False) -> go.Figure:
    fig = go.Figure()
    complete = flows.dropna(subset=["latitude", "longitude", "latitude_sede", "longitude_sede"])
    for row in complete.itertuples(index=False):
        width = 1.2 + 5 * np.sqrt(row.inscricoes / complete.inscricoes.max())
        fig.add_trace(go.Scattermap(lat=[row.latitude, row.latitude_sede], lon=[row.longitude, row.longitude_sede],
                                    mode="lines", line=dict(width=width, color=COLORS["primary"]), opacity=.5,
                                    name="", showlegend=False,
                                    hovertemplate=f"{row.origem} → {row.unidade}<br>{row.inscricoes} inscrições<extra></extra>"))
    origins = flows.dropna(subset=["latitude", "longitude"]).groupby(["origem", "latitude", "longitude", "precisao"], as_index=False)["inscricoes"].sum()
    if not origins.empty:
        fig.add_trace(go.Scattermap(lat=origins.latitude, lon=origins.longitude, mode="markers", name="Origem",
                                    marker=dict(size=8 + 20 * np.sqrt(origins.inscricoes / origins.inscricoes.max()), color=COLORS["primary"], opacity=.85),
                                    text=origins.origem, customdata=origins[["inscricoes", "precisao"]].to_numpy(),
                                    hovertemplate="%{text}<br>%{customdata[0]} inscrições<br>Precisão: %{customdata[1]}<extra></extra>"))
    units = flows.dropna(subset=["latitude_sede", "longitude_sede"]).groupby(["unidade", "latitude_sede", "longitude_sede", "precisao_sede"], as_index=False)["inscricoes"].sum()
    if not units.empty:
        fig.add_trace(go.Scattermap(lat=units.latitude_sede, lon=units.longitude_sede, mode="markers", name="Sede",
                                    marker=dict(size=14, color=COLORS["secondary"]), text=units.unidade,
                                    customdata=units[["inscricoes", "precisao_sede"]].to_numpy(),
                                    hovertemplate="Sede: %{text}<br>%{customdata[0]} inscrições<br>Precisão: %{customdata[1]}<extra></extra>"))
    center, zoom = dict(lat=-29.8, lon=-52.1), 5.4
    if fit_all:
        lats = pd.concat([origins.get("latitude", pd.Series(dtype=float)), units.get("latitude_sede", pd.Series(dtype=float))])
        lons = pd.concat([origins.get("longitude", pd.Series(dtype=float)), units.get("longitude_sede", pd.Series(dtype=float))])
        if not lats.empty:
            center = dict(lat=float((lats.min() + lats.max()) / 2), lon=float((lons.min() + lons.max()) / 2))
            span = max(float(lats.max() - lats.min()), float(lons.max() - lons.min()), .04)
            zoom = float(np.clip(np.log2(200 / span), 2, 11))
    fig.update_layout(map=dict(style="open-street-map", center=center, zoom=zoom), legend=dict(orientation="h"),
                      title="Conexões entre origens declaradas e sedes")
    return _layout(fig, height=580)


def flow_sankey(flows: pd.DataFrame) -> go.Figure:
    if flows.empty:
        return empty_figure("Sem conexões neste recorte.")
    grouped = flows.groupby(["origem", "unidade"], as_index=False)["inscricoes"].sum()
    origins, units = sorted(grouped.origem.unique()), sorted(grouped.unidade.unique())
    origin_index = {label: i for i, label in enumerate(origins)}
    unit_index = {label: len(origins) + i for i, label in enumerate(units)}
    fig = go.Figure(go.Sankey(textfont=dict(color=COLORS["dark"], size=14, weight=600, shadow="none"),
                              node=dict(label=origins + units, color=[COLORS["primary"]] * len(origins) + [COLORS["secondary"]] * len(units), pad=15, thickness=18),
                              link=dict(source=grouped.origem.map(origin_index), target=grouped.unidade.map(unit_index), value=grouped.inscricoes,
                                        color="rgba(0,78,137,.14)", hovertemplate="%{source.label} → %{target.label}<br>%{value} inscrições<extra></extra>")))
    fig.update_layout(title="Origem declarada → sede escolhida")
    return _layout(fig, height=max(430, min(900, max(len(origins), len(units)) * 24 + 100)))
