# Roadmap

A versão local 0.2.0-alpha inclui a nova interface e leitura de fotos no Windows. Os itens abaixo permanecem propostas para versões futuras.

## Próximas melhorias — mais rotina, mesmo núcleo local

- Monitoramento de pastas: detectar novos arquivos em uma pasta autorizada e avisar (nunca importar sem confirmação).
- Integrações reutilizáveis mais completas: mapeamentos por empresa/fornecedor, perfis de importação reutilizáveis entre arquivos.
- Relatórios periódicos: geração mensal agendada localmente do resumo (HTML/PDF/XLSX) em pasta escolhida.
- Controle avançado de despesas: recorrências, vencimentos, comparação de fornecedores.
- Novas bibliotecas de estratégias (por segmento: alimentação, serviços, comércio) mantendo o formato JSON versionado e as restrições.
- Estoque simplificado: entradas e saídas de itens com custo médio, separando compra (caixa) de custo (resultado).

## Versão 0.3 — inteligência opcional e explicável

- Integração **opcional** com IA (desligada por padrão), usando apenas os resultados estruturados dos motores como fonte de verdade.
- Perguntas em linguagem natural sobre os próprios dados (“por que meu resultado caiu?”) com resposta ancorada em evidências.
- Interpretação contextual de documentos complexos (com revisão humana obrigatória).
- Recomendações adaptativas avançadas e memória empresarial (histórico de decisões e resultados observados).
- Pré-requisitos: consentimento explícito, transparência sobre envio de dados e testes de privacidade.

## Versão 0.4 — conectores autorizados

- Conectores para sistemas de caixa e PDV (exportação/arquivo primeiro).
- Integração autorizada com ERPs e APIs financeiras abertas (Open Finance) somente com credenciais do próprio usuário.
- Dados recorrentes e acompanhamento contínuo com alertas locais.
- Conciliação de recebimentos e pagamentos (vendas ↔ recebimentos ↔ extratos).

## Versões futuras

- Aplicativo mobile companion (consulta e lançamentos rápidos).
- Gestão de equipes e permissões.
- Planejamento operacional (agenda, capacidade, horários).
- Automação empresarial (cobranças, lembretes).
- Integração com outros produtos JH, mantendo identidade e arquitetura próprias do JH Bridge.
- Validação em empresas reais com acompanhamento e métricas de uso (com consentimento).

## Critérios para cada versão

1. O núcleo matemático continua sendo a fonte dos números.
2. Nada de IA generativa sem controle do usuário e sem rastreabilidade.
3. Limitações documentadas e testes para todo valor de referência.
4. Processamento local por padrão; envio externo só com ação explícita.
5. Migrações de banco versionadas, sem perda de dados.
