"""Testes do validador estrutural EFD sem liberar TXT fiscal."""
from src.sped.gerador_xml_estrutura_efd import diagnosticar_estrutura_efd
from src.sped.gerador_xml_bloco9_memoria import memorizar_bloco_9


def _completo():
    base = [
        "|0000|020|", "|0001|1|", "|0990|3|",
        "|B001|1|", "|B990|2|",
        "|C001|1|", "|C990|2|",
        "|D001|1|", "|D990|2|",
        "|E001|1|", "|E990|2|",
        "|G001|1|", "|G990|2|",
        "|H001|1|", "|H990|2|",
        "|K001|1|", "|K990|2|",
        "|1001|1|", "|1990|2|",
    ]
    return [*base, *memorizar_bloco_9(base)["candidato_bloco_9"]]


def test_blocos_e_contagens_consistentes_nao_liberam_pva():
    analise = diagnosticar_estrutura_efd(_completo())
    assert analise["total_achados"] == 0
    assert analise["estrutura_sem_divergencias_detectadas"] is True
    assert analise["apto_pva"] is False
    assert analise["apto_transmitir"] is False


def test_ausencia_blocos_nao_equivale_a_ind_mov_sem_operacao():
    incompleto = ["|0000|020|", "|0001|1|", "|0990|3|",
                  "|C001|0|", "|C100|1|", "|C990|3|"]
    analise = diagnosticar_estrutura_efd(incompleto)
    assert set(("B", "D", "E", "G", "H", "K", "1", "9")).issubset(
        analise["blocos_ausentes"]
    )
    assert any(item["codigo"] == "BLOCO_AUSENTE" for item in analise["achados"])
    assert analise["apto_pva"] is False


def test_erro_encerramento_e_ordem_detectados():
    registros = _completo()
    registros[4] = "|B990|99|"
    registros[5], registros[7] = registros[7], registros[5]
    analise = diagnosticar_estrutura_efd(registros)
    codigos = {x["codigo"] for x in analise["achados"]}
    assert "TOTALIZADOR_BLOCO_DIVERGENTE" in codigos
    assert "ORDEM_BLOCOS_INVALIDA" in codigos


def test_bloco9_alterado_e_detectado():
    registros = _completo()
    registros[-1] = "|9999|1|"
    analise = diagnosticar_estrutura_efd(registros)
    assert "BLOCO_9_DIVERGENTE" in {x["codigo"] for x in analise["achados"]}


def test_movimento_nao_pode_ser_inferido_apenas_de_xml():
    registros = _completo()
    pos = registros.index("|H001|1|")
    registros[pos] = "|H001|0|"
    analise = diagnosticar_estrutura_efd(registros)
    assert "IND_MOV_DIVERGENTE" in {x["codigo"] for x in analise["achados"]}
    assert analise["apto_transmitir"] is False


def test_bloco_b_vazio_sp_ainda_precisa_abertura_e_encerramento():
    registros = _completo()
    assert "|B001|1|" in registros
    assert "|B990|2|" in registros
    assert diagnosticar_estrutura_efd(registros)["total_achados"] == 0


def test_registro_b470_df_com_movimento_exige_totalizacao_b_corrigida():
    registros = _completo()
    pos = registros.index("|B990|2|")
    registros.insert(pos, "|B470|0|")
    registros[registros.index("|B001|1|")] = "|B001|0|"
    registros[registros.index("|B990|2|")] = "|B990|3|"
    # Regerar apenas memoria de Bloco 9; nunca copiar totais anteriores.
    anteriores = [linha for linha in registros if not linha.startswith("|9")]
    registros = anteriores + memorizar_bloco_9(anteriores)["candidato_bloco_9"]
    assert diagnosticar_estrutura_efd(registros)["total_achados"] == 0
