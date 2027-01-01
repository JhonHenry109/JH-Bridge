# JH Bridge Mobile

Prévia Android nativa. O programa distribuível usa br.com.jh.bridge, versionCode 3003, versionName 0.3.1-alpha, minSdk 30 e targetSdk 36. A variante de desenvolvimento é br.com.jh.bridge.dev, tem chave independente e permite depuração. Não use dados pessoais na variante de teste.

## Compilar

Use o ambiente Python do Bridge no Windows x64, JDK 21 no PATH, [SDK Android oficial](https://developer.android.com/studio#command-tools) com platform 36 e Build Tools 36.0.0. Obtenha [ZXing Core 3.5.4](https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.4/) e, para AAB, [bundletool 1.18.3](https://github.com/google/bundletool/releases/tag/1.18.3). A montagem confere o SHA-256 dos JARs. Não há Gradle, repositório de serviços móveis ou coleta de dados.

```powershell
.venv\Scripts\python.exe mobile\build.py --tools "$env:ANDROID_HOME\build-tools\36.0.0" --android "$env:ANDROID_HOME\platforms\android-36\android.jar" --zxing core-3.5.4.jar --bundle bundletool-all-1.18.3.jar --out dist\android
```

O primeiro provisionamento de uma **nova identidade** requer a opção adicional `--initialize`. Não use para substituir uma identidade que já assinou pacotes. A chave de cada variante, com senha aleatória, é armazenada sob DPAPI por usuário em %LOCALAPPDATA%\JHBridgeSigning. O arquivo temporário PKCS#12 tem senha aleatória indisponível na linha de comando. Nunca envie esse diretório ao Git ou para a pasta de artefatos. Acesso ao perfil Windows desbloqueado pode permitir uso indevido. Guarde uma cópia recuperável do perfil e estabeleça custódia externa protegida do titular antes de distribuir. Uma cópia isolada do arquivo DPAPI não garante recuperação em outro PC.

O fluxo executa javac, D8, AAPT2, zipalign e [apksigner verify](https://developer.android.com/tools/apksigner). O pacote AAB utiliza recursos protobuf, assinatura JAR e validação do bundletool. A validação local não é homologação pelo Google. A versão pública tem depuração e backup desligados. A perspectiva de iOS exigiria outra interface e implementação do cofre.

Para repetir a verificação JVM, coloque java e javac do JDK no PATH e execute `.venv\Scripts\python.exe scripts\check_connect_java.py core-3.5.4.jar json-20250517.jar`. [org.json 20250517](https://repo.maven.apache.org/maven2/org/json/json/20250517/) é usado somente no ensaio em computador. O Android já oferece org.json. O teste usa um QR sintético em memória e a pilha TLS real, com destino de teste em loopback. Não substitui câmera, autenticação nem execução do aplicativo em telefone.

Para o teste em ART, inicie um emulador descartável, acrescente `--art SERIAL_DO_EMULADOR --android CAMINHO_ANDROID_JAR --d8 CAMINHO_D8_JAR` ao comando de interoperação. O cliente de ensaio é compilado para DEX e executado em ART. Um redirecionamento ADB temporário conecta o emulador ao loopback do PC. O teste usa a luminância do QR real, sem fotografá-lo. A chave de teste é efêmera. O JAR de teste permanece no AVD descartável. Não confundir esse ensaio com instalação do APK ou validação por Wi-Fi.

Após o sistema do emulador Android oficial iniciar, a opção adicional `--virtual-lan` usa a rede virtual do AVD e o [endereço especial de acesso ao PC](https://developer.android.com/studio/run/emulator-networking). O PC precisa da porta 47653 livre no loopback. O ensaio usa o ADB para iniciar o cliente de teste, sem redirecionar as conexões. Na segunda consulta, configura o endereço do próprio emulador como rota indisponível e o PC como alternativa. Na terceira, volta ao caminho normal. Esse ensaio isola a lógica de escolha de rota. A VPN real ainda exige o procedimento T05.

## Ensaios de tela e persistência

O conjunto AndroidUiTest usa JUnit 4 e Robolectric 4.18.1 em Windows x64, com API 30, renderização nativa e três tamanhos em dp. O teste lê uma projeção real do banco de demonstração. Um provedor transitório de teste mantém a chave na memória da JVM. A criptografia dos arquivos, as gravações, a leitura, a fila e os componentes de interface são os mesmos do código Android. O teste não certifica a implementação física do Keystore, sensores nem biometria. O código em mobile/tests não entra nos APKs.

Com JDK 21 e Maven 3.9.16, defina uma pasta de laboratório vazia fora do código. Rode `mvn -B -C -f mobile/tests/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.9.0:copy-dependencies "-DoutputDirectory=CAMINHO_ABSOLUTO_DO_LAB/lib"`. Na raiz do laboratório, disponibilize os JARs [android-all 11](https://repo.maven.apache.org/maven2/org/robolectric/android-all/11-robolectric-6757853/) e [android-all-instrumented 11 i7](https://repo.maven.apache.org/maven2/org/robolectric/android-all-instrumented/11-robolectric-6757853-i7/), mantendo os nomes publicados. O script confere os hashes dos JARs, AARs e classes extraídas. Não edite o inventário para contornar divergências.

Execute `.venv\Scripts\python.exe scripts\check_mobile_ui.py --lab CAMINHO_ABSOLUTO_DO_LAB --android CAMINHO_ANDROID_JAR --zxing CAMINHO_ZXING_JAR`. O ensaio grava somente em sua pasta de laboratório e em diretório temporário. As imagens produzidas ali são renderizações instrumentadas de teste. Não as descreva como fotografias de aparelho.

## Ensaio integrado em um emulador descartável

Use o Android Emulator oficial com AOSP 30, bloqueio de tela sintético já configurado e um perfil novo sem vínculo. A porta 47653 do loopback do PC deve estar livre. Confira os relógios dos dois sistemas. Use apenas um dispositivo virtual criado para esse fim. O teste requer a chave local de desenvolvimento existente e gera um APK separado com o identificador `br.com.jh.bridge.lab31`. Não envie esse APK para distribuição.

1. Repita o comando de compilação Android com `--lab`, sem `--bundle` ou `--initialize`, usando `--out dist\avd-lab`. O único arquivo produzido nessa pasta vazia deve ser `JH-Bridge-AVD-lab.apk`.
2. Confirme o identificador do emulador com `adb devices`. Use apenas o serial do ambiente descartável. Rode `adb -s SERIAL_DO_EMULADOR install dist\avd-lab\JH-Bridge-AVD-lab.apk`.
3. Com a tela do emulador desbloqueada, rode `.venv\Scripts\python.exe scripts\check_connect_avd.py --art SERIAL_DO_EMULADOR --output NOVA_PASTA_DE_CAPTURAS`. Confirme a credencial no próprio Android quando o sistema a pedir. O script não solicita nem guarda o segredo.
4. O teste gera uma empresa fictícia no PC e entrega um QR privado ao leitor ZXing do APK de ensaio. A aprovação automática ocorre somente no servidor de teste restrito a loopback. Ele verifica as duas revisões de um lançamento, fecha o serviço, prepara um CSV sintético pelo provedor privado, reabre a conexão, verifica o recibo único e revoga o vínculo.
5. O resultado esperado inclui cinco telas da demonstração. Consulte as [capturas da execução em Android 11](../docs/connect/RELATORIO_TESTES.md#integração-confirmada-no-emulador). Mesmo nesse ambiente, não registre nem compartilhe códigos temporários. O aplicativo de ensaio só grava telas quando o período pertence a uma empresa de demonstração. Use um novo emulador descartável para repetir o processo completo.

A leitura do QR usa uma imagem entregue pelo laboratório. O arquivo de ensaio entra pelo provedor privado. Os testes de câmera, escolha manual de documento e VPN real continuam descritos no [roteiro de campo](../docs/connect/RELATORIO_TESTES.md).
