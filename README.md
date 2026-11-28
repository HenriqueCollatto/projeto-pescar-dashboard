# Projeto Pescar Dashboard

Dashboard Streamlit para explorar inscrições: perfil socioeconômico, comparação entre sedes e anos, experiência profissional, inclusão e origens geográficas.

Este repositório contém somente o código, o logo institucional e referências geográficas revisadas. Não contém inscrições reais, planilhas de origem, bases individuais, relatórios, notebooks com resultados ou histórico do projeto privado. Os testes usam registros fictícios, criados exclusivamente para verificar o código.

## Executar

```bash
conda activate streamlit
pip install -r requirements.txt
streamlit run app.py
```

Sem senha configurada, o acesso fica bloqueado. Sem uma base privada, o painel informa que a configuração está pendente. Publicar este código não publica os dados nem configura automaticamente a hospedagem.

## Configurar os dados privados

No servidor autorizado, defina a variável de ambiente `PESCAR_DATA_DIR` com o diretório privado que contém:

- `inscricoes_dashboard.csv`: base tratada, com uma linha por inscrição e o esquema definido em `FINAL_COLUMNS` de `src/pescar/etl.py`;
- `geocodificacao_bairros_validada.csv`: cache opcional de coordenadas de bairros;
- `geocodificacao_unidades.csv`: cache opcional de coordenadas e precisão das sedes;
- `geocodificacao_cidades.csv`: cache opcional de coordenadas municipais.

Esses arquivos são preparados no ambiente privado do projeto. Não os envie ao GitHub. A base tratada ainda contém atributos individuais e não deve ser considerada anonimizada. A configuração padrão procura `data/private`, que é ignorado pelo Git. Também é possível montar um volume privado fora do checkout:

```bash
export PESCAR_DATA_DIR=/caminho/privado/dados-pescar
streamlit run app.py
```

Sem a seção `private_data` nos Secrets, o aplicativo lê somente os arquivos locais. Nunca use uma URL pública para distribuir a base individual.

Os caches geográficos são opcionais: sem eles, as conexões declaradas continuam disponíveis no Sankey, mas o mapa e as distâncias têm cobertura limitada ou indisponível. A estrutura dos caches está no código de `src/pescar/geography.py`.

## Controle de acesso

Crie `.streamlit/secrets.toml` no servidor usando `.streamlit/secrets.toml.example` como referência e substitua a senha de exemplo. Em uma hospedagem gerenciada, configure `APP_PASSWORD` no gerenciador de segredos da plataforma, nunca no repositório.

O acesso por senha é obrigatório por padrão. Somente para desenvolvimento local controlado, é possível desabilitá-lo explicitamente:

```bash
PESCAR_REQUIRE_AUTH=false streamlit run app.py
```

Não use essa exceção em um servidor acessível a terceiros com dados reais. Use HTTPS na hospedagem. A senha compartilhada não oferece contas individuais, perfis de permissão ou auditoria por usuário. Revise também os filtros e as exportações antes de ampliar o público: grupos pequenos e textos livres podem permitir identificação indireta.

## Streamlit Community Cloud

Configure o deploy a partir deste repositório, branch `main`, arquivo `app.py`, com Python 3.13. O armazenamento dos dados é separado: `HenriqueCollatto/projeto-pescar-dados`, que deve permanecer **privado**, contém somente os quatro CSVs descritos acima, dentro de `data/`.

No GitHub, crie um **fine-grained personal access token** com expiração, selecionando somente esse repositório privado e a permissão **Contents: Read-only**. Não use um token clássico, um token amplo da conta ou o token do aplicativo de linha de comando. Guarde a credencial no gerenciador de segredos do Community Cloud, não no código, em capturas de tela ou em mensagens.

Em `Advanced settings > Secrets`, configure:

```toml
APP_PASSWORD = "SUBSTITUA_PELA_SENHA_DO_DASHBOARD"

[private_data]
repository = "HenriqueCollatto/projeto-pescar-dados"
ref = "main"
token = "SUBSTITUA_PELO_TOKEN_RESTRITO_AO_REPOSITORIO_PRIVADO"
```

Após autenticar o usuário, o aplicativo verifica que o repositório é privado, resolve a referência para um commit e baixa apenas os quatro arquivos autorizados desse mesmo commit, via HTTPS autenticado. O token vai no cabeçalho, não na URL; redirecionamentos são bloqueados para não encaminhar credenciais a outro destino. As mensagens de erro não mostram respostas externas nem credenciais.

O snapshot é disponibilizado apenas após o download completo, em diretório ignorado pelo Git. O cache de carregamento dura até 15 minutos; alterações na base exigem um commit no repositório privado e podem ser percebidas no próximo carregamento após esse prazo. Os dados são obtidos novamente se o Cloud recriar o ambiente: a persistência local não é necessária. Não configure `PESCAR_REQUIRE_AUTH=false` no Cloud.

Referências: [Secrets do Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management), [persistência de arquivos no Cloud](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data), [permissões da API de conteúdo do GitHub](https://docs.github.com/en/rest/repos/contents).

## Exploração

| Pergunta | Visualizações |
| --- | --- |
| Qual o perfil socioeconômico dos inscritos? | Heatmap de idade × renda, boxplots e distribuição de moradia. |
| Como volume e perfil diferem entre sedes e anos? | Barras selecionáveis, pontos conectados e small multiples. |
| Como a composição familiar varia entre ciclos? | Heatmap de moradores por ano e boxplots anuais. |
| Qual a representatividade PCD? | Percentuais com denominadores e treemap selecionável. |
| De onde vêm as inscrições para cada sede? | Mapa e Sankey com modos exclusivos por origem ou por sede. |
| Qual a distância aproximada entre bairro e sede? | Média, mediana, quartis e cobertura do cálculo. |
| Qual experiência profissional é declarada por idade? | Heatmap de percentuais e cobertura das respostas. |

Os filtros globais coordenam todas as abas. Cliques nas barras de ano e sede e no treemap refinam o recorte. Uploads `.xlsx` são incrementais, validados e processados em memória durante a sessão, sem gravação pelo dashboard. A unidade e o ano podem ser informados na interface.

## Métodos e limites

- As contagens representam inscrições, não necessariamente pessoas únicas. O eixo temporal é o ano do processo; não há inferência de sazonalidade diária.
- Campos vazios permanecem ausentes. Idade inferior a 16 anos não determina o tipo de experiência profissional.
- Bairros são normalizados com município e UF como contexto, preservando o texto original. Similaridade gera sugestões para revisão, sem correção automática.
- A distância é calculada em linha reta entre o ponto representativo do bairro e a sede localizada no nível de endereço. Não representa rota ou tempo de deslocamento. Coordenadas apenas municipais ou no nível de rua não entram no cálculo. Estatísticas são ponderadas pelo número de inscrições e acompanhadas de cobertura.
- O heatmap de correlação inicialmente proposto foi substituído por distribuições: a renda per capita já depende do tamanho do domicílio. Boxplots usam todos os valores válidos; somente a escala visual é limitada ao percentil 99.

## Referências e identidade visual

- Municípios: [API de localidades do IBGE](https://servicodados.ibge.gov.br/api/docs/localidades). A referência distribuída contém somente códigos, nomes e UFs públicas.
- Cartografia: [OpenStreetMap](https://www.openstreetmap.org/copyright); eventuais caches privados devem preservar a proveniência e precisão das coordenadas.
- Interações: [Dashboard Design Patterns](https://dashboarddesignpatterns.github.io/).
- Logo oficial do Projeto Pescar, fornecido para este trabalho acadêmico. A publicação do código não transfere direitos sobre a marca.

## Testes

```bash
pip install -r requirements-dev.txt
PYTHONPATH=src python -m pytest -q
```

Os testes geram dados fictícios em diretórios temporários e não dependem das planilhas reais. Há verificações de normalização, deduplicação, filtros, estatísticas, precisão geográfica, autenticação obrigatória e carregamento da base privada.

## Antes de publicar alterações

Confira `git diff --cached` e `git ls-files`: não devem existir bases individuais, planilhas, relatórios, credenciais ou saídas de notebooks. O `.gitignore` evita inclusões comuns, mas não substitui a revisão dos arquivos. Não copie o diretório `.git` do projeto privado para este repositório.
