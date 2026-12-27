# Segurança e privacidade

O JH Bridge foi feito para lidar com informações empresariais que podem ser confidenciais, processando tudo **localmente**. Este documento explica os mecanismos existentes e, com a mesma clareza, o que **não** existe nesta versão.

## Princípios seguidos

1. **Processamento local e offline.** Nenhuma chamada HTTP, nenhum SDK de telemetria, nenhuma conta, nenhum envio automático de documentos. O código do app não importa nem usa bibliotecas de rede (`urllib`, `requests`, `socket`, `webbrowser`) e não há nenhum endereço de servidor no código.
2. **Acesso apenas ao que o usuário escolhe.** O app lê o arquivo selecionado (ou arrastado) e guarda no banco apenas nome, hash SHA-256, caminho, metadados e os registros importados. **Não copia** o arquivo original para dentro do app nem o modifica ou apaga.
3. **Minimização de dados.** O cadastro inicial não pede CNPJ, CPF, e-mail, telefone ou qualquer dado pessoal — só nome do negócio e respostas opcionais sobre a operação. O log de auditoria (`audit_log`, tabela local) guarda a ação, referências internas e, para lançamentos, tipo + valor + data (sem descrição nem nome de cliente). Os logs técnicos em arquivo registram apenas eventos como início, encerramento e erros.
4. **Isolamento por empresa.** Toda tabela de dados tem `business_id`; as consultas filtram por empresa e chaves estrangeiras com `ON DELETE CASCADE` impedem registros órfãos.
5. **SQL parametrizado.** Repositórios usam sempre `?` com parâmetros; nenhuma concatenação de entrada do usuário em SQL. Não há `eval`/`exec` para interpretar regras ou arquivos.
6. **Arquivos tratados como dados, nunca como código.** CSV/XLSX/PDF são lidos como texto/planilha; **macros e fórmulas não são executadas**. Fórmulas sem valor calculado ficam vazias com aviso. Referências a outros arquivos encontradas em PDFs são apenas exibidas e procuradas nos documentos importados — o app não abre caminhos externos nem URLs encontradas em arquivos.
7. **Exportações seguras.** CSV escrito em UTF-8 com BOM e proteção contra injeção de fórmulas: qualquer texto que comece com `=`, `+`, `-`, `@`, tab ou CR é prefixado com `'` (apóstrofo). Números legítimos continuam numéricos no XLSX (e só viram número quando o valor é de fato numérico). HTML tem escape de `< > & " '`. PDF é gerado como texto, sem HTML interpretado.
8. **Backup e restauração.** Backup consistente pela API `sqlite3.Connection.backup`; a restauração valida que o arquivo é um banco SQLite antes de substituir e guarda automaticamente uma cópia `*.pre_restore` do banco atual.
9. **Logs técnicos sem conteúdo financeiro.** O arquivo de log registra apenas eventos técnicos (início, encerramento, erros); descrições, valores e nomes não são gravados nele. O histórico de alterações fica no banco local (`audit_log`), acessível em Configurações → Histórico.
10. **Validação e limites.** Campos têm limite de tamanho (nome do negócio até 120 caracteres, descrição limitada), valores precisam ser numéricos válidos, arquivos acima de 50 MB são recusados, PDF tem extração limitada em páginas/candidatos.
11. **Referências externas não seguidas.** O software não acessa contas, bancos, URLs ou credenciais.

## Onde os dados ficam

```text
%LOCALAPPDATA%\JHBridge\
├── jhbridge.db        banco SQLite (WAL)
├── jhbridge.db-wal / -shm
├── backups\           backups criados pelo usuário (em Configurações)
├── exports\           pasta sugerida para exportações
└── logs\              logs técnicos
```

A pasta pode ser redirecionada por `JHBRIDGE_DATA_DIR` (usado em testes e capturas). O app nunca grava dados persistentes na pasta de instalação do executável nem em diretórios temporários do empacotamento.

## Boas práticas da ANPD consideradas

Com base no Guia de Segurança da Informação para Agentes de Tratamento de Pequeno Porte (ANPD, 2021 — ver `docs/FUNDAMENTACAO_CIENTIFICA.md`): inventário simples do que é guardado, minimização, controle de acesso ao ambiente local, cópias de segurança, cuidado com registros em log, limites e validação de entrada, e transparência sobre limitações.

## Limitações de segurança (reais nesta versão)

- **O banco local NÃO é criptografado.** Quem tiver acesso ao perfil do usuário no Windows e souber onde olhar consegue abrir o `jhbridge.db`. O app depende da proteção de login do Windows e das permissões da pasta do usuário.
- **Não há senha de acesso ao aplicativo** nem perfis de usuário. Um computador compartilhado permite que outra pessoa abra o JH Bridge.
- **Não há assinatura digital de código.** O Windows SmartScreen pode mostrar aviso de “editor desconhecido” na primeira execução; o app não desativa nem contorna o SmartScreen.
- **Não há atualização segura automática** nem canal de distribuição assinado.
- **Openpyxl e pypdf** fazem parsing de arquivos de terceiros; como em qualquer leitor, um arquivo malicioso explora eventuais falhas dessas bibliotecas. Não há sandbox adicional. Mantenha as dependências atualizadas antes de gerar novas distribuições.
- **Sem exclusão segura** (os dados apagados podem permanecer em páginas livres do arquivo SQLite até um `VACUUM`).
- **Backups não são criptografados** e ficam na mesma pasta de dados (ou onde o usuário salvar).
- **Log de auditoria** cobre ações internas relevantes; não é um registro à prova de adulteração.
- **Sem confirmação de que o computador está livre de malware.** A segurança física e do sistema operacional é responsabilidade do usuário.

## LGPD — declaração honesta

O JH Bridge adota práticas coerentes com a LGPD (minimização, finalidade, segurança proporcional, transparência), mas **não declara conformidade integral com a LGPD**. Para uso desta versão, entenda que: (a) os dados ficam no computador do usuário; (b) o titular dos dados é quem opera o app; (c) nenhuma avaliação jurídica de adequação foi feita. Antes de usar dados pessoais de terceiros (ex.: nomes de clientes em descrições), verifique suas próprias obrigações.

## Como verificar em testes

`tests/test_security_persistence.py` cobre: isolamento entre empresas, consultas parametrizadas resistentes a injeção, preservação do arquivo original, backup/restauração, persistência após fechar/reabrir, proteção de exportação (CSV e XLSX) contra injeção de fórmulas e escape em HTML. `tests/test_ui_smoke.py` e a revisão do código confirmam a ausência de `eval`/`exec` de regras e de qualquer chamada de rede no app.
