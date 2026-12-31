# Desempenho medido no Windows

Máquina de desenvolvimento Windows x64, i5 de quatro núcleos, cerca de 16 GiB de RAM. Testes sintéticos em processo Python 3.12 concorrendo com emulação por software. Uma amostra por tamanho. Medidas não são percentis de produção. Metas de laboratório desta prévia: até 2 s para 10 mil registros, projeção com menos de 100 KiB, nenhuma execução contínua do Connect desativado.

| Registros | Integral ms | Incremental ms | CPU integral ms | Dados integrais B | Delta B | Pico de memória MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 16 | 13 | 16 | 23.203 | 10.780 | 36,1 |
| 1.000 | 121 | 149 | 78 | 23.521 | 10.895 | 38,2 |
| 10.000 | 1.305 | 1.207 | 1.094 | 23.851 | 11.014 | 57,0 |
| 100.000 | 21.714 | 20.079 | 15.047 | 24.168 | 11.132 | 226,9 |

Amostras de vendas distribuídas em 28 dias, alterando um centavo da última venda. O tempo cobre seleção, projeção, cálculo, serialização e revisão antes da transmissão. Bytes de JSON sem sobrecarga TLS. Pico cumulativo do processo do ensaio. A consulta exibe só 100 movimentos e pagina em 12 no telefone, mas a análise do PC ainda percorre o histórico. Com 100 mil a atualização é demorada e pode atingir o timeout em hardware mais lento. Próximo passo: reutilizar projeções quando nenhuma tabela de origem mudou, com invalidação por transação e mudança de data.

O ZIP extraído exibiu a janela em aproximadamente 4,66 s e o EXE independente em 16,34 s. Picos observados na detecção de janela de 93,36 e 92,69 MiB. Ambos conservaram as 126 linhas e a integridade SQLite após abertura e fechamento. Não foi medida prontidão após a primeira interação. A variante portátil é a preferida para validação. Autonomia, fluidez e consumo de rede em uso real ainda exigem instrumentação em aparelho.

## Android no emulador

A abertura a frio da distribuição 3002 no AOSP 30 registrou 2.489 ms no relógio virtual e 2.546 ms de espera segundo o gerenciador de atividades. Uma consulta a `dumpsys meminfo` registrou 21.376 KiB de PSS e 134.152 KiB de RSS. O AVD x86_64 usou um núcleo, 1.536 MiB e tradução por software. Não extrapolar essas medições para telefones.

Na variante instrumentada com três meses e movimentos, os arquivos do cofre mediram 12.697 bytes para os dados, 204 para o vínculo e 60 para a chave de sessão protegida. O segundo processo recuperou o mesmo horário e os mesmos valores sem o serviço do computador. Os tamanhos não incluem a instalação nem o próprio armazenamento de chaves do Android.
