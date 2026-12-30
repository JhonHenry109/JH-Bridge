# Arquitetura

O JH Bridge é um monólito desktop em camadas: uma única aplicação Python com PySide6 (Qt Widgets), SQLite local e motores de cálculo puros. A partir da prévia 0.3.0-alpha existe o módulo [Connect](connect/ARQUITETURA_CONNECT.md), desativado inicialmente, com um canal TLS privado e uma caixa de entrada separada. O núcleo continua funcionando offline.

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Interface (PySide6 / Qt Widgets)                                     │
│  MainWindow · páginas (app/ui/pages) · diálogos · tema · education   │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ chamadas (uma fachada)
┌───────────────────────────────▼──────────────────────────────────────┐
│ Serviços (app/services)                                              │
│  AppService (fachada) · ImportService · DemoService · validação      │
└──────┬───────────────────┬───────────────────────┬───────────────────┘
       │                   │                       │
┌──────▼───────┐  ┌────────▼─────────┐  ┌──────────▼──────────┐
│ Motores      │  │ Importadores     │  │ Exportadores        │
│ (puros)      │  │ CSV/XLSX/PDF     │  │ CSV · XLSX · HTML · │
│ finance      │  │ detecção ·       │  │ PDF                 │
│ cashflow     │  │ mapeamento       │  └─────────────────────┘
│ scenarios    │  └────────┬─────────┘
│ analysis     │           │
│ recommend.   │           │
└──────────────┘           │
       ▲                   │
┌──────┴───────────────────▼───────────────────────────────────────────┐
│ Persistência (app/repositories, app/core/db.py) — SQLite parametrizado│
│  %LOCALAPPDATA%\JHBridge\jhbridge.db · migrações versionadas         │
└──────────────────────────────────────────────────────────────────────┘
```

## Camadas e responsabilidades

| Camada | Pasta | Responsabilidade | Não faz |
|---|---|---|---|
| Núcleo | `app/core` | Dinheiro em centavos (`money.py`), constantes de tipos e status (`constants.py`), caminhos (`paths.py`), conexão/migrações/backup (`db.py`), logs (`logging_config.py`) | Regra de negócio |
| Modelos | `app/models/entities.py` | `Business`, `Entry`, `Goal`, `Document`, etc. (dataclasses) | Cálculo |
| Repositórios | `app/repositories/repo.py` | SQL parametrizado, consultas por empresa, auditoria | Regra financeira |
| Motores | `app/engines` | Cálculo e regras determinísticas, sem Qt e sem banco | Ler arquivos, desenhar tela |
| Importadores | `app/importers` | Detectar encoding/separador/colunas; ler CSV/XLSX/PDF; sugerir mapeamento | Gravar no banco |
| Serviços | `app/services` | Orquestrar: `AppService` é a única porta usada pela UI; `ImportService` cuida de duplicidade, quarentena, revisões e importação | Fórmulas financeiras |
| Exportadores | `app/exporters/exporters.py` | CSV/XLSX/HTML/PDF com dados de origem e proteção contra fórmulas | Alterar dados |
| Interface | `app/ui` | Exibir, coletar, animar, acessar por teclado | Fórmulas financeiras |

## Fluxo principal de uma análise

1. A UI chama `AppService.analyze(business_id, ano, mês)`.
2. O serviço carrega lançamentos da empresa e chama `finance.compute_metrics` (período atual e anterior) e `cashflow.cash_flow`.
3. Compara períodos (`finance.compare_metrics`), avalia metas (`finance.evaluate_goal`) e reúne revisões abertas.
4. `analysis.diagnose` aplica as regras versionadas e gera achados com evidências; `analysis.generate_summary` monta o resumo determinístico; `analysis.assess_confidence` indica a confiabilidade.
5. `recommendations.recommend` cruza achados com a biblioteca (`knowledge/strategies.json`) e as restrições da empresa.
6. O resultado é um dicionário estruturado com indicadores, comparações, achados, resumo, metas, revisões, limitações e evidências — pronto para a tela, para exportação e para uma futura camada de IA que apenas interprete dados verificáveis.

## Interface

- `MainWindow`: cabeçalho horizontal fixo com a marca textual `bridge.` + símbolo, navegação em texto (7 páginas), seletor de negócio e de período, `Ajuda` (F1) e `Configurações`; `QStackedWidget` com as páginas; rodapé com pasta de dados e versão.
- Cada página é um `ScrollPage` (coluna de leitura de até 1040 px, centralizada) com composição própria — não há grade repetitiva de cartões.
- `app/ui/theme.py` centraliza paleta, fontes do sistema, folha de estilo QSS e animações (`Motion`; fade de 140–170 ms, desligável).
- Operações longas (importação) rodam em `FunctionWorker` (`QThread`) e voltam por sinais Qt (resultado, erro e progresso).
- SQLite: `Database` usa uma conexão por thread (`threading.local`), com `busy_timeout`, `foreign_keys=ON` e WAL; a UI compartilha apenas o caminho do banco. O worker cria `Database` e `AppService` dentro de `run()`, executa a importação em uma única transação (`BEGIN IMMEDIATE`) e fecha a conexão em `finally`. Repositórios nunca guardam `Connection`/`Cursor` criados em outra thread.
- `app/ui/education.py`: 14 conceitos com definição, exemplo, prática e limitação, usados na Ajuda.
- `app/ui/dialogs.py`: primeiro lançamento/edição, meta, importação com mapeamento e prévia de integração, prévia de PDF, nota, ação, estratégia, ajuda e configurações.
- Tabela de lançamentos usa `QAbstractTableModel` (sem milhares de widgets).

## Decisões de projeto

- **Dinheiro em centavos (`int`) e `Decimal`** nos cálculos percentuais; `float` não representa dinheiro.
- **Empresa demonstrativa criada pelo fluxo real de importação** (`seed_demo`), com arquivos em `demo/Mercado_Oliveira/`; nada é inserido “por baixo”.
- **Dados do usuário fora do projeto:** `%LOCALAPPDATA%\JHBridge` (redirecionável por `JHBRIDGE_DATA_DIR`).
- **Backup e restauração** usam a API de backup do SQLite; a restauração guarda uma cópia `.pre_restore`.
- **Sem estado global de negócio:** o `business_id` acompanha cada consulta; todas as tabelas de dados têm `business_id` e as consultas filtram por ele.
- **Erros:** a UI captura exceções de atualização de página, registra em log e mostra um aviso claro; falhas de importação viram mensagem, não travamento.

## Preparação para IA futura

Os motores já devolvem dicionários com indicadores, fórmulas, premissas, limitações, evidências (ids de lançamentos), achados e recomendações. Uma IA futura poderá consumir esse JSON, mas o motor matemático continua sendo a fonte dos números. Nesta versão **não há IA generativa, chatbot nem envio de dados para fora**.

## Banco de dados (SQLite, schema v2)

17 tabelas: `businesses`, `documents`, `import_mappings`, `imports`, `financial_entries`, `categories`, `source_records`, `review_items`, `goals`, `scenarios`, `restrictions`, `action_plans`, `actions`, `analysis_runs`, `settings`, `audit_log`, `schema_migrations`. Chaves estrangeiras ativas (`PRAGMA foreign_keys = ON`), índices por empresa/data/tipo, modo WAL. A migração 2 adiciona índices de duplicidade. Ver `app/core/db.py`.

## Testabilidade

Motores são funções puras sobre listas de `Entry` — por isso os testes financeiros não precisam de banco nem de tela. Serviços são testados com bancos temporários. A UI é testada com `QT_QPA_PLATFORM=offscreen` (`tests/test_ui_smoke.py`).
