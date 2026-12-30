# JH Bridge Mobile

Prévia Android nativa. O programa distribuível usa br.com.jh.bridge, versionCode 3001, versionName 0.3.0-alpha, minSdk 30 e targetSdk 36. A variante de desenvolvimento é br.com.jh.bridge.dev, tem chave independente e permite depuração. Não use dados pessoais na variante de teste.

## Compilar

Use o ambiente Python do Bridge no Windows x64, JDK 21 no PATH, [SDK Android oficial](https://developer.android.com/studio#command-tools) com platform 36 e Build Tools 36.0.0. Obtenha [ZXing Core 3.5.4](https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.4/) e, para AAB, [bundletool 1.18.3](https://github.com/google/bundletool/releases/tag/1.18.3). A montagem confere o SHA-256 dos JARs. Não há Gradle, repositório de serviços móveis ou coleta de dados.

```powershell
.venv\Scripts\python.exe mobile\build.py --tools "$env:ANDROID_HOME\build-tools\36.0.0" --android "$env:ANDROID_HOME\platforms\android-36\android.jar" --zxing core-3.5.4.jar --bundle bundletool-all-1.18.3.jar --out dist\android
```

O primeiro provisionamento de uma **nova identidade** requer a opção adicional `--initialize`. Não use para substituir uma identidade que já assinou pacotes. A chave de cada variante, com senha aleatória, é armazenada sob DPAPI por usuário em %LOCALAPPDATA%\JHBridgeSigning. O arquivo temporário PKCS#12 tem senha aleatória indisponível na linha de comando. Nunca envie esse diretório ao Git ou para a pasta de artefatos. Acesso ao perfil Windows desbloqueado pode permitir uso indevido. Guarde uma cópia recuperável do perfil e estabeleça custódia externa protegida do titular antes de distribuir. Uma cópia isolada do arquivo DPAPI não garante recuperação em outro PC.

O fluxo executa javac, D8, AAPT2, zipalign e [apksigner verify](https://developer.android.com/tools/apksigner). O pacote AAB utiliza recursos protobuf, assinatura JAR e validação do bundletool. A validação local não é homologação pelo Google. A versão pública tem depuração e backup desligados. A perspectiva de iOS exigiria outra interface e implementação do cofre.

Para repetir a verificação JVM, coloque java e javac do JDK no PATH e execute `.venv\Scripts\python.exe scripts\check_connect_java.py core-3.5.4.jar json-20250517.jar`. [org.json 20250517](https://repo.maven.apache.org/maven2/org/json/json/20250517/) é usado somente no ensaio em computador. O Android já oferece org.json. O teste usa um QR sintético em memória e a pilha TLS real, com destino de teste em loopback. Não substitui câmera, autenticação nem execução do aplicativo em telefone.

Para o teste em ART, inicie um emulador descartável, acrescente `--art SERIAL_DO_EMULADOR --android CAMINHO_ANDROID_JAR --d8 CAMINHO_D8_JAR` ao comando de interoperação. O cliente de ensaio é compilado para DEX e executado em ART. Um redirecionamento ADB temporário conecta o emulador ao loopback do PC. O teste usa a luminância do QR real, sem fotografá-lo. A chave de teste é efêmera. O JAR de teste permanece no AVD descartável. Não confundir esse ensaio com instalação do APK ou validação por Wi-Fi.
