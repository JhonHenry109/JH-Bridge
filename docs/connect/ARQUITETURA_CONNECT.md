# Arquitetura do Connect

A empresa opera no Windows e acompanha no Android. O cenário de referência é um dono com computador próprio e telefone de uso individual. Não há conta, serviço central, administração remota ou consulta SQL pelo celular.

```text
SQLite v2 → AppService → motores de análise → projeção de leitura
              Windows  ← TLS 1.3 sobre LAN ou VPN →  Android
          caixa separada ← arquivo e recibo → fila e cofre AES-GCM
          revisão no PC                            consulta offline
```

O primeiro clique em Conectar celular inicia o serviço. Uma instância da janela administra os vínculos locais. Cada vínculo mantém o negócio de origem, a lista explícita de negócios autorizados e as permissões de consulta e envio. Os registros da versão 0.3.0 continuam restritos à empresa original. O seletor usa interfaces locais privadas. O código e o endereço ficam no QR, sem anunciar nome de empresa. DNS-SD/mDNS e NSD seriam úteis em redes maiores, porém adicionariam multicast, permissões e dependência de roteadores. Aqui a descoberta é visual e há correção manual de IPv4 preservando o certificado. IPv6 não foi implementado.

Apenas o processo do desktop escuta, com quatro sessões simultâneas, 80 admissões por minuto globalmente, prazos de leitura, TLS 1.3 e uma operação autorizada por vez. Ao sair, o programa encerra o canal. A troca de empresa na janela cancela convites abertos e preserva os vínculos. A restauração exige desativá-lo. Minimizar é suficiente para manter a disponibilidade. A bandeja foi adiada porque cria a possibilidade de o titular achar que encerrou o compartilhamento. O endereço de rede fica protegido com DPAPI após o vínculo. Ao abrir o aplicativo com um aparelho autorizado, o Connect tenta retomar a escuta no mesmo endereço privado. O botão de desativação apaga essa preferência. Não há serviço do Windows.

O túnel opcional pertence ao dono. O programa não instala, negocia nem redistribui um cliente VPN. Pode ser uma interface WireGuard já configurada. [Documentação WireGuard](https://www.wireguard.com/quickstart/) e [projetos e licenças](https://www.wireguard.com/repositories/). Não dependemos de plano gratuito de terceiros. Licenciamento, autorização empresarial e alcance são responsabilidade da rede escolhida. STUN não assegura travessia de NAT simétrico ou CGNAT. Um relay TURN implicaria nova infraestrutura e política de dados. As duas rotas continuam usando TLS diretamente entre os programas.

## Decisão Android

| Alternativa | Vantagem | Custo neste produto |
|---|---|---|
| Flutter e Dart | Compartilhamento de UI com futuro iOS | Motor adicional e integração nativa para as chaves e câmera |
| Kotlin e Compose | UI declarativa e ecossistema Android | Gradle, compilador e dependências maiores para esta etapa |
| Java 11 e Views nativas | Serviços do sistema, um único JAR de runtime externo, verificação JVM do mesmo protocolo | Layout e ciclo de vida manuais, sem compartilhamento direto de UI com iOS |

Optou-se por Java, JDK 21, SDK 36 e ferramentas oficiais de linha de comando. MinSdk 30 permite credencial local e biometria forte com autenticação por operação. Target 36 acompanha o [requisito para novos envios](https://developer.android.com/google/play/requirements/target-sdk). Antes de mirar 37 será necessário adaptar a [permissão de rede local](https://developer.android.com/privacy-and-security/local-network-permission). A ausência do Gradle reduz o conjunto a auditar. O código não depende de Android Studio.

A chave de assinatura ECDSA do aparelho é própria do Keystore. O cofre utiliza uma segunda chave Keystore vinculada ao desbloqueio para envolver uma chave de dados aleatória. Os arquivos em noBackupFilesDir têm nonce gerado pelo provedor e autenticação do identificador. Dados e fila são protegidos individualmente com AES-256-GCM. O app descarta a chave da sessão ao sair da tela. O arquivo cifrado evita um banco próprio para algumas centenas de itens e permite substituição atômica. Não há garantia de limpeza de todas as cópias em memória da VM.

O primeiro plano atualiza ao desbloquear, por ação manual e em cerca de dois minutos se conectado. Há quatro novas tentativas automáticas com atraso de 30, 60, 120 e 240 segundos. JobScheduler permite lembrete genérico oportunista da fila com rede e permissão. O trabalho em segundo plano não abre o cofre, pois isso enfraqueceria a decisão sobre a autenticação local. [Restrições do Android](https://developer.android.com/develop/background-work/background-tasks).
