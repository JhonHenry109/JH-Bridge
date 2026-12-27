# Registro de participação da IA

Este registro descreve, com honestidade, quem fez o quê na Missão 001 do JH Bridge (versão 0.1.0-alpha). O objetivo é não atribuir a pessoas trabalho que foi realizado por IA, nem esconder a supervisão humana que existiu.

## Resumo

| Atividade | Quem realizou |
|---|---|
| Idealização do produto, nome, filosofia (“o usuário conhece seu trabalho…”) | Direção do produto — João Victor Silva de Lima (conforme a missão) |
| Direção do produto e decisões de escopo (P0/P1/P2) | João Victor Silva de Lima, expressas na missão 001 |
| Definição de requisitos, identidade visual desejada, paleta, valores de referência, critérios de aceitação | João Victor Silva de Lima, na especificação da missão |
| Pesquisa e seleção das referências iniciais (Sebrae, Serasa Experian, NBER, ANPD) | Indicadas na missão pelo titular; acesso e registro das fontes feitos pela IA em 27/12/2026 |
| Arquitetura, código, interface, banco, motores, testes, scripts, documentação e empacotamento | **Implementação assistida por IA** (agente Buffy/Freebuff, executando a missão redigida para o modelo “DeepSeek Flash”) |
| Execução dos testes automatizados e correção de falhas | IA (execução local com pytest; 104 testes aprovados) |
| Revisão visual das capturas e correção de defeitos de layout | IA (capturas reais + inspeção das imagens; correções de cabeçalho, tabela, ajuda, documentos e projeção) |
| Validação humana efetiva do produto | **Pendente nesta entrega** — o titular ainda não revisou o MVP; esta pasta `REVISAO_CHATGPT/001_JH_BRIDGE_MVP/` existe justamente para essa revisão |

## O que a IA fez

- Criou o ambiente virtual e instalou as dependências.
- Escreveu todo o código-fonte em `app/`, `knowledge/strategies.json`, `scripts/`, `tests/` e `demo/Mercado_Oliveira/` (este último gerado pelo próprio app, com dados fictícios).
- Desenhou o logotipo (SVG/PNG/ICO) a partir do conceito de ponte descrito na missão.
- Executou os testes, investigou as falhas e corrigiu motores, serviços e interface (ver `RELATORIO_TESTES.md`).
- Gerou as capturas reais e avaliou-as; corrigiu problemas encontrados (texto ilegível na lista de ajuda, linhas de tabela sem contraste, combos cortados no cabeçalho, rótulos estreitos no primeiro acesso, tabela de documentos estreita, projeção de caixa desalinhada).
- Mediu desempenho e otimizou a importação (remoção de commit por linha e índices de duplicidade: 10.000 linhas caíram de ~46,7 s para ~1,6 s).
- Empacotou o executável, testou a distribuição extraída e calculou o SHA-256.
- Escreveu a documentação, incluindo este registro, e preparou o repositório Git local sem publicar.

## O que a IA não fez / não pode afirmar

- Não testou o programa com dados financeiros reais de nenhum negócio.
- Não fez validação com usuários reais nem avaliação de usabilidade com pessoas.
- Não obteve certificado digital nem assinatura de código.
- Não validou conformidade jurídica com a LGPD nem revisão contábil das fórmulas por um contador.
- Não confirmou o funcionamento em uma instalação limpa do Windows sem Python (não havia máquina limpa autorizada); apenas nesta máquina, com a distribuição extraída em outra pasta.
- Não publicou nada no GitHub, não criou release e não acessou outros projetos.

## Decisões tomadas pela IA durante a execução (e registradas para revisão)

1. **Faturamento x receitas:** faturamento = apenas `venda` reconhecida; `receita` entra em receitas totais. Custos variáveis incluem `outra_despesa` e `imposto`; fixas = `despesa_fixa`.
2. **Saldo inicial ausente:** saldo final fica desconhecido (`None`), com limitação explícita, em vez de zero.
3. **Metas:** o faturamento do mês anterior é referência, não progresso de uma meta futura.
4. **Padronização textual:** sugestões (RapidFuzz) viram revisões; nunca alteram automaticamente identificadores, marcas ou nomes.
5. **Demonstração:** Mercado Oliveira é criado pelo fluxo real de importação dos arquivos em `demo/`, incluindo cópia idêntica (para disparar duplicidade), amostra inconsistente em quarentena (fora dos indicadores) e PDF textual com referência a arquivo ausente.
6. **Posicionamento do cenário central:** chamado “Estimativa central”, sem probabilidade.
7. **Licença do código:** não foi escolhida pelo titular; registrada como pendente em `LICENSE.md`, com as licenças de terceiros em `THIRD_PARTY_NOTICES.md` (PySide6/Qt sob LGPLv3, distribuído dinamicamente).
8. **Banco local sem criptografia:** mantido SQLite simples (privilégio à portabilidade e ao baixo custo) e documentado como limitação de segurança.
9. **Assinatura digital:** não há certificado; o executável não é assinado e o SmartScreen pode avisar.

## Observação sobre o modelo

A missão foi redigida para execução pelo “modelo DeepSeek Flash”. A execução técnica desta entrega foi feita pelo agente Buffy (Freebuff) no ambiente do titular. O relatório final usa o campo “MODELO” conforme a missão, e este registro deixa claro quem executou a implementação.
