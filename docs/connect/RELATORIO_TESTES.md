# Como repetir a validação

Ambiente Windows com dados fictícios. Não selecione um banco de produção para os ensaios. Use um diretório vazio e dedicado em JHBRIDGE_DATA_DIR. As capturas de telefone devem excluir informações sensíveis.

1. Rode `.venv\Scripts\python.exe -m pytest -q`. Antes do Connect foram 126 testes. As duas execuções integradas passaram nos mesmos 146 casos em 50,49 s e 75,41 s. O conjunto inclui vínculos, interrupção, revogação, reinício, alterações, exclusão, testes financeiros, isolamento e formatos de entrada. O teste de reconexão imediata revelou concorrência com a liberação do slot após perda de confirmação. Foi incluída espera limitada e o ensaio passou.
2. Repita a [interoperação com Java](../../mobile/README.md). Na empresa fictícia, o QR gerado pelo Windows foi lido pelo ZXing, houve 79 blocos na leitura integral, 5 após alterar um centavo e 0 sem mudanças. O cliente recusou o certificado divergente, o cursor corrompido e o dispositivo revogado. O mesmo cliente passou também no Android Runtime (ART) em AOSP API 30. Um túnel ADB temporário de laboratório ligou o emulador ao loopback do PC. Nos dois ambientes, duas transmissões do mesmo CSV sintético deixaram um único item na caixa. O ensaio usa a luminância do QR real gerado pelo computador e chaves efêmeras. Ele não avalia hardware, câmera, autenticação local, tela ou uma rede Wi-Fi física.
3. Rode `.venv\Scripts\python.exe scripts\build_exe.py` e repita com `--onefile`. Compare a assinatura e os hashes. Extraia o ZIP em pasta separada da instalação. Verifique abertura, fechamento, validação e integridade. Ambos os formatos abriram e encerraram com 126 lançamentos sintéticos preservados, em processo sem PATH do Python. O esquema 2 foi mantido.
4. Siga [a compilação Android](../../mobile/README.md). Confira a assinatura e compare o certificado das duas builds de mesma variante. Não instale a variante de desenvolvimento por cima da distribuição.

5. Repita os [testes de interface e persistência](../../mobile/README.md#ensaios-de-tela-e-persistência). Na compilação 3002, os 12 casos passaram em 18,856 s. A tela mostra o último horário, o resultado de R$ 400,00 e o faturamento de R$ 4.000,00 do banco de demonstração. Houve cobertura de ocultação, permissão de arquivos, estado inicial, reabertura da cópia cifrada, modificação indevida, cancelamento e falha de gravação da fila. Os três últimos ensaios adicionados cobrem o seletor de documentos e um provedor sintético, o bloqueio ao sair da tela e o fim das tentativas automáticas em caso de revogação ou erro de identidade. A chave em memória do teste substitui apenas o provedor de chaves do Android.
6. No laboratório Windows, a substituição via `AtomicFile.finishWrite` não atualizou um arquivo e não lançou exceção. Desde a 3002, a gravação sincroniza o arquivo temporário e exige movimentação atômica bem-sucedida. O teste de falha verifica que a cópia anterior continua legível. Se não for possível salvar o recibo, o documento pendente permanece no aparelho para nova tentativa.

## Roteiro de campo

| ID | Ensaio | Critério |
|---|---|---|
| T01 | Com o PC na empresa fictícia, vincule pela câmera e confira o mesmo código | Novembro mostra faturamento de R$ 4.000,00 e resultado de R$ 400,00 |
| T02 | Edite uma venda de teste no PC e atualize | O valor muda uma única vez, com o mesmo mês e categoria |
| T03 | Encerre o Bridge Windows | Consulte os últimos dados com data e indicação de indisponibilidade |
| T04 | Com autorização, deixe o telefone de teste sem rede e reabra | Autenticação local e leitura da mesma cópia |
| T05 | Configure uma VPN privada controlada e troque o celular para outra rede | Compare a rota secundária e o resultado, sem publicar a porta |
| T06 | Interrompa, altere o endereço e recupere | O certificado permanece e a cópia não é parcial |
| T07 | Envie um CSV fictício e salve uma cópia no PC | Um recibo e nenhuma gravação financeira automática |
| T08 | Coloque um arquivo na fila offline, reabra e reconecte | Um único recebimento, inclusive se o ACK for perdido |
| T09 | Revogue o vínculo no PC | Novas consultas recusadas, cópia anterior claramente identificada |
| T10 | Reinicie os dois programas e reative o Connect | Sem novo QR para uma autorização ainda válida |
| T11 | Instale os pacotes em ambiente limpo | Início sem dependências de desenvolvimento |
| T12 | Atualize a instalação de teste com a mesma assinatura | Dados e identidade preservados |

Um roteiro não comprova execução. Consulte a matriz de resultados da entrega. Para reproduzir em dispositivo físico, use apenas a demonstração, um aparelho com bloqueio de tela ativo e uma rede sob seu controle.
