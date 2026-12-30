# Bridge Connect • Guia da prévia 0.3.0-alpha

Use primeiro uma empresa de demonstração. Esta compilação é experimental e não foi homologada para dados reais. Não há publicação na Play Store. As versões públicas ficam em [GitHub Releases do JH Bridge](https://github.com/JhonHenry109/JH-Bridge/releases). Confira o número da versão antes de baixar. O Connect requer os dois aplicativos novos.

## Instalar

1. Faça backup pelo Bridge Windows. Feche o programa, extraia o ZIP em outra pasta e abra JH-Bridge.exe, ou use o EXE independente em Windows x64. O banco continua na pasta de dados do usuário. O Windows pode mostrar um aviso de editor desconhecido porque os executáveis não têm assinatura Authenticode. Não ignore bloqueios de proteção.
2. Compare o resultado de `Get-FileHash -Algorithm SHA256 .\nome-do-arquivo` com SHA256SUMS.txt de origem confiável. Não instale se divergir.
3. O Mobile exige Android 11 ou mais recente, bloqueio de tela seguro e câmera traseira para o primeiro vínculo. Transfira o APK de distribuição conferido e abra-o pelo instalador do Android. Respeite as políticas de instalação e o Play Protect. O APK dev é separado, voltado a testes. O AAB é para preparação da distribuição.
4. Atualize sem desinstalar e mantenha o mesmo pacote e assinatura. A desinstalação remove chaves e arquivos locais, inclusive os pendentes. Mudar o bloqueio de tela pode invalidar o cofre.

## Conectar na mesma rede

No rodapé do PC, escolha **Conectar celular**. Selecione a rede privada do computador e ative o Connect. Escolha o histórico de 1, 3 ou 6 meses. O resumo sempre inclui diagnóstico, metas e comparações que podem citar o período anterior. Autorize à parte os movimentos recentes e o envio de documentos.

Clique em **Conectar celular** dentro da janela. No celular, desbloqueie o Bridge e permita a câmera apenas para ler o código do PC. Confira os seis dígitos nas duas telas. Autorize somente se forem iguais e o aparelho for seu. O QR vence em 120 segundos. Se alguém fotografar o código, cancele e gere outro. Não envie o QR por mensagem.

Abra **Início** para conferir o mês, a última sincronização e o tipo de conexão. **Finanças** mostra histórico e movimentos permitidos. **Análise** reúne o relatório, os alertas e as metas. **Mais** oculta valores e mostra a hora de referência do PC. Os dados são um retrato do último mês com lançamentos. Saldo sem referência inicial continua desconhecido.

## Rede privada a distância

Use uma VPN de sua organização ou administrada por você, com rotas privadas entre os dois aparelhos. Não há servidor do desenvolvedor. A instalação do túnel fica fora do programa.

1. Confirme com o responsável pela rede que os endereços privados do PC e do celular podem se alcançar. Um túnel WireGuard já provisionado é um exemplo. Não compartilhe chaves.
2. Ative a VPN nos dois dispositivos. Em Conexão, mantenha a rede local e escolha como segunda interface o endereço privado do túnel do PC. Não selecione uma segunda placa comum por engano. Vincule o celular novamente se a configuração mudou.
3. Autorize somente o aplicativo nas redes privadas de confiança, conforme a política local, com TCP 47653 restrito aos pares. Não exponha a porta na internet, não encaminhe portas do roteador nem desligue o firewall.
4. Em outra rede, toque em Atualizar e confirme o modo indicado. A aplicação tenta a rota local primeiro e a privada em caso de indisponibilidade. Erro de identidade interrompe a tentativa. A indicação VPN identifica o segundo endereço escolhido, sem auditar a configuração do túnel. CGNAT, bloqueios corporativos e rotas sobrepostas podem impedir a comunicação. Não há garantia de acesso universal.

## Offline e envio

O PC precisa estar ligado, acordado, com o programa aberto, a empresa selecionada e o Connect ativado. Minimizar mantém o serviço. Encerrar o programa, mudar de empresa, suspender ou desligar o PC interrompe a conexão. O telefone não consegue distinguir sozinho essas causas de uma falha de rede. Após a primeira sincronização, desbloqueie o celular para consultar a cópia anterior. Veja a data antes de tomar decisões. Para atualizar, abra o aplicativo ou toque em **Atualizar**.

Em **Arquivos**, selecione um documento ou uma foto já salva. Confira nome, tamanho e estado. Toque em Enviar agora ou aguarde a próxima tentativa com o aplicativo aberto. A fila persiste offline, aceita cancelamento antes do envio e nova tentativa em falhas. Um lembrete opcional depende das regras do Android. Ele não abre o cofre em segundo plano.

São aceitos JPG, PNG, CSV UTF-8 tabular, XLSX simples e PDF sem elementos ativos. Limite de 4 MiB por arquivo e 20 MiB pendentes. Arquivos com fórmulas, links, estruturas incompatíveis ou nomes especiais podem ser recusados. O histórico local comporta até 100 itens. O limite do PC é de 100 MiB e 2.000 recibos. O recibo indica a chegada à caixa de entrada. O processamento indica se o dono salvou ou recusou a cópia. Só o dono importa os dados financeiros.

Em **Conectar celular → Caixa de entrada**, selecione o item, salve em uma pasta de confiança ou recuse. A cópia salva fora da caixa perde a proteção DPAPI da fila. Em **Documentos**, use a leitura de foto, PDF ou planilha do próprio Bridge para conferir a origem e os valores antes de lançar.

## Perda, revogação e diagnóstico

Em **Celulares**, confira o identificador com **Mais** no telefone e revogue o vínculo. Ele expira em 180 dias. A revogação bloqueia novas consultas. Um aparelho offline pode conservar informações recebidas antes da revogação. Em caso de perda, use também os recursos de bloqueio remoto do fabricante. Para sair no próprio celular, use **Desvincular e apagar dados** depois de resolver a fila. Revogue também no PC. Proteja a sessão do Windows e use criptografia de disco quando disponível.

Se o IP local mudar, reative a interface no PC e use **Mais → Atualizar endereço local**. Confira o relógio, a política de rede, a VPN e se o Wi-Fi de convidados isola os aparelhos. Diante de erro de certificado, não prossiga até confirmar o computador. Em caso de reinstalação ou troca de identidade, revogue e refaça o vínculo. Não restaure a pasta de identidade por cima de outra instalação.
