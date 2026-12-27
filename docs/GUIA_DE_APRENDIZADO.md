# Guia de aprendizado

Este guia explica, em linguagem simples, como o JH Bridge funciona por dentro, para que o titular do produto possa estudar o projeto. Ele não ensina a programar do zero, mas mostra onde olhar e o que cada parte faz. Toda a implementação foi assistida por IA (ver `docs/REGISTRO_PARTICIPACAO_IA.md`).

## 1. Como Python organiza o programa

Um programa Python é uma pasta de arquivos `.py`. Cada arquivo é um **módulo**; uma pasta com um `__init__.py` é um **pacote**. Aqui:

- `run.py` é a porta de entrada: só chama `app.main.main()`.
- `app/main.py` cria a aplicação Qt, abre o banco e mostra a janela.
- As pastas separam responsabilidades: `core` (base), `models` (dados), `repositories` (banco), `engines` (regras), `services` (coordenação), `ui` (tela), `importers` e `exporters`.

Como funciona uma chamada típica: a tela pede os dados ao `AppService` (em `app/services/app_service.py`), que usa os repositórios para ler o SQLite e os motores para calcular. A tela **não calcula** nada. Essa separação permite testar as contas sem abrir janela.

Conceitos úteis de Python usados no projeto: funções, classes, `dataclass` (estruturas de dados simples, em `app/models/entities.py`), `Decimal` (número decimal exato, usado para dinheiro e percentuais), `int` em centavos (R$ 12,34 = `1234`), f-strings (texto montado com variáveis), list comprehensions (listas filtradas) e context managers (`with`, usado nas transações do banco).

## 2. Como o Qt apresenta a interface

PySide6 é a biblioteca que liga Python ao Qt, um conjunto de componentes gráficos nativos. Termos importantes:

- **QApplication**: o motor da interface. Existe um só por execução (`build_application`, em `app/main.py`).
- **QMainWindow**: a janela principal (`app/ui/main_window.py`). Tem um cabeçalho horizontal, um `QStackedWidget` com as páginas e um rodapé.
- **Widget**: qualquer componente visual (botão, rótulo, campo de texto). Ficam em `app/ui/widgets.py`.
- **Layout**: `QVBoxLayout` (empilha), `QHBoxLayout` (lado a lado), `QFormLayout` (rótulo + campo), `QGridLayout` (grade). O layout decide o tamanho e a posição; não se posiciona pelo pixel.
- **Sinais e slots**: um botão emite `clicked`; conectamos (`connect`) a uma função Python. Ex.: `create.clicked.connect(self._create)`.
- **QSS**: folha de estilo parecida com CSS. Todo o visual fica em `app/ui/theme.py` (paleta, fontes, espaçamentos).
- **Modelo de tabela**: `EntryTableModel` (`app/ui/pages/money_page.py`) entrega texto por linha/coluna ao `QTableView` sem criar milhares de widgets.
- **Worker**: importações rodam em `FunctionWorker` (uma `QThread`) e avisam a tela por sinais (resultado, erro e progresso), para a janela não congelar. Cada worker abre e fecha a própria conexão SQLite dentro da thread; a importação inteira é uma transação única (falhou, desfaz tudo).

Para estudar: abra `app/ui/pages/business_page.py` e siga o método `refresh()` — ele pede `window.service.analyze(...)`, pega o resultado e monta os textos.

## 3. Como o SQLite armazena os dados

SQLite é um banco de dados completo em um único arquivo (`%LOCALAPPDATA%\JHBridge\jhbridge.db`). Tabelas são como planilhas com colunas fixas; cada linha tem um `id` (chave primária). `business_id` em cada tabela diz a qual negócio a linha pertence — por isso duas empresas nunca misturam dados.

- `app/core/db.py` cria as tabelas (migração 1) e os índices (migração 2), com controle de versão em `schema_migrations`. Atualizações futuras adicionam migrações sem apagar dados.
- `app/repositories/repo.py` contém o SQL. Sempre com `?` no lugar dos valores (consulta parametrizada), o que impede injeção de SQL.
- `with db.transaction():` garante que um conjunto de gravações seja salvo por inteiro ou desfeito por inteiro (ex.: importação de 10.000 linhas).
- Lançamentos excluídos recebem `deleted_at` (exclusão lógica): somem das telas e somas, mas o histórico permanece; a exclusão de verdade só ocorre ao apagar a empresa.
- Backup usa `conn.backup()`, que copia o banco de forma consistente mesmo em uso.

Tabelas principais: `businesses`, `financial_entries`, `documents`, `source_records`, `review_items`, `goals`, `restrictions`, `actions`, `action_plans`, `scenarios`, `settings`, `audit_log`.

## 4. Como os arquivos são importados

Etapas (código em `app/importers/` e `app/services/import_service.py`):

1. **Detectar** o tipo pelo conteúdo/extensão e calcular o SHA-256 (uma “impressão digital” do arquivo). Se o mesmo hash já foi importado para a empresa, nada é duplicado.
2. **Ler** o CSV com detecção de codificação (UTF-8, UTF-8 BOM, Windows-1252) e separador (`;`, `,`, tabulação); ou o XLSX com openpyxl; ou o PDF textual com pypdf.
3. **Sugerir o mapeamento**: para cada campo (data, valor, descrição, categoria, identificador…), o sistema compara o nome da coluna e o conteúdo das células e propõe a coluna correspondente. O usuário confirma no diálogo.
4. **Converter cada linha** (`map_row`): data em `AAAA-MM-DD`, valor em centavos, tipo conforme opção, categoria. Se algo falhar, a linha vai para a **quarentena** (`source_records`) e gera uma revisão; não entra em totais.
5. **Conferir duplicidade de registro** (identificador ou data+valor+tipo+descrição+categoria).
6. **Gravar** tudo em uma transação e registrar o documento e o resumo.

Os arquivos originais nunca são alterados nem executados.

## 5. Como os indicadores são calculados

Em `app/engines/finance.py`. Exemplo com o Mercado Oliveira (novembro/2026):

- Vendas: 40 lançamentos de R$ 100,00 → **faturamento** R$ 4.000,00.
- Custos variáveis: R$ 2.400,00 (60%).
- Despesas fixas: R$ 1.200,00.
- **Margem de contribuição** = 4.000 − 2.400 = R$ 1.600,00 → 1.600 ÷ 4.000 = **40%**.
- **Resultado** = 4.000 − 2.400 − 1.200 = R$ 400,00 → margem de resultado **10%**.
- **Ponto de equilíbrio** = 1.200 ÷ 0,40 = **R$ 3.000,00** (é quanto precisa vender para cobrir os custos fixos).
- **Ticket médio** = 4.000 ÷ 40 = R$ 100,00.

O **caixa** é calculado à parte (`app/engines/cashflow.py`): só entra o que foi efetivamente recebido/pago. Venda a prazo conta no faturamento, mas não no caixa até receber. Empréstimo e aporte entram no caixa sem serem faturamento. Retirada sai do caixa sem ser despesa. Sem saldo inicial, o saldo final fica “desconhecido” em vez de zero.

## 6. Como as regras produzem diagnósticos

Em `app/engines/analysis.py`, cada regra é uma condição explícita sobre os indicadores. Exemplo simplificado da regra `RESULTADO_NEGATIVO`: “se resultado < 0, então risco identificado, com explicação e possíveis causas”. As regras têm id, versão, evidências, causas possíveis, estratégias relacionadas e limitações. Não há “nota de saúde” nem caixa-preta.

O resumo automático monta frases a partir dos números — é texto determinístico, não IA. As recomendações (`app/engines/recommendations.py`) ligam cada achado a estratégias de `knowledge/strategies.json` e removem as que contrariam restrições da empresa (ex.: “não posso aumentar preços”). Se nada estiver errado, a conclusão é manter.

## 7. Como cenários são simulados

Em `app/engines/scenarios.py`. A ideia é simples: pegue o faturamento de referência, aplique uma hipótese de crescimento, recalcule custos variáveis (percentual), some despesas fixas e o novo gasto mensal e veja o resultado. Exemplo (referência R$ 4.000, 60% variáveis, R$ 1.200 fixos, novo gasto R$ 250):

- +10%: faturamento 4.400; custos 2.640 + 1.200 + 250 = 4.090; resultado **310**.
- +25%: 5.000; 3.000 + 1.200 + 250 = 4.450; resultado **550**.
- +40%: 5.600; 3.360 + 1.200 + 250 = 4.810; resultado **790**.

Cobrir R$ 250 de novo gasto com margem de 40% exige 250 ÷ 0,40 = **R$ 625** de faturamento adicional. O ponto de equilíbrio sobe para (1.200 + 250) ÷ 0,40 = **R$ 3.625**. Os cenários não têm probabilidade nem são previsão.

A projeção de caixa (`project_cash`) repete entradas e saídas mensais e soma eventos pontuais no mês escolhido: saldo futuro = saldo anterior + entradas − saídas.

## 8. Como os testes verificam os resultados

`pytest` executa funções que começam com `test_` em `tests/`. Os testes chamam os motores diretamente, sem interface:

```powershell
.venv\Scripts\python.exe -m pytest tests -q
```

- `test_finance.py`: indicadores e metas.
- `test_cashflow.py`: fluxo de caixa e projeção (1.000 + 3.500 − 3.600 = 900; venda a prazo não entra no caixa; empréstimo entra sem faturamento; retirada reduz caixa; pagamento futuro não é realizado; sem saldo inicial ≠ zero).
- `test_scenarios.py`: os valores de referência acima.
- `test_importers.py`: CSV brasileiro, XLSX, PDF, duplicidade, zeros à esquerda.
- `test_diagnostics.py`: regras, restrições e recomendações.
- `test_security_persistence.py`: isolamento, backup, restauração, injeção de fórmulas, HTML.
- `test_demo_goals_exporters.py`: demonstração, metas e exportações.
- `test_ui_smoke.py`: fluxo real da janela em modo offscreen (cadastro → lançamento → páginas → diálogo de ajuda → redimensionamento).

Se um teste falhar, leia a mensagem: ela mostra o valor esperado e o obtido. Quando um teste de valor de referência falha, quase sempre o defeito está no motor, não no teste.

## 9. Por onde continuar estudando

1. Rode `run.py`, abra a demonstração e tente cada página.
2. Leia `app/engines/finance.py` e `app/engines/cashflow.py` lado a lado com `docs/MOTOR_FINANCEIRO.md`.
3. Leia `app/engines/analysis.py` e `docs/MOTOR_DE_DIAGNOSTICO.md`.
4. Altere um texto de estratégia em `knowledge/strategies.json` e veja a mudança na página Meu plano.
5. Leia `docs/ARQUITETURA.md` para ver o desenho geral das camadas.
