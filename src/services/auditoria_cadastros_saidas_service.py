"""Auditoria operacional em lote: cadastro 0200 + NF-e/NFC-e de SAIDA propria.

NUNCA altera documentos, banco, regras ou SPED. O XML de fornecedor importado
na mesma sessao e ignorado pelo CNPJ do emitente. Sem base operacional aderente,
nao declarar uma venda como fiscalmente correta.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.core.caminhos import BANCO_FISCAL
from src.modelos.registro_0200 import Registro0200
from src.parecer.motor_parecer import MotorParecer
from src.services.piscofins_monofasico_service import PISCOFINSMonofasicoService


LEI_MONOFASICO = "https://www.planalto.gov.br/ccivil_03/leis/2002/L10485compilado.htm"
CFOPS_REVENDA = {
    "5102", "5106", "5403", "5405", "5406", "6102", "6106",
    "6403", "6404", "6405", "7102",
}
REGIMES = {"LUCRO REAL", "LUCRO PRESUMIDO", "SIMPLES NACIONAL", "MEI"}


def _digitos(v: Any) -> str:
    return "".join(c for c in str(v or "") if c.isdigit())


def _seguro(v: Any) -> str:
    texto = str(v if v is not None else "")
    return ("'" + texto) if texto.startswith(("=", "+", "-", "@")) else texto


def _mes(valor: str) -> str:
    texto = str(valor or "").strip()
    if len(texto) >= 7 and texto[4] == "-":
        return texto[:7]
    if len(texto) == 7 and texto[2] == "/" and texto[3:7].isdigit():
        return texto[3:7] + "-" + texto[:2]
    if len(texto) >= 10 and texto[2] == "/" and texto[5] == "/":
        return texto[6:10] + "-" + texto[3:5]
    return ""


def _campo_diferente(atual: str, esperado: str, *, icms: bool = False) -> bool:
    a, e = _digitos(atual), _digitos(esperado)
    if not a or not e:
        return False
    if icms and len(a) == 2 and len(e) == 3:
        e = e[-2:]
    if icms and len(e) == 2 and len(a) == 3:
        a = a[-2:]
    return a != e


@dataclass
class AchadoSaida:
    categoria: str
    nivel: str
    chave: str
    numero: str
    item: str
    produto: str
    ncm: str
    campo: str
    atual: str
    referencia: str
    motivo: str
    acao: str
    fundamento: str = ""
    regra_id: str = ""


@dataclass
class LinhaSaida:
    chave: str
    modelo: str
    numero: str
    item: str
    codigo: str
    descricao: str
    uf_origem: str
    uf_destino: str
    cfop: str
    ncm_xml: str
    ncm_0200: str
    cest_xml: str
    cest_0200: str
    cst_icms: str
    cst_pis: str
    cst_cofins: str
    aliquota_pis: float
    aliquota_cofins: float
    status: str
    regra_id: str = ""


@dataclass
class ResultadoCadastrosSaidas:
    empresa: str
    cnpj: str
    regime: str
    competencia: str
    documentos: int = 0
    documentos_nfce: int = 0
    documentos_ignorados_outros_emitentes: int = 0
    itens: int = 0
    itens_com_regra: int = 0
    itens_sem_regra: int = 0
    linhas: list[LinhaSaida] = field(default_factory=list)
    achados: list[AchadoSaida] = field(default_factory=list)
    observacoes: list[str] = field(default_factory=list)

    def exportar_excel(self, destino: str | Path) -> Path:
        """Relatorio tecnico revisavel, sem indicador de homologacao fiscal."""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        resumo = wb.active
        resumo.title = "Resumo"
        resumo.append(["FISCALPRO | AUDITORIA DE CADASTROS E SAIDAS | SOMENTE LEITURA"])
        resumo.append(["Empresa", self.empresa])
        resumo.append(["CNPJ emitente", self.cnpj])
        resumo.append(["Regime", self.regime])
        resumo.append(["Competencia", self.competencia])
        resumo.append(["NF-e 55", self.documentos])
        resumo.append(["NFC-e 65", self.documentos_nfce])
        resumo.append(["Itens de saida", self.itens])
        resumo.append(["Itens com regra operacional aderente", self.itens_com_regra])
        resumo.append(["Itens sem regra operacional aderente", self.itens_sem_regra])
        resumo.append(["Apontamentos", len(self.achados)])
        resumo.append([])
        resumo.append(["LIMITES", "Nao confronta notas de fornecedores; 0200 nao equivale ao cadastro completo do ERP."])
        resumo.append(["LIMITES", "Ausencia de alerta nao confirma tributacao correta sem base legal e regra aderente."])
        resumo.append(["LIMITES", "Validar status de autorizacao/cancelamento e eventos fora do XML importado."])
        for obs in self.observacoes:
            resumo.append(["OBSERVACAO", obs])

        saidas = wb.create_sheet("Saidas proprias")
        saidas.append([
            "Chave", "Modelo", "NF", "Item", "Codigo", "Descricao", "UF origem",
            "UF destino", "CFOP", "NCM XML", "NCM 0200", "CEST XML",
            "CEST 0200", "CST ICMS", "CST PIS", "CST COFINS",
            "Aliquota PIS (%)", "Aliquota COFINS (%)", "Situacao", "ID regra",
        ])
        for x in self.linhas:
            saidas.append([
                _seguro(x.chave), x.modelo, _seguro(x.numero), x.item, _seguro(x.codigo),
                _seguro(x.descricao), x.uf_origem, x.uf_destino, x.cfop,
                x.ncm_xml, x.ncm_0200, x.cest_xml, x.cest_0200,
                x.cst_icms, x.cst_pis, x.cst_cofins, x.aliquota_pis,
                x.aliquota_cofins, x.status, x.regra_id,
            ])
        pendencias = wb.create_sheet("Revisar e corrigir")
        pendencias.append([
            "Categoria", "Nivel", "Chave", "NF", "Item", "Produto",
            "NCM", "Campo", "Informado", "Referencia", "Motivo",
            "Acao sugerida", "Fundamento", "ID regra",
        ])
        for a in self.achados:
            pendencias.append([
                a.categoria, a.nivel, _seguro(a.chave), _seguro(a.numero), a.item,
                _seguro(a.produto), a.ncm, a.campo, _seguro(a.atual),
                _seguro(a.referencia), _seguro(a.motivo), _seguro(a.acao),
                a.fundamento, a.regra_id,
            ])
        for ws in wb:
            ws.sheet_view.showGridLines = False
            ws.freeze_panes = "A2"
            if ws != resumo:
                ws.auto_filter.ref = ws.dimensions
            for c in ws[1]:
                c.font = Font(name="Aptos", bold=True, color="FFFFFF", size=10)
                c.fill = PatternFill("solid", fgColor="214968")
                c.alignment = Alignment(vertical="center", wrap_text=True)
            ws.row_dimensions[1].height = 30
            for col in ws.columns:
                col_id = col[0].column
                maxlen = max(len(str(cell.value or "")) for cell in col[:min(len(col), 100)])
                ws.column_dimensions[get_column_letter(col_id)].width = max(14, min(maxlen + 3, 54))
            for row in ws.iter_rows(min_row=2):
                for c in row:
                    if c.data_type == "s" and len(str(c.value or "")) > 45:
                        c.alignment = Alignment(wrap_text=True, vertical="top")
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        wb.save(destino)
        return destino


class AuditoriaCadastrosSaidasService:
    """Foca unicamente nos dados proprios, sem promover referencia em regra."""

    @staticmethod
    def _cadastros(linhas_sped: list[str]) -> dict[str, Registro0200]:
        return {
            c.codigo: c for linha in linhas_sped
            if linha.startswith("|0200|")
            for c in [Registro0200(linha)]
            if c.codigo
        }

    @staticmethod
    def _regras_leitura(ncms: set[str]) -> tuple[dict[str, list[dict[str, Any]]], str]:
        """SQLite mode=ro: nao executa preparar_banco nem migracoes."""
        por_ncm: dict[str, list[dict[str, Any]]] = {}
        if not BANCO_FISCAL.is_file():
            return por_ncm, "Banco de regras nao encontrado; comparacao por regra indisponivel."
        try:
            uri = BANCO_FISCAL.resolve().as_uri() + "?mode=ro"
            with sqlite3.connect(uri, uri=True, timeout=5) as con:
                con.row_factory = sqlite3.Row
                tabelas = {
                    x[0] for x in con.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                if "tributacao_atual" not in tabelas:
                    return por_ncm, "Banco sem tabela tributacao_atual."
                for nc in sorted(ncms):
                    if len(nc) != 8:
                        continue
                    rows = con.execute(
                        """SELECT id,ncm,empresa,regime,operacao,finalidade,uf_origem,
                                  uf_destino,contribuinte,cfop,cst_icms,pis_cst AS cst_pis,
                                  cofins_cst AS cst_cofins,aliquota_pis,aliquota_cofins,
                                  vigencia_inicio,vigencia_fim,status,confiabilidade,fonte
                           FROM tributacao_atual WHERE ncm=?""",
                        (nc,),
                    ).fetchall()
                    for x in rows:
                        regra = dict(x)
                        regra["tipo_origem"] = "tributacao_atual"
                        por_ncm.setdefault(nc, []).append(regra)
            return por_ncm, ""
        except (OSError, sqlite3.Error) as ex:
            return {}, "Falha de leitura do banco de regras: " + str(ex)

    @classmethod
    def auditar(
        cls,
        linhas_sped: list[str],
        xmls: Any,
        *,
        cnpj: str,
        empresa: str,
        regime: str,
        competencia: str = "",
        regras_por_ncm: dict[str, list[dict[str, Any]]] | None = None,
    ) -> ResultadoCadastrosSaidas:
        cnpj = _digitos(cnpj)
        if len(cnpj) != 14:
            raise ValueError("Informe um SPED com CNPJ valido para filtrar notas emitidas pela empresa.")
        regime = str(regime or "").strip().upper()
        if regime not in REGIMES:
            raise ValueError("Confirme o regime tributario da empresa antes da auditoria de saidas.")
        if xmls is None:
            raise ValueError("Importe os XMLs/ZIP de saida emitidos pela empresa antes de auditar.")
        mes_competencia = _mes(competencia)
        resultado = ResultadoCadastrosSaidas(empresa, cnpj, regime, mes_competencia)
        cadastros = cls._cadastros(linhas_sped)
        todos = list((xmls.documentos or {}).values()) + list((xmls.documentos_nfce or {}).values())
        documentos = []
        for d in todos:
            if _digitos(getattr(d, "emitente_cnpj", "")) != cnpj:
                resultado.documentos_ignorados_outros_emitentes += 1
                continue
            if str(getattr(d, "tipo_operacao", "1")) != "1":
                continue
            data = str(getattr(d, "data_emissao", "") or "")
            if mes_competencia and data and not data.startswith(mes_competencia):
                continue
            documentos.append(d)
        if not documentos:
            raise ValueError(
                "Nao ha NF-e/NFC-e de SAIDA emitidas pelo CNPJ do SPED neste lote/competencia. "
                "Importe os XMLs das VENDAS da empresa, nao notas de fornecedores."
            )
        resultado.observacoes.append(
            f"{resultado.documentos_ignorados_outros_emitentes} documento(s) de outros emitentes ignorados."
        )
        resultado.observacoes.append(
            "O XML importado nao prova por si so a inexistencia de cancelamento posterior; "
            "validar eventos de autorizacao, cancelamento e inutilizacao na fonte oficial."
        )
        resultado.observacoes.append(
            "Cadastro 0200 da EFD nao inclui necessariamente todos os produtos do ERP; "
            "ausencia de item no 0200 e aviso, nao erro de cadastro confirmado."
        )
        ncms = {
            _digitos(item.ncm) for d in documentos for item in d.itens
            if len(_digitos(item.ncm)) == 8
        }
        if regras_por_ncm is None:
            regras_por_ncm, erro_regras = cls._regras_leitura(ncms)
            if erro_regras:
                resultado.observacoes.append(erro_regras)

        for d in sorted(documentos, key=lambda x: (x.chave, x.numero)):
            if d.modelo == "65":
                resultado.documentos_nfce += 1
            else:
                resultado.documentos += 1
            data = str(getattr(d, "data_emissao", "") or "")
            if not data:
                resultado.observacoes.append(
                    f"NF {d.numero}: data de emissao nao disponivel no lote; vigencia da regra exige validacao."
                )
            if d.protocolo_status and d.protocolo_status not in {"100", "150"}:
                resultado.observacoes.append(
                    f"NF {d.numero}: protocolo cStat={d.protocolo_status}; validar situacao antes de concluir."
                )
            for item in d.itens:
                resultado.itens += 1
                encontrados: list[AchadoSaida] = []
                cadastro = cadastros.get(str(item.codigo or ""))
                ncm = _digitos(item.ncm)
                cfop = _digitos(item.cfop)
                cest = _digitos(item.cest)
                destino = str(d.uf_destinatario or "").upper()
                origem = str(d.uf_emitente or "").upper()
                produto = str(item.codigo or "")
                numero = str(d.numero or "")

                def avisar(categoria: str, nivel: str, campo: str, atual: Any,
                           esperado: Any, motivo: str, acao: str, fundamento: str = "",
                           regra_id: str = "") -> None:
                    a = AchadoSaida(
                        categoria, nivel, d.chave, numero, str(item.numero_item),
                        produto, ncm, campo, str(atual or ""), str(esperado or ""),
                        motivo, acao, fundamento, regra_id,
                    )
                    encontrados.append(a)
                    resultado.achados.append(a)

                if len(ncm) != 8:
                    avisar("CADASTRO/SAIDA", "ERRO", "NCM", ncm, "8 digitos",
                           "NCM ausente ou com quantidade de digitos invalida no XML de saida.",
                           "Conferir classificacao do produto no cadastro e na emissao.")
                if not cfop or len(cfop) != 4 or cfop[0] not in "567":
                    avisar("SAIDA", "ERRO", "CFOP", cfop, "CFOP de saida 5/6/7",
                           "CFOP incompatível com documento de saida.",
                           "Revisar a natureza da operacao e a NF-e emitida.")
                elif origem in {"MG","SP","RJ","ES","BA","PR","SC","RS","GO","DF","MT","MS","TO","PA","AM","AC","AP","RR","RO","CE","PE","PB","RN","PI","SE","AL","MA"} and destino:
                    if cfop[0] in "56" and ((cfop[0] == "5") != (origem == destino)):
                        avisar("SAIDA", "REVISAR", "CFOP / UF", cfop, f"{origem} -> {destino}",
                               "Prefixo CFOP 5/6 nao corresponde ao destino no XML.",
                               "Conferir UF do destinatario, operacao e CFOP antes de corrigir.")
                if cadastro is None:
                    avisar("CADASTRO", "REVISAR", "Vinculo 0200", produto, "Produto no cadastro",
                           "Codigo cProd da saida nao localizado no 0200 da EFD carregada.",
                           "Cruzar com cadastro real do ERP; nao classificar como erro automaticamente.")
                else:
                    if len(_digitos(cadastro.ncm)) != 8:
                        avisar("CADASTRO", "REVISAR", "NCM 0200", cadastro.ncm, ncm,
                               "Cadastro 0200 tem NCM ausente ou invalido.",
                               "Verificar o NCM no ERP e no registro 0200.")
                    elif ncm and ncm != cadastro.ncm:
                        avisar("CADASTRO", "REVISAR", "NCM cadastro x saida", cadastro.ncm, ncm,
                               "NCM do cadastro 0200 diverge do XML emitido.",
                               "Confirmar NCM correto do produto e ajustar origem do cadastro, se necessario.")
                    if cadastro.cest and cest and cadastro.cest != cest:
                        avisar("CADASTRO", "REVISAR", "CEST cadastro x saida", cadastro.cest, cest,
                               "CEST do 0200 e do XML de saida diferem.",
                               "Conferir enquadramento legal e cadastro do ERP.")
                if cest and len(cest) != 7:
                    avisar("CADASTRO/SAIDA", "REVISAR", "CEST", cest, "7 digitos",
                           "CEST no XML nao tem sete digitos.",
                           "Conferir cadastro e XML da propria venda.")
                if d.protocolo_status and d.protocolo_status not in {"100", "150"}:
                    avisar("SAIDA/DOCUMENTO", "REVISAR", "Protocolo", d.protocolo_status,
                           "Autorizacao da NF-e", "Protocolo importado nao indica autorizacao 100/150.",
                           "Consultar situacao fiscal e eventos antes de avaliar a tributacao.")
                # Contexto da propria venda; outras operacoes permanecem sem regra.
                revenda = cfop in CFOPS_REVENDA
                contribuinte = (
                    "CONTRIBUINTE" if d.destinatario_contribuinte is True
                    else "NÃO CONTRIBUINTE" if d.destinatario_contribuinte is False
                    else "TODOS"
                )
                contexto = {
                    "empresa": empresa, "regime": regime, "operacao": "SAÍDA",
                    "finalidade": "REVENDA" if revenda else "NÃO INFORMADA",
                    "uf_origem": origem, "uf_destino": destino,
                    "contribuinte": contribuinte,
                    "data_operacao": data[:10] if data else (mes_competencia + "-01" if mes_competencia else ""),
                }
                regra_id = ""
                if revenda and len(ncm) == 8:
                    selecao = MotorParecer._selecionar_regra(
                        list((regras_por_ncm or {}).get(ncm, [])),
                        MotorParecer._contexto_normalizado(contexto),
                    )
                    regra = selecao.regra if selecao.aderencia >= 70 and selecao.empatadas == 1 else None
                    if regra is None:
                        resultado.itens_sem_regra += 1
                    else:
                        resultado.itens_com_regra += 1
                        regra_id = str(regra.get("id") or "")
                        for campo, campo_item, campo_regra in (
                            ("CFOP", cfop, regra.get("cfop")),
                            ("CST ICMS", item.cst_icms, regra.get("cst_icms")),
                            ("CST PIS", item.cst_pis, regra.get("cst_pis")),
                            ("CST COFINS", item.cst_cofins, regra.get("cst_cofins")),
                        ):
                            if _campo_diferente(
                                campo_item, str(campo_regra or ""), icms=campo == "CST ICMS"
                            ):
                                avisar("SAIDA/REGRA", "REVISAR", campo, campo_item, campo_regra,
                                       "Tributacao da saida diverge da regra operacional aderente.",
                                       "Conferir excecoes e vigencia da regra antes de corrigir a NF-e ou cadastro.",
                                       str(regra.get("fonte") or ""), regra_id)
                else:
                    resultado.itens_sem_regra += 1
                if not revenda:
                    avisar("SAIDA", "REVISAR", "Natureza da operacao", cfop, "Classificar",
                           "CFOP fora do conjunto de revendas classificadas automaticamente.",
                           "Verificar se e transferencia, bonificacao, devolucao, venda ou outra operacao.")

                # O motor monofasico existente verifica descricoes/EX TIPI; nunca
                # aplicar CST 04 automaticamente e nunca concluir creditos na entrada.
                if revenda and len(ncm) == 8:
                    mono = PISCOFINSMonofasicoService.analisar(
                        ncm, contexto=contexto,
                        descricao=str(item.descricao or ""),
                        ex_tipi=str(cadastro.ex_ipi or "") if cadastro else "",
                    )
                    if mono.get("exclusao_confirmada") and (item.cst_pis == "04" or item.cst_cofins == "04"):
                        avisar("SAIDA/PIS COFINS", "REVISAR", "CST PIS/COFINS",
                               f"{item.cst_pis}/{item.cst_cofins}", "Nao aplicar monofasico por este EX",
                               "Produto identificado fora da descricao do EX monofasico citado.",
                               "Conferir se existe outro fundamento para CST 04; senao revisar o cadastro da venda.",
                               LEI_MONOFASICO)
                    if mono.get("confirmado") and (item.cst_pis != "04" or item.cst_cofins != "04"):
                        avisar("SAIDA/PIS COFINS", "REVISAR", "CST PIS/COFINS",
                               f"{item.cst_pis}/{item.cst_cofins}", "04/04 (reavaliar)",
                               "Motor referencial identificou produto do regime monofasico na revenda.",
                               "Validar legislacao, tipo de produto e operacao; ajustar somente com confirmacao.",
                               LEI_MONOFASICO)
                    if (
                        regime in {"LUCRO REAL", "LUCRO PRESUMIDO"}
                        and item.cst_pis == "01" and item.cst_cofins == "01"
                    ):
                        padrão = (1.65, 7.60) if regime == "LUCRO REAL" else (0.65, 3.00)
                        if abs(item.aliquota_pis - padrão[0]) > 0.01 or abs(item.aliquota_cofins - padrão[1]) > 0.01:
                            avisar("SAIDA/PIS COFINS", "REVISAR", "Aliquotas PIS/COFINS",
                                   f"{item.aliquota_pis:.2f}/{item.aliquota_cofins:.2f}",
                                   f"{padrão[0]:.2f}/{padrão[1]:.2f} (regra geral)",
                                   "CST 01 com aliquotas diferentes do padrao do regime.",
                                   "Verificar excecoes, produtos e data antes de concluir divergencia.")
                if (
                    d.modelo == "55" and origem and destino and origem != destino
                    and d.consumidor_final and d.destinatario_contribuinte is False
                    and regime in {"LUCRO REAL", "LUCRO PRESUMIDO"}
                    and not item.tem_icms_uf_dest
                ):
                    avisar("SAIDA/DIFAL", "REVISAR", "Grupo ICMSUFDest", "Ausente",
                           "Conferir incidencia/dispensa", "Venda interestadual a consumidor final nao contribuinte sem grupo DIFAL no item.",
                           "Revisar regra aplicavel, eventuais excecoes e UF antes de gerar ajuste.")
                status = (
                    "ERRO ESTRUTURAL" if any(a.nivel == "ERRO" for a in encontrados)
                    else "REVISAR" if encontrados
                    else "SEM REGRA - NAO HOMOLOGADO" if not regra_id
                    else "SEM ALERTA NAS REGRAS VERIFICADAS"
                )
                resultado.linhas.append(
                    LinhaSaida(
                        d.chave, d.modelo, numero, str(item.numero_item), produto,
                        str(item.descricao or ""), origem, destino, cfop, ncm,
                        cadastro.ncm if cadastro else "", cest,
                        cadastro.cest if cadastro else "", item.cst_icms,
                        item.cst_pis, item.cst_cofins, item.aliquota_pis,
                        item.aliquota_cofins, status, regra_id,
                    )
                )
        if resultado.itens_sem_regra:
            resultado.observacoes.append(
                "Itens sem regra contextual completa nao estao homologados; conferir base legal e cadastro."
            )
        return resultado
