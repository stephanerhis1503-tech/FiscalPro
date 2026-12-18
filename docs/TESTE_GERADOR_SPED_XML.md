# TESTE DO GERADOR SPED XML (ISOLADO)

Este teste roda **sem instalar ou atualizar o FiscalPro** e **sem abrir o banco principal**.
Nao gera TXT de EFD para transmissao; apenas previa JSON e bloqueios de conferencia.

## Pelo GitHub Desktop (Windows)

1. Abra o repositorio **FiscalPro** no GitHub Desktop.
2. Clique em **Fetch origin** e, se necessario, **Pull origin**.
3. Em **Current branch**, selecione **feature/gerador-sped-xml-etapa1**. Caso ainda nao apareca, procure em **Branches** e atualize o origin. **Nao faça merge**.
4. Clique em **Repository > Show in Explorer**.
5. Na pasta do repositorio, dê duplo clique em **TESTAR_GERADOR_SPED_XML.bat**.
6. Na janela que abrir, clique em **Importar cadastro EFD** e selecione o JSON privado da Rota Sportiva (perfil B e IND_ATIV 1). Nao adicione o JSON ao Git.
7. Clique em **Adicionar XML/ZIP** duas vezes, ou selecione de uma vez os arquivos ZIP da NF-e e do CT-e.
8. Clique em **Gerar previa / conferir XMLs** e verifique os documentos, CFOPs, total dos CT-e e as pendencias.
9. Para a transferencia NF-e 329, selecione a linha e use **Confirmar data de entrada**: 09/11/2026. O saldo credor anterior e o credito da transferencia foram informados como zero; confirme-os nos botoes quando necessario.
10. Clique em **Exportar previa JSON** e confira o relatorio. O botao TXT permanece desativado.

## Se o arquivo .bat nao abrir

- Tenha **Python 3** instalado. No GitHub Desktop, use **Repository > Open in Terminal** e execute:
  `python tools/abrir_gerador_sped_xml_teste.py --smoke`
- Para abrir a tela:
  `python tools/abrir_gerador_sped_xml_teste.py`
- Se houver erro, compartilhe uma captura da tela. A verificacao automatizada no GitHub testa importacao e logica, mas nao substitui o teste visual no Windows.

**IMPORTANTE:** Codigo experimental da PR #29. Nao instalar por cima do FiscalPro principal, nao enviar JSON com CPF/dados de contato ao repositorio, nao transmitir nenhum resultado no PVA.
