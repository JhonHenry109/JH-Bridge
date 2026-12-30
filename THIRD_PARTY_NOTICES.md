# Avisos de terceiros e licenças

O JH Bridge 0.3.0-alpha usa componentes de terceiros. Este arquivo lista cada um, sua licença e o
uso no projeto. Os textos integrais ficam na pasta [`LICENSES/`](LICENSES/) e são copiados para
dentro da distribuição. A versão ZIP mantém a pasta `LICENSES/` ao lado do executável.
O EXE único descompacta esses arquivos em uma pasta temporária durante o uso.

| Componente | Versão | Licença | Uso no JH Bridge |
|---|---|---|---|
| PyWinRT (runtime e projeções de OCR, imagens, idiomas, streams e Foundation) | 4.x | MIT | Acesso local ao reconhecimento de texto do Windows |
| typing_extensions | 4.16 | PSF-2.0 | Dependência do PyWinRT |
| Python | 3.12 | PSF | Interpretador incluído nos dois formatos para Windows |
| PySide6 (Qt for Python) e shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (distribuído sob **LGPLv3**) | Interface gráfica (Qt Widgets, QtCore, QtGui) |
| Qt 6 (bibliotecas dinâmicas incluídas pelo PySide6) | 6.12.x | LGPLv3 / GPLv3 (The Qt Company e contribuidores) | Base do PySide6 |
| openpyxl | 3.1.5 | MIT | Leitura de XLSX e geração de relatórios XLSX |
| et_xmlfile | 2.0.0 | MIT | Dependência do openpyxl |
| pypdf | 7.4.2 | BSD-3-Clause | Extração de texto de PDFs textuais |
| rapidfuzz | 4.0.1 | MIT | Sugestão de mapeamento de colunas e de correção textual |
| reportlab | 5.2.0 | BSD-3-Clause (ReportLab Inc.) | Geração do PDF de resumo |
| Pillow | 13.0.0 | MIT-CMU (HPND) | Leitura/gravação de imagens (recursos e testes de imagem) |
| charset-normalizer | 3.5.3 | MIT | Dependência do reportlab |
| PyInstaller | 6.22.3 | GPL-2.0-or-later com exceção para bootloader | **Ferramenta de build** (não é biblioteca de runtime; o bootloader faz parte do executável) |
| pytest | 9.2.0 | MIT | **Somente desenvolvimento/testes** (não vai para a distribuição) |

## Qt / PySide6 — LGPLv3

- O JH Bridge usa PySide6 e as bibliotecas Qt **dinamicamente** (DLLs separadas na pasta
  `_internal/PySide6` do ZIP). Use a versão ZIP para substituir as DLLs por versões compatíveis.
  O EXE único extrai as mesmas bibliotecas dinamicamente a cada abertura.
- Textos das licenças incluídos: `LICENSES/LGPL-3.0.txt` e `LICENSES/GPL-3.0.txt`
  (obtidos em https://www.gnu.org/licenses/lgpl-3.0.txt e https://www.gnu.org/licenses/gpl-3.0.txt).
- Qt é marca registrada da The Qt Company Oy. O JH Bridge não é afiliado nem endossado pela Qt Company.
- O código do JH Bridge não altera nem recompila o Qt/PySide6.

## Observações

- **Fontes:** a interface usa fontes do sistema (Georgia e Segoe UI, com alternativas), que **não são
  redistribuídas** dentro do pacote. Em outro computador, o Windows fornece suas próprias fontes.
- **Imagens:** o logotipo `app/resources/logo.svg` (e os PNG/ICO gerados dele) foi desenhado
  originalmente para este projeto; não usa marcas de terceiros.
- **Dados demonstrativos:** `demo/Mercado_Oliveira/` é fictício e criado pelo próprio projeto.
- **Licença do próprio JH Bridge:** ainda não definida pelo titular — ver `LICENSE.md`.
- Este resumo foi elaborado a partir dos metadados (METADATA/dist-info) das versões instaladas em
  dezembro de 2026. Antes de uma distribuição pública, revise as licenças das versões que forem
  efetivamente empacotadas.

## Bridge Connect

Windows usa cryptography (Apache-2.0 ou BSD-3-Clause, inclui OpenSSL), cffi (MIT), pycparser (BSD), qrcode (BSD) e defusedxml (PSF). A montagem copia as licenças das distribuições Python. Ver também os avisos do Qt Network na distribuição PySide6.
No Android, o leitor usa ZXing Core 3.5.4, Apache-2.0. O APK inclui o texto de licença em assets. Ferramentas de compilação e emuladores não são redistribuídos.
