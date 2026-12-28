"""Leitura segura e sem mutacoes de TXT exportado do PVA para conferencia EFD.

A exportacao do PVA e referencia documental, nao homologacao fiscal nem
permissao para inserir creditos, zerar campos ou transmitir a EFD.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from src.sped.gerador_xml_e300_e310_e316 import CAMPOS_E310, CAMPOS_E316
from src.sped.gerador_xml_e111_e116 import CAMPOS_E116
from src.sped.gerador_xml_bloco_e import CAMPOS_E110_SAIDA
from src.sped.gerador_xml_txt_rascunho import _D190, _D100


ZERO = Decimal("0.00")
MAX_BYTES = 25 * 1024 * 1024


@dataclass
class ReferenciaPVA:
    cnpj: str
    competencia: str
    uf: str
    total_linhas: int
    contagem: dict[str, int]
    e110: dict[str, Decimal] | None = None
    e110_campos: dict[str, str] = field(default_factory=dict)
    d190_por_chave: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    d100_por_chave: dict[str, dict[str, str]] = field(default_factory=dict)
    blocos_auxiliares: dict[str, dict[str, object]] = field(default_factory=dict)
    e116: list[dict[str, str]] = field(default_factory=list)
    cadastro_0000: dict[str, str] = field(default_factory=dict)
    cadastro_0100: dict[str, str] = field(default_factory=dict)
    cadastro_0005: dict[str, str] = field(default_factory=dict)
    chaves_c100: list[str] = field(default_factory=list)
    chaves_d100: list[str] = field(default_factory=list)
    ufs: dict[str, dict[str, object]] = field(default_factory=dict)
    alertas: list[str] = field(default_factory=list)


def _valor(campos: list[str], posicao: int, origem: str) -> Decimal:
    if posicao >= len(campos) or not campos[posicao].strip():
        raise ValueError(f"{origem}: campo monetario {posicao} ausente")
    try:
        valor = Decimal(campos[posicao].strip().replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"{origem}: valor monetario invalido") from exc
    if not valor.is_finite():
        raise ValueError(f"{origem}: valor monetario invalido")
    return valor


def _campo(campos: list[str], posicao: int, origem: str) -> str:
    if posicao >= len(campos):
        raise ValueError(f"{origem}: campo {posicao} ausente")
    return campos[posicao].strip()


def ler_referencia_pva(
    caminho: str | Path, *, cnpj_esperado: str = "",
    competencia_esperada: str = "", uf_esperada: str = "",
) -> ReferenciaPVA:
    """Extrai apenas totais para conferencia; nao altera pre-escrituracao.

    Os campos da EFD sao preservados como informados no TXT para exposicao.
    A consistencia PVA e o direito ao credito NAO sao certificados aqui.
    """
    arquivo = Path(caminho)
    if arquivo.stat().st_size > MAX_BYTES:
        raise ValueError("TXT maior que o limite de 25 MB para conferencia")
    bruto = arquivo.read_bytes()
    try:
        conteudo = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        conteudo = bruto.decode("cp1252")
    linhas = [linha.strip() for linha in conteudo.splitlines() if linha.strip()]
    if not linhas or not linhas[0].startswith("|0000|"):
        raise ValueError("Arquivo nao comeca pelo registro 0000 da EFD")
    if len(linhas) > 500000:
        raise ValueError("Arquivo com quantidade de registros acima do limite de conferencia")
    cabecalho = linhas[0].split("|")[1:-1]
    cnpj = _campo(cabecalho, 6, "0000")
    uf = _campo(cabecalho, 8, "0000")
    inicio = _campo(cabecalho, 3, "0000")
    fim = _campo(cabecalho, 4, "0000")
    if not re.fullmatch(r"\d{14}", cnpj) or not re.fullmatch(r"\d{8}", inicio):
        raise ValueError("CNPJ ou periodo invalidos no registro 0000")
    if not re.fullmatch(r"\d{8}", fim) or inicio[2:] != fim[2:]:
        raise ValueError("Periodo inicial/final divergente no registro 0000")
    competencia = f"{inicio[2:4]}/{inicio[4:]}"
    cnpj_comparacao = re.sub(r"\D", "", cnpj_esperado)
    if cnpj_comparacao and cnpj != cnpj_comparacao:
        raise ValueError("TXT pertence a outro CNPJ; nao misturar estabelecimentos")
    if competencia_esperada and competencia != competencia_esperada.strip():
        raise ValueError("TXT pertence a outra competencia")
    if uf_esperada and uf != uf_esperada.strip().upper():
        raise ValueError("TXT pertence a outra UF")

    registros: Counter[str] = Counter()
    resultado = ReferenciaPVA(cnpj, competencia, uf, len(linhas), {})
    resultado.cadastro_0000 = {
        "NOME": _campo(cabecalho, 5, "0000"),
        "IE": _campo(cabecalho, 9, "0000"),
        "COD_MUN": _campo(cabecalho, 10, "0000"),
        "IND_PERFIL": _campo(cabecalho, 13, "0000"),
        "IND_ATIV": _campo(cabecalho, 14, "0000"),
    }
    uf_atual = ""
    cte_atual = ""
    aberturas_auxiliares: dict[str, str] = {}
    indicadores_1010: tuple[str, ...] | None = None
    for numero, linha in enumerate(linhas, 1):
        if not linha.startswith("|") or not linha.endswith("|"):
            raise ValueError(f"Linha {numero}: delimitadores EFD invalidos")
        campos = linha.split("|")[1:-1]
        codigo = campos[0]
        registros[codigo] += 1
        if codigo in {"G001", "H001", "K001", "1001"}:
            bloco_aux = "1" if codigo == "1001" else codigo[0]
            if bloco_aux in aberturas_auxiliares:
                resultado.alertas.append(f"Bloco {bloco_aux}: abertura duplicada")
            else:
                aberturas_auxiliares[bloco_aux] = _campo(campos, 1, codigo)
        if codigo == "1010":
            if indicadores_1010 is not None:
                resultado.alertas.append("Registro 1010 duplicado no TXT PVA")
            else:
                indicadores_1010 = tuple(campos[1:])
        if codigo == "0005":
            from src.sped.gerador_xml_txt_rascunho import _0005
            if resultado.cadastro_0005:
                resultado.alertas.append("Mais de um registro 0005: conferir cadastro")
            else:
                resultado.cadastro_0005 = {
                    nome: _campo(campos, pos, "0005")
                    for pos, nome in enumerate(_0005, start=1)
                }
        elif codigo == "0100":
            from src.sped.gerador_xml_cadastro import CAMPOS_REGISTRO_0100
            if resultado.cadastro_0100:
                resultado.alertas.append("Mais de um registro 0100: conferir contabilista")
            else:
                resultado.cadastro_0100 = {
                    nome: _campo(campos, pos, "0100")
                    for pos, (nome, _campo_interno) in enumerate(
                        CAMPOS_REGISTRO_0100, start=1
                    )
                }
        elif codigo == "C100":
            # Campo 09 do registro (incluindo REG): chave NF-e do C100.
            chave = _campo(campos, 8, "C100")
            if re.fullmatch(r"\d{44}", chave):
                resultado.chaves_c100.append(chave)
        elif codigo == "D100":
            # Campo 10 do registro (incluindo REG): chave CT-e do D100.
            chave = _campo(campos, 9, "D100")
            cte_atual = chave if re.fullmatch(r"\d{44}", chave) else ""
            if cte_atual:
                resultado.chaves_d100.append(cte_atual)
                resultado.d100_por_chave[cte_atual] = {
                    nome: _campo(campos, pos, "D100")
                    for pos, nome in enumerate(_D100, start=1)
                }
        elif codigo == "D190":
            if not cte_atual:
                resultado.alertas.append(
                    f"Linha {numero}: D190 sem chave D100 anterior"
                )
            else:
                resultado.d190_por_chave.setdefault(cte_atual, []).append({
                    nome: _campo(campos, pos, "D190")
                    for pos, nome in enumerate(_D190, start=1)
                })
        elif codigo == "E110":
            if resultado.e110 is not None:
                resultado.alertas.append("Mais de um E110: conferir periodos separadamente")
            resultado.e110_campos = {
                nome: _campo(campos, pos, "E110")
                for pos, nome in enumerate(CAMPOS_E110_SAIDA, start=1)
            }
            resultado.e110 = {
                "debitos": _valor(campos, 1, "E110"),
                "creditos": _valor(campos, 5, "E110"),
                "recolher": _valor(campos, 12, "E110"),
            }
        elif codigo == "E116":
            resultado.e116.append({
                "cod_or": _campo(campos, 1, "E116"),
                "valor": _campo(campos, 2, "E116"),
                "vencimento": _campo(campos, 3, "E116"),
                "cod_rec": _campo(campos, 4, "E116"),
                "mes_ref": _campo(campos, 9, "E116"),
                "campos": {
                    nome: _campo(campos, indice, "E116")
                    for indice, nome in enumerate(CAMPOS_E116, start=1)
                },
            })
        elif codigo == "E300":
            uf_atual = _campo(campos, 1, "E300")
            if not re.fullmatch(r"[A-Z]{2}", uf_atual):
                raise ValueError("UF invalida no registro E300")
            resultado.ufs.setdefault(uf_atual, {"e310": [], "e316": []})
        elif codigo == "E310":
            if not uf_atual:
                raise ValueError("E310 sem registro E300 anterior")
            indicador = _campo(campos, 1, "E310")
            resultado.ufs[uf_atual]["e310"].append({
                "indicador": indicador,
                "debitos": _valor(campos, 3, "E310"),
                "a_recolher": sum((_valor(campos, i, "E310") for i in (9, 11, 19, 21)), ZERO),
                # Campos integrais do TXT; NENHUM valor e inferido do XML.
                "campos": {
                    "IND_MOV_FCP_DIFAL": indicador,
                    **{
                        nome: _campo(campos, posicao, "E310")
                        for posicao, nome in enumerate(CAMPOS_E310, start=2)
                    },
                },
            })
        elif codigo == "E316":
            if not uf_atual:
                raise ValueError("E316 sem registro E300 anterior")
            resultado.ufs[uf_atual]["e316"].append({
                "cod_or": _campo(campos, 1, "E316"),
                "valor": _valor(campos, 2, "E316"),
                "vencimento": _campo(campos, 3, "E316"),
                "cod_rec": _campo(campos, 4, "E316"),
                "mes_ref": _campo(campos, 9, "E316"),
                "campos": {
                    nome: _campo(campos, posicao, "E316")
                    for posicao, nome in enumerate(CAMPOS_E316, start=1)
                },
            })
    for tipo, chaves in (("C100", resultado.chaves_c100), ("D100", resultado.chaves_d100)):
        if len(set(chaves)) != len(chaves):
            resultado.alertas.append(f"{tipo}: chave de documento duplicada no TXT PVA")
    # Resumo dos blocos G/H/K/1: somente evidencia de estrutura no TXT.
    # A ausencia de registro NO PVA nao prova ausencia de obrigacao fiscal.
    for bloco_aux, abertura, fechamento, permitidos in (
        ("G", "G001", "G990", {"G001", "G990"}),
        ("H", "H001", "H990", {"H001", "H990"}),
        ("K", "K001", "K990", {"K001", "K990"}),
        ("1", "1001", "1990", {"1001", "1010", "1990"}),
    ):
        extras = sorted(
            codigo for codigo in registros
            if codigo.startswith(bloco_aux) and codigo not in permitidos
        )
        resultado.blocos_auxiliares[bloco_aux] = {
            "indicador": aberturas_auxiliares.get(bloco_aux, ""),
            "aberturas": registros[abertura],
            "encerramentos": registros[fechamento],
            "registros_adicionais": extras,
            "indicadores_1010": list(indicadores_1010 or [])
            if bloco_aux == "1" else [],
        }
    resultado.contagem = dict(registros)
    if _campo(linhas[-1].split("|")[1:-1], 0, "final") != "9999":
        resultado.alertas.append("Registro 9999 nao encontrado no fim do arquivo")
    elif int(linhas[-1].split("|")[2]) != len(linhas):
        resultado.alertas.append("Contagem 9999 diverge do numero de linhas")
    for uf_destino, bloco in resultado.ufs.items():
        apuracoes = bloco["e310"]
        guias = bloco["e316"]
        if len(apuracoes) != 1:
            resultado.alertas.append(f"{uf_destino}: quantidade de E310 diferente de um")
            continue
        recolher = apuracoes[0]["a_recolher"]
        total_guias = sum((item["valor"] for item in guias), ZERO)
        if recolher != total_guias:
            resultado.alertas.append(f"{uf_destino}: E310 diverge da soma dos E316")
        if apuracoes[0]["indicador"] == "0" and apuracoes[0]["debitos"] > ZERO:
            resultado.alertas.append(f"{uf_destino}: IND_MOV=0 (sem operacoes) com debitos; revisar no PVA")
    return resultado


def formatar_referencia_pva(r: ReferenciaPVA) -> str:
    """Exibe comparacao e alertas sem promover o TXT a verdade fiscal."""
    dinheiro = lambda valor: f"R$ {valor:.2f}".replace(".", ",")
    linhas = [
        "TXT EXPORTADO DO PVA - REFERENCIA DE CONFERENCIA (SOMENTE LEITURA)",
        f"CNPJ: {r.cnpj} | Competencia: {r.competencia} | UF: {r.uf}",
        f"Linhas: {r.total_linhas} | NF-e C100: {r.contagem.get('C100',0)} | "
        f"CT-e D100/D190: {r.contagem.get('D100',0)}/{r.contagem.get('D190',0)}",
        "",
    ]
    if r.e110:
        linhas.extend([
            "ICMS PROPRIO - E110",
            f"Debitos {dinheiro(r.e110['debitos'])} | "
            f"Creditos {dinheiro(r.e110['creditos'])} | "
            f"A recolher {dinheiro(r.e110['recolher'])}",
        ])
    linhas.append(f"E116: {len(r.e116)} obrigacao(oes)")
    for item in r.e116:
        linhas.append(
            f"  COD_OR {item['cod_or']} | {item['valor']} | "
            f"Venc. {item['vencimento']} | Receita {item['cod_rec']}"
        )
    linhas.extend(["", "DIFAL/FCP - E310 x E316"])
    for uf, bloco in sorted(r.ufs.items()):
        guias = bloco["e316"]
        total = sum((item["valor"] for item in guias), ZERO)
        e310 = bloco["e310"]
        recolher = sum((item["a_recolher"] for item in e310), ZERO)
        linhas.append(
            f"{uf}: E310 {dinheiro(recolher)} | "
            f"E316 {len(guias)} guia(s), {dinheiro(total)} | "
            f"Diferenca {dinheiro(recolher-total)}"
        )
    if r.alertas:
        linhas.extend(["", "PONTOS PARA CONFERIR:", *[f"- {x}" for x in r.alertas]])
    linhas.extend([
        "", "Importar este TXT NAO modifica XMLs, creditos, E110, E310 ou guias.",
        "Validacao tecnica no PVA nao equivale a homologacao tributaria.",
    ])
    return "\n".join(linhas)

def formatar_conferencia_previa_x_pva(referencia: ReferenciaPVA, previa: object) -> str:
    """Compara somente o status da sessao; NUNCA recupera campos fiscais.

    A EFD PVA exportada contem valores finais, mas nao e prova do direito
    ao credito nem da completude do lote XML. A comparacao nao altera a previa.
    """
    identidade = (getattr(previa, "cnpj", None),
                  getattr(previa, "competencia", None),
                  getattr(previa, "uf", None))
    if identidade != (referencia.cnpj, referencia.competencia, referencia.uf):
        raise ValueError("PVA e previa XML sao de estabelecimentos ou periodos diferentes")
    documentos = len(getattr(previa, "documentos", []) or [])
    transportes = len(getattr(previa, "transportes_d100", []) or [])
    pva_c100 = referencia.contagem.get("C100", 0)
    pva_d100 = referencia.contagem.get("D100", 0)
    pva_d190 = referencia.contagem.get("D190", 0)
    campos_e110 = (
        (getattr(previa, "confirmacoes_apuracao", {}) or {}).get(
            "campos_e110_documentados"
        ) or {}
    )
    conf_e116 = (getattr(previa, "confirmacoes_bloco_e", {}) or {})
    e116_sessao = len(conf_e116.get("obrigacoes_e116") or [])
    conf_difal = (getattr(previa, "confirmacoes_difal_por_uf", {}) or {})
    ufs_sessao = (conf_difal.get("ufs") or {})
    ufs_revisadas = sorted(
        uf for uf, dados in ufs_sessao.items()
        if isinstance(dados, dict) and dados.get("revisado") is True
    )
    tem_cadastro = bool(getattr(previa, "cadastro_preliminar", None))
    texto = [
        "COMPARATIVO: PREVIA XML x TXT CORRIGIDO NO PVA",
        f"CNPJ {referencia.cnpj} | {referencia.competencia} | {referencia.uf}",
        "O TXT PVA e referencia documental: seus registros NAO foram "
        "copiados para a previa.",
        "",
        "DOCUMENTOS IDENTIFICADOS",
        f"C100: previa XML {documentos} | referencia PVA {pva_c100}",
        f"D100: previa XML {transportes} | referencia PVA {pva_d100}",
        f"D190 no PVA: {pva_d190} | validar separadamente o tratamento fiscal.",
        (
            "Quantidades de documentos coincidem; "
            "chaves, eventos e tributacao ainda exigem comparacao."
            if (documentos == pva_c100 and transportes == pva_d100)
            else "Quantidade de documentos DIVERGENTE; conferir fontes XML."
        ),
        "",
        "VALORES DOCUMENTADOS NA REFERENCIA",
    ]
    if referencia.e110:
        r = referencia.e110
        texto.extend([
            f"E110 PVA: debitos R$ {r['debitos']:.2f}, "
            f"creditos R$ {r['creditos']:.2f}, "
            f"recolher R$ {r['recolher']:.2f}",
            f"E110 na sessao: {len(campos_e110)} campo(s) com referencia documental.",
        ])
        if not campos_e110:
            texto.append(
                "E110 do TXT nao foi restaurado na sessao; "
                "nao apropriar o credito do CT-e automaticamente."
            )
    # A coincidencia de quantidade nao comprova coincidencia de chaves.
    def _chaves_xml(registros: object, nome_reg: str, campo_chave: str) -> set[str]:
        chaves: set[str] = set()
        for item in registros or []:
            if isinstance(item, dict):
                chave = item.get("chave") or (item.get(nome_reg) or {}).get(campo_chave)
            else:
                chave = getattr(item, "chave", None)
                if not chave:
                    principal = getattr(item, nome_reg, {}) or {}
                    chave = principal.get(campo_chave) if isinstance(principal, dict) else ""
            if isinstance(chave, str) and re.fullmatch(r"\d{44}", chave):
                chaves.add(chave)
        return chaves

    for tipo, campo_reg, campo_chave, referencia_chaves, regs in (
        ("C100", "c100", "CHV_NFE", referencia.chaves_c100,
         getattr(previa, "documentos", [])),
        ("D100", "d100", "CHV_CTE", referencia.chaves_d100,
         getattr(previa, "transportes_d100", [])),
    ):
        origem = _chaves_xml(regs, campo_reg, campo_chave)
        destino = set(referencia_chaves)
        if origem and destino:
            so_pva = sorted(destino - origem)
            so_xml = sorted(origem - destino)
            texto.append(
                f"CHAVES {tipo}: {len(origem & destino)} coincidentes; "
                f"{len(so_pva)} so no PVA; {len(so_xml)} so nos XMLs."
            )
            if so_pva:
                texto.append(
                    "  Apenas PVA: " + ", ".join(so_pva[:5])
                    + (" ..." if len(so_pva) > 5 else "")
                )
            if so_xml:
                texto.append(
                    "  Apenas XML: " + ", ".join(so_xml[:5])
                    + (" ..." if len(so_xml) > 5 else "")
                )
        else:
            texto.append(f"CHAVES {tipo}: faltam chaves para cruzamento completo.")

    texto.extend([
        f"E116: {len(referencia.e116)} obrigacao(oes) no PVA; "
        f"{e116_sessao} na sessao do Gerador.",
        f"Cadastro EFD na sessao: {'presente' if tem_cadastro else 'pendente'}",
        "",
        "DIFAL / FCP POR UF",
        f"UFs com E310 no PVA: {', '.join(sorted(referencia.ufs)) or 'nenhuma'}",
        f"UFs revisadas na sessao: {', '.join(ufs_revisadas) or 'nenhuma'}",
        "",
        "CONCLUSAO",
        "Pendencias da previa nao sao erros novos do PVA.",
        "Para gerar EFD nova, falta reconciliar dados e comprovantes "
        "dos demais registros. Nao repetir manualmente o DIFAL ja importado.",
        "Nao usar o TXT de referencia como atalho para validar credito ou transmitir.",
    ])
    return "\n".join(texto)


def formatar_conferencia_e110_d190_pva(
    referencia: ReferenciaPVA, previa: object, *,
    previa_corrigida: Mapping[str, object] | None = None,
    resultado_correcoes: Mapping[str, object] | None = None,
) -> str:
    """Compara PVA com a memoria corrigida quando fornecida, sem mutacoes.

    A montagem fiscal e o comparativo devem usar a MESMA copia das
    correcoes documentadas; o XML original permanece intocado.
    """
    identidade = (
        getattr(previa, "cnpj", None), getattr(previa, "competencia", None),
        getattr(previa, "uf", None),
    )
    if identidade != (referencia.cnpj, referencia.competencia, referencia.uf):
        raise ValueError("PVA e previa XML sao de empresas ou periodos distintos")
    if previa_corrigida is not None:
        if (
            previa_corrigida.get("cnpj"), previa_corrigida.get("competencia"),
            previa_corrigida.get("uf"),
        ) != (referencia.cnpj, referencia.competencia, referencia.uf):
            raise ValueError("Memoria corrigida pertence a outra empresa ou periodo")
    linhas = [
        "DETALHE E110 E D190 - PVA x XML (LEITURA; NAO TRANSMITIR)",
        f"CNPJ {referencia.cnpj} | {referencia.competencia} | {referencia.uf}",
        (
            "D190: comparando MEMORIA CORRIGIDA (XML original preservado)."
            if previa_corrigida is not None
            else "D190: comparando a PREVIA XML ORIGINAL, sem correcoes."
        ),
    ]
    if resultado_correcoes is not None and previa_corrigida is not None:
        aplicadas = int(resultado_correcoes.get("quantidade_aplicadas", 0))
        bloqueadas = int(resultado_correcoes.get("quantidade_bloqueadas", 0))
        linhas.append(
            f"Correcoes C/D aplicadas em memoria: {aplicadas}; "
            f"bloqueadas: {bloqueadas}."
        )
        if bloqueadas:
            linhas.append(
                "ATENCAO: correcoes bloqueadas; conferir a aba Auditoria C/D/E."
            )
    if referencia.e110_campos:
        campos = referencia.e110_campos
        linhas.append(
            f"E110: {len(campos)} campos lidos do PVA; "
            "NENHUM credito importado automaticamente"
        )
        for nome in CAMPOS_E110_SAIDA:
            linhas.append(f"  {nome}: {campos.get(nome) or 'AUSENTE'}")
    else:
        linhas.append("E110: registro integral nao encontrado no TXT PVA")
    transportes = (
        previa_corrigida.get("transportes_d100", []) if previa_corrigida is not None
        else getattr(previa, "transportes_d100", [])
    ) or []
    de_xml: dict[str, object] = {}
    for item in transportes:
        if isinstance(item, Mapping):
            chave = item.get("chave") or (item.get("d100") or {}).get("CHV_CTE")
        else:
            chave = getattr(item, "chave", "") or (
                getattr(item, "d100", {}) or {}
            ).get("CHV_CTE", "")
        if chave:
            if str(chave) in de_xml:
                raise ValueError("CT-e duplicado na memoria de comparacao PVA")
            de_xml[str(chave)] = item
    nao_encontrados = sorted(set(referencia.d190_por_chave) - set(de_xml))
    linhas += [
        "",
        f"D190: {sum(len(g) for g in referencia.d190_por_chave.values())} "
        "grupos no PVA, vinculados por CHV_CTE",
    ]
    if nao_encontrados:
        linhas.append(f"CHAVES D190 sem CT-e XML: {len(nao_encontrados)}")
    conferidos = 0
    revisar = 0
    ausentes_em_ambos = 0
    for chave, grupos in sorted(referencia.d190_por_chave.items()):
        doc = de_xml.get(chave)
        if doc is None:
            continue
        cands = (
            doc.get("d190", []) if isinstance(doc, Mapping)
            else getattr(doc, "d190", [])
        ) or []
        if len(grupos) != len(cands):
            linhas.append(
                f"CT-e {chave}: PVA com {len(grupos)} D190, "
                f"XML com {len(cands)} grupo(s) candidato(s)"
            )
            revisar += 1
            continue
        for pos, (pva, xml) in enumerate(zip(grupos, cands), start=1):
            alterados: list[str] = []
            campos_ausentes: list[str] = []
            campos = (
                "CST_ICMS", "CFOP", "ALIQ_ICMS", "VL_OPR",
                "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC",
            )
            for campo in campos:
                valor_xml = str(xml.get(campo, "") or "").strip()
                valor_pva = str(pva.get(campo, "") or "").strip()
                if valor_xml.startswith(("REVISAR", "PENDENTE", "NAO_CLASSIFICADO")):
                    valor_xml = ""
                if not valor_xml and not valor_pva:
                    # Dois vazios nao divergem; permanecem incompletos e
                    # exigem revisao separada, sem simular valor fiscal.
                    campos_ausentes.append(campo)
                    continue
                try:
                    if campo in ("ALIQ_ICMS", "VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC"):
                        igual = (
                            bool(valor_xml) and bool(valor_pva)
                            and Decimal(valor_xml.replace(",", ".")) ==
                            Decimal(valor_pva.replace(",", "."))
                        )
                    else:
                        igual = valor_xml == valor_pva and bool(valor_pva)
                except InvalidOperation:
                    igual = False
                if not igual:
                    alterados.append(
                        f"{campo}: XML={valor_xml or 'AUSENTE'} / "
                        f"PVA={valor_pva or 'AUSENTE'}"
                    )
            if alterados:
                revisar += 1
                linhas.append(f"CT-e {chave} | D190 {pos}: {len(alterados)} campo(s) distintos")
                linhas.extend("  " + campo for campo in alterados)
                if campos_ausentes:
                    linhas.append(
                        "  Campos ausentes no XML e no PVA: "
                        + ", ".join(campos_ausentes)
                    )
            elif campos_ausentes:
                ausentes_em_ambos += 1
                linhas.append(
                    f"CT-e {chave} | D190 {pos}: sem divergencia, "
                    "mas com campos ausentes no XML e no PVA: "
                    + ", ".join(campos_ausentes)
                )
            else:
                conferidos += 1
    linhas += [
        f"D190 sem diferencas nos campos comparados: {conferidos}",
        f"D190/grupos com diferencas a revisar: {revisar}",
        f"D190/grupos sem divergencia mas incompletos em ambos: {ausentes_em_ambos}",
        "Campos ausentes nas duas fontes nao sao divergencia, "
        "mas nao comprovam a escrituracao: revisar tratamento fiscal.",
        "Diferença de campo nao demonstra direito a credito; "
        "conferir CT-e, tomador, CFOP, tributacao e comprovantes.",
        "E110 de referencia nao preenche memoria, saldos anteriores ou "
        "credito condicionado. TXT de teste permanece bloqueado.",
    ]
    return "\n".join(linhas)
