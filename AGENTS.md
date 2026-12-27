# AGENTS.md — orientações para agentes e pessoas que forem alterar o JH Bridge

Este arquivo resume as regras do projeto para quem continuar o desenvolvimento (humano ou IA).

## Contexto

- **Produto:** JH Bridge, aplicativo desktop de gestão e orientação para pequenos negócios (pt-BR).
- **Versão atual:** 0.1.0-alpha (MVP). Direção do produto: João Victor Silva de Lima.
- **Implementação desta versão:** assistida por IA (ver `docs/REGISTRO_PARTICIPACAO_IA.md`).
- **Pasta de dados do usuário:** `%LOCALAPPDATA%\JHBridge` (ou `JHBRIDGE_DATA_DIR` em testes). Nunca commitar bancos, backups, logs ou documentos reais.

## Regras que não podem ser quebradas

1. **Dinheiro em centavos (int) e `Decimal`.** Não usar `float` como valor monetário principal. Formatação em pt-BR: `R$ 1.234,56`; datas `DD/MM/AAAA`.
2. **Motores independentes da UI.** `app/engines/*` não importa nada de `app.ui` e não abre banco. Fórmulas financeiras ficam nos motores; a interface só exibe e coleta dados.
3. **Nada de IA generativa, HTTP, telemetria, serviços pagos, Flask, Electron ou navegador embutido.** O app é local e offline. Não adicionar dependência nova sem necessidade real.
4. **Dados ausentes não são zero.** Indicador desconhecido é `None` + limitação explícita. Zero registrado, ausente, incompleto, estimativo e confirmado são coisas diferentes.
5. **Importação não altera o arquivo original.** Nunca executar macros/fórmulas; nunca abrir URLs; nunca confiar em nomes de coluna só por semelhança.
6. **Revisões não acusam fraude nem confirmam prejuízo.** São convites para conferir, com impacto calculável e ações do usuário.
7. **Diagnóstico é determinístico e versionável.** Regras em `app/engines/analysis.py` com `id`, condições, evidências, explicação, causas, estratégias e limitações. Sem pontuação arbitrária de “saúde”.
8. **Recomendações respeitam restrições** (`knowledge/strategies.json` + tabela `restrictions`). Sem problemas relevantes → orientação “manter”, sem empurrar estratégias.
9. **Exportações seguras:** prefixo `'` em textos que começam com `= + - @` em CSV (anti-injeção de fórmulas); HTML com escape; XLSX com números reais.
10. **SQL sempre parametrizado.** Nada de `eval`/`exec` para interpretar regras.
11. **Português claro na interface.** Termos técnicos explicados; erros compreensíveis; não usar só cor para comunicar estado.
12. **Sem promessas.** Não afirmar que o software garante lucro, crescimento ou conformidade LGPD. Documentar limitações.

## Identidade visual

Editorial, acolhedora, profissional: fundo marfim `#F7F6F0`, verde-floresta `#25483B`, verde secundário `#52735C`, grafite `#252B28`, cinza `#73796F`, âmbar e vermelho discretos. Navegação **horizontal** em texto (`Meu negócio`, `Meu dinheiro`, `Metas`, `Cenários`, `Meu plano`, `Documentos`, `Revisões`). **Evitar** menu lateral, grade de cartões repetitivos, excesso de ícones/gráficos/abas, bordas arredondadas em tudo. Animações de 120–200 ms, desligáveis (`reduce_motion` ou `JHBRIDGE_REDUCE_MOTION=1`). Tema centralizado em `app/ui/theme.py`.

## Mapa do código

| Camada | Arquivos-chave |
|---|---|
| Núcleo | `app/core/db.py` (schema v2, migrações), `app/core/money.py`, `app/core/constants.py`, `app/core/paths.py`, `app/core/logging_config.py` |
| Motores | `app/engines/finance.py`, `cashflow.py`, `validation.py`, `scenarios.py`, `analysis.py`, `recommendations.py` |
| Importação | `app/importers/detectors.py`, `mapping.py`; `app/services/import_service.py` |
| Exportação | `app/exporters/exporters.py` |
| Fachada | `app/services/app_service.py` (único ponto usado pela UI) |
| Demo | `app/services/demo_service.py`, `demo_files.py`, `demo/Mercado_Oliveira/` |
| UI | `app/ui/main_window.py`, `theme.py`, `widgets.py`, `dialogs.py`, `education.py`, `workers.py`, `app/ui/pages/*` |
| Estratégias | `knowledge/strategies.json` (27 itens) |
| Testes | `tests/` (104 testes) |

## Valores de referência que os testes protegem

- Outubro/2026: faturamento 3.600, custos variáveis 2.160, fixas 1.140, resultado 300.
- Novembro/2026: faturamento 4.000, variáveis 2.400, fixas 1.200, resultado 400; crescimento 11,11%; resultado +33,33%; MC 40%; margem 10%; ponto de equilíbrio 3.000.
- Meta dezembro: R$ 5.000 = +25% sobre novembro (referência, não progresso).
- Cenários: pessimista 4.400 / 4.090 / 310; central 5.000 / 4.450 / 550; otimista 5.600 / 4.810 / 790; cobertura do novo gasto de R$ 250 → R$ 625; PE pós-gasto R$ 3.625.
- Caixa: 1.000 + 3.500 − 3.600 = 900.

Se um teste nesses valores falhar, **investigue o motor antes de mudar o teste**.

## Comandos úteis

```powershell
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\python.exe run.py
.venv\Scripts\python.exe scripts\benchmark.py
.venv\Scripts\python.exe scripts\capture_screenshots.py   # usa o plugin nativo do Windows (fontes reais)
.venv\Scripts\python.exe scripts\build_exe.py             # PyInstaller one-folder, ZIP e SHA-256
```

Capturas com `QT_QPA_PLATFORM=offscreen` sem `QT_QPA_FONTDIR` saem sem fontes no Windows; use o padrão nativo.

## O que não fazer

- Não publicar (`git push`), não criar release, não enviar dados para fora.
- Não alterar outros projetos (JH Studio, JH Diagnostics, portfólio, audiovisual).
- Não usar dados financeiros reais do titular; tudo em `demo/` é fictício.
- Não prometer funcionalidades de versões futuras (ver `docs/ROADMAP.md`).
- Não adicionar OCR, IA, integrações bancárias ou sincronização nesta linha 0.1.x.
