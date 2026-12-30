# Connect · análise prévia e critérios de recusa

O dono controla Windows e escolhe uma empresa por vínculo. Limites de confiança entre processo local, arquivos recebidos, rede hostil, celular e Git. O PC tem autoridade sobre toda escrita financeira. Não há relay. Perfil JH Universal Production 1.0.0, módulos 01/02/07–11, P1–4, casos 06/10. Segurança, isolamento e clareza de estado precedem animação. A aprovação visual cabe ao proprietário.

| Ameaça | Controle e ensaio exigido | Residual |
|---|---|---|
| Wi-Fi hostil, interceptação, falsa descoberta, downgrade | TLS 1.3, certificado por instalação fixado via QR, validade e assinatura verificadas antes de credenciais, versão exata. Testar pin errado. | QR trocado fisicamente exige conferir o código no PC correto. |
| Foto do QR, dois pedidos, personificação, replay | Convite aleatório descartável de 120 s, aprovação humana local, chave P-256 por telefone, desafio aleatório por sessão, uma operação por sessão. Testar recusa, tempo, repetição, assinatura, interrupção. | Uma foto pode inutilizar um convite. Cancelar e gerar outro. |
| Furto, credencial obsoleta, exposição em logs | DPAPI por usuário, Keystore, bloqueio local, conteúdo autenticado, sem backup Android nem dados em alertas, expiração e revogação no servidor. | Windows já desbloqueado, root, malware e memória do processo ficam fora da garantia. Offline não recebe exclusão remota. |
| Troca de empresa, SQL, privilégios | Escopo persistido localmente, consultas parametrizadas e operações enumeradas. Sem SQL do cliente, administração ou gravação financeira por rede. Testar empresas, remoção e restauração. | Verificar autorização ao restaurar cópias. |
| Arquivos ativos, caminho, expansão, indisponibilidade | Limitar conexões, prazo, tamanho, formatos e fila. Armazenar por identificador, separar leitura e decisão do dono. Testar rejeição e deduplicação. | Parsers são complexos. Sem imunidade a falhas inéditas ou saturação local. |
| Perda de rede, versão ou corrupção | Revisões de conteúdo, base conferida, substituição atômica e recuperação integral, recibo persistido. Ensaiar interrupção, versão e exclusão. | Dados ficam antigos até novo contato. |
| Cadeia de suprimentos, Git e empacotamento | Fontes oficiais, inventário, hashes, inspeção de histórico e artefatos antes de publicar. | Auditorias cobrem apenas achados reconhecidos. Pendência grave impede distribuição. |

Referências de controle [MASVS](https://mas.owasp.org/MASVS/), [Keystore](https://developer.android.com/privacy-and-security/keystore), [DPAPI](https://learn.microsoft.com/en-us/windows/desktop/api/dpapi/nf-dpapi-cryptprotectdata). Não equivale a certificação.
