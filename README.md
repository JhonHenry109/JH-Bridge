# JH Bridge

**Versão 0.1.1-alpha · MVP · Windows x64 · Português do Brasil**

## [Baixar JH Bridge para Windows 10 e 11 (64 bits)](https://github.com/JhonHenry109/JH-Bridge/releases/download/v0.1.1-alpha/JH-Bridge-Windows-x64.exe)

Abra o arquivo **JH-Bridge-Windows-x64.exe** com dois cliques. O programa inclui o Python e as bibliotecas necessárias. Você pode usá-lo offline e sem permissões de administrador. A primeira abertura pode levar alguns segundos.

[ZIP portátil](https://github.com/JhonHenry109/JH-Bridge/releases/download/v0.1.1-alpha/JH-Bridge-v0.1.1-alpha-Windows-x64.zip) · [Arquivos e hashes SHA-256](https://github.com/JhonHenry109/JH-Bridge/releases/tag/v0.1.1-alpha)

JH Bridge é um aplicativo desktop de gestão financeira, diagnóstico empresarial, planejamento e orientação para pequenos negócios: MEI, microempresas, autônomos, comerciantes, prestadores de serviço, restaurantes, barbearias, mercados de bairro e quem está começando.

> O usuário conhece seu trabalho. O JH Bridge o ajuda a compreender e administrar o negócio construído a partir desse trabalho.

O programa transforma planilhas, lançamentos e PDFs em respostas simples: quanto vendeu, quanto gastou, quanto sobrou, quanto dinheiro existe em caixa, o que mudou entre períodos, quais inconsistências merecem revisão, se as metas são alcançáveis e quais estratégias podem ser testadas — sempre explicando de onde veio cada conclusão.

- **Local e privado:** funciona sem internet, sem conta, sem telemetria e sem IA generativa.
- **Explicável:** cada número tem fórmula, origem e limitação registradas.
- **Cuidadoso:** não inventa dados; diferença entre zero registrado, ausência de informação e estimativa.
- **Empresa demonstrativa fictícia:** “Mercado Oliveira” permite testar tudo sem dados reais.

![Tela Meu negócio](docs/jh-bridge.png)

## O que o MVP faz

| Área | O que existe nesta versão |
|---|---|
| Primeiro acesso | “Vamos conhecer seu negócio.” Sete perguntas opcionais + escolha de caminho (documentos, do zero ou os dois). Sem CNPJ/CPF. Botão para carregar a empresa demonstrativa. |
| Meu negócio | Página inicial editorial: o que aconteceu, o que significa, o que merece atenção, o que você pode fazer e como chegamos à conclusão. |
| Meu dinheiro | Lançamentos manuais (venda, custo variável, despesa fixa, outras despesas, imposto, contas a receber/pagar, entrada/saída de caixa, aporte, empréstimo, retirada, saldo inicial), filtros, edição, exclusão com confirmação, visão de resultado e visão de caixa. |
| Documentos | Importação de CSV e XLSX com mapeamento assistido, reutilização de mapeamentos, prévia de integração, duplicidade por SHA-256 e por registro, quarentena, PDF textual como evidência, referências a arquivos ausentes. |
| Revisões | Central com 12 categorias de ocorrência: o que foi encontrado, onde, por que importa, causas possíveis, impacto, o que verificar e ações (confirmar, ignorar com justificativa, não aplicável, adiar, solicitar informação). |
| Metas | “Onde você quer chegar?” — 9 tipos, valor atual automático quando confiável, progresso, prazo, alerta de metas conflitantes. Referência anterior não é tratada como progresso. |
| Cenários | Três cenários (pessimista, estimativa central, otimista), simulador de vendas, campanha, preço e demanda, automação administrativa e projeção de caixa de 1 a 6 meses. |
| Meu plano | Estratégias ligadas ao diagnóstico viram ações com prazo, custo, indicador de sucesso, estado e registro do que mudou. |
| Biblioteca de estratégias | 27 estratégias em 4 categorias, com restrições do usuário (ex.: “não posso aumentar preços”, “já tentei”). |
| Exportação | CSV de lançamentos, plano, revisões e cenários; XLSX consolidado; resumo em HTML e PDF textual; PDFs originais continuam intactos. |
| Ajuda | 14 conceitos financeiros com definição simples, exemplo, uso prático e limitação, mais uma barra interativa de R$ 100. |

## Como abrir no Windows

- **Arquivo único** — baixe o EXE pelo link acima. Ele extrai os componentes necessários em uma pasta temporária ao abrir.
- **Pasta portátil** — se preferir manter os componentes já extraídos, baixe o ZIP portátil e escolha **Extrair tudo**. Abra a pasta `JH-Bridge` e execute `JH-Bridge.exe`. Mantenha a pasta `_internal` ao lado dele.
- **Atenção** — o download **Code → Download ZIP** contém apenas o código-fonte. Para usar o programa, escolha um dos dois arquivos acima.

Os dois formatos usam a mesma pasta de dados do usuário. Os executáveis ainda não têm assinatura digital e o Windows pode apresentar um aviso de editor desconhecido. Confira a origem do download e o SHA-256 antes de executar.

### Para desenvolvimento com Python 3.12

Em PowerShell, na pasta do projeto:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py
```

## Onde ficam os dados

Tudo fica em `%LOCALAPPDATA%\JHBridge` (Windows): banco `jhbridge.db`, backups, `exports` e `logs`. Nada é enviado para a internet. A variável de ambiente `JHBRIDGE_DATA_DIR` redireciona essa pasta (útil para testes). Veja [docs/SEGURANCA_E_PRIVACIDADE.md](docs/SEGURANCA_E_PRIVACIDADE.md).

## Testes e verificações

```powershell
.venv\Scripts\python.exe -m pytest tests -q          # 118 testes
.venv\Scripts\python.exe scripts\benchmark.py        # desempenho real
.venv\Scripts\python.exe scripts\capture_screenshots.py
.venv\Scripts\python.exe scripts\build_exe.py        # pasta portátil, ZIP e SHA-256
.venv\Scripts\python.exe scripts\build_exe.py --onefile  # EXE único e SHA-256
```

A suíte cobre os motores financeiros, a importação, o isolamento entre empresas e a interface. Os dois últimos comandos geram os pacotes em `dist`. Use `--output PASTA` para separar as versões.

## Estrutura do projeto

```text
JH-Bridge/
├── app/
│   ├── main.py              # entrada da aplicação
│   ├── core/                # dinheiro, datas, caminhos, banco, logs
│   ├── models/              # entidades
│   ├── repositories/        # acesso a dados (SQL parametrizado)
│   ├── engines/             # finance, cashflow, scenarios, analysis, recommendations, validation
│   ├── importers/           # detecção de formato, CSV/XLSX/PDF, mapeamento
│   ├── exporters/           # CSV, XLSX, HTML, PDF
│   ├── services/            # fachada, importação, demo, validação
│   ├── ui/                  # tema, widgets, diálogos, páginas
│   └── resources/           # logo.svg, logo.png, icon_256.png, logo.ico
├── knowledge/strategies.json
├── demo/Mercado_Oliveira/   # arquivos fictícios de demonstração
├── tests/                   # 118 testes pytest
├── scripts/                 # benchmark, capturas, build, logo
├── docs/                    # documentação
├── LICENSES/                # textos de licença de terceiros
├── requirements.txt
├── run.py
```

## Documentação

- [Arquitetura](docs/ARQUITETURA.md)
- [Motor financeiro](docs/MOTOR_FINANCEIRO.md)
- [Importação e validação](docs/IMPORTACAO_E_VALIDACAO.md)
- [Motor de diagnóstico](docs/MOTOR_DE_DIAGNOSTICO.md)
- [Cenários e premissas](docs/CENARIOS_E_PREMISSAS.md)
- [Fundamentação científica](docs/FUNDAMENTACAO_CIENTIFICA.md)
- [Identidade visual](docs/IDENTIDADE_VISUAL.md)
- [Segurança e privacidade](docs/SEGURANCA_E_PRIVACIDADE.md)
- [Guia de aprendizado](docs/GUIA_DE_APRENDIZADO.md)
- [Registro de participação da IA](docs/REGISTRO_PARTICIPACAO_IA.md)
- [Limitações conhecidas](docs/LIMITACOES_CONHECIDAS.md)
- [Roadmap](docs/ROADMAP.md)
- [Licenças de terceiros](THIRD_PARTY_NOTICES.md)

## Licença

O código-fonte ainda não tem licença de distribuição definida pelo titular. Veja [LICENSE.md](LICENSE.md) e [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) (PySide6/Qt sob LGPLv3; demais bibliotecas sob licenças permissivas).

## Aviso

O JH Bridge é uma ferramenta de apoio à gestão. Ele não substitui contador, não promete crescimento nem lucro e não apresenta simulações como previsões. Os resultados são estimativas condicionadas aos dados e premissas informados.
