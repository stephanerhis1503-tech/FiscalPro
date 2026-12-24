# FiscalPro — ponto de continuidade do Gerador SPED via XMLs
Atualizado: 18/12/2026. Arquivo de acompanhamento; nao substitui evidencia fiscal.

## Objetivo principal da usuaria
Terminar rapidamente o gerador de EFD ICMS/IPI via XMLs da filial Rota Sportiva SP. Eliminar a necessidade de preencher campos e dezenas de planilhas manualmente; preferir TXT **somente para diagnostico no PVA**, sem assinar/transmitir, e separar pendencias documentais para fechamento posterior.

## Repositorio/branch
- GitHub: stephanerhis1503-tech/FiscalPro
- Branch de desenvolvimento: `feature/gerador-sped-xml-etapa1`
- Estabelecimento: Rota Sportiva, CNPJ 68.119.724/0002-73, UF SP
- Competencia: 12/2026, MES INCOMPLETO ao dia 18/12.
- Nao remover modulos aprovados nem sobrescrever dados do usuario. Nao presumir credito, CST, saldo, guia, zeros sem evidencia.

## Estado atual observado no chat
- Previas XML montadas: 1.925 linhas fiscais 0/C/D/E, 1.973 estruturais candidatas, 55 ocorrencias tecnicas (nao sao erros confirmados no PVA).
- Correcoes documentadas C/D: **1.284 declaradas / 1.284 aplicadas / zero bloqueadas**.
- Ultimo relatorio do PVA visto em conversa anterior: **39 erros** (20 campos de 5 D190 CT-e sem credito, 18 E310/E316, 1 E110/E116). Isso NAO equivale a validacao do TXT mais recente; o TXT corrigido do PVA ainda nao havia sido carregado na sessao atual.
- Gerador ja tem botao `3. Gerar TXT de teste` que exporta estrutura para diagnostico PVA, com alerta para NAO assinar/transmitir. A interface mostra `2. Conferir TXT corrigido no PVA` e `Conferir fechamento`.
- Ponto de atencao D190: 5 CT-e classificados sem credito com CST_ICMS, VL_BC_ICMS, VL_ICMS, VL_RED_BC sem conclusao fiscal. Nao copiar CST do XML sem validar; nao apropriar credito automaticamente.
- E110/E116: ultimo PVA indicou debitos R$ 3.700,07, creditos R$ 698,27, imposto R$ 3.001,80 sem obrigacao E116 coerente. Credito pode incluir CT-e de NF-e cancelada; revisar antes de consolidar.

## DIFAL/FCP dezembro
- XMLs: DIFAL R$ 1.436,63 e FCP R$ 0,70 = R$ 1.437,33, *somas documentais, nao apuracao*.
- 83 GNREs conciliadas e aprovadas por lote no E316 em memoria, R$ 958,74, 16 UFs, sem comprovacao de pagamento.
- Diferenca indicativa XML x E316: R$ 478,59; 43 NF-e sem guia vinculada no lote e 13 GNREs adicionais em revisao (que nao devem ser duplicadas/importadas automaticamente).
- E310 ainda nao revisado para **18 UFs**, mesmo nas 7 UFs com igualdade documental (AL, AM, DF, GO, MA, PA, PE).
- 11 UFs com diferencas documentais: BA 74,25; CE 33,80; ES 79,40; MG 58,26; MS 26,00; MT 7,70; PB 16,90; PR 21,00; RJ 137,28; RS 17,00; SC 7,00. ES e PB sem E316 no lote. Nunca tratar diferenca como imposto automaticamente.
- Fluxo implementado na branch: importar GNRE Excel para conciliacao, `Importar E316 revisado (lote)`, `Conferir E310 x E316 por UF`, `Importar E310 assistido (lote)`, com validacoes que bloqueiam valores nao comprovados. Testes adicionados no GitHub, sem afirmar sucesso do CI caso nao verificado.
- Ultimo commit conhecido dessa serie: `3d8cd788` (testes E310 em lote).

## SPED Fiscal novembro da MESMA filial recebido e lido
- Arquivo enviado na conversa: `SpedEFD-68119724000273-162094570117-Remessa de arquivo original-nov.2026(2).txt`.
- Identificacao 0000: CNPJ 68119724000273, periodo 01/11/2026–30/11/2026, IE 162094570117, SP, perfil B.
- E300/E310 de novembro: MG 15,60; MS 13,00; RJ 10,40; RS 6,50. Em todos os quatro E310, saldos credores a transportar zerados. Isso documenta apenas as quatro UFs que aparecem no TXT; NAO comprova saldo zero nas 14 UFs sem E300/E310.
- Novembro total DIFAL dessas UFs: R$ 45,50. E316 de novembro soma R$ 45,50, COD_OR 003, COD_REC 100102; NAO copiar codigos automaticamente para dezembro.
- E110 de novembro sem saldo credor a transportar (0,00); isso nao confirma toda a apuracao de dezembro.
- Confirmar se SPED novembro e ultimo arquivo entregue, sem retificacao posterior, antes de usar como evidencia definitiva.

## Decisao de produto
- Usuaria esta frustrada com a quantidade de etapas, planilhas e chats longos; **nao solicitar que preencha os 20 campos E310 por UF** sem necessidade.
- Priorizar um caminho simples, reaproveitando o que ja foi validado, com TXT de diagnostico PVA e relatorio curto de excecoes. O fechamento fiscal definitivo e separado e precisa de documentacao.
- A cada nova conversa, ler ESTE ARQUIVO no GitHub, conferir o estado real da branch e continuar do ultimo passo; nao exigir recapitulacao de meses.
- Antes de novos commits, validar os testes e preservar 1.284 correcoes C/D e cadastros/dados existentes. O arquivo e um ponto de controle, nao prova que arquivos locais ou sessao UI estao persistidos.

## Validacao 18/12/2026 - arquivo TXT realmente enviado
- Arquivo da usuaria: `TESTE_PVA_NAO_TRANSMITIR_68119724000273_12-2026  4.txt` (1973 linhas, terminacoes CRLF).
- Conferencia do TXT feita diretamente no arquivo enviado, nao inferida da previa:
  - `C100=579`, `C101=125`, `C190=566`, `D100=219`, `D190=219`.
  - `E100=1`, `E110=1`, `E116=0`, `E300=0`, `E310=0`, `E316=0`.
  - `E110` atual: `|E110|3700,07||0,00|0,00|||0,00|0,00|0,00||||||` (DEBITOS 3.700,07, creditos/recolher ainda nao documentados). O valor antigo 3.001,80 do PDF do PVA NAO esta no TXT.
  - 5 `D190` seguem com quatro campos vazios cada (CST_ICMS, VL_BC_ICMS, VL_ICMS, VL_RED_BC), nas linhas TXT 1718, 1766, 1768, 1836, 1910, CT-e frete VL_OPR R$ 26,05, CFOP 1353/2353. Os 20 erros D190 do PDF coincidem com estas linhas do TXT.
- Relatorio PVA de **18/12/2026 as 08:53** tinha 39 erros: 18 E310/E316, 20 D190, 1 E110/E116. O PDF diz `Estado da escrituracao sem vinculo com arquivo`; apresentava E310 e E110 total credito 698,27 / recolher 3001,80 que nao existem no TXT de teste enviado posteriormente. Portanto PDF **nao valida esse TXT exatamente como exportado**; PVA possivelmente manteve/gerou apuracao de sessao anterior. Nao tentar corrigir os 18 E310 deste PDF no novo TXT sem revalidacao.
- PASSO SEGUINTE: importar o arquivo de teste especifico numa escrituracao de teste do PVA, sem sobrescrever outra escrituracao sem backup; executar NOVA validacao e exportar relatorio com horario posterior a importacao. Comparar somente erros realmente gerados pelo arquivo atual.
- Nao reimportar GNRE nem E316; E316 documentados em memoria nao saem no TXT de teste enquanto E310 nao for revisado, o que e intencional. Nao preencher automaticamente valores para eliminar erros.
- Foi feita alteracao na UI em commit `30831ebc`: fluxo de quatro botoes e ferramentas avancadas por abas. A usuaria confirmou a tela nova e gerou TXT pelo fluxo rapido.


## PVA 18/12/2026 09:14 - arquivo de TESTE corretamente revalidado
- Nova validacao de 6 paginas traz **30 erros**, e nao os 39 da sessao anterior:
  20 x campos D190 de cinco CT-e SEM_CREDITO (CST, base, ICMS e reducao vazios);
  1 x ausencia E300 para 18 UFs de DIFAL com C101;
  9 x E110 (8 campos obrigatorios nao informados, mais credito esperado 698,27).
- A soma R$698,27 vem de R$665,87 em D190 preenchidos de CT-e e R$32,40 em C190 entradas CFOP 2202. **E uma igualdade exigida pelo PVA, nao prova de direito a credito**, precisa reconciliação antes de confirmar E110.
- O TXT atual tem E300/E310/E316 ausentes porque apuracao DIFAL da memoria nao foi revisada; NAO produzir E310 ficticio ou inferir COD_REC / pagamento.
- Previas JSON de dezembro fornecidas na conversa (montadas): 219 CT-e, 214 CREDITO_A_CONFERIR e **5 SEM_CREDITO**. NF-e 579.
- Os cinco CT-e SEM_CREDITO: 71840774 (DIFAL CFOP2353, ICMS XML 3,13), 97172203 (1353, 5,73), 161631374 (1353, 3,13), 97589343 (2353, 3,13), 71979707 (2353, 3,13). Destaque somado R$18,25, **sem direito a credito segundo classificacao ja documentada**, mas precisa verificar enquadramento fiscal do tomador para preencher D190.
- Desenvolvido fluxo assistido `Revisar 5 CT-e sem credito (lote)` em Ferramentas avancadas > CT-e e C/D; altera exclusivamente campos D190 (CST090 sob confirmacao fiscal, base zero, ICMS zero, reducao zero) e D100 (base/ICMS zero) na copia documental, apos questionamento e referencia, sem mexer na memoria XML ou no E110, e resguarda as 1.284 correcoes C/D. **NAO afirmar que CST 090 e sempre valido: requer confirmacao fiscal.** Em caso de regime/operacao diferente, corrigir individualmente.
- Codigos: `src/sped/gerador_xml_d190_sem_credito_lote.py` (commits 92001d9 e 7112181), UI `src/ui/janela_gerador_sped_xml.py` (19e577b), testes `tests/test_gerador_sped_xml_d190_sem_credito_lote.py` (ac3b6b4). Testes CI ainda nao confirmados.
- Prioridade: primeiro corrigir somente D190 com revisao fiscal, revalidar PVA, depois E110 e DIFAL (nao repetir dezenas de planilhas).


## PVA em 18/12/2026 as 09h30 (PDF novo) — 19 erros restantes
- PDF oficial da sessao PVA mostra **19 erros**: **0 em D190** (antes 20; correcao dos 5 CT-e sem credito saiu do relatorio), **1 E110/E116** e **18 E310/E316**. D190 sem erros no relatorio NAO comprova direito a credito nem validacao fiscal dos CSTs.
- E110 exibido no PVA: debitos R$3.700,07, creditos R$698,27, recolher R$3.001,80, DEB_ESP R$0. E116 nao soma com esse valor. Campos agora aparecem todos no PVA; confirmar origem/legitimidade dos R$698,27 antes de reconhecer imposto R$3.001,80 ou criar E116. Vencimento e COD_REC exigem evidencia.
- PVA passou a conter E310 para 18 UFs com somas por UF aparentemente originadas dos XMLs; cada E310 falha por **somatorio E316**. O PVA nomeia o estado de escrituracao "sem vinculo com arquivo", por isso o PDF sozinho NAO prova que esses E310 vieram do TXT mais recente.
- Na memoria FiscalPro ja foram conciliados 83 E316 (R$958,74), documentados em 16 UFs, enquanto XMLs 12/2026 somam R$1437,33 (DIFAL R$1436,63 + FCP R$0,70); diferenca R$478,59 em 11 UFs. Mesmo as 7 UFs com igualdade na memoria falham no PVA, sugerindo que E316 aprovado em memoria **nao consta como filhos nos E310 do PVA**. Nao duplicar nem gerar E316 ficticio; E310 exige revisao fiscal de saldos/creditos/ajustes. 43 NF-e ainda sem guia, 13 GNREs em revisao.
- **Nao pedir novamente para conferir D190 ou gerar planilhas em lote**. Priorizar E110/E116 e conferencia E310/E316 com registros efetivos no TXT/PVA, preservando todas as 1284 correcoes C/D. Sem assinar/transmitir: periodo parcial em 18/12/2026.


## TXT nº 5 recebido 18/12/2026 ~09h38: verificacao DIRETA (soma efetiva)
- Arquivo: TESTE_PVA_NAO_TRANSMITIR_68119724000273_12-2026  5.txt, exatamente 1973 linhas SPED, 201238 bytes, ISO-8859-1 e CRLF.
- Contagem registros: C100 579, C101 125, C190 566, D100 219, D190 219, E110 1, E116 0, E300 0, E310 0, E316 0.
- Cinco D190 com CST 090; NENHUM D190 com CST, VL_BC_ICMS, VL_ICMS ou VL_RED_BC vazio. PVA 09h30 ja tinha confirmado zero erros D190. NAO repetir esta correção.
- Linha 1926 E110 exatamente `|E110|3700,07||0,00|0,00|||0,00|0,00|0,00||||||`; nao contem creditos R$698,27 nem recolher R$3001,80, que constam no estado do PVA. Cuidado: relatorio PDF PVA indicou `Estado da escrituracao sem vinculo com arquivo`; portanto estado interno do PVA modifica/completa a apuracao e nao deve ser confundido com TXT exportado.
- XMLs 12/2026 possuem C101 e 83 E316 foram documentados na MEMORIA da sessao (R$958,74), mas o TXT exportado tem zero E316 porque E310 das 18 UFs nao foram revisados. Nao reimportar GNRE, nao fabricar E310, E116, saldo ou vencimento sem evidencia. Falta R$478,59 em conciliacao documental, incluindo 43 NF-e sem guia no lote.
- Implementado diagnostico somente leitura `diagnosticar_apuracoes_omitidas_txt` em `src/sped/gerador_xml_exportacao_integral.py` commit b3be92c; checklist `*_PENDENCIAS.txt` gerado com TXT passa a informar contagens C101/E300/E310/E316, quantos E316 documentados ficaram fora do TXT, campos vazios do E110 e E116 sem exportacao. Sem alterar dados tributarios.
- Testes adicionados em `tests/test_gerador_sped_xml_diagnostico_apuracoes_omitidas.py` commit ce6f18f; workflow CI estava `queued` na consulta. Verificar CI antes de instalar. Objetivo de desenvolvimento: automatizar consolidacao documental de apuracao SEM presumir tributos, preservar correcoes C/D.


## 21/12/2026 — causa de R$ 3,13 no E110 IDENTIFICADA (sem apropriacao)
- Resultado real da usuaria em `Investigar R$ 3,13 CT-e/E110`: NF-e entradas C190 R$32,40 (CFOP 2202); D190 CT-e escriturado R$665,87; credito potencial condicionado CT-e R$662,74; diferenca **R$3,13**.
- A diferenca decorre especificamente do CT-e **159859485**, chave **35261203007331007901570011598594851570858520**, ICMS destacado/documentado no D190 **R$3,13**, status de triagem **REVISAR_NFE_CANCELADA**. O CT-e referenciou uma NF-e cancelada, mas o transporte nao foi confirmado ou negado neste resultado. Nao excluir nem zerar este CT-e automaticamente.
- PVA soma 32,40 + 665,87 = 698,27. Excluindo apenas 3,13 do potencial, soma indicativa = 695,14. **Nenhum montante esta homologado como credito fiscal E110**, inclusive os R$32,40 de CFOP 2202.
- Conferencia anterior havia informado 1.314 correcoes C/D aplicadas, zero bloqueadas. Preservar integralmente.
- Fonte oficial: SEFAZ-SP RC32506/2025 (2026-06-22): credito de frete ao tomador que contrata e paga, sujeito a vedações e comprovacao; SEFAZ-SP RC26585/2022: CT-e de transporte efetivamente realizado nao deve ser cancelado apenas por erro/cancelamento da NF-e. Verificar eventos do CT-e, efetiva prestacao, cobrança/estorno frete, tomador e notas vinculadas antes de tomar decisao sobre D190 ou E110.
- Proxima acao: confrontar CT-e 159859485 com cancelamento NF-e, efetiva prestacao/cobranca do frete e eventuais eventos cancelamento/substituicao do CT-e. Se sem direito a credito comprovado, revisar o D190 desse UNICO CT-e e os campos relacionados, respeitando correcao C/D previamente documentada (nao sobrepor silenciosamente). Se credito sustentado, manter D190 e reconhecer no E110 apenas com comprovantes. Ambos exigem validacao fiscal.
- Nao repetir GNREx83 nem a triagem de D190 dos outros 5; nao gerar E116/E310/E316 de forma ficticia.
