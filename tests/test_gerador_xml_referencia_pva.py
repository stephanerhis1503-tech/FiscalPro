"""Regressoes do leitor documental PVA: dados totalmente sinteticos."""
from pathlib import Path
from decimal import Decimal

import pytest

from src.sped.gerador_xml_referencia_pva import (
    formatar_referencia_pva,
    ler_referencia_pva,
)


def _escrever(tmp_path: Path, linhas: list[str]) -> Path:
    caminho = tmp_path / "efd_pva_sintetico.txt"
    caminho.write_text("\r\n".join(linhas) + "\r\n", encoding="utf-8")
    return caminho


def _linha(registro: str, valores: dict[int, str], tamanho: int) -> str:
    campos = [""] * tamanho
    campos[0] = registro
    for pos, valor in valores.items():
        campos[pos] = valor
    return "|" + "|".join(campos) + "|"


def _modelo(tmp_path: Path) -> Path:
    # CNPJ, endereco e participantes sao sinteticos, sem dados de clientes reais.
    cabecalho = _linha("0000", {
        1: "020", 2: "0", 3: "01112026", 4: "30112026",
        5: "EMPRESA TESTE", 6: "00000000000000", 8: "SP",
    }, 15)
    e110 = _linha("E110", {1: "188,50", 5: "26,86", 12: "161,64"}, 15)
    e116 = _linha("E116", {
        1: "000", 2: "161,64", 3: "21122026", 4: "046-2", 9: "112026"
    }, 10)
    e300 = _linha("E300", {1: "MG", 2: "01112026", 3: "30112026"}, 4)
    e310 = _linha("E310", {
        **{i: "0" for i in range(2, 22)},
        1: "0", 3: "15,60", 7: "15,60", 9: "15,60"
    }, 22)
    e316a = _linha("E316", {
        1: "003", 2: "7,80", 3: "02122026", 4: "100102", 9: "112026",
    }, 10)
    e316b = _linha("E316", {
        1: "003", 2: "7,80", 3: "07122026", 4: "100102", 9: "112026",
    }, 10)
    final = _linha("9999", {1: "7"}, 2)
    return _escrever(tmp_path, [cabecalho, e110, e116, e300, e310, e316a, e316b, final])


def test_referencia_pva_conciliacao_e_aviso_sem_mutacao(tmp_path):
    arquivo = _modelo(tmp_path)
    # Ajusta apenas a contagem 9999 do fixture.
    linhas = arquivo.read_text(encoding="utf-8").splitlines()
    linhas[-1] = "|9999|8|"
    arquivo = _escrever(tmp_path, linhas)
    antes = arquivo.read_bytes()
    referencia = ler_referencia_pva(
        arquivo, cnpj_esperado="00000000000000",
        competencia_esperada="11/2026", uf_esperada="SP",
    )
    assert referencia.e110["creditos"] == Decimal("26.86")
    assert len(referencia.ufs["MG"]["e316"]) == 2
    assert referencia.ufs["MG"]["e310"][0]["a_recolher"] == Decimal("15.60")
    assert any("IND_MOV=0" in alerta for alerta in referencia.alertas)
    texto = formatar_referencia_pva(referencia)
    assert "Diferenca R$ 0,00" in texto
    assert arquivo.read_bytes() == antes


def test_referencia_pva_recusa_outro_cnpj_periodo_e_uf(tmp_path):
    arquivo = _modelo(tmp_path)
    with pytest.raises(ValueError, match="outro CNPJ"):
        ler_referencia_pva(arquivo, cnpj_esperado="11111111111111")
    with pytest.raises(ValueError, match="outra competencia"):
        ler_referencia_pva(arquivo, competencia_esperada="12/2026")
    with pytest.raises(ValueError, match="outra UF"):
        ler_referencia_pva(arquivo, uf_esperada="MG")


def test_referencia_pva_recusa_arquivo_invalido(tmp_path):
    arquivo = _escrever(tmp_path, ["nao e EFD"])
    with pytest.raises(ValueError, match="0000"):
        ler_referencia_pva(arquivo)
