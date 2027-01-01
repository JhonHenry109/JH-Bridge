# Distribuição do JH Bridge no Windows

Os executáveis Windows desta prévia estão sem assinatura Authenticode. O Windows pode mostrar um alerta de editor desconhecido. Confira a origem e o SHA-256 e respeite os bloqueios do sistema. A assinatura do Android é independente.

## Preparação da Store

1. O titular deve iniciar o [cadastro individual gratuito](https://storedeveloper.microsoft.com/) e concluir a [validação de identidade da Microsoft](https://learn.microsoft.com/en-us/windows/apps/publish/whats-new-individual-developer). Documentos, selfie e credenciais ficam entre o titular e a Microsoft.
2. Reserve o nome do aplicativo no Partner Center. Na identidade do produto, copie os valores exatos de Package/Identity/Name, Package/Identity/Publisher e Publisher display name. Confira o nome exibido antes de gerar o envio.
3. Em Windows x64 com o SDK e o ambiente Python do projeto, gere a pasta portátil. O argumento `--sdk` é a pasta de MakeAppx.exe. Um ensaio sem dados de publicador é possível com `--test`. O arquivo de ensaio usa um nome fictício, é temporário e não deve ser instalado nem enviado à Store.

```powershell
.venv\Scripts\python.exe scripts\build_exe.py
.venv\Scripts\python.exe scripts\build_msix.py --source dist\0.3.1-alpha\JH-Bridge --out dist\teste --sdk "$SdkX64" --test
.venv\Scripts\python.exe scripts\build_msix.py --source dist\0.3.1-alpha\JH-Bridge --out dist\store --sdk "$SdkX64" --name "$IdentityName" --publisher "$Publisher" --display "$PublisherDisplayName" --title "$NomeReservado"
```

O empacotador valida o manifesto e confere o conteúdo extraído em relação à pasta portátil. A versão da Store usa quatro números com o último igual a zero. Para ajustar, use `--version`. A identidade do ensaio nunca é usada no comando de distribuição.

4. Antes da submissão, valide instalação, atualização, preservação da base e do vínculo, permissões de rede privada, leitura de documentos e desinstalação em ambiente de teste. Revise o uso de runFullTrust pelo aplicativo Win32, privacidade, classificação, capturas, descrição e requisitos de certificação.
5. Envie o MSIX com a identidade correta no Partner Center. A [assinatura da Store](https://learn.microsoft.com/pt-br/windows/apps/package-and-deploy/code-signing-options) depende da distribuição do pacote pela Microsoft. Ela não se estende aos executáveis avulsos do GitHub. Esses executáveis precisam de certificado de assinatura confiável próprio para identificar o editor.

Não instale certificados de teste como autoridades confiáveis nos computadores dos usuários. Não distribua chaves privadas. A assinatura não garante ausência de alertas em todos os ambientes.
