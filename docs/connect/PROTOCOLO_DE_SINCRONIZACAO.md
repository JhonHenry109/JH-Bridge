# Canal e contrato v1

Transporte TLS 1.3, sem tickets de retomada. Quadro formado por tamanho de 4 bytes sem sinal em ordem de rede seguido de objeto JSON UTF-8. Sem HTTP ou porta administrativa. A identificação inicial traz v=1 e uma das operações pair, sync ou upload. O servidor não devolve o painel antes de validar o vínculo. Limites de 4096 bytes para a abertura, 256 para a consulta, 5.650.000 incluindo base64 para upload e 2.000.000 para resposta.

1. QR com versão, IPv4 local, segundo IPv4 opcional, porta TCP 47653, resumo SHA-256 do certificado do PC e 32 bytes aleatórios em hexadecimal. Prazo monotônico de 120 s. O cliente verifica validade, assinatura, finalidade e igualdade exata do certificado antes de transmitir o convite. Identidade do PC ECDSA P-256 por instalação, protegida com DPAPI. Certificado válido por 730 dias. Ao expirar é necessária renovação local e novo vínculo.
2. O PC consome atomicamente o convite. O cliente comprova posse da chave por SHA256withECDSA sobre desafio aleatório de 32 bytes representado em hexadecimal. A chave pública é SPKI em base64. Os dois lados exibem o mesmo código de seis dígitos. O dono aprova no desktop. Recusa, encerramento ou expiração não concedem acesso. A aprovação salva um identificador aleatório, chave pública, permissões e prazo de 180 dias no registro DPAPI da empresa. São aceitos até 12 vínculos no serviço ativo. Um recibo de vínculo perdido após aprovação pode deixar um aparelho a remover no PC.
3. Cada consulta ou envio usa nova sessão, novo desafio e assinatura. O identificador não funciona como senha. A autorização é conferida na instalação selecionada e jamais por um número de empresa solicitado pelo celular. Renovação por revogação e novo vínculo. Revogar não recolhe bytes já entregues nem apaga um telefone desconectado.
4. A projeção é construída numa transação SQLite com os motores existentes. Cada bloco é um texto JSON UTF-8 compacto, chaves ordenadas. O hash SHA-256 desses bytes constitui a revisão. O cursor identifica o snapshot pelo SHA-256 do mapa ordenado de revisões. O relógio serve apenas para exibição.
5. O cliente envia o cursor da cópia persistida. O servidor compara com a última revisão confirmada daquele aparelho. Em caso de ausência, reinício, interrupção sem confirmação ou divergência, envia uma cópia completa com base vazia. Caso contrário envia mudanças em put e chaves removidas em delete. Ambos incluem revisions, cursor, schema, v e stamp UTC. O custo do manifesto permanece mesmo sem alterações. Uma atualização durante a leitura aparece na próxima transação.
6. O cliente confere versão, base, campos obrigatórios, contagem, hashes e referência dos movimentos. Só após a troca do arquivo cifrado por movimentação atômica confirmada pelo sistema de arquivos envia ack com o cursor. Se o processamento falhar, a cópia válida anterior continua disponível. Se a cópia estiver ilegível, é necessária nova leitura integral.
7. O envio usa UUID sem hífens, nome, SHA-256 e conteúdo em base64. Recebimento único por empresa, dispositivo e identificador ou hash. Em interrupção, reenvia o arquivo completo. A caixa valida em subprocesso com prazo de 45 s. O processo tem os direitos do usuário, sem isolamento de privilégios. A cópia fica cifrada em SQLite separado, com identificador interno. Só a janela local pode recusá-la ou gravar um arquivo novo com criação exclusiva. O recibo confirma validação e armazenamento. As 100 respostas mais recentes do próprio dispositivo acompanham a sincronização.

## Contratos dos blocos

| Chaves | Dados |
|---|---|
| company | Nome, período, indicador de demonstração e de mês em andamento, quantidade de revisões de alto impacto e permissão de detalhes |
| finance e cash | Resultado operacional e métricas financeiras distintas de recebimentos, pagamentos e saldo. Inteiros em centavos ou null para desconhecido |
| report, alerts, tips, goals | Resumo do relatório, até 20 achados, 10 recomendações e 30 metas. As datas no canal usam ISO |
| history | Últimos 1, 3 ou 6 meses até o mês selecionado ou o último com dados. Mês ausente difere de valor zero |
| categories, order e eN | Opcionais, até 30 categorias e 100 movimentos do mês autorizado com identificador estável N. Sem notas, caminhos ou referências privadas de origem |
| selection | Sob solicitação, inclui negócios permitidos, mês escolhido, meses disponíveis, permissão de envio e endereço opcional da VPN |
| receipts | Confirmações da caixa deste vínculo. received aguarda decisão, saved indica cópia salva e rejected indica recusa |

Estados na interface distinguem ausência de vínculo, confirmação pendente, pareado, conexão em andamento, sincronização pela rede local ou segunda rota, conclusão, cópia antiga, PC indisponível, offline, erro de comunicação ou de identidade, vínculo vencido e revogado. A fila distingue pendência, transferência, recebimento, processamento, falha e cancelamento. Arquivos recebidos não viram lançamentos.

## Seleção a partir da 0.3.1

Depois da autenticação o cliente pede `catalog=true` e pode enviar `scope` opaco e `period` no formato AAAA-MM. Campos vazios escolhem o negócio de origem e o último mês com registros. O Windows valida o vínculo, as permissões, a existência do negócio e os períodos permitidos antes da projeção. Um pedido inválido não retorna dados. A permissão de meses é independente do tamanho do gráfico. O bloco de seleção participa do mesmo controle de revisões e confirmação que os indicadores.

O envio inclui o escopo salvo ao enfileirar. Envios de versões anteriores sem escopo continuam destinados ao negócio inicial. A caixa e o recibo usam negócio e identificador do dispositivo. O limite do validador é de 45 segundos e o Android espera até 65 segundos pela resposta ao envio.
