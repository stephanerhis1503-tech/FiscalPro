"""Cancelamento documentado: XML, retomada, auditoria e TXT usam a mesma evidencia."""
from copy import deepcopy
import json

from src.sped.gerador_xml_auditoria_cde import auditar_registros_cde
from src.sped.gerador_xml_autosessao import salvar_progresso, recuperar_progresso
from src.sped.gerador_xml_cancelamento_cte import registrar_cancelamento_cte
from src.sped.gerador_xml_conciliacao_creditos_e110 import auditar_origens_credito_e110
from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde
from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
from src.sped.gerador_xml_montagem_integrada import diagnosticar_montagem_integrada
from src.sped.gerador_xml_previa import montar_previa_sped_xml
from src.sped.gerador_xml_sessao import carregar_estado_teste
from src.sped.gerador_xml_txt_rascunho import (
    _dados, diagnosticar_campos_txt_rascunho, montar_rascunho_txt,
)
from tests.test_gerador_sped_xml_cancelamento_cte_documentado import (
    CNPJ, CHAVE, NFE, REFERENCIA, _correcoes, _previa, _registrar,
)


def _fonte(tmp_path):
    # Todos os identificadores e valores desta fixture sao ficticios.
    xml = f"""<cteProc><CTe><infCte Id="CTe{CHAVE}">
      <ide><mod>57</mod><serie>1</serie><nCT>1</nCT>
      <dhEmi>2026-12-15T10:00:00-03:00</dhEmi><tpCTe>0</tpCTe>
      <CFOP>5353</CFOP><UFIni>SP</UFIni><UFFim>SP</UFFim>
      <cMunIni>3550308</cMunIni><cMunFim>3509502</cMunFim>
      <toma3><toma>0</toma></toma3></ide>
      <emit><CNPJ>00000000000001</CNPJ><xNome>TRANSPORTADOR FICTICIO</xNome>
      <enderEmit><UF>SP</UF></enderEmit></emit>
      <rem><CNPJ>{CNPJ}</CNPJ><enderReme><UF>SP</UF></enderReme></rem>
      <dest><CPF>00000000000</CPF><enderDest><UF>SP</UF></enderDest></dest>
      <vPrest><vTPrest>10.00</vTPrest><vRec>10.00</vRec></vPrest>
      <imp><ICMS><ICMS00><CST>00</CST><vBC>10.00</vBC>
      <pICMS>12.00</pICMS><vICMS>1.20</vICMS></ICMS00></ICMS></imp>
      <infCTeNorm><infDoc><infNFe><chave>{NFE}</chave></infNFe></infDoc></infCTeNorm>
      </infCte></CTe><protCTe><infProt><chCTe>{CHAVE}</chCTe>
      <cStat>100</cStat></infProt></protCTe></cteProc>"""
    caminho = tmp_path / "cte_original.xml"
    caminho.write_text(xml, encoding="utf-8")
    return caminho


def _preparar(tmp_path):
    caminho = _fonte(tmp_path)
    inicial = montar_previa_sped_xml([caminho], CNPJ, "12/2026", "SP")
    correcoes = _correcoes(_dados(inicial))
    declaracao = registrar_cancelamento_cte(
        inicial, chave=CHAVE, data_cancelamento="15/12/2026 10:05:00",
        referencia=REFERENCIA, documentacao_validada=True,
    )
    atual = montar_previa_sped_xml(
        [caminho], CNPJ, "12/2026", "SP",
        cancelamentos_cte_documentados=declaracao,
    )
    atual.correcoes_cde_documentadas = correcoes
    return caminho, inicial, atual


def test_previa_preserva_xml_e_origem_e_marca_somente_triagem(tmp_path):
    caminho, inicial, atual = _preparar(tmp_path)
    original = caminho.read_bytes()
    assert atual.transportes_d100 == inicial.transportes_d100
    assert atual.transportes_d100[0].d100["COD_SIT"] == "00"
    triagem = atual.triagem_creditos_cte[0]
    assert triagem["situacao"] == "CANCELADO_DOCUMENTADO"
    assert triagem["credito_potencial"] is None
    assert atual.resumo_creditos_cte["credito_potencial_condicionado"] == "0.00"
    assert atual.resumo_creditos_cte["icms_destacado_xml"] == "1.20"
    assert _dados(atual)["cancelamentos_cte_documentados"] == atual.cancelamentos_cte_documentados
    assert not any(
        p.chave == CHAVE and p.codigo in {
            "CTE_SEM_DATA", "CTE_CREDITO_NAO_CLASSIFICADO", "CTE_CREDITO_EM_ANALISE",
        }
        for p in diagnosticar_pre_fechamento(atual).pendencias
    )
    assert caminho.read_bytes() == original


def test_serializador_sem_valores_filhos_ou_falsos_campos_obrigatorios(tmp_path):
    _, inicial, atual = _preparar(tmp_path)
    copia, diagnostico = aplicar_correcoes_cde(_dados(atual), atual.correcoes_cde_documentadas)
    assert diagnostico["quantidade_aplicadas"] == 6
    assert diagnostico["quantidade_bloqueadas"] == 0
    texto = montar_rascunho_txt(copia)
    linha = next(x for x in texto.splitlines() if x.startswith("|D100|"))
    partes = linha.split("|")
    assert partes[4] == ""  # COD_PART deve estar vazio no cancelado.
    assert partes[5:11] == ["57", "02", "1", "", "1", CHAVE]
    assert all(x == "" for x in partes[11:-1])
    assert "|D190|" not in texto
    assert "|D990|3|" in texto
    campos = diagnosticar_campos_txt_rascunho(copia)
    assert not any(x.startswith(("D100.", "D190.")) for x in campos["campos_a_conferir"])
    auditoria = auditar_registros_cde(copia)
    assert not any(x["registro"] in {"D100", "D190", "D100/D190"} for x in auditoria["achados"])
    antes_e110 = next(x for x in montar_rascunho_txt(inicial).splitlines() if x.startswith("|E110|"))
    depois_e110 = next(x for x in texto.splitlines() if x.startswith("|E110|"))
    assert depois_e110 == antes_e110
    # O caminho que aplica C/D antes de chamar o serializador tambem funciona.
    montagem = diagnosticar_montagem_integrada(atual)
    linhas = montagem["_registros_candidatos_internos"]
    if linhas:
        assert not any(x.startswith("|D190|") for x in linhas)


def test_auditoria_detecta_filho_e_valor_indevidos_em_cancelado(tmp_path):
    _, _, atual = _preparar(tmp_path)
    copia, _ = aplicar_correcoes_cde(_dados(atual), atual.correcoes_cde_documentadas)
    copia["transportes_d100"][0]["d100"]["VL_ICMS"] = "1.20"
    copia["transportes_d100"][0]["d190"] = [{"VL_ICMS": "1.20"}]
    codigos = {x["codigo"] for x in auditar_registros_cde(copia)["achados"]}
    assert "CANCELADO_COM_CAMPO_INFORMADO" in codigos
    assert "CANCELADO_COM_FILHOS" in codigos


def test_previa_json_e_retomada_preservam_correcoes_e_cancelamento(tmp_path):
    caminho, _, atual = _preparar(tmp_path)
    salvo = atual.salvar_json(tmp_path / "previa.json")
    estado = carregar_estado_teste(salvo)
    assert estado.cancelamentos_cte_documentados == atual.cancelamentos_cte_documentados
    assert estado.correcoes_cde_documentadas == atual.correcoes_cde_documentadas
    retomada = montar_previa_sped_xml(
        [caminho], estado.cnpj, estado.competencia, estado.uf,
        cancelamentos_cte_documentados=estado.cancelamentos_cte_documentados,
    )
    retomada.correcoes_cde_documentadas = estado.correcoes_cde_documentadas
    r = auditar_origens_credito_e110(retomada)
    assert r["cte_cancelados"] == 1
    assert r["icms_d190_escriturado"] == "0.00"
    assert r["diferenca_d190_menos_potencial"] == "0.00"
    assert r["correcoes_aplicadas"] == 6


def test_backup_reabre_cancelamento_e_sessao_antiga_permanece_compativel(tmp_path):
    caminho, _, atual = _preparar(tmp_path)
    declaracoes = {
        "cnpj": CNPJ, "competencia": "12/2026", "uf": "SP",
        "correcoes_cde_documentadas": atual.correcoes_cde_documentadas,
        "cancelamentos_cte_documentados": atual.cancelamentos_cte_documentados,
    }
    arquivo = salvar_progresso(declaracoes, [str(caminho)], base=tmp_path / "backup")
    payload = json.loads(arquivo.read_text())
    estado = carregar_estado_teste(arquivo)
    assert estado.cancelamentos_cte_documentados["itens"][0]["chave"] == CHAVE
    assert payload["correcoes_cde_documentadas"] == atual.correcoes_cde_documentadas
    payload.pop("cancelamentos_cte_documentados")
    antigo = tmp_path / "sessao_antiga.json"
    antigo.write_text(json.dumps(payload), encoding="utf-8")
    assert carregar_estado_teste(antigo).cancelamentos_cte_documentados["itens"] == []


def test_reconciliacao_cancelamento_sem_apropriacao_presumida():
    # Valores inteiramente ficticios para testar a conciliacao aritmetica.
    p = _previa()
    for i, doc in enumerate(p["transportes_d100"]):
        valor = "1.20" if i == 0 else "50.00"
        doc["icms_destacado_xml"] = valor
        doc["d100"]["VL_ICMS"] = valor
        doc["d190"][0]["VL_ICMS"] = valor
    p["documentos"] = [{
        "chave": NFE, "c100": {"IND_OPER": "0", "COD_SIT": "00", "NUM_DOC": "999"},
        "c190": [{"CFOP": "2202", "VL_ICMS": "5.00"}],
    }]
    p["triagem_creditos_cte"] = [
        {"chave": CHAVE, "situacao": "REVISAR_NFE_CANCELADA", "credito_potencial": None},
        {"chave": p["transportes_d100"][1]["chave"], "situacao": "POTENCIAL_CONDICIONADO", "credito_potencial": "50.00"},
    ]
    antes = auditar_origens_credito_e110(p)
    assert antes["icms_d190_escriturado"] == "51.20"
    p["cancelamentos_cte_documentados"] = _registrar(p)
    original = deepcopy(p)
    depois = auditar_origens_credito_e110(p)
    assert depois["icms_d190_escriturado"] == "50.00"
    assert depois["diferenca_d190_menos_potencial"] == "0.00"
    assert depois["total_aritmetico_c190_mais_d190"] == "55.00"
    assert depois["credito_apropriado_e110"] is None
    assert depois["cte_cancelados"] == 1
    assert not depois["d190_nao_potenciais_com_icms"]
    assert p == original
