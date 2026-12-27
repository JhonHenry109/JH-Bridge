# Importação e validação

Implementação: `app/importers/detectors.py`, `app/importers/mapping.py`, `app/services/import_service.py`, `app/services/validation_service.py`, `app/engines/validation.py`. Telas em `app/ui/pages/documents_page.py`, `reviews_page.py` e diálogos em `app/ui/dialogs.py`.

## Formatos suportados

| Formato | Como é lido | Observações |
|---|---|---|
| CSV | Detecção de codificação (UTF-8, UTF-8 com BOM, Windows-1252, Latin-1) e separador (`;`, `,`, tabulação) | Formato brasileiro: vírgula decimal, milhar com ponto (`1.234,56`); aceita também `1234.56` |
| XLSX | openpyxl, com escolha de aba | Fórmulas sem valor calculado geram aviso e célula vazia; **macros nunca são executadas**; `.xlsm` lido como planilha comum |
| PDF textual | pypdf | Só camada de texto. PDF digitalizado é registrado como “sem texto extraível” (sem OCR nesta versão) |
| TXT/JSON | Não suportado nesta versão | Botão e mensagem explicam os formatos aceitos |

Limites: 50 MB por arquivo (`MAX_FILE_BYTES` em `detectors.py`); a prévia mostra as primeiras 200 linhas e a importação processa todas as linhas do arquivo; o PDF exibe as primeiras páginas na prévia e até 100 candidatos.

## Fluxo de importação de tabela

1. **Selecionar** (botão ou arrastar e soltar) → detecta tipo, calcula SHA-256, lê a tabela.
2. **Duplicidade de arquivo:** se o SHA-256 já existe para a empresa, mostra o documento anterior, **não importa** e cria revisão `arquivo_duplicado`.
3. **Prévia e mapeamento assistido** (`ImportDialog`): mostra cabeçalhos, amostra, aba, encoding, separador; sugere colunas (Data, Valor, Descrição, Categoria, Identificador, Vencimento, Baixa, Tipo opcional) usando nome + conteúdo; o usuário confirma ou altera; pode salvar o mapeamento para reusar (tabela `import_mappings`).
4. **Prévia da integração** (antes de confirmar): registros válidos, total monetário de entrada, já existentes/iguais, possíveis correspondências, inválidos, ambíguos e lançamentos atuais da empresa. Junções não são feitas às cegas: a importação **anexa** lançamentos; correspondências ambíguas vão para revisão em vez de multiplicar valores.
5. **Importar** (worker em segundo plano): grava documento, lançamentos (numa única transação), quarentena, revisões e registro em `imports`/`audit_log`.
6. **Resultado:** mensagem com importados, repetidos ignorados e linhas inválidas separadas para revisão.

## Regras de normalização

- Valores: aceita `R$`, espaços, milhar `.` e decimal `,` (pt-BR) ou ponto decimal; negativo com `-` ou parênteses; arredondado a centavos.
- Datas: `DD/MM/AAAA`, `DD/MM/AA`, `AAAA-MM-DD`, `DD-MM-AAAA`; datas ambíguas (dia e mês ≤ 12) são interpretadas como `dia/mês` (padrão brasileiro) e geram uma revisão de impacto baixo; a opção de formato preferido (`dmy`/`mdy`) fica no diálogo.
- Identificadores são **texto**: zeros à esquerda preservados (`000123` continua `000123`).
- Tipos: um tipo padrão para o arquivo ou coluna de tipo com palavras-chave (`DEFAULT_TYPE_TERMS`); termos não reconhecidos → quarentena.
- Linha de total (`Total`, `Total geral`, `Total:`) é **conferida** contra a soma das linhas anteriores e **não é importada**; divergência gera revisão `total_incorreto`.

## Duplicidades

- **Arquivo idêntico:** SHA-256 em `documents` (por empresa). Não reimporta.
- **Arquivo diferente com os mesmos registros:** cada linha é comparada com o que já existe (identificador de referência + tipo, ou data + valor + tipo + descrição + categoria). Repetidos são ignorados e viram revisão — nunca se apaga automaticamente uma transação legítima de mesmo valor.
- **Dentro do mesmo arquivo:** identificador repetido → `correspondencia_ambigua`; linha idêntica sem identificador → `registro_duplicado`.

## Quarentena (`source_records`)

Linhas inválidas, amostras e candidatos extraídos de PDF ficam com estado `pendente`. **Nada em quarentena entra em indicadores.** Na página Documentos o usuário pode “Conferir e lançar…” (abre o formulário já preenchido) ou “Ignorar”; ambos mudam o estado do registro.

## PDF textual

- Registra nome, páginas, hash, texto extraído (exibido na prévia), valores e datas **candidatos** (regex conservadora) e referências explícitas a outros arquivos (`nome.pdf`, `.csv`, `.xlsx`, `.txt`, `.json`).
- Candidatos não são somados ao faturamento: ficam em quarentena para confirmação; a página Documentos explica que o PDF é tratado como **evidência**.
- Referências a arquivos: a busca ocorre apenas entre os documentos importados e as pastas dos arquivos importados. Se não estiver lá, cria revisão com a frase “não localizado entre os documentos analisados” — nunca afirma que o arquivo não existe no computador.
- PDF sem texto: registrado com estado `sem_texto` e revisão correspondente.

## Central de revisões

12 categorias: `arquivo_duplicado`, `registro_duplicado`, `valor_divergente`, `campo_ausente`, `data_invalida`, `periodo_incompativel`, `total_incorreto`, `documento_ausente`, `erro_textual`, `correspondencia_ambigua`, `nao_classificado`, `pdf_sem_texto`.

Cada item guarda: o que foi encontrado, onde, por que merece atenção, causas possíveis, impacto na análise, o que verificar, nível de impacto (`baixo`/`medio`/`alto`) e estado (`aberto`, `confirmado`, `ignorado`, `nao_aplicavel`, `adiado`, `info_solicitada`). Ações na tela: Confirmar, Ignorar com justificativa, Não aplicável, Adiar, Solicitar informações.

Regras de conduta embutidas:
- Divergência **não** é tratada como prejuízo confirmado; inconsistência **não** é acusação de fraude.
- Revisões de impacto alto e abertas reduzem a confiabilidade exibida para o período.
- Itens de impacto baixo não bloqueiam operações.

## Sugestões de correção textual

`validation_service` sugere normalizações (espaços extras, capitalização, categorias parecidas com RapidFuzz) sem alterar automaticamente nomes de pessoas, marcas, códigos ou identificadores. A sugestão aparece como revisão `erro_textual` para confirmação — ex.: “Alugel → Aluguel”. É padronização de vocabulário, **não** revisão gramatical.

## Testes

`tests/test_importers.py` (22 testes): CSV brasileiro (encoding, separador, valores, datas ambíguas, identificador com zeros), arquivo vazio, arquivo inválido, XLSX (incluindo fórmula sem valor calculado), mapeamento e sugestão, duplicidade de arquivo, reimportação, PDF com candidatos e referências, PDF sem texto.
