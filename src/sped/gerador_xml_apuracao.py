"""Conferencia assistida da apuracao ICMS - NUNCA transmite EFD.

Sem saldo anterior, transferencias de credito, ajustes e debitos especiais
declarados/documentados, o modulo nao apresenta ICMS a recolher como definitivo.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Mapping
import re

CAMPOS_E110 = (
    "VL_TOT_DEBITOS", "VL_AJ_DEBITOS", "VL_TOT_AJ_DEBITOS",
    "VL_ESTORNOS_CRED", "VL_TOT_CREDITOS", "VL_AJ_CREDITOS",
    "VL_TOT_AJ_CREDITOS", "VL_ESTORNOS_DEB", "VL_SLD_CREDOR_ANT",
    "VL_TOT_DED", "DEB_ESP",
)
CENTAVO = Decimal("0.01")


def _decimal_positivo(valor: str | int | Decimal, campo: str) -> Decimal:
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{campo}: valor nao numerico") from exc
    if not numero.is_finite() or numero < 0:
        raise ValueError(f"{campo}: informe valor positivo ou zero")
    if numero.quantize(CENTAVO, rounding=ROUND_HALF_UP) != numero:
        raise ValueError(f"{campo}: informe ate duas casas decimais")
    return numero


@dataclass(slots=True)
class ConfirmacoesICMSXML:
    """Declaracoes por estabelecimento/competencia, ainda sem prova documental.

    Nao presumir que credito de transferencia zero zera os outros creditos
    do periodo. O numero fornecido nao comprova ausencia de credito de origem.
    """
    cnpj_empresa: str
    competencia: str
    saldo_credor_anterior_informado: str | None = None
    creditos_transferencia_por_chave: dict[str, str] = field(default_factory=dict)
    cod_fin_efd: str | None = None
    origem_cod_fin_efd: str | None = None
    efd_anterior_recepcionada: bool = False
    campos_e110_documentados: dict[str, dict[str, str]] = field(default_factory=dict)
    # Declaracoes independentes do E110, com fonte por CNPJ e competencia.
    # O usuario precisa confirmar os DOIS fechamentos: transferencia e lote.
    referencia_transferencia_revisada: str | None = None
    referencia_documentos_conciliados: str | None = None

    def __post_init__(self) -> None:
        if not re.fullmatch(r"\d{14}", re.sub(r"\D", "", self.cnpj_empresa)):
            raise ValueError("CNPJ de estabelecimento invalido")
        self.cnpj_empresa = re.sub(r"\D", "", self.cnpj_empresa)
        if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", self.competencia):
            raise ValueError("Competencia no formato MM/AAAA")

    def informar_saldo_credor_anterior(self, valor: str | int | Decimal) -> None:
        novo = f"{_decimal_positivo(valor, 'VL_SLD_CREDOR_ANT'):.2f}"
        anterior = self.campos_e110_documentados.get("VL_SLD_CREDOR_ANT")
        if anterior and anterior["valor"] != novo:
            # Uma mudanca no valor invalida a evidencia previamente declarada.
            self.campos_e110_documentados.pop("VL_SLD_CREDOR_ANT")
        self.saldo_credor_anterior_informado = novo

    def informar_campo_e110_documentado(
        self, campo: str, valor: str | int | Decimal, referencia: str,
    ) -> None:
        """Registra valor declarado e referencia de comprovacao, sem homologar."""
        if campo not in CAMPOS_E110:
            raise ValueError("Campo E110 desconhecido ou derivado; use um dos 11 campos base")
        if not isinstance(referencia, str):
            raise ValueError("E110 exige referencia documental textual")
        referencia = referencia.strip()
        if not 8 <= len(referencia) <= 200 or any(
            ord(char) < 32 or char == "|" for char in referencia
        ):
            raise ValueError("E110 exige referencia documental de 8 a 200 caracteres")
        numero = f"{_decimal_positivo(str(valor).replace(',', '.'), campo):.2f}"
        if campo == "VL_SLD_CREDOR_ANT":
            if (self.saldo_credor_anterior_informado is not None
                    and numero != self.saldo_credor_anterior_informado):
                raise ValueError("Saldo E110 nao confere com saldo anterior declarado")
            self.saldo_credor_anterior_informado = numero
        self.campos_e110_documentados[campo] = {
            "valor": numero, "referencia": referencia,
        }

    def documentar_conciliacao_e110(self, tipo: str, referencia: str) -> None:
        """Registra uma decisao expressa, nunca infere completude dos XMLs."""
        if tipo not in {"TRANSFERENCIA", "DOCUMENTOS"}:
            raise ValueError("Tipo de conciliacao E110 desconhecido")
        if not isinstance(referencia, str):
            raise ValueError("Informe a referencia documental da conciliacao E110")
        referencia = referencia.strip()
        if not 8 <= len(referencia) <= 200 or any(
            ord(c) < 32 or c == "|" for c in referencia
        ):
            raise ValueError("Referencia de conciliacao E110 invalida")
        if tipo == "TRANSFERENCIA":
            self.referencia_transferencia_revisada = referencia
        else:
            self.referencia_documentos_conciliados = referencia

    def remover_conciliacao_e110(self, tipo: str) -> None:
        if tipo == "TRANSFERENCIA":
            self.referencia_transferencia_revisada = None
        elif tipo == "DOCUMENTOS":
            self.referencia_documentos_conciliados = None
        else:
            raise ValueError("Tipo de conciliacao E110 desconhecido")

    def remover_campo_e110_documentado(self, campo: str) -> None:
        if campo not in CAMPOS_E110:
            raise ValueError("Campo E110 desconhecido")
        self.campos_e110_documentados.pop(campo, None)

    def campos_e110_com_documentacao(self) -> set[str]:
        """Comprovacoes declaradas para conferência, nao homologadas."""
        return set(self.campos_e110_documentados)

    def informar_credito_transferencia(self, chave: str, valor: str | int | Decimal) -> None:
        if not re.fullmatch(r"\d{44}", chave):
            raise ValueError("Chave NF-e de transferencia deve ter 44 digitos")
        self.creditos_transferencia_por_chave[chave] = f"{_decimal_positivo(valor, 'Credito de transferencia'):.2f}"

    def confirmar_finalidade_efd(
        self, codigo: str, *, efd_anterior_recepcionada: bool = False,
    ) -> None:
        """A finalidade vale somente para este estabelecimento e competencia.

        Uma EFD de mes anterior nao torna a EFD atual substituta. "1"
        requer declaracao explicita de arquivo anterior recepcionado para
        o mesmo estabelecimento e MES de referencia.
        """
        if codigo not in ("0", "1"):
            raise ValueError("COD_FIN deve ser 0 (original) ou 1 (substituto)")
        if codigo == "1" and efd_anterior_recepcionada is not True:
            raise ValueError("Substituto exige EFD anterior recepcionada no mesmo periodo")
        if codigo == "0" and efd_anterior_recepcionada:
            raise ValueError("Original nao pode confirmar EFD anterior no mesmo periodo")
        self.cod_fin_efd = codigo
        self.origem_cod_fin_efd = "DECLARADO_PELO_USUARIO"
        self.efd_anterior_recepcionada = codigo == "1"

    def remover_credito_transferencia(self, chave: str) -> None:
        """Remove somente o credito informado para uma chave da NF-e."""
        self.creditos_transferencia_por_chave.pop(chave, None)

    def como_dict(self) -> dict:
        return {
            "cnpj_empresa": self.cnpj_empresa,
            "competencia": self.competencia,
            "origem": "DECLARADO_PELO_USUARIO",
            "saldo_credor_anterior_informado": self.saldo_credor_anterior_informado,
            "creditos_transferencia_por_chave": dict(sorted(self.creditos_transferencia_por_chave.items())),
            "cod_fin_efd": self.cod_fin_efd,
            "origem_cod_fin_efd": self.origem_cod_fin_efd,
            "efd_anterior_recepcionada": self.efd_anterior_recepcionada,
            "campos_e110_documentados": {
                campo: dict(self.campos_e110_documentados[campo])
                for campo in sorted(self.campos_e110_documentados)
            },
            "revisao_transferencia_credito": {
                "confirmado": True, "referencia": self.referencia_transferencia_revisada,
            } if self.referencia_transferencia_revisada else None,
            "conciliacao_documental": {
                "confirmado": True, "referencia": self.referencia_documentos_conciliados,
            } if self.referencia_documentos_conciliados else None,
            "comprovacao_documental": "PENDENTE",
            "observacao": (
                "Credito zero na transferencia depende de conferir se houve "
                "credito de ICMS apropriado na origem; nao equivale a zerar "
                "VL_TOT_CREDITOS ou outros ajustes/creditos da competencia."
            ),
            "apto_gerar_efd": False,
        }

    def campos_e110_declarados(self) -> dict[str, str]:
        """Campos explicitados; nenhuma lacuna ou credito e presumido."""
        declarados = {
            campo: item["valor"] for campo, item in self.campos_e110_documentados.items()
        }
        if (self.saldo_credor_anterior_informado is not None
                and "VL_SLD_CREDOR_ANT" not in declarados):
            declarados["VL_SLD_CREDOR_ANT"] = self.saldo_credor_anterior_informado
        return declarados


@dataclass(frozen=True)
class ConferenciaICMS:
    situacao: str
    campos_confirmados: dict[str, str]
    campos_pendentes: list[str]
    total_debitos: str | None
    total_creditos: str | None
    saldo_apurado: str | None
    icms_a_recolher: str | None
    saldo_credor_transportar: str | None
    debitos_especiais: str | None
    observacoes: list[str]
    apto_gerar_efd: bool = False

    def como_dict(self) -> dict:
        return asdict(self)


def conferir_apuracao_icms(
    campos_informados: Mapping[str, str | int | Decimal],
    campos_com_documentacao: set[str] | frozenset[str],
    *,
    transferencia_credito_revisada: bool = False,
    documentos_conciliados: bool = False,
) -> ConferenciaICMS:
    """Calcula memoria SOMENTE se todos os campos E110 forem explicitados.

    Zero deve ser confirmado pelo usuario, nunca presumido pelo programa.
    Creditos de transferencia nao sao derivados de vICMS zerado na NF.
    O calculo nao equivale a validacao fiscal nem a autorizacao de TXT.
    """
    extras = set(campos_informados) - set(CAMPOS_E110)
    if extras:
        raise ValueError("Campos desconhecidos: " + ", ".join(sorted(extras)))
    valores = {
        k: _decimal_positivo(v, k) for k, v in campos_informados.items()
    }
    confirmados = set(campos_com_documentacao) & set(CAMPOS_E110)
    faltam = [campo for campo in CAMPOS_E110 if campo not in valores or campo not in confirmados]
    observacoes = [
        "Valores devem ser reconciliados com o SPED anterior e documentos da competencia.",
        "Credito transferido entre estabelecimentos exige conferencia legal e documental.",
        "Apuracao preliminar nao substitui E110/E111/E116 nem a validacao no PVA.",
    ]
    if not transferencia_credito_revisada:
        observacoes.append("PENDENTE: revisar transferencia de credito do ICMS entre MG e SP.")
    if not documentos_conciliados:
        observacoes.append("PENDENTE: reconciliar NF-e referenciadas e documentos do operador logistico.")
    if faltam:
        return ConferenciaICMS(
            situacao="INCOMPLETA",
            campos_confirmados={
                k: f"{valores[k]:.2f}" for k in CAMPOS_E110 if k in valores and k in confirmados
            },
            campos_pendentes=faltam,
            total_debitos=None,
            total_creditos=None,
            saldo_apurado=None,
            icms_a_recolher=None,
            saldo_credor_transportar=None,
            debitos_especiais=None,
            observacoes=observacoes,
        )

    # Campos do E110: ajuste e total de ajustes sao campos distintos. A fonte
    # deve garantir que nao contem o mesmo lancamento duas vezes.
    debitos = (
        valores["VL_TOT_DEBITOS"] + valores["VL_AJ_DEBITOS"]
        + valores["VL_TOT_AJ_DEBITOS"] + valores["VL_ESTORNOS_CRED"]
    )
    creditos = (
        valores["VL_TOT_CREDITOS"] + valores["VL_AJ_CREDITOS"]
        + valores["VL_TOT_AJ_CREDITOS"] + valores["VL_ESTORNOS_DEB"]
        + valores["VL_SLD_CREDOR_ANT"]
    )
    saldo = max(debitos - creditos, Decimal(0))
    deducoes = valores["VL_TOT_DED"]
    recolher = max(saldo - deducoes, Decimal(0))
    # Guia Pratico: o saldo credor a transportar inclui a deducao quando
    # (debitos - creditos - deducoes) e negativo. Nao e apenas
    # max(creditos - debitos, 0).
    transportar = max(creditos + deducoes - debitos, Decimal(0))
    deducao_maior_que_saldo = deducoes > saldo
    if deducao_maior_que_saldo:
        observacoes.append(
            "Deducao superior ao saldo devedor: confirmar permissao na "
            "legislacao da UF antes de homologar saldo credor a transportar."
        )
    if (not transferencia_credito_revisada or not documentos_conciliados
            or deducao_maior_que_saldo):
        # Pode-se simular o resultado, mas nao informar valor a recolher
        # enquanto o conjunto documental da Rota estiver pendente.
        observacoes.append("Memoria calculada apenas para simulacao; valor final bloqueado.")
        status = "SIMULACAO_PENDENTE"
        recolher_exibido = None
    else:
        status = "MEMORIA_CONFERIDA"
        recolher_exibido = f"{recolher:.2f}"
    return ConferenciaICMS(
        situacao=status,
        campos_confirmados={k: f"{valores[k]:.2f}" for k in CAMPOS_E110},
        campos_pendentes=[],
        total_debitos=f"{debitos:.2f}",
        total_creditos=f"{creditos:.2f}",
        saldo_apurado=f"{saldo:.2f}",
        icms_a_recolher=recolher_exibido,
        saldo_credor_transportar=f"{transportar:.2f}",
        debitos_especiais=f"{valores['DEB_ESP']:.2f}",
        observacoes=observacoes,
    )


def obter_cod_fin_efd_confirmado(
    confirmacoes: Mapping[str, object] | None, *, cnpj: str, competencia: str,
) -> str:
    """Retorna a finalidade confirmada, ou vazio; nunca usa mes anterior."""
    dados = confirmacoes or {}
    if not isinstance(dados, Mapping):
        raise ValueError("Confirmacoes COD_FIN devem ser objeto")
    codigo = dados.get("cod_fin_efd")
    if codigo is None:
        return ""
    if (dados.get("cnpj_empresa") != cnpj
            or dados.get("competencia") != competencia):
        raise ValueError("COD_FIN confirmado para outro CNPJ ou competencia")
    if codigo not in ("0", "1") or dados.get("origem_cod_fin_efd") != "DECLARADO_PELO_USUARIO":
        raise ValueError("COD_FIN nao confirmado validamente")
    if codigo == "1" and dados.get("efd_anterior_recepcionada") is not True:
        raise ValueError("COD_FIN substituto exige declaracao de EFD recepcionada")
    if codigo == "0" and dados.get("efd_anterior_recepcionada") is True:
        raise ValueError("COD_FIN original conflita com declaracao de EFD anterior")
    return codigo
