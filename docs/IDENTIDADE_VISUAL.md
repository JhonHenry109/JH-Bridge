# Identidade visual

O JH Bridge foi desenhado para parecer um **orientador empresarial**, não um painel técnico. A identidade é editorial: títulos em serifada, texto corrido em sans-serif do sistema, bastante espaço em branco, filetes finos em vez de caixas, números integrados à frase, cor usada com parcimônia. Nada de menu lateral, grade de cartões iguais nem ícones decorativos.

## Paleta

| Nome | Hex | Uso |
|---|---|---|
| Marfim | `#F7F6F0` | Fundo das janelas |
| Papel | `#FBFAF5` | Blocos e tabelas |
| Verde-floresta | `#25483B` | Ação principal, títulos de seção, números, marca |
| Verde-floresta escuro | `#1B372D` | Hover da ação principal |
| Verde secundário | `#52735C` | Linha de apoio / subtítulo editorial |
| Sálvia | `#E8EEE7` | Destaques suaves, seleção, fundo de progresso |
| Grafite | `#252B28` | Texto principal |
| Cinza neutro | `#606E65` | Texto secundário, rótulos |
| Âmbar | `#895409` / fundo `#F5EAD6` | Atenção |
| Vermelho discreto | `#9B3B2E` / fundo `#F4E2DE` | Risco, erro, valor de saída |
| Dourado | `#C28B2C` | Ponto final da marca (`JH Bridge.`) e foco tracejado |
| Bordas | `#DAD6C6` / `#E7E3D5` | Filetes |

A paleta sugerida na missão foi mantida; “papel”, “sálvia”, “dourado” e tons de apoio foram refinamentos artísticos para hierarquia e contraste. Texto grafite sobre marfim e verde sobre marfim têm contraste alto. Estados nunca dependem só da cor: há texto (“Aberta”, “Impacto médio”, “Pendente”), sublinhado e negrito.

## Tipografia

- **Títulos, números e marca:** Georgia (fallback Palatino Linotype, Cambria, Times New Roman).
- **Corpo, rótulos, botões e tabelas:** Segoe UI (fallback Calibri, Arial).
- Apenas fontes do sistema — nenhuma fonte é baixada nem redistribuída.
- Hierarquia: sobrancelha em maiúsculas espaçadas (10 px) → título de página serifado (31 px) → texto de apoio → seções (18 px) → corpo (13 px) → apoio (11–12 px).

## Marca

- Texto `JH Bridge.` em Georgia negrito sobre verde escuro, com ponto dourado.
- Símbolo minimalista de **ponte** (um vão em arco e duas margens) em SVG; PNG e ICO gerados por `scripts/build_logo.py`.
- Arquivos: `app/resources/logo.svg`, `logo.png`, `icon_256.png`, `logo.ico`.
- Conceito: ponte = dados → compreensão, trabalho → gestão, situação atual → objetivo. A identidade institucional é **JH Bridge**; a marca textual na interface é `JH Bridge.`.
- Sem logotipos de terceiros. A marca não é gigante: ocupa o canto esquerdo do cabeçalho e o ícone do executável.

## Navegação e composição

- A faixa superior de 60 px em verde escuro `#143A2E` reúne a marca, a empresa, o mês, a ajuda e as configurações. Abaixo dela, sete destinos em uma faixa horizontal de 45 px com indicador deslizante. O cadastro inicial dispensa essa faixa.
- **Rodapé fino:** pasta de dados local e versão.
- **Cada página tem composição própria:**
  - *Meu negócio*: manchete editorial em serifada + paisagem vetorial da ponte, cinco indicadores e gráficos + seções “O que aconteceu / O que isso significa / O que merece sua atenção / O que você pode fazer / Como chegamos a essa conclusão” em blocos com filete lateral (verde, âmbar ou vermelho).
  - *Meu dinheiro*: barra de ações, filtros rotulados em maiúsculas, tabela limpa com filetes horizontais e valor colorido (saída em vermelho, entrada em verde).
  - *Metas*: cartão de meta com quatro colunas de números e barra de progresso; referência anterior separada do progresso.
  - *Cenários*: abas contextuais em texto (não abas permanentes no topo do app), formulário em grade de 3 colunas e três colunas de resultado; simuladores em painéis próprios.
  - *Meu plano*: sugestões ligadas ao diagnóstico em cartões amplos, uma ação por vez, com estado em pílula.
  - *Documentos*: área de soltar arquivos tracejada, tabela de documentos, quarentena em blocos e notas de privacidade.
  - *Revisões*: filtros no topo e blocos de revisão em duas colunas com os seis campos (o que, onde, por que, causas, impacto, o que verificar) e botões de decisão.
- **Primeiro acesso:** boas-vindas com ponte ilustrada e demonstração à esquerda. Cadastro com rótulos acima dos campos à direita.
- **Ajuda:** lista de 14 termos à esquerda, explicação estruturada à direita e ilustração interativa de R$ 100 com dois cursores e barra segmentada.

## Movimento

- Abertura em planos com a ponte desenhada em código, transições de 180–200 ms, barras escalonadas e indicador de leitura, tudo desligável em Configurações (“Reduzir animações”) ou com `JHBRIDGE_REDUCE_MOTION=1`.
- A luz do leitor só se move durante o arraste ou processamento. A abertura pode ser pulada com um clique ou com Esc.
- Animações usam `QPropertyAnimation` leve, sem GPU dedicada.

## Ícone e execução

- `logo.ico` com tamanhos múltiplos para o executável e a barra de tarefas (legível em tamanho pequeno, traço espesso em verde sobre marfim).
- Janela redimensionável, tamanho inicial ajustado à área útil da tela (até 1366×850), mínimo 960×580.

## O que este projeto evita (em relação a JH Studio / JH Diagnostics)

Sem menu lateral, sem dashboard de cartões, sem mistura de dados reais e projeções sem distinção (projeções aparecem rotuladas como simulação), sem excesso de gráficos (apenas barras de progresso/distribuição e tabelas), sem fontes carregadas da internet, sem identidade reaproveitada de outros produtos.

## Capturas reais

As capturas em `REVISAO_CHATGPT/001_JH_BRIDGE_MVP/capturas/` foram geradas por `scripts/capture_screenshots.py` diretamente dos widgets Qt (plugin nativo do Windows, fontes reais) em 1366×768 e 1920×1080, com o banco de demonstração. Elas mostram a edição histórica 0.1.0-alpha — inclusive rolagem no topo quando a página é mais alta que a janela.
