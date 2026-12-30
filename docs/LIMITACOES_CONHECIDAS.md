# Limitações conhecidas

Esta é a lista objetiva do que o JH Bridge 0.2.0-alpha **não** faz, faz de forma limitada ou ainda não teve validação. Itens marcados como “não verificado” não foram confirmados em condições reais.

## Dados e contabilidade

- O resultado é um **resultado operacional simplificado**, não lucro líquido contábil: não há depreciação, provisão, imposto sobre o lucro, CMV por competência nem estoque contábil.
- Compras de estoque seguem a data do lançamento; o app não distingue compra de estoque (caixa) de custo da mercadoria vendida (resultado).
- Não há conciliação bancária, imports de extrato OFX, integração com PDV/ERP ou emissão fiscal.
- A base de cálculo é o regime informado pelo usuário; o app não calcula tributos.
- Os valores dependem da qualidade dos dados importados; o indicador de confiabilidade é qualitativo, não estatístico.

## Importação

- Formatos aceitos: CSV, XLSX (e `.xlsm` lido como planilha) e PDF **textual**. Não há suporte a `.xls` antigo, ODS, JSON/TXT estruturado, OFX, XML de nota fiscal ou HEIC. Fotos avulsas podem ser JPG, PNG, WebP ou BMP.
- A leitura de fotos depende do OCR instalado no Windows. PDFs sem texto exigem exportar a página como imagem. Fotos inclinadas, escrita à mão e tabelas podem perder informações. Confira a transcrição.
- Extração de valores/datas de PDF é conservadora e sempre passa por quarentena; pode deixar de reconhecer formatos incomuns.
- CSV com cabeçalhos muito fora do padrão podem exigir mapeamento manual; a sugestão é heurística (nome + conteúdo), não garantia.
- Datas ambíguas são assumidas como `dia/mês` por padrão (com revisão); pode ser preciso escolher o formato no diálogo e reimportar.
- Não há uma tela para importar vários arquivos de uma vez (arrastar vários abre o primeiro por vez).
- Não há limite fixo de linhas, mas um arquivo de 50 MB é o teto; importações muito grandes rodam em segundo plano e podem levar alguns segundos.
- A importação **anexa** lançamentos; não faz junção (join) de tabelas nem relaciona automaticamente vendas e pagamentos além de sinalizar correspondências/ambiguidades para revisão.

## Revisões e padronização

- A padronização textual é sugestão de vocabulário (RapidFuzz), **não** revisão gramatical.
- A detecção de erros de digitação depende de vocabulário confirmado; nomes pouco frequentes podem não ser sugeridos.
- Revisões não são atualizadas automaticamente quando o usuário corrige o arquivo original; é preciso reimportar a versão corrigida.

## Diagnóstico, estratégias e metas

- 11 regras de diagnóstico; não há regras específicas por setor (margens “boas” variam por negócio e não são julgadas).
- A biblioteca tem 27 estratégias; não é um catálogo exaustivo e não estima retorno sem premissas do usuário.
- Metas automáticas dependem do tipo; metas personalizadas sem valor monetário não têm progresso numérico.
- Cenários e projeção de caixa são determinísticos e lineares (crescimento aplicado ao faturamento, custos variáveis proporcionais); não modelam sazonalidade, capacidade, inflação nem financiamento.
- O histórico de análises (`analysis_runs`) não é gravado automaticamente; simulações salvas em `scenarios` ainda não têm tela de histórico.

## Interface e plataforma

- Testado apenas em **Windows 11 x64** (máquina do titular). Não há teste em Windows 10, Linux ou macOS — o código usa Qt multiplataforma, mas isso não foi verificado.
- **Não verificado em instalação limpa do Windows sem Python.** O executável foi testado nesta máquina com a distribuição extraída em outra pasta.
- Acessibilidade: há navegação por teclado, foco visível e contraste; **não** foi testado com leitor de tela (NVDA etc.) nem em escala de fonte do Windows acima de 100%.
- Não há tema escuro (a paleta é clara, editorial).
- Não há tradução para outros idiomas.
- A janela principal tem mínimo de 960×580. Conteúdo extenso pode exigir rolagem.
- A rolagem das páginas é vertical; páginas longas (Documentos, Revisões) exigem rolar.
- Em modo `QT_QPA_PLATFORM=offscreen` sem `QT_QPA_FONTDIR`, as fontes não aparecem nas capturas — usar o plugin nativo para capturas reais.

## Segurança e privacidade

- Banco SQLite **não criptografado**; sem senha de acesso ao app; sem perfis de usuário.
- Sem assinatura digital de código (SmartScreen pode avisar).
- Sem exclusão segura nem retenção automática; backups não criptografados.
- Log de auditoria local registra tipo, valor e data de lançamentos (sem descrição); não é à prova de adulteração.
- **Não declara conformidade integral com a LGPD.**
- Sem atualização automática.

## Distribuição

- `.exe` empacotado com PyInstaller one-folder; o primeiro número da pasta `_internal` pode variar entre builds; não é um instalador MSI.
- Tamanho da distribuição é dominado pelo Qt/PySide6 (ver `RELATORIO_DESEMPENHO.md`); não foi feito esforço de cortar módulos do Qt além das exclusões do build.
- Licença do código-fonte ainda não definida pelo titular; licenças de terceiros documentadas.
- Repositório Git local preparado, **sem push** e sem release.

## Coisas que parecem existir mas não existem

- Não há IA generativa, chatbot, “assistente inteligente” nem envio de dados para nuvem.
- Não há monitoramento de pastas, integração bancária, aplicativo mobile, acesso remoto, pagamentos ou login.
- `docs/ROADMAP.md` lista isso como trabalho futuro — não há telas falsas dessas funções.

## Pendências de validação humana

- Revisão do titular sobre textos, identidade visual e fluxo (usar `REVISAO_CHATGPT/001_JH_BRIDGE_MVP/`).
- Teste em um computador Windows limpo, sem Python, e em Windows 10 se disponível.
- Revisão das fórmulas financeiras por contador, se o produto evoluir para uso com dados reais.
- Definição da licença do código e revisão jurídica de privacidade antes de distribuição pública.
