"""Tela de pre-escrituracao EFD ICMS/IPI a partir de XMLs.

Fase experimental: consulta, previa JSON e rascunho TXT NAO TRANSMITIR.
Integracao independente do SPED Inteligente para evitar regressao.
"""
from __future__ import annotations

from datetime import datetime
from copy import deepcopy
import json
import hashlib
from pathlib import Path
from tkinter import (
    BOTH, END, LEFT, RIGHT, X, Y, Canvas, Frame, Label, Listbox, Scrollbar,
    BooleanVar, StringVar, Text, Toplevel, filedialog, messagebox, simpledialog, ttk,
)

from src.sped.gerador_xml_importacao_difal_pva import (preparar_proposta_difal_pva, preparar_rascunho_e310_pva)
from src.sped.gerador_xml_gnre_planilha import (
    preparar_conciliacao_gnre_planilha, formatar_conciliacao_gnre_planilha,
)
from src.sped.gerador_xml_gnre_e316_lote import preparar_importacao_e316_gnre_revisada
from src.sped.gerador_xml_e310_simples_lote import preparar_e310_simplificado_lote
from src.sped.gerador_xml_conciliacao_e310_e316 import (
    preparar_conferencia_e310_e316_por_uf,
    formatar_conferencia_e310_e316_por_uf,
)
from src.sped.gerador_xml_0005_pva import propor_complemento_0005_pva
from src.sped.gerador_xml_importacao_d190_pva import preparar_correcoes_d190_pva
from src.sped.gerador_xml_e110_lote_pva import preparar_e110_lote_pva
from src.sped.gerador_xml_e110_lote_local import (
    preparar_e110_lote_sem_pva, calcular_proposta_debitos_xml, GRUPO_POR_CAMPO,
)
from src.sped.gerador_xml_apuracao_automatica import (
    preparar_apuracao_automatica, registrar_propostas_apuracao,
    formatar_apuracao_automatica,
)
from src.sped.gerador_xml_auditoria_entradas import (
    auditar_icms_entradas, formatar_auditoria_entradas,
)
from src.sped.gerador_xml_blocos_pva_lote import propor_blocos_auxiliares_pva
from src.sped.gerador_xml_importacao_cadastro_e116_pva import (
    propor_cadastro_efd_pva, propor_e116_pva,
)
from src.sped.gerador_xml_referencia_pva import ler_referencia_pva, formatar_referencia_pva, formatar_conferencia_previa_x_pva, formatar_conferencia_e110_d190_pva
from src.sped.gerador_xml_previa import PreviaSpedXML, montar_previa_sped_xml
from src.sped.gerador_xml_txt_rascunho import salvar_rascunho_txt
from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML, conferir_apuracao_icms, CAMPOS_E110
from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar
from src.sped.gerador_xml_sessao import carregar_estado_teste
from src.sped.gerador_xml_reaproveitar_0200 import (
    propor_reaproveitamento_0200, aplicar_reaproveitamento_0200,
)
from src.sped.gerador_xml_autosessao import (salvar_progresso, recuperar_progresso, ultimo_progresso)
from src.sped.gerador_xml_competencia_mensal import preparar_cadastro_mes_seguinte
from src.sped.gerador_xml_cte import TRATAMENTOS_CREDITO_CTE, sugerir_ctes_credito_a_conferir
from src.sped.gerador_xml_credito_cte import montar_painel_conferencia_cte
from src.sped.gerador_xml_conciliacao_creditos_e110 import auditar_origens_credito_e110, formatar_auditoria_origens_credito_e110
from src.sped.gerador_xml_difal import formatar_painel_difal_nfe
from src.sped.gerador_xml_e300_e310_e316 import (modelo_conferencia_difal, preparar_e300_e310_e316, formatar_painel_e300, CAMPOS_E310, CODIGOS_E316)
from src.sped.gerador_xml_frete_ml import conciliar_fretes_ml, formatar_painel_fretes_ml
from src.sped.gerador_xml_datas_cte import sugerir_datas_cte_emissao
from src.sped.gerador_xml_datas_nfe_lote import agrupar_datas_nfe_entrada_emissao
from src.sped.gerador_xml_datas_cte_pva import preparar_datas_cte_pva
from src.sped.gerador_xml_pre_apuracao_e110 import montar_pre_apuracao_e110
from src.sped.gerador_xml_bloco_e import montar_memoria_e110_rascunho, formatar_checklist_e110_para_tela
from src.sped.gerador_xml_e111_e116 import preparar_e111_e116, formatar_painel_e111_e116
from src.sped.gerador_xml_conciliacao_bloco_e import diagnosticar_conciliacao_bloco_e, formatar_conciliacao_bloco_e
from src.sped.gerador_xml_painel_fechamento import consolidar_bloqueios_sped_xml, formatar_bloqueios_sped_xml
from src.sped.gerador_xml_aplicabilidade_blocos import (analisar_aplicabilidade_blocos, formatar_painel_aplicabilidade, SITUACOES_POR_BLOCO, preparar_revisao_blocos_lote, preparar_indicadores_1010)
from src.sped.gerador_xml_montagem_integrada import (diagnosticar_montagem_integrada, formatar_montagem_integrada)
from src.sped.gerador_xml_exportacao_integral import (preparar_exportacao_integral, formatar_pre_validacao_integral, salvar_txt_teste_pva, conferir_requisitos_teste_pva, formatar_requisitos_teste_pva)
from src.sped.gerador_xml_auditoria_cde import auditar_registros_cde, formatar_auditoria_cde
from src.sped.gerador_xml_auditoria_previa_historica import (auditar_arquivo_previa_historica, formatar_auditoria_previa_historica)
from src.sped.gerador_xml_consolidacao_cde import consolidar_auditoria_com_correcoes, formatar_consolidacao_cde
from src.sped.gerador_xml_triagem_pendencias import formatar_triagem_prioritaria_efd
from src.sped.gerador_xml_correcoes_cde import (CAMPOS_CORRIGIVEIS, criar_correcao_cde, criar_correcoes_cst_d190_lote, criar_correcoes_calculo_d190_lote, aplicar_correcoes_cde, validar_correcoes_cde)
from src.sped.gerador_xml_d190_sem_credito_lote import preparar_correcao_d190_sem_credito_lote
from src.sped.gerador_xml_cancelamento_cte import importar_cancelamento_cte_documentado
from src.sped.gerador_xml_txt_rascunho import _dados
from src.sped.gerador_xml_catalogo import (
    codigos_revenda_transferencia, aplicar_tipos_item_confirmados,
    aplicar_descricoes_unidades_confirmadas, conferir_catalogo_olist_compartilhado,
)
from .estilos import COR_CARD, COR_FUNDO, COR_PRIMARIA, COR_TEXTO, FONTE_NORMAL
from .layout_responsivo import dimensionar_janela


class JanelaGeradorSPEDXML(Toplevel):
    """Previa de documentos e registros, sem alterar SPEDs existentes."""

    UFS = (
        "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
        "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
        "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
    )

    def __init__(self, master=None, *, restaurar_automaticamente=True):
        super().__init__(master)
        self.title("FiscalPro - Gerador de SPED por XML (pre-escrituracao)")
        dimensionar_janela(self, 1300, 850, 980, 620)
        self.configure(bg=COR_FUNDO)
        self.cnpj_var = StringVar(master=self)
        self.competencia_var = StringVar(master=self, value=datetime.now().strftime("%m/%Y"))
        self.uf_var = StringVar(master=self, value="")
        self.status_var = StringVar(master=self, value="Selecione a empresa e os XMLs.")
        self.resumo_var = StringVar(master=self, value="Nenhuma previa gerada.")
        self.filtro_documentos_var = StringVar(master=self)
        self.tipo_documentos_var = StringVar(master=self, value="Todos")
        self._linhas_documentos = []
        self.fontes: list[str] = []
        self.planilha_fretes_ml: str = ""
        self.datas_entrada: dict[str, str] = {}
        self.classificacoes_credito_cte: dict[str, str] = {}
        self.custeio_frete_cte_declarado: dict[str, str] = {}
        self.tipos_item_confirmados: dict[str, dict[str, str]] = {}
        self.reaproveitamento_0200_por_periodo: dict[tuple[str, str], dict[str, object]] = {}
        self.descricoes_unidades_confirmadas: dict[str, str] = {}
        self.conferencia_catalogo_olist: dict[str, object] = {}
        self.previa: PreviaSpedXML | None = None
        self.referencia_pva = None
        self.cadastro_por_periodo: dict[tuple[str, str], CadastroEFDPreliminar] = {}
        self.confirmacoes_por_periodo: dict[tuple[str, str], ConfirmacoesICMSXML] = {}
        self.bloco_e_por_periodo: dict[tuple[str, str], dict[str, object]] = {}
        self.difal_por_periodo: dict[tuple[str, str], dict[str, object]] = {}
        self.aplicabilidade_por_periodo: dict[tuple[str, str], dict[str, object]] = {}
        self.correcoes_cde_por_periodo: dict[tuple[str, str], dict[str, object]] = {}
        self.cancelamentos_cte_por_periodo: dict[tuple[str, str], dict[str, object]] = {}
        self._criar_interface()
        self._ultimo_progresso_hash: str | None = None
        self._restaurando_progresso = False
        self._falha_progresso_avisada = False
        self.protocol("WM_DELETE_WINDOW", self._fechar_com_progresso)
        if restaurar_automaticamente:
            self.after_idle(self._oferecer_retomada_auto)
        self.after(15000, self._salvamento_periodico)

    def _criar_interface(self) -> None:
        faixa = Frame(self, bg=COR_PRIMARIA)
        faixa.pack(fill=X)
        Label(
            faixa, text="Gerador de SPED por XML - pre-escrituracao",
            bg=COR_PRIMARIA, fg="white", font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w", padx=16, pady=(9, 1))
        Label(
            faixa,
            text="Conferencia de XMLs e registros candidatos. NAO gera TXT para transmissao.",
            bg=COR_PRIMARIA, fg="white", font=("Segoe UI", 9),
        ).pack(anchor="w", padx=17, pady=(0, 10))

        dados = ttk.LabelFrame(self, text="1. Estabelecimento e competencia", padding=(10, 8))
        dados.pack(fill=X, padx=12, pady=(10, 4))
        ttk.Label(dados, text="CNPJ do estabelecimento").grid(row=0, column=0, sticky="w")
        ttk.Label(dados, text="Competencia (MM/AAAA)").grid(row=0, column=1, sticky="w", padx=(12, 0))
        ttk.Label(dados, text="UF do estabelecimento").grid(row=0, column=2, sticky="w", padx=(12, 0))
        ttk.Entry(dados, textvariable=self.cnpj_var, width=24).grid(
            row=1, column=0, sticky="ew", pady=(3, 0),
        )
        ttk.Entry(dados, textvariable=self.competencia_var, width=16).grid(
            row=1, column=1, sticky="ew", padx=(12, 0), pady=(3, 0),
        )
        ttk.Combobox(
            dados, textvariable=self.uf_var, values=self.UFS, state="readonly", width=10,
        ).grid(row=1, column=2, sticky="ew", padx=(12, 0), pady=(3, 0))
        dados.columnconfigure(0, weight=2)
        dados.columnconfigure(1, weight=1)
        dados.columnconfigure(2, weight=1)

        fontes = ttk.LabelFrame(self, text="2. Fontes XML / ZIP", padding=(8, 6))
        fontes.pack(fill=X, padx=12, pady=4)
        self.lista_fontes = Listbox(fontes, selectmode="extended", height=3)
        self.lista_fontes.grid(row=0, column=0, rowspan=3, sticky="nsew", padx=(0, 8))
        ttk.Button(fontes, text="Adicionar XML/ZIP", command=self.adicionar_arquivos).grid(
            row=0, column=1, sticky="ew", pady=1,
        )
        ttk.Button(fontes, text="Adicionar pasta", command=self.adicionar_pasta).grid(
            row=1, column=1, sticky="ew", pady=1,
        )
        ttk.Button(fontes, text="Remover selecionados", command=self.remover_fontes).grid(
            row=2, column=1, sticky="ew", pady=1,
        )
        fontes.columnconfigure(0, weight=1)
        fontes.columnconfigure(1, minsize=190)

        # A rotina da usuaria deve caber em quatro acoes claras.
        # Todos os comandos tecnicos anteriores continuam no painel avancado.
        botoes_estilo = ttk.Style(self)
        botoes_estilo.configure(
            "FiscalPro.Gerador.Passo.TButton",
            padding=(9, 10), font=("Segoe UI", 10, "bold"),
        )
        fluxo = ttk.LabelFrame(self, text="3. Fluxo rapido para testar no PVA", padding=(8, 8))
        fluxo.pack(fill=X, padx=12, pady=(7, 2))
        ttk.Button(
            fluxo, text="1. Conferir XMLs", command=self.gerar_previa,
            style="FiscalPro.Gerador.Passo.TButton",
        ).grid(row=0, column=0, padx=4, sticky="ew")
        self.btn_txt = ttk.Button(
            fluxo, text="2. Gerar TXT de teste", command=self.iniciar_teste_pva_rapido,
            style="FiscalPro.Gerador.Passo.TButton", state="disabled",
        )
        self.btn_txt.grid(row=0, column=1, padx=4, sticky="ew")
        ttk.Button(
            fluxo, text="3. Conferir TXT do PVA", command=self.importar_referencia_pva,
            style="FiscalPro.Gerador.Passo.TButton",
        ).grid(row=0, column=2, padx=4, sticky="ew")
        self.btn_montagem_integrada = ttk.Button(
            fluxo, text="4. Ver pendencias", command=self.conferir_montagem_integrada,
            style="FiscalPro.Gerador.Passo.TButton", state="disabled",
        )
        self.btn_montagem_integrada.grid(row=0, column=3, padx=4, sticky="ew")
        for coluna in range(4):
            fluxo.columnconfigure(coluna, weight=1)
        ttk.Label(
            fluxo,
            text="TXT de teste = diagnostico no PVA. Nao assinar ou transmitir "
                 "antes de concluir a competencia e a revisao fiscal.",
        ).grid(row=1, column=0, columnspan=4, sticky="w", padx=5, pady=(6, 0))

        apoio = Frame(self, bg=COR_FUNDO)
        apoio.pack(fill=X, padx=12, pady=(2, 5))
        ttk.Button(
            apoio, text="Retomar sessao", command=self.retomar_teste_json,
        ).pack(side=LEFT)
        self.btn_exportar = ttk.Button(
            apoio, text="Salvar previa JSON", command=self.exportar_json, state="disabled",
        )
        self.btn_exportar.pack(side=LEFT, padx=(6, 0))
        ttk.Button(
            apoio, text="Iniciar proximo mes", command=self.iniciar_proximo_mes,
        ).pack(side=LEFT, padx=(6, 0))
        ttk.Button(
            apoio, text="Ferramentas avancadas...",
            command=self._abrir_ferramentas_avancadas,
        ).pack(side=LEFT, padx=(6, 0))

        # Cada ferramenta tecnica possui uma categoria e continua disponivel.
        # Nao remover botoes, confirmacoes nem referencias usadas por outros metodos.
        self.janela_ferramentas = Toplevel(self)
        self.janela_ferramentas.title("FiscalPro - Ferramentas avancadas do SPED")
        self.janela_ferramentas.geometry("1060x620")
        self.janela_ferramentas.withdraw()
        self.janela_ferramentas.protocol(
            "WM_DELETE_WINDOW", self.janela_ferramentas.withdraw,
        )
        abas_tecnicas = ttk.Notebook(self.janela_ferramentas)
        abas_tecnicas.pack(fill=BOTH, expand=True, padx=10, pady=10)
        aba_docs = Frame(abas_tecnicas, bg=COR_FUNDO)
        aba_cte = Frame(abas_tecnicas, bg=COR_FUNDO)
        aba_icms = Frame(abas_tecnicas, bg=COR_FUNDO)
        aba_difal = Frame(abas_tecnicas, bg=COR_FUNDO)
        aba_pva = Frame(abas_tecnicas, bg=COR_FUNDO)
        abas_tecnicas.add(aba_docs, text="Documentos e cadastros")
        abas_tecnicas.add(aba_cte, text="CT-e e C/D")
        abas_tecnicas.add(aba_icms, text="ICMS / E110 / E116")
        abas_tecnicas.add(aba_difal, text="DIFAL e GNRE")
        abas_tecnicas.add(aba_pva, text="Retorno PVA e blocos")

        def grupo_avancado(aba, titulo, definicoes):
            """Grade de tres colunas; comandos preservados e sem corte horizontal."""
            quadro = ttk.LabelFrame(aba, text=titulo, padding=(8, 8))
            quadro.pack(fill=X, padx=10, pady=(10, 3))
            for indice, (texto, comando, identificador) in enumerate(definicoes):
                botao = ttk.Button(
                    quadro, text=texto, command=comando,
                    state="disabled" if identificador else "normal",
                )
                botao.grid(
                    row=indice // 3, column=indice % 3,
                    sticky="ew", padx=4, pady=4,
                )
                if identificador:
                    setattr(self, identificador, botao)
            for coluna in range(3):
                quadro.columnconfigure(coluna, weight=1)

        grupo_avancado(aba_docs, "Cadastro e fontes complementares", [
            ("Confirmar saldo anterior", self.confirmar_saldo_anterior, None),
            ("Importar cadastro EFD", self.importar_cadastro_efd, None),
            ("Conciliação Mercado Livre (Excel)", self.importar_conciliacao_frete_ml, None),
            ("Confirmar finalidade 0000", self.confirmar_finalidade_efd, None),
            ("Reaproveitar 0200 do mes anterior", self.reaproveitar_0200_anterior, None),
            ("Unidade 0190 (UNID)", self.confirmar_descricao_unid, "btn_descricao_unid"),
        ])
        grupo_avancado(aba_docs, "NF-e, transferencias e datas", [
            ("Confirmar data de entrada", self.confirmar_data_entrada, "btn_data"),
            ("Datas NF-e por CFOP/dia (lote)", self.confirmar_datas_nfe_lote, "btn_datas_nfe_lote"),
            ("Confirmar revenda NF-e 329", self.confirmar_revenda_transferencia, "btn_revenda_transferencia"),
            ("Credito da transferencia", self.confirmar_credito_transferencia, "btn_credito_transf"),
            ("Auditar previa JSON antiga", self.auditar_json_historico, None),
        ])

        grupo_avancado(aba_cte, "Conferencia de CT-e e frete", [
            ("Classificar credito CT-e", self.classificar_credito_cte, "btn_credito_cte"),
            ("Custeio frete CT-e", self.confirmar_custeio_frete_cte, "btn_custeio_cte"),
            ("Datas CT-e do XML (lote)", self.confirmar_datas_cte_lote, "btn_datas_cte_lote"),
            ("Conciliar datas CT-e com PVA", self.conciliar_datas_cte_pva_lote, None),
            ("Credito CT-e a conferir (lote)", self.classificar_ctes_credito_lote, "btn_cte_credito_lote"),
            ("Importar cancelamento CT-e", self.importar_cancelamento_cte, None),
        ])
        grupo_avancado(aba_cte, "Correcoes C/D documentadas", [
            ("Corrigir C190/D100/D190", self.corrigir_cde, None),
            ("CST 000 CT-e (lote)", self.confirmar_cst_d190_lote, None),
            ("Calcular BC/ICMS D190 (lote)", self.calcular_d190_lote, None),
            ("Revisar 5 CT-e sem credito (lote)", self.revisar_cte_sem_credito_lote, None),
            ("Importar D190 do PVA (lote)", self.importar_d190_pva_lote, None),
            ("Retirar ultima correcao C/D", self.retirar_correcao_cde, None),
        ])
        ttk.Label(
            aba_cte,
            text="Conferir o tratamento fiscal: CST e base CT-e nao geram credito automaticamente.",
        ).pack(anchor="w", padx=16, pady=(8, 2))

        grupo_avancado(aba_icms, "Apuracao do ICMS proprio", [
            ("Apuracao automatica ICMS (painel)", self.abrir_apuracao_automatica, None),
            ("Investigar R$ 3,13 CT-e/E110", self.conferir_origens_credito_e110, None),
            ("Auditar ICMS entradas (lote)", self.abrir_auditoria_entradas, None),
            ("E110 sem PVA (lote)", self.revisar_e110_local_lote, None),
            ("E110 do PVA (lote)", self.revisar_e110_pva_lote, None),
            ("Informar campo E110", self.confirmar_campo_e110, None),
            ("Retirar comprovacao E110", self.remover_campo_e110, None),
            ("Conciliar E110 e documentos", self.confirmar_conciliacoes_e110, None),
        ])
        grupo_avancado(aba_icms, "Ajustes e obrigacoes (Bloco E)", [
            ("Adicionar E111", self.adicionar_e111, None),
            ("Adicionar E116", self.adicionar_e116, None),
            ("Revisar ajustes E111", self.revisar_e111, None),
            ("Revisar obrigacoes E116", self.revisar_e116, None),
            ("Excluir ultimo lancamento E", self.excluir_ultimo_bloco_e, None),
        ])

        grupo_avancado(aba_difal, "Conferencia em lote (preferencial)", [
            ("Conferir GNRE Excel", self.conferir_gnre_planilha, None),
            ("Importar E316 revisado", self.importar_e316_gnre_revisada_lote, None),
            ("Conferir E310 x E316 por UF", self.conferir_e310_e316_por_uf, None),
            ("Importar E310 assistido", self.importar_e310_assistido_lote, None),
        ])
        grupo_avancado(aba_difal, "Revisao individual (somente excecoes)", [
            ("Preencher campo E310", self.preencher_e310_uf, None),
            ("Adicionar guia E316", self.adicionar_e316_uf, None),
            ("Revisar DIFAL/FCP por UF", self.revisar_difal_uf, None),
        ])

        grupo_avancado(aba_pva, "Complementos a partir do TXT do PVA", [
            ("Rascunho E310 do PVA (sem aprovar)", self.importar_rascunho_e310_pva, None),
            ("Importar DIFAL revisado", self.importar_difal_pva_lote, None),
            ("Complemento 0005 do PVA", self.importar_0005_pva, None),
            ("Cadastro / E116 do PVA", self.importar_cadastro_e116_pva_lote, None),
            ("Blocos G/H/K/1 do PVA", self.revisar_blocos_pva_lote, None),
        ])
        grupo_avancado(aba_pva, "Aplicabilidade dos blocos", [
            ("Revisar G/H/K/1 em conjunto", self.revisar_aplicabilidade_lote, None),
            ("Revisar blocos individualmente", self.revisar_aplicabilidade, None),
            ("Conferir indicadores 1010", self.conferir_indicadores_1010, None),
        ])
        ttk.Label(
            aba_pva,
            text="TXT do PVA e fonte de comparacao. Nao presumir ajustes nem creditos.",
        ).pack(anchor="w", padx=16, pady=(8, 2))

        Label(
            self, textvariable=self.resumo_var, bg=COR_CARD, fg=COR_TEXTO,
            anchor="w", justify="left", font=FONTE_NORMAL,
        ).pack(fill=X, padx=12, pady=(6, 4), ipady=7, ipadx=8)

        abas = ttk.Notebook(self)
        abas.pack(fill=BOTH, expand=True, padx=12, pady=(0, 4))
        aba_docs = Frame(abas, bg=COR_FUNDO)
        aba_pend = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_docs, text="Documentos")
        abas.add(aba_pend, text="Pendencias e bloqueios")
        aba_auditoria_cde = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_auditoria_cde, text="Auditoria C/D/E")
        self.txt_auditoria_cde = Text(aba_auditoria_cde, wrap="word", font=("Consolas", 10))
        barra_cde = ttk.Scrollbar(aba_auditoria_cde, command=self.txt_auditoria_cde.yview)
        self.txt_auditoria_cde.configure(yscrollcommand=barra_cde.set)
        self.txt_auditoria_cde.pack(side=LEFT, fill=BOTH, expand=True)
        barra_cde.pack(side=RIGHT, fill=Y)
        self._set_texto_auditoria_cde("Gere uma previa para auditar C100/C170/C190, D100/D190 e E110.")

        aba_referencia_pva = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_referencia_pva, text="TXT corrigido no PVA")
        self.txt_referencia_pva = Text(
            aba_referencia_pva, wrap="word", font=("Consolas", 10)
        )
        barra_referencia = ttk.Scrollbar(
            aba_referencia_pva, command=self.txt_referencia_pva.yview
        )
        self.txt_referencia_pva.configure(yscrollcommand=barra_referencia.set)
        self.txt_referencia_pva.pack(side=LEFT, fill=BOTH, expand=True)
        barra_referencia.pack(side=RIGHT, fill=Y)
        self._set_texto_referencia_pva(
            "Importe o TXT corrigido no PVA no botao 2 para conferir sem alterar a previa."
        )
        self.abas_resultados = abas
        self.aba_referencia_pva = aba_referencia_pva

        aba_difal = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_difal, text="Conferencia DIFAL/FCP")
        self.aba_difal_resultados = aba_difal
        self.txt_difal = Text(aba_difal, wrap="word", font=("Consolas", 10))
        barra_difal = ttk.Scrollbar(aba_difal, command=self.txt_difal.yview)
        self.txt_difal.configure(yscrollcommand=barra_difal.set)
        self.txt_difal.pack(side=LEFT, fill=BOTH, expand=True)
        barra_difal.pack(side=RIGHT, fill=Y)
        self._set_texto_difal("Gere a previa para conferir DIFAL/FCP por NF-e e UF.")

        aba_ctes = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_ctes, text="Conferencia CT-e")
        self.txt_ctes = Text(aba_ctes, wrap="word", font=("Consolas", 10))
        barra_ctes = ttk.Scrollbar(aba_ctes, command=self.txt_ctes.yview)
        self.txt_ctes.configure(yscrollcommand=barra_ctes.set)
        self.txt_ctes.pack(side=LEFT, fill=BOTH, expand=True)
        barra_ctes.pack(side=RIGHT, fill=Y)
        self._set_texto_ctes("Gere a previa para conferir os CT-e por chave.")

        aba_ml = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_ml, text="Conciliação fretes ML")
        self.aba_ml_resultados = aba_ml
        self.txt_frete_ml = Text(aba_ml, wrap="word", font=("Consolas", 10))
        barra_ml = ttk.Scrollbar(aba_ml, command=self.txt_frete_ml.yview)
        self.txt_frete_ml.configure(yscrollcommand=barra_ml.set)
        self.txt_frete_ml.pack(side=LEFT, fill=BOTH, expand=True)
        barra_ml.pack(side=RIGHT, fill=Y)
        self._set_texto_frete_ml("Selecione a planilha ML e gere a prévia. Não atribuir créditos automaticamente.")

        aba_e110 = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_e110, text="Checklist Bloco E")
        self.txt_e110 = Text(aba_e110, wrap="word", font=("Consolas", 10))
        barra_e110 = ttk.Scrollbar(aba_e110, command=self.txt_e110.yview)
        self.txt_e110.configure(yscrollcommand=barra_e110.set)
        self.txt_e110.pack(side=LEFT, fill=BOTH, expand=True)
        barra_e110.pack(side=RIGHT, fill=Y)
        self._set_texto_e110("Gere uma previa para consultar o checklist documental do E110.")

        aba_ajustes = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_ajustes, text="Ajustes E111 / E116")
        self.txt_ajustes_e = Text(aba_ajustes, wrap="word", font=("Consolas", 10))
        barra_ajustes = ttk.Scrollbar(aba_ajustes, command=self.txt_ajustes_e.yview)
        self.txt_ajustes_e.configure(yscrollcommand=barra_ajustes.set)
        self.txt_ajustes_e.pack(side=LEFT, fill=BOTH, expand=True)
        barra_ajustes.pack(side=RIGHT, fill=Y)
        self._set_texto_ajustes_e("Informe os ajustes e recolhimentos documentados, sem presumir valores.")

        aba_aplicabilidade = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_aplicabilidade, text="Aplicabilidade B/G/H/K/1")
        self.txt_aplicabilidade = Text(aba_aplicabilidade, wrap="word", font=("Consolas", 10))
        barra_aplicabilidade = ttk.Scrollbar(aba_aplicabilidade, command=self.txt_aplicabilidade.yview)
        self.txt_aplicabilidade.configure(yscrollcommand=barra_aplicabilidade.set)
        self.txt_aplicabilidade.pack(side=LEFT, fill=BOTH, expand=True)
        barra_aplicabilidade.pack(side=RIGHT, fill=Y)
        self._set_texto_aplicabilidade("Aguardando revisao documental por empresa e competencia.")

        aba_montagem = Frame(abas, bg=COR_FUNDO)
        abas.add(aba_montagem, text="Montagem integrada")
        self.aba_montagem_integrada = aba_montagem
        self.txt_montagem_integrada = Text(aba_montagem, wrap="word", font=("Consolas", 10))
        barra_montagem = ttk.Scrollbar(aba_montagem, command=self.txt_montagem_integrada.yview)
        self.txt_montagem_integrada.configure(yscrollcommand=barra_montagem.set)
        self.txt_montagem_integrada.pack(side=LEFT, fill=BOTH, expand=True)
        barra_montagem.pack(side=RIGHT, fill=Y)
        self._set_texto_montagem_integrada("Gere a previa, depois confira a estrutura integrada. NAO TRANSMITIR.")

        pesquisa_docs = ttk.Frame(aba_docs)
        pesquisa_docs.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(pesquisa_docs, text="Localizar numero ou chave:").pack(side=LEFT)
        entrada_busca = ttk.Entry(pesquisa_docs, textvariable=self.filtro_documentos_var, width=27)
        entrada_busca.pack(side=LEFT, padx=(5, 8))
        entrada_busca.bind("<KeyRelease>", lambda _ev: self._aplicar_filtro_documentos())
        ttk.Label(pesquisa_docs, text="Documento:").pack(side=LEFT)
        seletor_docs = ttk.Combobox(
            pesquisa_docs, textvariable=self.tipo_documentos_var,
            values=("Todos", "CT-e", "NF-e"), state="readonly", width=9,
        )
        seletor_docs.pack(side=LEFT, padx=(5, 8))
        seletor_docs.bind("<<ComboboxSelected>>", lambda _ev: self._aplicar_filtro_documentos())
        ttk.Button(pesquisa_docs, text="Limpar filtro",
                   command=self._limpar_filtro_documentos).pack(side=LEFT)
        self.contador_documentos_var = StringVar(master=self, value="0 documentos")
        ttk.Label(pesquisa_docs, textvariable=self.contador_documentos_var).pack(side=LEFT, padx=(10, 0))

        campos = ("operacao", "numero", "dt_doc", "dt_es", "cfops", "valor", "situacao", "chave")
        self.tabela = ttk.Treeview(aba_docs, columns=campos, show="headings", height=14)
        titulos = {
            "operacao": "Entrada/Saida", "numero": "NF-e", "dt_doc": "Emissao",
            "dt_es": "Entrada", "cfops": "CFOP (previa)", "valor": "Valor R$",
            "situacao": "Situacao", "chave": "Chave",
        }
        larguras = {
            "operacao": 100, "numero": 78, "dt_doc": 97, "dt_es": 97,
            "cfops": 130, "valor": 110, "situacao": 190, "chave": 355,
        }
        for campo in campos:
            self.tabela.heading(campo, text=titulos[campo])
            self.tabela.column(campo, width=larguras[campo], anchor="w" if campo in ("situacao", "chave") else "center")
        barra_y = ttk.Scrollbar(aba_docs, orient="vertical", command=self.tabela.yview)
        barra_x = ttk.Scrollbar(aba_docs, orient="horizontal", command=self.tabela.xview)
        self.tabela.configure(yscrollcommand=barra_y.set, xscrollcommand=barra_x.set)
        self.tabela.grid(row=1, column=0, sticky="nsew")
        barra_y.grid(row=1, column=1, sticky="ns")
        barra_x.grid(row=2, column=0, sticky="ew")
        aba_docs.rowconfigure(1, weight=1)
        aba_docs.columnconfigure(0, weight=1)
        self.tabela.bind("<<TreeviewSelect>>", lambda _evento: self._atualizar_botao_data())

        self.txt_pendencias = Text(aba_pend, wrap="word", font=("Consolas", 10))
        barra_pend = ttk.Scrollbar(aba_pend, command=self.txt_pendencias.yview)
        self.txt_pendencias.configure(yscrollcommand=barra_pend.set)
        self.txt_pendencias.pack(side=LEFT, fill=BOTH, expand=True)
        barra_pend.pack(side=RIGHT, fill=Y)
        self._set_texto_pendencias(
            "Nenhuma previa gerada.\n\n"
            "O SPED TXT so podera ser liberado com cadastros completos, "
            "apuracao de ICMS/IPI e validacao oficial no PVA."
        )
        Label(
            self, textvariable=self.status_var, bg=COR_FUNDO, fg=COR_TEXTO,
            anchor="w", font=("Segoe UI", 9),
        ).pack(fill=X, padx=13, pady=(0, 8))


    def _abrir_ferramentas_avancadas(self) -> None:
        """Exibe os controles tecnicos sem roubar a area dos resultados."""
        self.janela_ferramentas.deiconify()
        self.janela_ferramentas.lift()
        self.janela_ferramentas.focus_set()

    def _set_texto_referencia_pva(self, texto: str) -> None:
        self.txt_referencia_pva.configure(state="normal")
        self.txt_referencia_pva.delete("1.0", END)
        self.txt_referencia_pva.insert("1.0", texto)
        self.txt_referencia_pva.configure(state="disabled")

    def importar_referencia_pva(self) -> None:
        """Conferencia dos totais de TXT do PVA - jamais modifica declaracoes."""
        caminho = filedialog.askopenfilename(
            parent=self, title="Selecionar TXT corrigido e exportado pelo PVA",
            filetypes=[("TXT EFD", "*.txt"), ("Todos os arquivos", "*.*")],
        )
        if not caminho:
            return
        try:
            referencia = ler_referencia_pva(
                caminho,
                cnpj_esperado=self.cnpj_var.get(),
                competencia_esperada=self.competencia_var.get(),
                uf_esperada=self.uf_var.get(),
            )
        except (OSError, ValueError) as exc:
            messagebox.showerror("TXT PVA invalido", str(exc), parent=self)
            return
        self.referencia_pva = referencia
        self._set_texto_referencia_pva(formatar_referencia_pva(referencia))
        self.abas_resultados.select(self.aba_referencia_pva)
        self.status_var.set(
            "Referencia PVA conferida em modo leitura; nenhum lancamento foi alterado."
        )

    def revisar_blocos_pva_lote(self) -> None:
        """Registra aplicabilidade revisada com base nos blocos do TXT PVA."""
        if self.previa is None or self.referencia_pva is None:
            messagebox.showwarning(
                "Faltam fontes",
                "Gere a previa XML e importe o TXT do PVA antes de revisar blocos.",
                parent=self,
            )
            return
        ref = self.referencia_pva
        if (self.previa.cnpj, self.previa.competencia, self.previa.uf) != (
            ref.cnpj, ref.competencia, ref.uf,
        ):
            messagebox.showerror(
                "Referencia divergente",
                "TXT PVA pertence a outro CNPJ, competencia ou UF.",
                parent=self,
            )
            return
        situacoes = []
        for bloco in ("G", "H", "K", "1"):
            dados = ref.blocos_auxiliares.get(bloco) or {}
            extras = dados.get("registros_adicionais") or []
            situacoes.append(
                f"{bloco}: IND={dados.get('indicador') or '?'}; "
                f"adicionais={', '.join(extras) if extras else 'nenhum no TXT'}"
            )
        texto = (
            f"CNPJ {ref.cnpj} | {ref.competencia} | {ref.uf}\n\n"
            + "\n".join(situacoes)
            + "\n\nO TXT sozinho nao comprova que G/H/K/1 nao tenham "
            "registros exigiveis. Verifique CIAP, inventario, RCPE, "
            "registro 1010 e demais obrigacoes para a competencia.\n\n"
            "Apos conferencia fiscal real, confirma a revisao destes blocos? "
            "Itens que nao puderem ser comprovados continuarao pendentes."
        )
        if not messagebox.askyesno(
            "Revisar blocos G/H/K/1 do PVA",
            texto, default="no", icon="warning", parent=self,
        ):
            return
        doc = simpledialog.askstring(
            "Fundamento dos blocos",
            "Informe documentos de suporte da revisao de G/H/K/1 "
            "(nao use somente o TXT PVA como fundamento):",
            parent=self,
        )
        if doc is None:
            return
        try:
            declaracoes = self._declaracoes_aplicabilidade()
            proposta, resumo = propor_blocos_auxiliares_pva(
                ref, declaracoes_atuais=declaracoes,
                referencia_documental=doc,
                revisao_fiscal_confirmada=True,
            )
            declaracoes.update(proposta)
            self._atualizar_aplicabilidade()
            self.abas_resultados.select(self.aba_montagem_integrada)
            self.conferir_montagem_integrada()
            messagebox.showinfo(
                "Revisao dos blocos",
                "Blocos propostos: "
                + (", ".join(resumo["blocos_propostos"]) or "nenhum")
                + "\nBlocos que continuam exigindo revisao: "
                + ("; ".join(resumo["blocos_nao_inferidos"]) or "nenhum")
                + "\nNao libera transmissao nem supre obrigacoes.",
                parent=self,
            )
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(
                "Revisao de blocos bloqueada", str(exc), parent=self,
            )

    def importar_0005_pva(self) -> None:
        """Restaurar apenas cadastro complementar, com confirmacao documental."""
        if self.previa is None or self.referencia_pva is None:
            messagebox.showwarning(
                "Fontes pendentes",
                "Gere a previa e selecione o TXT corrigido do PVA pelo botao 2.",
                parent=self,
            )
            return
        ref = self.referencia_pva
        chave = (self.previa.cnpj, self.previa.competencia)
        cadastro = self.cadastro_por_periodo.get(chave)
        if cadastro is None:
            messagebox.showerror(
                "Cadastro EFD ausente",
                "Recupere o cadastro da empresa pelo botao 5 antes do registro 0005.",
                parent=self,
            )
            return
        campos = ref.cadastro_0005
        if not campos:
            messagebox.showerror(
                "0005 nao encontrado",
                "O TXT do PVA selecionado nao contem o registro 0005.",
                parent=self,
            )
            return
        resumo = "\n".join(
            f"{rotulo}: {campos.get(rotulo, '') or '(vazio)'}"
            for rotulo in ("FANTASIA", "CEP", "END", "NUM", "COMPL",
                           "BAIRRO", "FONE", "FAX", "EMAIL")
        )
        if not messagebox.askyesno(
            "0005 do PVA - conferencia do endereco",
            f"CNPJ {ref.cnpj} | {ref.competencia} | {ref.uf}\n\n"
            + resumo
            + "\n\nOs dados cadastrais acima correspondem ao endereco "
            "e aos contatos reais do estabelecimento? "
            "Nenhum campo existente sera sobrescrito.",
            default="no", icon="warning", parent=self,
        ):
            return
        try:
            proposta = propor_complemento_0005_pva(
                ref, cadastro, conferencia_documental_confirmada=True,
            )
            self.cadastro_por_periodo[chave] = proposta
            self.gerar_previa()
            self.status_var.set(
                "Registro 0005 documentado: gere TXT de teste e valide no PVA."
            )
        except (ValueError, TypeError, KeyError) as exc:
            messagebox.showerror(
                "Importacao 0005 bloqueada", str(exc), parent=self,
            )

    def importar_cadastro_e116_pva_lote(self) -> None:
        """Importacao documental assistida sem sobrescrever cadastro nem E116."""
        if self.referencia_pva is None or self.previa is None:
            messagebox.showwarning(
                "Faltam fontes", "Gere a previa XML e importe o TXT corrigido do PVA.",
                parent=self,
            )
            return
        ref = self.referencia_pva
        previa = self.previa
        if (previa.cnpj, previa.competencia, previa.uf) != (
            ref.cnpj, ref.competencia, ref.uf
        ):
            messagebox.showerror(
                "Empresa divergente",
                "TXT PVA e previa XML pertencem a empresas ou periodos diferentes.",
                parent=self,
            )
            return
        chave = (ref.cnpj, ref.competencia)
        cadastro_atual = self.cadastro_por_periodo.get(chave)
        bloco_atual = self._declaracoes_bloco_e()
        if cadastro_atual is not None and bloco_atual.get("obrigacoes_e116"):
            messagebox.showinfo(
                "Ja registrado",
                "Cadastro e E116 ja existem na sessao. Nao sobrescrevemos dados.",
                parent=self,
            )
            return
        if ref.e110 is None:
            messagebox.showerror(
                "E110 ausente",
                "TXT do PVA sem apuracao E110: nao e possivel conciliar o E116.",
                parent=self,
            )
            return
        if not messagebox.askyesno(
            "Cadastro e E116 - conferencia documental",
            f"CNPJ {ref.cnpj} | {ref.competencia} | {ref.uf}\n\n"
            f"Cadastro da empresa/contador: {'JA INFORMADO' if cadastro_atual else 'A IMPORTAR'}\n"
            f"Obrigacoes E116 no TXT: {len(ref.e116)}\n"
            f"ICMS E110 a recolher no TXT: "
            f"R$ {ref.e110['recolher']:.2f}\n\n"
            "Confirma que revisou os dados do estabelecimento, contador, "
            "codigo de receita, vencimento e obrigacao fiscal na documentacao?\n"
            "Nenhum credito, pagamento ou saldo sera importado automaticamente.\n"
            "O TXT definitivo continua bloqueado.",
            default="no", icon="warning", parent=self,
        ):
            return
        try:
            novo_cadastro = None
            novas_obrigacoes = None
            if cadastro_atual is None:
                novo_cadastro = propor_cadastro_efd_pva(
                    ref, cnpj=ref.cnpj, competencia=ref.competencia, uf=ref.uf,
                    revisao_documental_confirmada=True,
                )
            if not bloco_atual.get("obrigacoes_e116"):
                novas_obrigacoes = propor_e116_pva(
                    ref, cnpj=ref.cnpj, competencia=ref.competencia, uf=ref.uf,
                    declaracoes_atuais=bloco_atual,
                    revisao_documental_confirmada=True,
                )
            if novo_cadastro is not None:
                self.cadastro_por_periodo[chave] = novo_cadastro
            if novas_obrigacoes is not None:
                self.bloco_e_por_periodo[chave] = novas_obrigacoes
            # Regerar somente a memoria a partir dos XMLs; nenhuma linha do
            # TXT de referencia e reaproveitada como EFD definitiva.
            self.gerar_previa()
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(
                "Importacao do cadastro/E116 bloqueada", str(exc), parent=self,
            )
            return
        self.status_var.set(
            "Cadastro EFD e E116 revisados na sessao; confira fechamento e PVA."
        )
        self.abas_resultados.select(self.aba_montagem_integrada)
        self.conferir_montagem_integrada()

    def importar_rascunho_e310_pva(self) -> None:
        """Restaura E310 do PVA na sessao em modo rascunho, sem lancar E316."""
        if self.previa is None or self.referencia_pva is None:
            messagebox.showwarning(
                "Faltam fontes",
                "Retome a sessao XML e use '2. Conferir TXT corrigido no PVA' antes deste comando.",
                parent=self,
            )
            return
        ref = self.referencia_pva
        if (ref.cnpj, ref.competencia, ref.uf) != (
            self.previa.cnpj, self.previa.competencia, self.previa.uf,
        ):
            messagebox.showerror(
                "Referencia divergente",
                "O TXT do PVA pertence a outra filial, UF ou competencia.",
                parent=self,
            )
            return
        try:
            dados = self._declaracoes_difal()
            proposta, resumo = preparar_rascunho_e310_pva(ref, dados)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            messagebox.showerror("E310 rascunho nao importado", str(exc), parent=self)
            return
        if not messagebox.askyesno(
            "Restaurar E310 do PVA - APENAS RASCUNHO",
            f"Copiar E310 de {len(resumo['ufs_rascunho'])} UFs para revisao?"
            "\n\nIND_MOV=0 com movimento sera proposto como 1 em: "
            + (", ".join(resumo["indicadores_propostos_1"]) or "nenhuma")
            + "\nUFs sem E316 na sessao: "
            + (", ".join(resumo["ufs_sem_e316"]) or "nenhuma")
            + "\n\nNENHUMA UF sera marcada como revisada. "
            "Nenhum E316, E116, credito ou pagamento sera criado. "
            "Nao assinar nem transmitir.",
            default="no", icon="warning", parent=self,
        ):
            return
        chave = (self.previa.cnpj, self.previa.competencia)
        anterior = self.difal_por_periodo.get(chave)
        memoria_anterior = deepcopy(self.previa.confirmacoes_difal_por_uf)
        self.difal_por_periodo[chave] = proposta
        try:
            self._atualizar_memoria_difal()
            self._salvar_progresso_atual()
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if anterior is None:
                self.difal_por_periodo.pop(chave, None)
            else:
                self.difal_por_periodo[chave] = anterior
            self.previa.confirmacoes_difal_por_uf = memoria_anterior
            messagebox.showerror(
                "E310 rascunho nao salvo", str(exc), parent=self,
            )
            return
        self.abas_resultados.select(self.aba_difal_resultados)
        self.status_var.set(
            f"E310: {len(resumo['ufs_rascunho'])} UF(s) como rascunho PVA; "
            "nenhum lancamento aprovado. Conferir E310 x E316 por UF."
        )
        messagebox.showinfo(
            "E310 copiado apenas para revisao",
            f"Rascunho de {len(resumo['ufs_rascunho'])} UF(s) salvo.\n"
            "Confirme depois os valores, codigos e guias reais no painel DIFAL.\n"
            "Nao assinar ou transmitir.",
            parent=self,
        )

    def importar_difal_pva_lote(self) -> None:
        """Importa exclusivamente apuracao DIFAL e guias, apos revisao completa."""
        if self.referencia_pva is None:
            messagebox.showwarning(
                "Falta TXT do PVA",
                "Primeiro clique em 2. Conferir TXT corrigido no PVA.",
                parent=self,
            )
            return
        if self.previa is None:
            messagebox.showwarning(
                "Faltam XMLs",
                "Adicione os XMLs da competencia e gere a previa antes de importar DIFAL.",
                parent=self,
            )
            return
        ref = self.referencia_pva
        if (ref.cnpj, ref.competencia, ref.uf) != (
            self.previa.cnpj, self.previa.competencia, self.previa.uf
        ):
            messagebox.showerror(
                "Empresas diferentes",
                "TXT do PVA e previa XML nao pertencem ao mesmo estabelecimento/periodo.",
                parent=self,
            )
            return
        linhas = []
        for uf, bloco in sorted(ref.ufs.items()):
            try:
                total = sum(guia["valor"] for guia in bloco["e316"])
                linhas.append(
                    f"{uf}: {len(bloco['e316'])} guia(s) | R$ {total:.2f} | "
                    f"E310 R$ {sum(i['a_recolher'] for i in bloco['e310']):.2f}"
                )
            except (KeyError, ValueError, TypeError):
                messagebox.showerror(
                    "Referencia incompleta", "TXT do PVA nao contem guias completas.",
                    parent=self,
                )
                return
        resumo = "\n".join(linhas)
        if not messagebox.askyesno(
            "DIFAL por lote - revisao documental",
            "Confira os XMLs e os comprovantes de cada GNRE antes de confirmar:\n\n"
            + resumo
            + "\n\nOs COD_OR, COD_REC, valores e vencimentos correspondem "
            "aos documentos? O arquivo PVA e as GNREs foram conferidos "
            "para ESTE CNPJ e competencia?\n\n"
            "Nao importar duplicado e nao inferir credito, pagamento ou saldo.",
            default="no", icon="warning", parent=self,
        ):
            return
        try:
            dados = self._declaracoes_difal()
            novos = preparar_proposta_difal_pva(
                ref, dados, triagens=self.previa.triagem_difal_nfe,
                comprovantes_conferidos=True,
            )
            chave = (ref.cnpj, ref.competencia)
            anterior = self.difal_por_periodo.get(chave)
            self.difal_por_periodo[chave] = novos
            try:
                self._atualizar_memoria_difal()
            except Exception:
                self.difal_por_periodo[chave] = anterior
                raise
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Importacao DIFAL bloqueada", str(exc), parent=self)
            return
        self.status_var.set(
            f"DIFAL importado para revisao em lote: {len(novos['ufs'])} UF(s). "
            "Exporte nova previa e teste TXT no PVA."
        )
        self.abas_resultados.select(self.aba_difal_resultados)
        messagebox.showinfo(
            "Conferencia DIFAL importada",
            "E310 e E316 foram cadastrados na sessao apos confirmacao documental. "
            "Ainda e necessario conferir o TXT gerado no PVA; "
            "nenhuma quitacao foi inferida.",
            parent=self,
        )

    def _set_texto_montagem_integrada(self, texto: str) -> None:
        self.txt_montagem_integrada.configure(state="normal")
        self.txt_montagem_integrada.delete("1.0", END)
        self.txt_montagem_integrada.insert(END, texto)
        self.txt_montagem_integrada.configure(state="disabled")

    def conferir_montagem_integrada(self) -> None:
        """Executa diagnostico integrado, sem criar arquivo de transmissao."""
        # Exibe sempre o resultado do botao na aba correta, sem exigir busca manual.
        self.abas_resultados.select(self.aba_montagem_integrada)
        if self.previa is None:
            messagebox.showwarning("Sem previa", "Gere a previa antes da montagem integrada.", parent=self)
            return
        try:
            memoria = diagnosticar_montagem_integrada(self.previa)
        except (ValueError, KeyError, TypeError) as exc:
            self._set_texto_montagem_integrada("Montagem bloqueada: " + str(exc))
            self.status_var.set("Montagem integrada bloqueada; revisar os campos e documentos.")
            return
        fechamento = preparar_exportacao_integral(self.previa)
        texto_fechamento = formatar_pre_validacao_integral(fechamento)
        # A montagem integrada e o comparativo devem usar as mesmas
        # correcoes documentadas; nunca alterar a previa original.
        memoria_corrigida, diagnostico_correcoes = aplicar_correcoes_cde(
            _dados(self.previa), self.previa.correcoes_cde_documentadas,
        )
        if self.referencia_pva is None:
            texto_fechamento = (
                "TXT CORRIGIDO DO PVA AINDA NAO IMPORTADO NESTA SESSAO.\n"
                "Clique em '2. Conferir TXT corrigido no PVA', selecione o "
                "TXT validado e depois clique novamente em 'Conferir fechamento'.\n"
                "As pendencias abaixo sao da previa XML, nao sao erros do PVA.\n\n"
                + texto_fechamento
            )
        else:
            try:
                texto_fechamento = (
                    formatar_conferencia_previa_x_pva(
                        self.referencia_pva, self.previa
                    ) + "\n\n" +
                    formatar_conferencia_e110_d190_pva(
                        self.referencia_pva, self.previa,
                        previa_corrigida=memoria_corrigida,
                        resultado_correcoes=diagnostico_correcoes,
                    ) + "\n\n" + texto_fechamento
                )
            except ValueError:
                texto_fechamento = (
                    "ATENCAO: TXT do PVA de outro estabelecimento ou periodo.\n\n"
                    + texto_fechamento
                )
        self._set_texto_montagem_integrada(texto_fechamento)
        self.status_var.set(
            f"Fechamento para TXT: {fechamento['total_pendencias']} pendencia(s). "
            "Ainda nao liberar para PVA."
        )

    def _invalidar_previa(self) -> None:
        self.previa = None
        self.btn_exportar.configure(state="disabled")
        self.btn_txt.configure(state="disabled")
        self.btn_montagem_integrada.configure(state="disabled")
        self._set_texto_montagem_integrada("Fontes alteradas: gere uma nova previa.")
        self.btn_data.configure(state="disabled")
        self.btn_credito_transf.configure(state="disabled")
        self.btn_credito_cte.configure(state="disabled")
        self.btn_custeio_cte.configure(state="disabled")
        self.btn_datas_cte_lote.configure(state="disabled")
        self.btn_datas_nfe_lote.configure(state="disabled")
        self.btn_revenda_transferencia.configure(state="disabled")
        self.btn_descricao_unid.configure(state="disabled")
        self.btn_cte_credito_lote.configure(state="disabled")
        self.resumo_var.set("Fontes alteradas. Gere uma nova previa.")
        self.tabela.delete(*self.tabela.get_children())
        self._set_texto_e110("Gere uma nova previa para consultar o E110.")
        self._set_texto_auditoria_cde("Fontes alteradas. Gere uma nova previa para auditar C/D/E.")
        self._set_texto_ajustes_e("Gere uma nova previa para consultar E111 e E116.")
        self._set_texto_ctes("Gere uma nova previa para conferir os CT-e.")
        self._set_texto_frete_ml("Selecione conciliação ML e gere uma nova prévia.")
        self._set_texto_difal("Gere uma nova previa para conferir DIFAL/FCP.")

    def adicionar_arquivos(self) -> None:
        nomes = filedialog.askopenfilenames(
            parent=self, title="Selecione XMLs e/ou ZIPs",
            filetypes=[("XML ou ZIP", "*.xml *.zip"), ("XML", "*.xml"), ("ZIP", "*.zip")],
        )
        if nomes:
            self._adicionar_fontes(nomes)

    def adicionar_pasta(self) -> None:
        pasta = filedialog.askdirectory(parent=self, title="Pasta com XMLs")
        if pasta:
            self._adicionar_fontes([pasta])

    def _adicionar_fontes(self, fontes) -> None:
        adicionou = False
        for fonte in fontes:
            path = str(Path(fonte).resolve())
            if path not in self.fontes:
                self.fontes.append(path)
                self.lista_fontes.insert(END, path)
                adicionou = True
        if adicionou:
            self._invalidar_previa()
            self.status_var.set(f"{len(self.fontes)} fonte(s) selecionada(s).")

    def remover_fontes(self) -> None:
        for indice in reversed(self.lista_fontes.curselection()):
            del self.fontes[indice]
            self.lista_fontes.delete(indice)
        self._invalidar_previa()
        self.status_var.set(f"{len(self.fontes)} fonte(s) selecionada(s).")

    def _set_texto_pendencias(self, texto: str) -> None:
        self.txt_pendencias.configure(state="normal")
        self.txt_pendencias.delete("1.0", END)
        self.txt_pendencias.insert(END, texto)
        self.txt_pendencias.configure(state="disabled")

    def auditar_json_historico(self) -> None:
        """Audita snapshot historico sem mexer na sessao atual ou nos XMLs."""
        nome = filedialog.askopenfilename(
            parent=self, title="Auditar previa historica (somente leitura)",
            filetypes=[("Previa SPED XML", "*.json")],
        )
        if not nome:
            return
        try:
            diagnostico = auditar_arquivo_previa_historica(nome)
            # O relatorio historico nao aplica correcoes ao preview atual:
            # apenas exibe as conclusoes do JSON que foi selecionado.
            self._set_texto_auditoria_cde(
                formatar_auditoria_previa_historica(diagnostico)
            )
            self.status_var.set(
                "Auditoria historica concluida em memoria: "
                f"{diagnostico['bloqueios_historicos']} bloqueios originais; "
                f"{diagnostico['reauditoria_cde']['bloqueios']} na reauditoria C/D/E. "
                "Nao modifica a sessao nem libera PVA."
            )
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror(
                "Previa historica invalida", str(exc), parent=self,
            )

    def _declaracoes_cde(self) -> dict[str, object]:
        if self.previa is None:
            raise ValueError("Gere a previa dos XMLs antes das correcoes")
        chave = (self.previa.cnpj, self.previa.competencia)
        if chave not in self.correcoes_cde_por_periodo:
            self.correcoes_cde_por_periodo[chave] = {
                "cnpj_empresa": chave[0], "competencia": chave[1],
                "origem": "DECLARADO_PELO_USUARIO", "itens": [],
            }
        return self.correcoes_cde_por_periodo[chave]

    def _atualizar_auditoria_cde(self) -> None:
        if self.previa is None:
            return
        dados = self._declaracoes_cde()
        self.previa.correcoes_cde_documentadas = {
            **dados, "itens": [dict(item) for item in dados["itens"]],
        }
        _, consolidacao = consolidar_auditoria_com_correcoes(self.previa)
        self._set_texto_auditoria_cde(formatar_consolidacao_cde(consolidacao))
        if getattr(self, "cadastro_por_periodo", None) is not None:
            chave = (self.previa.cnpj, self.previa.competencia)
            cadastro = self.cadastro_por_periodo.get(chave)
            confirmacoes = self._obter_confirmacoes()
            memoria = conferir_apuracao_icms(
                confirmacoes.campos_e110_declarados(),
                confirmacoes.campos_e110_com_documentacao(),
            )
            painel = consolidar_bloqueios_sped_xml(
                self.previa,
                cadastro_efd=cadastro.cadastro_efd if cadastro else {},
                apuracao_icms=memoria,
            )
            self._set_texto_pendencias(
                formatar_triagem_prioritaria_efd(painel["triagem_prioritaria"])
                + "\n\n" + formatar_bloqueios_sped_xml(painel)
            )

    def corrigir_cde(self) -> None:
        try:
            dados = self._declaracoes_cde()
            registro = simpledialog.askstring(
                "Correcao documental C/D", "Registro: C190, D100 ou D190", parent=self,
            )
            if registro is None:
                return
            registro = registro.strip().upper()
            if registro not in CAMPOS_CORRIGIVEIS:
                raise ValueError("Registro nao permitido")
            chave = simpledialog.askstring(
                "Chave do documento", "Informe a chave NF-e/CT-e de 44 digitos:", parent=self,
            )
            if chave is None:
                return
            indice = simpledialog.askinteger(
                "Indice do grupo", "Indice do grupo: 0 para D100, ou a partir de 0 para C190/D190.",
                initialvalue=0, minvalue=0, maxvalue=9999, parent=self,
            )
            if indice is None:
                return
            campo = simpledialog.askstring(
                "Campo a documentar", "Campo disponivel: " + ", ".join(sorted(CAMPOS_CORRIGIVEIS[registro])),
                parent=self,
            )
            if campo is None:
                return
            valor = simpledialog.askstring(
                "Valor documentado", "Informe o valor confirmado (zero somente se comprovado):",
                parent=self,
            )
            if valor is None:
                return
            referencia = simpledialog.askstring(
                "Documento suporte", "Referencia documental (minimo 8 caracteres):", parent=self,
            )
            if referencia is None:
                return
            justificativa = simpledialog.askstring(
                "Justificativa", "Justificativa fiscal da correcao (minimo 8 caracteres):", parent=self,
            )
            if justificativa is None:
                return
            if not messagebox.askyesno(
                "Confirmar correcao documental",
                "Confirma que o valor e a referencia foram conferidos?\n"
                "A correcao sera aplicada SOMENTE a memoria do SPED, sem alterar o XML.\n"
                "Nao autoriza PVA ou transmissao.",
                default="no", parent=self,
            ):
                return
            item = criar_correcao_cde(
                _dados(self.previa), registro=registro, chave=chave.strip(),
                indice=indice, campo=campo.strip().upper(), valor=valor,
                referencia=referencia, justificativa=justificativa,
            )
            proposta = {**dados, "itens": [*dados["itens"], item]}
            validar_correcoes_cde(
                cnpj=self.previa.cnpj, competencia=self.previa.competencia,
                declaracoes=proposta,
            )
            dados.update(proposta)
            self._atualizar_auditoria_cde()
            self.status_var.set("Correcao registrada apenas na memoria. Confira os bloqueios e a montagem.")
        except ValueError as exc:
            messagebox.showerror("Correcao C/D nao aplicada", str(exc), parent=self)

    def confirmar_cst_d190_lote(self) -> None:
        """Registra CST 000 informado pelo responsavel, chave a chave."""
        try:
            if self.previa is None:
                raise ValueError("Gere a previa com os CT-e antes de confirmar CST")
            dados = self._declaracoes_cde()
            referencia = simpledialog.askstring(
                "CST D190 dos CT-e",
                "Referencia da classificacao fiscal CST 000 (8 a 200 caracteres):",
                parent=self,
            )
            if referencia is None:
                return
            justificativa = (
                "CST 000 confirmado para os CT-e da Rota pelo responsavel fiscal"
            )
            itens = criar_correcoes_cst_d190_lote(
                _dados(self.previa), cst="000",
                referencia=referencia, justificativa=justificativa,
            )
            existentes = {
                (x["registro"], x["chave"], x["indice"], x["campo"])
                for x in dados["itens"]
            }
            itens = [
                x for x in itens
                if (x["registro"], x["chave"], x["indice"], x["campo"]) not in existentes
            ]
            if not itens:
                self.status_var.set("CST D190 ja documentado; nenhuma correcao nova.")
                return
            if not messagebox.askyesno(
                "Confirmar CST 000 por lote",
                f"Aplicar CST 000 a {len(itens)} D190 dos CT-e carregados?\\n"
                "Nao altera XML nem confirma credito/base/reducao de ICMS.\\n"
                "Somente memoria de teste, sem transmissao.",
                default="no", parent=self,
            ):
                return
            proposta = {**dados, "itens": [*dados["itens"], *itens]}
            validar_correcoes_cde(
                cnpj=self.previa.cnpj, competencia=self.previa.competencia,
                declaracoes=proposta,
            )
            dados.update(proposta)
            self._atualizar_auditoria_cde()
            self.status_var.set(
                f"CST 000 documentado em {len(itens)} D190; ICMS e base pendentes."
            )
        except ValueError as exc:
            messagebox.showerror("CST D190 nao aplicado", str(exc), parent=self)

    def calcular_d190_lote(self) -> None:
        """Documenta apenas CT-e ainda nao corrigidos, sem mexer no E110."""
        try:
            if self.previa is None:
                raise ValueError("Gere a previa e carregue os CT-e antes do calculo")
            dados = self._declaracoes_cde()
            origem = _dados(self.previa)
            _, situacao = aplicar_correcoes_cde(origem, dados)
            if situacao["quantidade_bloqueadas"]:
                raise ValueError(
                    f"Ha {situacao['quantidade_bloqueadas']} correcoes anteriores bloqueadas; "
                    "conferir Auditoria C/D antes de novo lote."
                )
            campos_seis = {
                ("D190", "CST_ICMS"), ("D190", "VL_BC_ICMS"),
                ("D190", "VL_ICMS"), ("D190", "VL_RED_BC"),
                ("D100", "VL_BC_ICMS"), ("D100", "VL_ICMS"),
            }
            por_chave = {}
            for item in situacao["aplicadas"]:
                por_chave.setdefault(item["chave"], set()).add(
                    (item["registro"], item["campo"])
                )
            ja_conferidas = {
                chave for chave, campos in por_chave.items()
                if campos_seis.issubset(campos)
            }
            total_ctes = len(origem.get("transportes_d100") or [])
            sem_credito = {
                str(doc.get("chave") or (doc.get("d100") or {}).get("CHV_CTE") or "")
                for doc in (origem.get("transportes_d100") or [])
                if doc.get("tratamento_credito") == "SEM_CREDITO"
            } - ja_conferidas
            faltantes = total_ctes - len(ja_conferidas)
            elegiveis = faltantes - len(sem_credito)
            if faltantes <= 0:
                self.status_var.set("Todos os CT-e do lote ja possuem seis correcoes documentadas.")
                return
            if elegiveis <= 0:
                messagebox.showinfo(
                    "D190: tratamento individual",
                    f"{len(sem_credito)} CT-e sem credito fora do calculo automatico. "
                    "Conferir seus D100/D190 individualmente, sem presumir valores.",
                    parent=self,
                )
                return
            if not messagebox.askyesno(
                "Novos CT-e - conferencia fiscal",
                f"{total_ctes} CT-e no lote; {len(ja_conferidas)} ja corrigidos; "
                f"{len(sem_credito)} SEM CREDITO excluidos do calculo; "
                f"{elegiveis} a conferir no lote.\\n\\n"
                "Somente os CT-e elegiveis serao avaliados; os SEM CREDITO "
                "continuam pendentes para tratamento fiscal individual.\\n"
                "Confirma, para os elegiveis, CST 000, BC integral, "
                "aliquota e imposto do XML, reducao zero, e que os valores "
                "D100/D190 sao escrituraveis sob a otica do tomador?\\n"
                "A confirmacao NAO representa credito no E110.",
                default="no", icon="warning", parent=self,
            ):
                return
            referencia = simpledialog.askstring(
                "Suporte fiscal D190 dos novos CT-e",
                "Referencia documental da revisao dos CT-e ainda pendentes "
                "(8 a 200 caracteres):",
                parent=self,
            )
            if referencia is None:
                return
            itens = criar_correcoes_calculo_d190_lote(
                origem, referencia=referencia,
                justificativa="CST, base integral e ICMS conferidos por CT-e sob otica tomador",
                chaves_ja_conferidas=ja_conferidas,
                excluir_sem_credito=True,
            )
            existentes = {
                (x["registro"], x["chave"], x["indice"], x["campo"])
                for x in dados["itens"]
            }
            novos = [
                x for x in itens
                if (x["registro"], x["chave"], x["indice"], x["campo"]) not in existentes
            ]
            if not novos:
                self.status_var.set("Nenhum campo novo a documentar no lote D190.")
                return
            proposta = {**dados, "itens": [*dados["itens"], *novos]}
            validar_correcoes_cde(
                cnpj=self.previa.cnpj, competencia=self.previa.competencia,
                declaracoes=proposta,
            )
            # Somente persistir apos validar o conjunto completo.
            dados.update(proposta)
            self._atualizar_auditoria_cde()
            self.status_var.set(
                f"{len(novos)} campos D100/D190 novos documentados; "
                f"{len(ja_conferidas)} CT-e anteriores preservados. "
                "Creditos E110 continuam pendentes."
            )
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Calculo D190 nao aplicado", str(exc), parent=self)

    def revisar_cte_sem_credito_lote(self) -> None:
        """Conferencia fiscal dos D190 sem credito, sem tocar no E110."""
        if self.previa is None:
            messagebox.showwarning(
                "CT-e pendente", "Retome a sessao e confira os XMLs antes.",
                parent=self,
            )
            return
        try:
            declaracoes = self._declaracoes_cde()
            origem = _dados(self.previa)
            propostas, resumo = preparar_correcao_d190_sem_credito_lote(
                origem,
                referencia="Conferencia preliminar 12/2026",  # Apenas diagnostico inicial.
                justificativa="CT-e sem credito: enquadramento do tomador a validar",
                cst_fiscal_confirmado="090",
                correcoes_existentes=declaracoes["itens"],
            )
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Revisao CT-e", str(exc), parent=self)
            return
        docs = "\n".join(
            f"- CT-e {item['numero']}, CFOP {item['cfop']}, "
            f"ICMS XML R$ {item['icms_destacado_xml']}"
            for item in resumo["documentos"]
        )
        if not messagebox.askyesno(
            "D190 dos CT-e SEM CREDITO - CONFERENCIA FISCAL",
            f"{resumo['quantidade_cte']} CT-e / {resumo['quantidade_campos']} campos:\n"
            + docs + "\n\n"
            "Confirma para TODOS: enquadramento do tomador CST 090, "
            "base e ICMS de credito 0,00, reducao de BC 0,00, "
            "sem direito a credito e XMLs fiscalmente conferidos?\n"
            "O ICMS destacado no XML fica preservado para auditoria. "
            "NAO altera E110, XML ou credito. "
            "Se existir situacao diferente, escolha NAO e revise individualmente.",
            default="no", icon="warning", parent=self,
        ):
            return
        referencia = simpledialog.askstring(
            "Documento fiscal de suporte",
            "Informe a referencia da revisao fiscal (minimo 8 caracteres):",
            parent=self,
        )
        if referencia is None:
            return
        try:
            propostas, resumo = preparar_correcao_d190_sem_credito_lote(
                origem, referencia=referencia,
                justificativa="Revisao fiscal CT-e tributado sem direito a credito da filial",
                cst_fiscal_confirmado="090",
                correcoes_existentes=declaracoes["itens"],
            )
            novos = {**declaracoes, "itens": [*declaracoes["itens"], *propostas]}
            validar_correcoes_cde(
                cnpj=self.previa.cnpj, competencia=self.previa.competencia,
                declaracoes=novos,
            )
            # Verificar TODO o lote na memoria clonada antes de gravar.
            _, diagnostico = aplicar_correcoes_cde(origem, novos)
            if diagnostico["quantidade_bloqueadas"]:
                raise ValueError(
                    f"{diagnostico['quantidade_bloqueadas']} campos bloqueados; "
                    "nenhuma correcao foi incorporada"
                )
            declaracoes.update(novos)
            self._atualizar_auditoria_cde()
            self._salvar_progresso_atual()
            messagebox.showinfo(
                "D190 documentados",
                f"{len(propostas)} campos registrados, sem alterar XML ou E110. "
                "Gere novo TXT de teste e valide no PVA.",
                parent=self,
            )
        except (ValueError, OSError, TypeError, KeyError) as exc:
            messagebox.showerror("D190 nao atualizado", str(exc), parent=self)

    def importar_d190_pva_lote(self) -> None:
        """Registra correcoes documentais por chave; nao reconhece credito."""
        if self.previa is None or self.referencia_pva is None:
            messagebox.showwarning(
                "Faltam fontes", "Gere a previa XML e carregue o TXT corrigido do PVA.",
                parent=self,
            )
            return
        ref = self.referencia_pva
        resumo = [
            f"CNPJ {ref.cnpj} | {ref.competencia} | {ref.uf}",
            f"CT-e D100: {len(ref.chaves_d100)}",
            f"Grupos D190: {sum(len(g) for g in ref.d190_por_chave.values())}",
            "Nenhum credito sera apropriado no E110.",
            "Dados ja preenchidos nao serao substituidos.",
            "Confirme somente se o enquadramento fiscal do tomador, o CST,",
            "a base integral, a aliquota e o ICMS de TODOS os CT-e foram",
            "conferidos com os respectivos XMLs e documentos fiscais.",
        ]
        if not messagebox.askyesno(
            "D190 em lote - revisao fiscal",
            "\n".join(resumo) + "\n\nConfirma a revisao documental?",
            default="no", icon="warning", parent=self,
        ):
            return
        referencia = simpledialog.askstring(
            "Suporte documental D190",
            "Informe a referencia fiscal dos XMLs/CT-e e do TXT PVA conferidos:",
            parent=self,
        )
        if referencia is None:
            return
        try:
            declaracoes = self._declaracoes_cde()
            proposta, resultado = preparar_correcoes_d190_pva(
                ref, _dados(self.previa),
                declaracoes_atuais=declaracoes,
                referencia_documental=referencia,
                conferencia_fiscal_confirmada=True,
            )
            if not resultado["campos_novos"]:
                messagebox.showinfo(
                    "D190 ja conferido",
                    "Nenhum novo campo necessario; as correcoes ja estao na sessao.",
                    parent=self,
                )
                return
            # Persistir lote completo somente apos validar todas as chaves.
            declaracoes.update(proposta)
            self._atualizar_auditoria_cde()
            self.status_var.set(
                f"D190: {resultado['ctes_conferidos']} CT-e conferidos; "
                f"{resultado['campos_novos']} campos documentados. "
                "E110 e credito continuam pendentes."
            )
            self.abas_resultados.select(self.aba_montagem_integrada)
            self.conferir_montagem_integrada()
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(
                "Lote D190 nao aplicado", str(exc), parent=self,
            )

    def retirar_correcao_cde(self) -> None:
        try:
            dados = self._declaracoes_cde()
            if not dados["itens"]:
                raise ValueError("Nenhuma correcao assistida a retirar")
            if not messagebox.askyesno(
                "Desfazer correcao", "Retirar a ultima correcao C/D documentada? XML original sera preservado.",
                default="no", parent=self,
            ):
                return
            dados["itens"].pop()
            self._atualizar_auditoria_cde()
        except ValueError as exc:
            messagebox.showerror("Correcao C/D", str(exc), parent=self)

    def _set_texto_auditoria_cde(self, texto: str) -> None:
        self.txt_auditoria_cde.configure(state="normal")
        self.txt_auditoria_cde.delete("1.0", END)
        self.txt_auditoria_cde.insert(END, texto)
        self.txt_auditoria_cde.configure(state="disabled")

    def _set_texto_difal(self, texto: str) -> None:
        self.txt_difal.configure(state="normal")
        self.txt_difal.delete("1.0", END)
        self.txt_difal.insert(END, texto)
        self.txt_difal.configure(state="disabled")

    def _set_texto_frete_ml(self, texto: str) -> None:
        self.txt_frete_ml.configure(state="normal")
        self.txt_frete_ml.delete("1.0", END)
        self.txt_frete_ml.insert(END, texto)
        self.txt_frete_ml.configure(state="disabled")

    def importar_conciliacao_frete_ml(self) -> None:
        nome = filedialog.askopenfilename(
            parent=self, title="Conciliação por vendas Mercado Livre",
            filetypes=[("Planilha Excel", "*.xlsx")],
        )
        if not nome:
            return
        self.planilha_fretes_ml = nome
        if self.previa is not None:
            self.gerar_previa()
            if self.previa is not None:
                # O relatorio financeiro fica em outra aba, nao em
                # "Conferencia CT-e". Abrir o resultado da importacao
                # evita concluir incorretamente que a planilha nao entrou.
                self.abas_resultados.select(self.aba_ml_resultados)
                if self.previa.conciliacao_frete_ml:
                    self.status_var.set(
                        "Conciliação ML importada. Confira a aba Conciliação fretes ML; "
                        "nenhum credito de ICMS foi apropriado."
                    )
                else:
                    self.status_var.set(
                        "Conciliação ML não validada. Confira a mensagem "
                        "na aba Conciliação fretes ML."
                    )
        else:
            self.status_var.set(
                "Planilha Mercado Livre selecionada. Gere a prévia dos XMLs."
            )
            self.abas_resultados.select(self.aba_ml_resultados)

    def _set_texto_ctes(self, texto: str) -> None:
        self.txt_ctes.configure(state="normal")
        self.txt_ctes.delete("1.0", END)
        self.txt_ctes.insert(END, texto)
        self.txt_ctes.configure(state="disabled")

    def _set_texto_e110(self, texto: str) -> None:
        self.txt_e110.configure(state="normal")
        self.txt_e110.delete("1.0", END)
        self.txt_e110.insert(END, texto)
        self.txt_e110.configure(state="disabled")

    def _set_texto_ajustes_e(self, texto: str) -> None:
        self.txt_ajustes_e.configure(state="normal")
        self.txt_ajustes_e.delete("1.0", END)
        self.txt_ajustes_e.insert(END, texto)
        self.txt_ajustes_e.configure(state="disabled")

    def _set_texto_aplicabilidade(self, texto: str) -> None:
        self.txt_aplicabilidade.configure(state="normal")
        self.txt_aplicabilidade.delete("1.0", END)
        self.txt_aplicabilidade.insert(END, texto)
        self.txt_aplicabilidade.configure(state="disabled")

    def _declaracoes_aplicabilidade(self) -> dict[str, object]:
        import re
        cnpj = re.sub(r"\D", "", self.cnpj_var.get())
        competencia = self.competencia_var.get().strip()
        uf = self.uf_var.get().strip().upper()
        analisar_aplicabilidade_blocos(cnpj=cnpj, competencia=competencia, uf=uf)
        chave = (cnpj, competencia)
        if chave not in self.aplicabilidade_por_periodo:
            self.aplicabilidade_por_periodo[chave] = {
                "cnpj_empresa": cnpj, "competencia": competencia, "uf": uf,
                "origem": "DECLARADO_PELO_USUARIO", "blocos": {},
            }
        return self.aplicabilidade_por_periodo[chave]

    def _atualizar_aplicabilidade(self) -> None:
        if self.previa is None:
            return
        dados = self._declaracoes_aplicabilidade()
        memoria = analisar_aplicabilidade_blocos(
            cnpj=self.previa.cnpj, competencia=self.previa.competencia,
            uf=self.previa.uf, declaracoes=dados,
        )
        self.previa.confirmacoes_aplicabilidade = {
            **dados, "blocos": {k: dict(v) for k, v in dados["blocos"].items()}
        }
        self._set_texto_aplicabilidade(formatar_painel_aplicabilidade(memoria))

    def conferir_indicadores_1010(self) -> None:
        """Conferencia separada do registro 1010, sem mudar a situacao do Bloco 1."""
        try:
            dados = self._declaracoes_aplicabilidade()
            bloco = (dados.get("blocos") or {}).get("1") or {}
            if bloco.get("revisado") is not True:
                raise ValueError("Revise primeiro a aplicabilidade do Bloco 1.")
        except ValueError as exc:
            messagebox.showerror("Bloco 1 pendente", str(exc), parent=self)
            return
        from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010

        janela = Toplevel(self)
        janela.title("FiscalPro - Conferencia do registro 1010")
        janela.geometry("900x710")
        janela.minsize(750, 600)
        janela.transient(self)
        janela.grab_set()

        base = ttk.Frame(janela, padding=12)
        base.pack(fill=BOTH, expand=True)
        ttk.Label(
            base, text=f"Registro 1010 | {dados['competencia']} / {dados['uf']}",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 6))
        ttk.Label(
            base,
            text="Revise cada indicador S/N conforme as operacoes da filial. "
                 "A tela nao preenche automaticamente os campos sem evidencia.",
            wraplength=820,
        ).pack(anchor="w", pady=(0, 6))
        if dados["uf"] == "SP" and int(dados["competencia"][-4:]) >= 2023:
            ttk.Label(
                base,
                text="SP: o registro 1601 e dispensado desde 01/2023 "
                     "(Portaria CAT 147/2009, Anexo I, item 17; Portaria SRE 44/2023). "
                     "Por isso IND_CART deve ser N. Confira os outros 12 indicadores.",
                wraplength=820,
            ).pack(anchor="w", pady=(0, 6))

        area = ttk.Frame(base)
        area.pack(fill=BOTH, expand=True)
        indicadores = bloco.get("indicadores_1010") or {}
        respostas: dict[str, StringVar] = {}
        opcoes = ("PENDENTE", "N", "S")
        for pos, campo in enumerate(CAMPOS_1010):
            linha = ttk.Frame(area)
            linha.pack(fill=X, pady=2)
            ttk.Label(linha, text=f"{pos + 1:02d}. {campo}", width=30).pack(side=LEFT)
            valor = StringVar(master=janela, value=indicadores.get(campo, "PENDENTE"))
            respostas[campo] = valor
            combo = ttk.Combobox(
                linha, values=opcoes, textvariable=valor, width=12, state="readonly",
            )
            combo.pack(side=LEFT, padx=6)
            if campo == "IND_CART" and dados["uf"] == "SP" and int(dados["competencia"][-4:]) >= 2023:
                ttk.Label(linha, text="SP: indicar N por dispensa do 1601").pack(side=LEFT)
        ttk.Label(
            base,
            text="Para concluir o Bloco 1, use o botao especifico abaixo, "
                 "SOMENTE se os 13 indicadores forem N e nao houver "
                 "outros registros obrigatorios.",
            wraplength=810,
        ).pack(anchor="w", pady=(8, 4))
        ttk.Label(base, text="Referencia documental do Bloco 1:").pack(anchor="w", pady=(8, 3))
        referencia = StringVar(master=janela, value=str(bloco.get("referencia") or "").strip())
        ttk.Entry(base, textvariable=referencia).pack(fill=X)

        rodape = ttk.Frame(base)
        rodape.pack(fill=X, pady=(14, 0))
        def salvar(*, concluir_bloco1: bool = False) -> None:
            valores = {campo: campo_var.get() for campo, campo_var in respostas.items()}
            if "PENDENTE" in valores.values():
                messagebox.showwarning(
                    "1010 incompleto", "Confira S ou N para todos os 13 indicadores.",
                    parent=janela,
                )
                return
            try:
                novo = preparar_indicadores_1010(
                    dados, valores, referencia=referencia.get(),
                    conferencia_confirmada=True,
                    sem_registros_adicionais_confirmado=concluir_bloco1,
                )
            except ValueError as exc:
                messagebox.showerror("1010 nao registrado", str(exc), parent=janela)
                return
            if not messagebox.askyesno(
                "Confirmacao documental 1010",
                ("Confirma a revisao documental dos 13 indicadores 1010 "
                 "E a inexistencia de OUTROS registros obrigatorios no Bloco 1? "
                 "A situacao sera alterada para SEM REGISTROS ADICIONAIS. "
                 "Nao libera transmissao."
                 if concluir_bloco1 else
                 "Confirma a revisao documental dos 13 indicadores 1010? "
                 "A situacao do Bloco 1 sera MANTIDA; caso esteja A ESCRITURAR, "
                 "a estrutura integral continuara bloqueada."),
                default="no", parent=janela,
            ):
                return
            dados.update(novo)
            if self.previa is not None:
                self._atualizar_aplicabilidade()
            situacao_salva = novo["blocos"]["1"]["situacao"]
            janela.destroy()
            if self.previa is not None:
                # A previa ja recebe a revisao atualizada. Nao precisa
                # regenerar ou reimportar os XMLs para ver o fechamento.
                self.conferir_montagem_integrada()
            self.status_var.set(
                "Bloco 1: " + situacao_salva + ". Situacao salva na competencia."
            )
            messagebox.showinfo(
                "Bloco 1 atualizado",
                f"Situacao salva: {situacao_salva}\n"
                + ("Fechamento recalculado sem reimportar XMLs."
                   if self.previa is not None
                   else "Gere a previa para atualizar o fechamento."),
                parent=self,
            )

        ttk.Button(rodape, text="Cancelar", command=janela.destroy).pack(side=RIGHT)
        ttk.Button(
            rodape, text="Salvar e concluir Bloco 1 (13 N)",
            command=lambda: salvar(concluir_bloco1=True),
        ).pack(side=RIGHT, padx=(0, 8))
        ttk.Button(
            rodape, text="Salvar 1010 sem concluir",
            command=lambda: salvar(concluir_bloco1=False),
        ).pack(side=RIGHT, padx=(0, 8))
        janela.bind("<Escape>", lambda _event: janela.destroy())

    def revisar_aplicabilidade_lote(self) -> None:
        """Revisa blocos na mesma janela, sem presumir ausencia de movimento."""
        try:
            dados = self._declaracoes_aplicabilidade()
        except ValueError as exc:
            messagebox.showerror("Aplicabilidade invalida", str(exc), parent=self)
            return

        blocos = ("B", "G", "H", "K", "1") if dados["uf"] == "DF" else ("G", "H", "K", "1")
        atual = dados["blocos"]
        anteriores = [
            str(item.get("referencia") or "").strip()
            for item in atual.values()
            if isinstance(item, dict) and item.get("revisado") is True
        ]
        referencia_anterior = next((x for x in reversed(anteriores) if x), "")

        janela = Toplevel(self)
        janela.title("FiscalPro - Revisao de aplicabilidade em conjunto")
        janela.geometry("1050x570")
        janela.minsize(820, 480)
        janela.transient(self)
        janela.grab_set()
        corpo = ttk.Frame(janela, padding=14)
        corpo.pack(fill=BOTH, expand=True)
        ttk.Label(
            corpo,
            text=f"Blocos de {dados['competencia']} / {dados['uf']} - revise apenas o que foi comprovado",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 5))
        ttk.Label(
            corpo,
            text="Manter nao altera o bloco. Sem registros so pode ser confirmado com evidencia. "
                 "Se houver registros exigidos, escolha 'A escriturar'.",
            wraplength=950,
        ).pack(anchor="w", pady=(0, 12))
        lista = ttk.Frame(corpo)
        lista.pack(fill=BOTH, expand=True)
        for coluna, titulo in enumerate(("Bloco", "Situacao", "Referencia documental (8 a 200 caracteres)")):
            ttk.Label(lista, text=titulo, font=("Segoe UI", 10, "bold")).grid(
                row=0, column=coluna, sticky="w", padx=(3, 8), pady=(0, 7),
            )

        escolhas: dict[str, StringVar] = {}
        referencias: dict[str, StringVar] = {}
        for indice, bloco in enumerate(blocos, 1):
            existente = atual.get(bloco) or {}
            escolha = StringVar(master=janela, value="MANTER")
            referencia = StringVar(
                master=janela,
                value=str(existente.get("referencia") or "").strip() or referencia_anterior,
            )
            escolhas[bloco], referencias[bloco] = escolha, referencia
            ttk.Label(lista, text=bloco, width=6).grid(
                row=indice, column=0, sticky="w", padx=(3, 8), pady=5,
            )
            a, b = SITUACOES_POR_BLOCO[bloco]
            opcoes = (
                ("Manter (sem alteracao)", "MANTER"),
                (a.replace("_", " ").capitalize(), "1"),
                (b.replace("_", " ").capitalize(), "2"),
                ("Remover revisao", "REMOVER"),
            )
            # Exibir nomes explicativos sem perder o identificador da opcao.
            nomes = [t for t, _ in opcoes]
            indice_opcao = StringVar(master=janela, value=nomes[0])
            def sincronizar(_valor=None, *, var=indice_opcao, alvo=escolha, op=opcoes):
                alvo.set(next(codigo for titulo, codigo in op if titulo == var.get()))
            combo = ttk.Combobox(
                lista, textvariable=indice_opcao, values=nomes,
                state="readonly", width=35,
            )
            combo.grid(row=indice, column=1, sticky="ew", padx=(0, 8), pady=5)
            combo.bind("<<ComboboxSelected>>", sincronizar)
            ttk.Entry(lista, textvariable=referencia).grid(
                row=indice, column=2, sticky="ew", pady=5,
            )
        lista.columnconfigure(2, weight=1)
        ttk.Label(
            corpo, text="Referencia comum (opcional; preenche apenas campos vazios):",
        ).pack(anchor="w", pady=(8, 2))
        referencial_comum = StringVar(master=janela, value=referencia_anterior)
        ttk.Entry(corpo, textvariable=referencial_comum).pack(fill=X)

        def preencher_vazios() -> None:
            valor = referencial_comum.get().strip()
            if not valor:
                return
            for var in referencias.values():
                if not var.get().strip():
                    var.set(valor)

        ttk.Button(
            corpo, text="Copiar referencia para campos vazios", command=preencher_vazios,
        ).pack(anchor="w", pady=(5, 9))
        confirmar_1010 = BooleanVar(master=janela, value=False)
        ttk.Checkbutton(
            corpo,
            text="Bloco 1 sem adicionais: conferi individualmente os 13 indicadores "
                 "1010 e todos sao N (nao presumir).",
            variable=confirmar_1010,
        ).pack(anchor="w", pady=(4, 9))
        botoes = ttk.Frame(corpo)
        botoes.pack(fill=X, side="bottom", pady=(6, 0))

        def salvar() -> None:
            alteracoes = {
                bloco: {
                    "opcao": escolhas[bloco].get(),
                    "referencia": referencias[bloco].get().strip(),
                    "confirmacao_1010": confirmar_1010.get() if bloco == "1" else False,
                }
                for bloco in blocos if escolhas[bloco].get() != "MANTER"
            }
            if not alteracoes:
                messagebox.showinfo(
                    "Nada alterado", "Selecione ao menos um bloco para revisar.",
                    parent=janela,
                )
                return
            try:
                candidato = preparar_revisao_blocos_lote(
                    dados, alteracoes, conferencia_confirmada=True,
                )
            except ValueError as exc:
                messagebox.showerror("Revisao nao salva", str(exc), parent=janela)
                return
            detalhes = "\n".join(
                f"{bloco}: "
                + ("REMOVER REVISAO" if item["opcao"] == "REMOVER"
                   else SITUACOES_POR_BLOCO[bloco][int(item["opcao"]) - 1])
                for bloco, item in alteracoes.items()
            )
            if not messagebox.askyesno(
                "Confirmacao documental por bloco",
                f"CNPJ {dados['cnpj_empresa']} / {dados['competencia']}\n\n"
                + detalhes
                + "\n\nConfirma que cada decisao foi conferida com os documentos "
                  "aplicaveis a este bloco? Nao presume ausencia de movimento "
                  "e nao libera transmissao.",
                default="no", icon="warning", parent=janela,
            ):
                return
            dados.update(candidato)
            if self.previa is not None:
                self._atualizar_aplicabilidade()
            janela.destroy()
            self.status_var.set(
                f"Aplicabilidade: {len(alteracoes)} bloco(s) revisado(s). "
                "Gere a previa e confira o fechamento."
            )

        ttk.Button(botoes, text="Cancelar", command=janela.destroy).pack(side=RIGHT)
        ttk.Button(
            botoes, text="Conferir e salvar revisoes", command=salvar,
        ).pack(side=RIGHT, padx=(0, 10))
        janela.bind("<Escape>", lambda _event: janela.destroy())

    def revisar_aplicabilidade(self) -> None:
        try:
            dados = self._declaracoes_aplicabilidade()
            uf = dados["uf"]
            disponiveis = ("B", "G", "H", "K", "1") if uf == "DF" else ("G", "H", "K", "1")
            bloco = simpledialog.askstring(
                "Aplicabilidade EFD", "Informe o bloco a revisar: " + ", ".join(disponiveis),
                parent=self,
            )
            if bloco is None:
                return
            bloco = bloco.strip().upper()
            if bloco not in disponiveis:
                raise ValueError("Bloco nao disponivel para esta UF")
            estados = SITUACOES_POR_BLOCO[bloco]
            escolha = simpledialog.askstring(
                f"Bloco {bloco}",
                f"1 = {estados[0]}\n2 = {estados[1]}\n3 = REMOVER REVISAO\n"
                "Nenhuma opcao presume ausencia de operacao.",
                parent=self,
            )
            if escolha is None:
                return
            if escolha.strip() not in ("1", "2", "3"):
                raise ValueError("Informe 1, 2 ou 3")
            candidato = {**dados, "blocos": dict(dados["blocos"])}
            if escolha.strip() == "3":
                candidato["blocos"].pop(bloco, None)
            else:
                # Reutilizar somente evidencias ja informadas neste CNPJ e
                # competencia. A sugestao e editavel e nunca confirma
                # automaticamente a ausencia de movimento de outro bloco.
                atual = dados["blocos"].get(bloco) or {}
                referencia_atual = str(atual.get("referencia") or "").strip()
                anteriores = [
                    str(item.get("referencia") or "").strip()
                    for nome, item in reversed(list(dados["blocos"].items()))
                    if nome != bloco and isinstance(item, dict)
                    and item.get("revisado") is True
                ]
                sugestao = referencia_atual or next(
                    (valor for valor in anteriores if valor), ""
                )
                referencia = simpledialog.askstring(
                    f"Fundamento bloco {bloco}",
                    "Referencia documental ou fundamento da revisao (8 a 200 caracteres):\n"
                    "Quando disponivel, a ultima referencia desta competencia "
                    "aparece preenchida. Mantenha-a SOMENTE se a mesma evidencia "
                    "tambem fundamentar este bloco.",
                    initialvalue=sugestao,
                    parent=self,
                )
                if referencia is None:
                    return
                referencia = referencia.strip()
                if not messagebox.askyesno(
                    "Confirmar revisao do bloco",
                    f"CNPJ {dados['cnpj_empresa']} / {dados['competencia']} / {uf}\n"
                    f"Bloco {bloco}: {estados[int(escolha.strip()) - 1]}\n"
                    "Confirma a revisao documental? Nao libera o PVA.",
                    default="no", parent=self,
                ):
                    return
                registro_bloco = {
                    "situacao": estados[int(escolha.strip()) - 1],
                    "revisado": True, "referencia": referencia,
                }
                if bloco == "1" and escolha.strip() == "1":
                    from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
                    # Usar a caixa existente: 13 respostas explicitas S/N.
                    # Sem confirmacao, nao inventar N nem gerar registro 1010.
                    anterior = (dados["blocos"].get("1") or {}).get("indicadores_1010") or {}
                    exemplo = ",".join(str(anterior.get(c, "?")) for c in CAMPOS_1010)
                    respostas = simpledialog.askstring(
                        "Registro 1010 - 13 respostas S/N",
                        "Informe S (sim) ou N (nao), separados por virgula,\\n"
                        "na ordem: " + ", ".join(CAMPOS_1010) + "\\n"
                        "Confira com a contabilidade e a UF. Nao presuma N.",
                        initialvalue=exemplo, parent=self,
                    )
                    if respostas is None:
                        return
                    valores = [v.strip().upper() for v in respostas.split(",")]
                    if len(valores) != len(CAMPOS_1010) or any(v != "N" for v in valores):
                        raise ValueError(
                            "Para SEM_REGISTROS_ADICIONAIS, confirme 13 indicadores N. "
                            "Algum S exige escrituracao adicional e revisao especifica."
                        )
                    registro_bloco["indicadores_1010"] = dict(zip(CAMPOS_1010, valores))
                candidato["blocos"][bloco] = registro_bloco
            memoria = analisar_aplicabilidade_blocos(
                cnpj=str(dados["cnpj_empresa"]), competencia=str(dados["competencia"]),
                uf=str(uf), declaracoes=candidato,
            )
            dados.update(candidato)
            if self.previa is not None:
                self._atualizar_aplicabilidade()
            self.status_var.set(
                "Revisao de aplicabilidade registrada. "
                f"Blocos pendentes: {', '.join(memoria['blocos_pendentes']) or 'nenhum'}."
            )
        except ValueError as exc:
            messagebox.showerror("Aplicabilidade invalida", str(exc), parent=self)

    def _declaracoes_difal(self) -> dict[str, object]:
        import re
        cnpj = re.sub(r"\D", "", self.cnpj_var.get())
        competencia = self.competencia_var.get().strip()
        uf = self.uf_var.get().strip().upper()
        chave = (cnpj, competencia)
        if chave not in self.difal_por_periodo:
            destinos = sorted({
                item["uf_destino"] for item in self.previa.triagem_difal_nfe
            }) if self.previa is not None else []
            self.difal_por_periodo[chave] = modelo_conferencia_difal(
                cnpj=cnpj, competencia=competencia,
                uf_origem=uf, ufs_destino=destinos,
            )
        dados = self.difal_por_periodo[chave]
        # Ao regenerar XMLs, acrescentar destinos descobertos posteriormente
        # sem perder declaracoes existentes na sessao.
        if self.previa is not None:
            destinos = {
                item["uf_destino"] for item in self.previa.triagem_difal_nfe
            }
            ausentes = destinos - set(dados["ufs"])
            if ausentes:
                modelo = modelo_conferencia_difal(
                    cnpj=cnpj, competencia=competencia, uf_origem=uf,
                    ufs_destino=sorted(ausentes),
                )
                dados["ufs"].update(modelo["ufs"])
        return dados

    def _atualizar_memoria_difal(self) -> None:
        if self.previa is None:
            return
        dados = self._declaracoes_difal()
        resultado = preparar_e300_e310_e316(
            cnpj=self.previa.cnpj, competencia=self.previa.competencia,
            uf_origem=self.previa.uf, declaracoes=dados,
            triagens=self.previa.triagem_difal_nfe,
        )
        self.previa.confirmacoes_difal_por_uf = {
            **dados, "ufs": {
                uf: {**item, "e310": dict(item["e310"]), "e316": [
                    dict(obr) for obr in item["e316"]
                ]} for uf, item in dados["ufs"].items()
            },
        }
        self._set_texto_difal(
            formatar_painel_e300(resultado) + "\n\n" +
            formatar_painel_difal_nfe(
                self.previa.triagem_difal_nfe, self.previa.resumo_difal_nfe,
                cnpj=self.previa.cnpj, competencia=self.previa.competencia,
                uf_origem=self.previa.uf, situacao_e300=resultado,
            )
        )

    def _selecionar_uf_difal(self) -> tuple[dict[str, object], str]:
        if self.previa is None:
            raise ValueError("Gere a previa antes de revisar DIFAL/FCP")
        dados = self._declaracoes_difal()
        if not dados["ufs"]:
            raise ValueError("Nenhuma UF de destino cadastrada para revisao")
        uf = simpledialog.askstring(
            "UF de destino DIFAL", "Informe a UF: " + ", ".join(sorted(dados["ufs"])),
            parent=self,
        )
        if uf is None:
            return dados, ""
        uf = uf.strip().upper()
        if uf not in dados["ufs"]:
            raise ValueError("UF nao encontrada; revise o XML e o cadastro de destinos")
        return dados, uf

    def conferir_gnre_planilha(self) -> None:
        """Importa somente pre-conciliacao GNRE; nao lancar E316 automaticamente."""
        if self.previa is None:
            messagebox.showwarning(
                "Sem previa", "Gere a previa de XMLs antes de importar GNRE.",
                parent=self,
            )
            return
        arquivo = filedialog.askopenfilename(
            parent=self, title="Importar conciliacao GNRE x XML - SOMENTE REVISAO",
            filetypes=[("Planilha FiscalPro de GNRE", "*.xlsx")],
        )
        if not arquivo:
            return
        try:
            resultado = preparar_conciliacao_gnre_planilha(
                arquivo, cnpj=self.previa.cnpj,
                competencia=self.previa.competencia,
                triagens=self.previa.triagem_difal_nfe,
            )
        except (ValueError, OSError, TypeError) as exc:
            messagebox.showerror(
                "GNRE nao importada", str(exc), parent=self,
            )
            return
        self.conciliacao_gnre = resultado
        self._set_texto_difal(formatar_conciliacao_gnre_planilha(resultado))
        self.abas_resultados.select(self.aba_difal_resultados)
        self.status_var.set(
            f"GNRE: {resultado['quantidade_conciliadas']} guia(s) "
            f"conferida(s) sem lancamento E316; "
            f"{resultado['quantidade_em_revisao']} a revisar."
        )
        messagebox.showinfo(
            "GNREs lidas para conferencia",
            "As guias foram cruzadas com NF-e da previa. "
            "Nenhum E316, E310 ou pagamento foi registrado. "
            "Confira as divergencias na aba DIFAL antes de documentar obrigacoes.",
            parent=self,
        )

    def importar_e316_gnre_revisada_lote(self) -> None:
        """Registra E316 revisados por UF; exige planilha e confirmacao expressa."""
        if self.previa is None or not getattr(self, "conciliacao_gnre", None):
            messagebox.showwarning(
                "Falta conciliacao GNRE",
                "Primeiro importe a planilha de conciliacao GNRE desta sessao.",
                parent=self,
            )
            return
        arquivo = filedialog.askopenfilename(
            parent=self, title="Selecione o E316 revisado por UF - NAO TRANSMITIR",
            filetypes=[("Planilha E316 revisada", "*.xlsx")],
        )
        if not arquivo:
            return
        try:
            dados = self._declaracoes_difal()
            proposta, resumo = preparar_importacao_e316_gnre_revisada(
                arquivo,
                conciliacao=self.conciliacao_gnre,
                declaracoes_atuais=dados,
            )
        except (ValueError, OSError, TypeError, KeyError) as exc:
            messagebox.showerror("E316 nao importado", str(exc), parent=self)
            return
        total = str(resumo["total"]).replace(".", ",")
        if not messagebox.askyesno(
            "Confirmar obrigacoes E316 por UF",
            f"{resumo['qtd_guias']} GNRE(s), {resumo['qtd_grupos']} grupo(s) "
            f"e {len(resumo['ufs'])} UF(s) aprovados na planilha.\n"
            f"Valor total: R$ {total}.\n\n"
            "Confirma que COD_OR, COD_REC, MES_REF, vencimento e "
            "a documentacao de cada grupo foram revisados?\n\n"
            "Os E316 serao documentados apenas na memoria. "
            "Nenhum pagamento, E310, credito ou transmissao sera presumido. "
            "Nao repetir o lote para evitar duplicidade.",
            default="no", icon="warning", parent=self,
        ):
            return
        chave = (self.previa.cnpj, self.previa.competencia)
        anterior = self.difal_por_periodo.get(chave)
        self.difal_por_periodo[chave] = proposta
        try:
            self._atualizar_memoria_difal()
        except Exception as exc:
            if anterior is None:
                self.difal_por_periodo.pop(chave, None)
            else:
                self.difal_por_periodo[chave] = anterior
            messagebox.showerror(
                "E316 nao importado", f"Falha ao atualizar memoria: {exc}", parent=self,
            )
            return
        self.status_var.set(
            f"E316 revisados em memoria: {resumo['qtd_guias']} "
            f"obrigacao(oes), {len(resumo['ufs'])} UF(s). "
            "E310 e demais documentos continuam pendentes."
        )
        self.abas_resultados.select(self.aba_difal_resultados)
        messagebox.showinfo(
            "E316 documentados para revisao",
            f"{resumo['qtd_guias']} E316 adicionados apenas na memoria. "
            "A conciliacao final E310/E316 por UF ainda e obrigatoria.",
            parent=self,
        )

    def conferir_e310_e316_por_uf(self) -> None:
        """Mostra diferencas documentais entre XMLs, E316 e E310 por UF."""
        if self.previa is None:
            messagebox.showwarning(
                "Sem previa", "Gere a previa dos XMLs antes da conferencia.",
                parent=self,
            )
            return
        try:
            resultado = preparar_conferencia_e310_e316_por_uf(
                declaracoes=self._declaracoes_difal(),
                triagens=self.previa.triagem_difal_nfe,
                cnpj=self.previa.cnpj,
                competencia=self.previa.competencia,
            )
            self._set_texto_difal(formatar_conferencia_e310_e316_por_uf(resultado))
            self.abas_resultados.select(self.aba_difal_resultados)
            self.status_var.set(
                f"Conferencia DIFAL/E316 por UF: {len(resultado['por_uf'])} UF(s), "
                "somente leitura, sem novas obrigacoes."
            )
        except (ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Conferencia E310/E316", str(exc), parent=self)

    def importar_e310_assistido_lote(self) -> None:
        """Registra E310 simplificado somente com confirmacoes por UF no Excel."""
        if self.previa is None:
            messagebox.showwarning(
                "Faltam XMLs", "Gere a previa dos XMLs antes do E310 em lote.",
                parent=self,
            )
            return
        arquivo = filedialog.askopenfilename(
            parent=self,
            title="E310 revisado por UF - SOMENTE CONFERENCIA / NAO TRANSMITIR",
            filetypes=[("Modelo E310 revisado", "*.xlsx")],
        )
        if not arquivo:
            return
        try:
            dados = self._declaracoes_difal()
            proposta, resumo = preparar_e310_simplificado_lote(
                arquivo,
                cnpj=self.previa.cnpj,
                competencia=self.previa.competencia,
                uf_origem=self.previa.uf,
                triagens=self.previa.triagem_difal_nfe,
                declaracoes_atuais=dados,
            )
        except (ValueError, OSError, TypeError, KeyError) as exc:
            messagebox.showerror("E310 em lote nao importado", str(exc), parent=self)
            return
        total = str(resumo["total_recolher_e310"]).replace(".", ",")
        uf_texto = ", ".join(resumo["ufs_aprovadas"])
        if not messagebox.askyesno(
            "Confirmacao fiscal de E310 por UF",
            f"{resumo['quantidade_ufs_aprovadas']} UF(s): {uf_texto}\\n"
            f"Recolhimento declarado: R$ {total}.\\n\\n"
            "Confirma documentalmente que todos os XMLs/eventos foram revisados, "
            "o saldo anterior e zero, nao ha outros creditos, deducoes "
            "ou ajustes e os E316 estao corretos?\\n\\n"
            "Zeros serao lancados SOMENTE nos campos dessas UFs em nome "
            "dessa confirmacao. NAO serao presumidos pagamentos. "
            "A EFD permanece nao transmissivel.",
            default="no", icon="warning", parent=self,
        ):
            return
        chave = (self.previa.cnpj, self.previa.competencia)
        anterior = self.difal_por_periodo.get(chave)
        self.difal_por_periodo[chave] = proposta
        try:
            self._atualizar_memoria_difal()
        except Exception as exc:
            if anterior is None:
                self.difal_por_periodo.pop(chave, None)
            else:
                self.difal_por_periodo[chave] = anterior
            messagebox.showerror("E310 em lote nao aplicado", str(exc), parent=self)
            return
        self.status_var.set(
            f"E310 documentado para {resumo['quantidade_ufs_aprovadas']} UF(s). "
            "Outras UFs permanecem pendentes; nao transmitir."
        )
        self.abas_resultados.select(self.aba_difal_resultados)
        messagebox.showinfo(
            "E310 em lote registrado para conferencia",
            f"{resumo['quantidade_ufs_aprovadas']} UF(s) com E310 documentado. "
            "Revise os candidatos na aba DIFAL e teste no PVA apenas quando "
            "as demais pendencias documentais forem resolvidas.",
            parent=self,
        )

    def preencher_e310_uf(self) -> None:
        try:
            dados, uf = self._selecionar_uf_difal()
            if not uf:
                return
            campo = simpledialog.askstring(
                "Campo E310", "Informe IND_MOV_FCP_DIFAL ou campo monetario:\n"
                + ", ".join(CAMPOS_E310), parent=self,
            )
            if campo is None:
                return
            campo = campo.strip().upper()
            if campo not in (*CAMPOS_E310, "IND_MOV_FCP_DIFAL"):
                raise ValueError("Campo E310 desconhecido")
            item = dados["ufs"][uf]
            valor = simpledialog.askstring(
                f"E310 {uf}: {campo}",
                "Informe valor comprovado, inclusive zero expresso. "
                "Nao utilizar valor estimado dos XMLs.",
                initialvalue=item["e310"].get(campo, ""), parent=self,
            )
            if valor is None:
                return
            copia_uf = {**item, "e310": {**item["e310"], campo: valor.strip()}, "revisado": False}
            copia = {**dados, "ufs": {**dados["ufs"], uf: copia_uf}}
            preparar_e300_e310_e316(
                cnpj=dados["cnpj_empresa"], competencia=dados["competencia"],
                uf_origem=dados["uf_origem"], declaracoes=copia,
            )
            dados["ufs"][uf] = copia_uf
            self._atualizar_memoria_difal()
            self.status_var.set(f"E310 de {uf}: campo {campo} registrado sem homologacao.")
        except ValueError as exc:
            messagebox.showerror("E310 invalido", str(exc), parent=self)

    def adicionar_e316_uf(self) -> None:
        try:
            dados, uf = self._selecionar_uf_difal()
            if not uf:
                return
            item: dict[str, object] = {}
            for nome in ("COD_OR", "VL_OR", "DT_VCTO", "COD_REC", "MES_REF"):
                valor = simpledialog.askstring(f"E316 {uf}", f"Informe {nome} documentado:", parent=self)
                if valor is None:
                    return
                item[nome] = valor.strip()
            referencia = simpledialog.askstring(
                f"E316 {uf}", "Referencia documental da guia/recolhimento:", parent=self,
            )
            if referencia is None:
                return
            item["referencia_documental"] = referencia.strip()
            if not messagebox.askyesno(
                "Comprovacao E316", "Confirma os dados da guia ou obrigacao fiscal?",
                default="no", parent=self,
            ):
                return
            item["documentacao_validada"] = True
            original = dados["ufs"][uf]
            novo = {**original, "e316": [*original["e316"], item], "revisado": False}
            copia = {**dados, "ufs": {**dados["ufs"], uf: novo}}
            preparar_e300_e310_e316(
                cnpj=dados["cnpj_empresa"], competencia=dados["competencia"],
                uf_origem=dados["uf_origem"], declaracoes=copia,
            )
            dados["ufs"][uf] = novo
            self._atualizar_memoria_difal()
        except ValueError as exc:
            messagebox.showerror("E316 invalido", str(exc), parent=self)

    def revisar_difal_uf(self) -> None:
        try:
            dados, uf = self._selecionar_uf_difal()
            if not uf:
                return
            item = dados["ufs"][uf]
            referencia = simpledialog.askstring(
                f"Revisao DIFAL {uf}",
                "Referencia da apuracao (minimo 8 caracteres):",
                initialvalue=item.get("referencia_documental", ""), parent=self,
            )
            if referencia is None:
                return
            if not messagebox.askyesno(
                "Confirmar revisao por UF",
                f"Confirma a revisao documental de {uf}, {dados['competencia']}?\n"
                "Notas, devolucoes, saldos, codigos e guias precisam estar completos.",
                default="no", parent=self,
            ):
                return
            novo = {**item, "revisado": True,
                    "referencia_documental": referencia,
                    "documentos_conciliados": True,
                    "codigos_receita_conferidos": True}
            copia = {**dados, "ufs": {**dados["ufs"], uf: novo}}
            resultado = preparar_e300_e310_e316(
                cnpj=dados["cnpj_empresa"], competencia=dados["competencia"],
                uf_origem=dados["uf_origem"], declaracoes=copia,
                triagens=self.previa.triagem_difal_nfe if self.previa else [],
            )
            if uf in resultado["ufs_sem_candidato"]:
                raise ValueError("Ha divergencias ou campos pendentes em " + uf
                                 + "; nao e possivel confirmar a revisao.")
            dados["ufs"][uf] = novo
            self._atualizar_memoria_difal()
        except ValueError as exc:
            messagebox.showerror("Revisao DIFAL invalida", str(exc), parent=self)

    def _declaracoes_bloco_e(self) -> dict[str, object]:
        import re
        cnpj = re.sub(r"\D", "", self.cnpj_var.get())
        competencia = self.competencia_var.get().strip()
        # Reutilizar a validacao de estabelecimento e competencia.
        ConfirmacoesICMSXML(cnpj, competencia)
        chave = (cnpj, competencia)
        if chave not in self.bloco_e_por_periodo:
            self.bloco_e_por_periodo[chave] = {
                "cnpj_empresa": cnpj, "competencia": competencia,
                "origem": "DECLARADO_PELO_USUARIO",
                "ajustes_e111": [], "obrigacoes_e116": [],
                "revisao_ajustes_e111_confirmada": False,
                "revisao_obrigacoes_e116_confirmada": False,
            }
        return self.bloco_e_por_periodo[chave]

    def _atualizar_bloco_e(self) -> None:
        if self.previa is None:
            return
        declaracoes = self._declaracoes_bloco_e()
        self.previa.confirmacoes_bloco_e = {
            **declaracoes,
            "ajustes_e111": [dict(item) for item in declaracoes["ajustes_e111"]],
            "obrigacoes_e116": [dict(item) for item in declaracoes["obrigacoes_e116"]],
        }
        memoria = montar_memoria_e110_rascunho(
            confirmacoes=self.previa.confirmacoes_apuracao,
            memoria_documental=self.previa.memoria_pre_apuracao_e110,
            cnpj=self.previa.cnpj, competencia=self.previa.competencia,
        )
        painel = preparar_e111_e116(
            confirmacoes=declaracoes,
            registro_e110=memoria["registro_e110_candidato"],
            cnpj=self.previa.cnpj, competencia=self.previa.competencia,
        )
        self._set_texto_ajustes_e(formatar_painel_e111_e116(painel))

    def _incluir_lancamento_bloco_e(self, campo: str, item: dict[str, object]) -> None:
        declaracoes = self._declaracoes_bloco_e()
        copia = {**declaracoes, campo: [*declaracoes[campo], item]}
        if campo == "ajustes_e111":
            copia["revisao_ajustes_e111_confirmada"] = False
        else:
            copia["revisao_obrigacoes_e116_confirmada"] = False
        preparar_e111_e116(
            confirmacoes=copia, registro_e110={},
            cnpj=str(copia["cnpj_empresa"]), competencia=str(copia["competencia"]),
        )
        declaracoes.update(copia)
        self._atualizar_bloco_e()
        self.status_var.set("Lancamento registrado para revisao documental. TXT definitivo bloqueado.")

    def adicionar_e111(self) -> None:
        try:
            self._declaracoes_bloco_e()
            codigo = simpledialog.askstring("Ajuste E111", "COD_AJ_APUR (8 caracteres da tabela UF):", parent=self)
            if codigo is None:
                return
            valor = simpledialog.askstring("Ajuste E111", "Valor documentado do ajuste (R$):", parent=self)
            if valor is None:
                return
            descricao = simpledialog.askstring("Ajuste E111", "Descricao complementar (opcional):", parent=self)
            if descricao is None:
                return
            if not messagebox.askyesno("Documentacao E111",
                                      "Confirma que o documento fiscal de suporte foi conferido?",
                                      default="no", parent=self):
                return
            self._incluir_lancamento_bloco_e("ajustes_e111", {
                "COD_AJ_APUR": codigo, "DESCR_COMPL_AJ": descricao,
                "VL_AJ_APUR": valor, "documentacao_validada": True,
            })
        except ValueError as exc:
            messagebox.showerror("E111 invalido", str(exc), parent=self)

    def adicionar_e116(self) -> None:
        try:
            self._declaracoes_bloco_e()
            campos = [
                ("COD_OR", "Codigo da obrigacao COD_OR:"),
                ("VL_OR", "Valor da obrigacao (R$):"),
                ("DT_VCTO", "Vencimento DDMMAAAA:"),
                ("COD_REC", "Codigo de receita confirmado:"),
                ("MES_REF", "Mes de referencia MMAAAA:"),
            ]
            item: dict[str, object] = {}
            for nome, pergunta in campos:
                valor = simpledialog.askstring("Obrigacao E116", pergunta, parent=self)
                if valor is None:
                    return
                item[nome] = valor
            if not messagebox.askyesno("Documentacao E116",
                                      "Confirma guia, vencimento e codigo de receita conferidos?",
                                      default="no", parent=self):
                return
            item["documentacao_validada"] = True
            self._incluir_lancamento_bloco_e("obrigacoes_e116", item)
        except ValueError as exc:
            messagebox.showerror("E116 invalido", str(exc), parent=self)

    def _revisar_grupo_bloco_e(self, campo: str, flag: str, titulo: str) -> None:
        try:
            declaracoes = self._declaracoes_bloco_e()
            if not messagebox.askyesno(
                titulo,
                f"CNPJ {declaracoes['cnpj_empresa']} - {declaracoes['competencia']}\n"
                f"Itens cadastrados: {len(declaracoes[campo])}.\n\n"
                "Confirma que TODOS os lancamentos ou sua ausencia foram revisados?\n"
                "Nenhum dado sera transmitido.",
                default="no", parent=self,
            ):
                return
            copia = {**declaracoes, flag: True}
            preparar_e111_e116(
                confirmacoes=copia, registro_e110={},
                cnpj=str(copia["cnpj_empresa"]), competencia=str(copia["competencia"]),
            )
            declaracoes[flag] = True
            self._atualizar_bloco_e()
        except ValueError as exc:
            messagebox.showerror("Revisao invalida", str(exc), parent=self)

    def revisar_e111(self) -> None:
        self._revisar_grupo_bloco_e("ajustes_e111", "revisao_ajustes_e111_confirmada", "Revisar E111")

    def revisar_e116(self) -> None:
        self._revisar_grupo_bloco_e("obrigacoes_e116", "revisao_obrigacoes_e116_confirmada", "Revisar E116")

    def excluir_ultimo_bloco_e(self) -> None:
        try:
            dados = self._declaracoes_bloco_e()
            escolha = simpledialog.askstring(
                "Excluir lancamento", "Informe E111 ou E116 para excluir o ultimo item:",
                parent=self,
            )
            if escolha is None:
                return
            grupo = {"E111": ("ajustes_e111", "revisao_ajustes_e111_confirmada"),
                     "E116": ("obrigacoes_e116", "revisao_obrigacoes_e116_confirmada")}.get(escolha.strip().upper())
            if grupo is None or not dados[grupo[0]]:
                raise ValueError("Grupo invalido ou sem lancamentos")
            if not messagebox.askyesno("Confirmar exclusao",
                                      f"Excluir o ultimo item {escolha.upper()}? A revisao sera desfeita.",
                                      default="no", parent=self):
                return
            dados[grupo[0]].pop()
            dados[grupo[1]] = False
            self._atualizar_bloco_e()
        except ValueError as exc:
            messagebox.showerror("Exclusao invalida", str(exc), parent=self)

    def gerar_previa(self) -> bool:
        if not self.fontes:
            messagebox.showwarning("XMLs nao selecionados", "Adicione XMLs, ZIPs ou pastas.", parent=self)
            return False
        if not self.uf_var.get():
            messagebox.showwarning("UF obrigatoria", "Selecione a UF do estabelecimento.", parent=self)
            return False
        self.status_var.set("Conferindo documentos, chaves e valores...")
        self.update_idletasks()
        try:
            chave_periodo = (
                "".join(c for c in self.cnpj_var.get() if c.isdigit()),
                self.competencia_var.get().strip(),
            )
            resultado = montar_previa_sped_xml(
                self.fontes, self.cnpj_var.get(), self.competencia_var.get(),
                self.uf_var.get(), self.datas_entrada,
                self.classificacoes_credito_cte,
                self.custeio_frete_cte_declarado,
                cancelamentos_cte_documentados=self.cancelamentos_cte_por_periodo.get(
                    chave_periodo, {},
                ),
            )
        except (ValueError, OSError) as exc:
            self._invalidar_previa()
            self.status_var.set("Erro na conferencia.")
            messagebox.showerror("Nao foi possivel gerar a previa", str(exc), parent=self)
            return False
        self.previa = resultado
        self._aplicar_confirmacoes_na_previa()
        if self.planilha_fretes_ml:
            try:
                resultado.conciliacao_frete_ml = conciliar_fretes_ml(
                    resultado, self.planilha_fretes_ml,
                )
                self._set_texto_frete_ml(formatar_painel_fretes_ml(
                    resultado.conciliacao_frete_ml,
                ))
            except (OSError, ValueError) as exc:
                resultado.conciliacao_frete_ml = {}
                self._set_texto_frete_ml(f"Falha na conciliação ML: {exc}")
                messagebox.showwarning("Conciliação ML não carregada", str(exc), parent=self)
        else:
            self._set_texto_frete_ml("Conciliação ML não selecionada. O crédito continua em análise.")
        try:
            aplicar_descricoes_unidades_confirmadas(
                resultado, self.descricoes_unidades_confirmadas,
            )
            resultado.diagnostico_catalogo = aplicar_tipos_item_confirmados(
                resultado, self.tipos_item_confirmados,
            )
            reap = self.reaproveitamento_0200_por_periodo.get(
                (resultado.cnpj, resultado.competencia)
            )
            if reap:
                resultado.diagnostico_catalogo = aplicar_reaproveitamento_0200(
                    resultado, reap,
                )
            resultado.diagnostico_catalogo = conferir_catalogo_olist_compartilhado(
                resultado, self.conferencia_catalogo_olist,
            )
            resultado.conferencia_catalogo_olist = dict(self.conferencia_catalogo_olist)
        except ValueError as exc:
            self._invalidar_previa()
            messagebox.showerror("Classificacao de produtos invalida", str(exc), parent=self)
            return False
        self.btn_descricao_unid.configure(
            state="normal" if any(u.get("UNID") == "UNID" for u in resultado.unidades_0190)
            else "disabled"
        )
        self.btn_revenda_transferencia.configure(
            state="normal" if any(
                item.c100.get("IND_OPER") == "0" and item.c100.get("NUM_DOC") == "329"
                and item.c100.get("COD_MOD") == "55" and item.c170
                for item in resultado.documentos
            ) else "disabled"
        )
        resultado.memoria_pre_apuracao_e110 = montar_pre_apuracao_e110(resultado).como_dict()
        self._atualizar_memoria_difal()
        # A triagem CT-e mostra a origem XML, mas os campos D100/D190
        # tambem precisam ter diagnostico da memoria C/D corrigida.
        # Nao repetir as pendencias XML ja documentadas pelo usuario.
        correcoes_atual = self._declaracoes_cde()
        resultado.correcoes_cde_documentadas = {
            **correcoes_atual,
            "itens": [dict(item) for item in correcoes_atual["itens"]],
        }
        cde_corrigida, status_cde = aplicar_correcoes_cde(
            _dados(resultado), resultado.correcoes_cde_documentadas,
        )
        ctes_cancelados = {
            cte["chave"]: cte
            for cte in cde_corrigida.get("transportes_d100") or []
            if (cte.get("d100") or {}).get("COD_SIT") == "02"
        }
        total_d190_exigidos = len(resultado.transportes_d100) - len(ctes_cancelados)
        campos_d190 = ("CST_ICMS", "VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC")
        d190_conferidos = sum(
            bool(cte.get("d190"))
            and all(
                str(grupo.get(campo) or "").strip()
                and not str(grupo.get(campo)).startswith(("REVISAR", "PENDENTE"))
                for grupo in cte["d190"] for campo in campos_d190
            )
            for cte in cde_corrigida.get("transportes_d100") or []
        )
        resumo_cde_cte = (
            "MEMORIA C/D CORRIGIDA (NAO E HOMOLOGACAO FISCAL):\n"
            f"Correcoes C/D aplicadas: {status_cde['quantidade_aplicadas']} | "
            f"Bloqueadas: {status_cde['quantidade_bloqueadas']}\n"
            f"CT-e com campos D190 criticos informados: {d190_conferidos}/"
            f"{total_d190_exigidos}\n"
            f"CT-e com cancelamento documentado: {len(ctes_cancelados)} "
            "(D100 cancelado, sem valores e sem D190).\n"
            "O resumo de trajetos abaixo reflete a ORIGEM XML antes das "
            "correcoes; nao repetir ajustes documentados. "
            "Credito E110 permanece pendente de conferencia.\n"
        )
        self._set_texto_ctes(
            resumo_cde_cte + "\n" + montar_painel_conferencia_cte(
                resultado.transportes_d100, resultado.triagem_creditos_cte,
                cnpj=resultado.cnpj, competencia=resultado.competencia,
                documentos_inventario=resultado.inventario.documentos,
            )
        )
        self.btn_datas_cte_lote.configure(
            state="normal" if sugerir_datas_cte_emissao(
                resultado.inventario.documentos, resultado.competencia, self.datas_entrada,
            ) else "disabled"
        )
        self.btn_datas_nfe_lote.configure(
            state="normal" if agrupar_datas_nfe_entrada_emissao(
                resultado.inventario.documentos, resultado.competencia,
                self.datas_entrada,
            ) else "disabled"
        )
        self.btn_cte_credito_lote.configure(
            state="normal" if sugerir_ctes_credito_a_conferir(
                [doc for doc in resultado.inventario.documentos
                 if doc.chave not in ctes_cancelados],
                self.classificacoes_credito_cte,
            ) else "disabled"
        )
        self._linhas_documentos = []
        for doc in resultado.inventario.documentos:
            emissao = doc.emissao[:10]
            data_entrada = doc.data_entrada_efetiva
            dt_es = datetime.strptime(data_entrada, "%Y-%m-%d").strftime("%d/%m/%Y") if data_entrada else "-"
            cfops = doc.cfop_entrada_sugerido or ", ".join(doc.cfops_documento)
            if doc.modelo == "57":
                transporte = next((t for t in resultado.transportes_d100 if t.chave == doc.chave), None)
                if transporte is not None and transporte.d190:
                    cfops = transporte.d190[0]["CFOP"] + " (sugerido)"
            situacao_exibida = doc.situacao
            valor_exibido = doc.valor
            if doc.chave in ctes_cancelados:
                # A linha representa a memoria fiscal; o inventario/XML
                # permanece disponivel para auditoria sem ser alterado.
                situacao_exibida = "CANCELADO DOCUMENTADO"
                cfops, dt_es, valor_exibido = "-", "-", "-"
            self._linhas_documentos.append((
                doc.chave, doc.modelo, (
                    doc.direcao, doc.numero, emissao, dt_es, cfops,
                    valor_exibido, situacao_exibida, doc.chave,
                ),
            ))
        self._aplicar_filtro_documentos()
        resumo = resultado.resumo
        registros = resumo.get("quantidades_por_registro_previa", {})
        self.resumo_var.set(
            "Entradas: {0} (R$ {1})  |  Saidas: {2} (R$ {3})  |  "
            "C100: {4}  C170: {5}  C190: {6}  D100: {7}  D190: {8}".format(
                resumo.get("documentos_entrada", 0),
                resumo.get("valor_entradas_xml", "0.00"),
                resumo.get("documentos_saida", 0),
                resumo.get("valor_saidas_xml", "0.00"),
                registros.get("C100", 0), registros.get("C170", 0), registros.get("C190", 0),
                len(cde_corrigida.get("transportes_d100") or []),
                sum(len(cte.get("d190") or [])
                    for cte in cde_corrigida.get("transportes_d100") or []),
            )
        )
        pend = resultado.pendencias
        confirmacoes = self._obter_confirmacoes()
        declarados = confirmacoes.campos_e110_declarados()
        documentados = confirmacoes.campos_e110_com_documentacao()
        memoria = conferir_apuracao_icms(declarados, documentados)
        chave_cadastro = (resultado.cnpj, resultado.competencia)
        cadastro = self.cadastro_por_periodo.get(chave_cadastro)
        aplicabilidade = analisar_aplicabilidade_blocos(
            cnpj=resultado.cnpj, competencia=resultado.competencia, uf=resultado.uf,
            declaracoes=self._declaracoes_aplicabilidade(),
        )
        fechamento = diagnosticar_pre_fechamento(
            resultado,
            cadastro_efd=cadastro.cadastro_efd if cadastro else {},
            apuracao_icms=memoria,
            aplicabilidade_blocos_conferida=aplicabilidade["revisao_completa"],
            blocos_com_escrituracao_pendente=tuple(
                aplicabilidade["blocos_com_registros_a_escriturar"]
            ),
        )
        resultado.cadastro_preliminar = cadastro.como_dict() if cadastro else {}
        memoria_e110_tela = montar_memoria_e110_rascunho(
            confirmacoes=resultado.confirmacoes_apuracao,
            memoria_documental=resultado.memoria_pre_apuracao_e110,
            cnpj=resultado.cnpj, competencia=resultado.competencia,
        )
        self._set_texto_e110(formatar_checklist_e110_para_tela(memoria_e110_tela))
        self._atualizar_bloco_e()
        self._atualizar_aplicabilidade()
        conferencia_bloco_e = diagnosticar_conciliacao_bloco_e(
            cnpj=resultado.cnpj, competencia=resultado.competencia,
            campos_e110=declarados, campos_documentados=documentados,
            declaracoes_e111_e116=resultado.confirmacoes_bloco_e,
        )
        self._set_texto_ajustes_e(
            self.txt_ajustes_e.get("1.0", END).rstrip()
            + "\n\n" + formatar_conciliacao_bloco_e(conferencia_bloco_e)
        )
        referencias = resumo.get("nfe_referenciadas_fora_lote", [])
        conciliacao_fretes = resultado.conciliacao_cte
        credito_fretes = resultado.resumo_creditos_cte
        previa_e110 = resultado.memoria_pre_apuracao_e110
        texto = (
            f"PREVIA, NAO TRANSMITIR  |  {resultado.cnpj}  |  {resultado.competencia}  |  {resultado.uf}\n"
            f"Apontamentos: {len(pend)}\n"
            f"NF-e referenciadas fora do lote: {len(referencias)}\n"
            f"CT-e identificados: {conciliacao_fretes.get('qtd_ctes', 0)}\n"
            f"Frete CT-e nos XMLs: R$ {conciliacao_fretes.get('valor_frete_ctes_xml', '0.00')}\n"
            f"ICMS destacado no CT-e (NAO e credito automatico): R$ {conciliacao_fretes.get('icms_destacado_ctes_xml', '0.00')}\n"
            f"Credito potencial de CT-e, sujeito a comprovacao: R$ {credito_fretes.get('credito_potencial_condicionado', '0.00')}\n"
            f"CT-e com credito potencial condicionado: {credito_fretes.get('qtd_credito_potencial_condicionado', 0)}\n"
            f"CT-e com desconto nos repasses declarado: {credito_fretes.get('qtd_custeio_desconto_repasses_declarado', 0)} (comprovacao pendente)\n"
            f"Produtos 0200 com TIPO_ITEM 00 confirmado: {resultado.diagnostico_catalogo.get('qtd_itens_tipo_00_confirmados', 0)}\n"
            f"Catalogo compartilhado Olist: {resultado.diagnostico_catalogo.get('qtd_skus_conciliados_olist', 0)} SKU(s) conciliados, {resultado.diagnostico_catalogo.get('qtd_produtos_nao_conciliados_olist', 0)} divergencia(s)\n"
            f"Unidades 0190 sem descricao homologada: {', '.join(resultado.diagnostico_catalogo.get('unidades_0190_descricao_pendente', [])) or 'nenhuma'}\n"
            f"NF-e saida sem CT-e no lote: {len(conciliacao_fretes.get('nfes_sem_cte_correspondente_no_lote', []))}\n"
            f"ICMS saidas C190 (memoria documental): R$ {previa_e110['total_icms_c190_saidas_xml']}\n"
            f"NF-e saidas conferidas C100 x C190: {previa_e110['quantidade_nfes_saida_conferidas']}/{previa_e110['quantidade_nfes_saida_encontradas']}\n"
            f"E110: debitos/creditos finais nao apurados; credito CT-e condicionado R$ {previa_e110['credito_potencial_cte_condicionado']}\n"
            f"Apuracao ICMS: {memoria.situacao} - imposto a recolher nao calculado\n"
            f"Pre-fechamento EFD: {fechamento.qtd_bloqueios} bloqueio(s)\n"
            f"Saldo credor anterior declarado: {confirmacoes.saldo_credor_anterior_informado or 'PENDENTE'}\n"
            f"Créditos de transferência declarados: {len(confirmacoes.creditos_transferencia_por_chave)} documento(s)\n"
            f"Campos E110 a confirmar/documentar: {', '.join(memoria.campos_pendentes)}\n\n"
            + "\n".join(f"{i}. {item}" for i, item in enumerate(pend, 1))
            + "\n\nPRE-APURACAO ICMS POR CFOP (C190 - NAO E E110 FINAL):\n"
            + "\n".join(
                f"CFOP {cfop}: ICMS R$ {dados['vl_icms']} em {dados['registros_c190']} C190"
                for cfop, dados in previa_e110['icms_c190_por_cfop'].items()
            )
            + "\n\nPRE-FECHAMENTO POR REGISTRO:\n"
            + "\n".join(f"[{p.registro}] {p.mensagem} - {p.proxima_acao}" for p in fechamento.pendencias)
            + "\n\nBLOQUEIO DE TXT: apuracao, ajustes, creditos, saldos, perfil, "
            "completude dos documentos e PVA ainda nao concluidos."
        )
        resultado.diagnostico_fechamento = fechamento.como_dict()
        painel_unificado = consolidar_bloqueios_sped_xml(
            resultado, cadastro_efd=cadastro.cadastro_efd if cadastro else {},
            apuracao_icms=memoria, aplicabilidade=aplicabilidade,
        )
        self._atualizar_auditoria_cde()
        self._set_texto_pendencias(
            formatar_triagem_prioritaria_efd(painel_unificado["triagem_prioritaria"])
            + "\n\n" + formatar_bloqueios_sped_xml(painel_unificado)
            + "\n\nDETALHAMENTO DA PREVIA:\n" + texto
        )
        self.btn_exportar.configure(state="normal")
        self.btn_txt.configure(state="normal")
        self.btn_montagem_integrada.configure(state="normal")
        self._set_texto_montagem_integrada("Previa atualizada. Clique em Conferir montagem integrada EFD.")
        self.status_var.set(
            f"Previa concluida: {len(resultado.inventario.documentos)} documento(s). "
            "TXT desabilitado ate validacao integral."
        )
        self._atualizar_botao_data()
        return True

    def _limpar_filtro_documentos(self) -> None:
        """Restaura a lista completa, sem modificar a sessao fiscal."""
        self.filtro_documentos_var.set("")
        self.tipo_documentos_var.set("Todos")
        self._aplicar_filtro_documentos()

    def _aplicar_filtro_documentos(self) -> None:
        """Filtra somente a lista visivel por numero, chave e tipo."""
        busca = self.filtro_documentos_var.get().strip().lower()
        tipo = self.tipo_documentos_var.get()
        selecionados = set(self.tabela.selection())
        self.tabela.delete(*self.tabela.get_children())
        exibidos = 0
        for chave, modelo, valores in self._linhas_documentos:
            if tipo == "CT-e" and modelo != "57":
                continue
            if tipo == "NF-e" and modelo != "55":
                continue
            if busca and busca not in str(valores[1]).lower() and busca not in chave.lower():
                continue
            self.tabela.insert("", END, iid=chave, values=valores)
            exibidos += 1
            if chave in selecionados:
                self.tabela.selection_add(chave)
        self.contador_documentos_var.set(
            f"{exibidos} de {len(self._linhas_documentos)} documentos"
        )
        self._atualizar_botao_data()

    def _atualizar_botao_data(self) -> None:
        if self.previa is None or not self.tabela.selection():
            self.btn_data.configure(state="disabled")
            self.btn_credito_transf.configure(state="disabled")
            self.btn_credito_cte.configure(state="disabled")
            self.btn_custeio_cte.configure(state="disabled")
            return
        chave = self.tabela.selection()[0]
        doc = next((item for item in self.previa.inventario.documentos if item.chave == chave), None)
        cancelado = chave in {
            item["chave"]
            for item in self.previa.cancelamentos_cte_documentados.get("itens", [])
        }
        entrada = doc is not None and doc.direcao == "ENTRADA" and not cancelado
        transferencia = (
            entrada and doc.modelo == "55"
            and doc.cfop_entrada_sugerido == "2152"
        )
        self.btn_data.configure(state="normal" if entrada else "disabled")
        self.btn_data.configure(
            text="Confirmar data do CT-e" if entrada and doc.modelo == "57"
            else "Confirmar data de entrada"
        )
        self.btn_credito_transf.configure(state="normal" if transferencia else "disabled")
        cte_tomado = entrada and doc.modelo == "57"
        self.btn_credito_cte.configure(state="normal" if cte_tomado else "disabled")
        self.btn_custeio_cte.configure(state="normal" if cte_tomado else "disabled")

    def confirmar_descricao_unid(self) -> None:
        """Confirma descricao da unidade no 0190 sem homologar catalogo."""
        if self.previa is None:
            return
        if not any(u.get("UNID") == "UNID" for u in self.previa.unidades_0190):
            return
        anterior = self.descricoes_unidades_confirmadas.get("UNID", "")
        descricao = simpledialog.askstring(
            "Unidade do registro 0190",
            "O XML utiliza o codigo UNID.\n"
            "Informe a descricao que corresponde a esta unidade no cadastro da filial.\n"
            "Ex.: UNIDADE (somente se for unidade individual, nao caixa/pacote).\n\n"
            "Isso nao homologa os codigos internos nem libera o SPED TXT.",
            initialvalue=anterior, parent=self,
        )
        if descricao is None:
            return
        estado_anterior = dict(self.descricoes_unidades_confirmadas)
        self.descricoes_unidades_confirmadas["UNID"] = descricao.strip()
        self.gerar_previa()
        if self.previa is None:
            self.descricoes_unidades_confirmadas = estado_anterior
            return
        messagebox.showinfo(
            "Unidade confirmada",
            f"0190.UNID=UNID, DESCR={descricao.strip()}.\n"
            "Codigo interno de produtos e catalogo continuam pendentes.",
            parent=self,
        )

    def reaproveitar_0200_anterior(self) -> None:
        """Reaproveita classificacoes, nunca saldos, creditos ou dados fiscais."""
        if self.previa is None:
            messagebox.showwarning(
                "Previa necessaria",
                "Gere a previa de dezembro antes de comparar o 0200 do mes anterior.",
                parent=self,
            )
            return
        caminho = filedialog.askopenfilename(
            parent=self, title="Selecionar previa JSON 0200 do mes anterior",
            filetypes=[("Previas JSON", "*.json")],
        )
        if not caminho:
            return
        try:
            fonte = Path(caminho)
            if fonte.stat().st_size > 12 * 1024 * 1024:
                raise ValueError("JSON anterior excede 12 MB")
            anterior = json.loads(fonte.read_text(encoding="utf-8"))
            if not isinstance(anterior, dict):
                raise ValueError("JSON anterior invalido")
            proposta = propor_reaproveitamento_0200(
                self.previa, anterior, arquivo_fonte=fonte.name,
            )
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("0200 nao reaproveitado", str(exc), parent=self)
            return
        itens = proposta["itens"]
        divergencias = proposta["divergencias"]
        if not messagebox.askyesno(
            "Conferir TIPO_ITEM em lote",
            f"Previas {proposta['competencia_anterior']} -> "
            f"{proposta['competencia']} | {proposta['cnpj_empresa']}\n"
            f"Produtos TIPO_ITEM=00 com SKU/EAN/NCM/CEST/unidade iguais: "
            f"{len(itens)}\n"
            f"Divergentes ou ausentes: {len(divergencias)}\n\n"
            "Confirma reaproveitar SOMENTE a classificacao para revenda "
            "desses produtos identicos?\n\n"
            "Nao copiar saldos, impostos, creditos, datas, CFOP ou "
            "valores de novembro. Produtos divergentes ficam PENDENTES.",
            default="no", icon="warning", parent=self,
        ):
            return
        chave = (self.previa.cnpj, self.previa.competencia)
        anterior_salvo = self.reaproveitamento_0200_por_periodo.get(chave)
        proposta["confirmado_pelo_usuario"] = True
        self.reaproveitamento_0200_por_periodo[chave] = proposta
        self.gerar_previa()
        if self.previa is None:
            if anterior_salvo is None:
                self.reaproveitamento_0200_por_periodo.pop(chave, None)
            else:
                self.reaproveitamento_0200_por_periodo[chave] = anterior_salvo
            return
        messagebox.showinfo(
            "TIPO_ITEM reaproveitado em lote",
            f"{len(itens)} classificacao(oes) 0200 reaproveitada(s).\n"
            f"Produtos divergentes/ausentes: {len(divergencias)}.\n"
            "Confira o diagnostico; NCM, CEST, estoque e apuracao "
            "continuam sujeitos a revisao.",
            parent=self,
        )

    def confirmar_revenda_transferencia(self) -> None:
        """Classifica somente itens da transferencia selecionada e autorizada."""
        if self.previa is None:
            return
        documentos = [
            doc for doc in self.previa.documentos
            if doc.c100.get("IND_OPER") == "0"
            and doc.c100.get("NUM_DOC") == "329"
            and doc.c100.get("COD_MOD") == "55"
        ]
        if len(documentos) != 1:
            messagebox.showerror(
                "Transferencia nao localizada",
                "A previa deve conter exatamente uma NF-e 329 de entrada.",
                parent=self,
            )
            return
        chave = documentos[0].chave
        try:
            codigos = codigos_revenda_transferencia(self.previa, chave)
            if len(codigos) != 18:
                raise ValueError(
                    "A transferencia selecionada nao contem os 18 codigos "
                    "esperados. Confira os XMLs e o estabelecimento."
                )
        except ValueError as exc:
            messagebox.showerror("Classificacao bloqueada", str(exc), parent=self)
            return
        if not messagebox.askyesno(
            "Confirmar mercadorias para revenda",
            f"NF-e 329 - {len(codigos)} COD_ITEM diferentes:\n"
            + ", ".join(codigos)
            + "\n\nConfirma que todos sao mercadorias para revenda "
            "(TIPO_ITEM = 00 no registro 0200)?\n\n"
            "Isso nao comprova os codigos de estoque internos, "
            "nem valida o NCM/CEST ou a descricao 0190. "
            "O TXT continuara bloqueado.",
            icon="warning", default="no", parent=self,
        ):
            return
        anterior = dict(self.tipos_item_confirmados)
        self.tipos_item_confirmados[chave] = {cod: "00" for cod in codigos}
        self.gerar_previa()
        if self.previa is None:
            self.tipos_item_confirmados = anterior
            return
        messagebox.showinfo(
            "Classificacao preliminar registrada",
            f"{len(codigos)} mercadorias da NF-e 329 receberam TIPO_ITEM 00 "
            "na previa. Unidade 0190 e codigos internos continuam em conferencia.",
            parent=self,
        )

    def classificar_ctes_credito_lote(self) -> None:
        """Marca CT-e nao classificados para revisao, sem apropriar credito."""
        if self.previa is None:
            return
        cancelados = {
            item["chave"]
            for item in self.previa.cancelamentos_cte_documentados.get("itens", [])
        }
        propostas = sugerir_ctes_credito_a_conferir(
            [doc for doc in self.previa.inventario.documentos if doc.chave not in cancelados],
            self.classificacoes_credito_cte,
        )
        if not propostas:
            messagebox.showinfo(
                "Sem CT-e novos",
                "Nao ha CT-e autorizado e tomado sem classificacao.", parent=self,
            )
            return
        if not messagebox.askyesno(
            "Classificacao de CT-e para conferencia",
            f"Marcar {len(propostas)} CT-e como CREDITO_A_CONFERIR?\\n\\n"
            "Isso NAO confirma o direito ao credito, NAO altera valores "
            "de imposto e NAO apropria ICMS no E110. O extrato do Mercado Livre "
            "e a revisao fiscal permanecem pendentes.\\n\\n"
            "As classificacoes anteriores serao preservadas.",
            icon="warning", default="no", parent=self,
        ):
            return
        anteriores = dict(self.classificacoes_credito_cte)
        self.classificacoes_credito_cte.update(propostas)
        self.gerar_previa()
        if self.previa is None:
            self.classificacoes_credito_cte = anteriores
            return
        messagebox.showinfo(
            "CT-e marcados para revisao",
            f"{len(propostas)} CT-e classificados como CREDITO_A_CONFERIR. "
            "O valor de ICMS continua fora do E110; a revisao documental "
            "e o TXT permanecem pendentes.",
            parent=self,
        )

    def conciliar_datas_cte_pva_lote(self) -> None:
        """Confere DT_A_P versus CT-e XML e PVA antes de registrar datas."""
        if self.previa is None or self.referencia_pva is None:
            messagebox.showwarning(
                "Fontes ausentes",
                "Gere a previa XML e importe o TXT do PVA pelo botao 2.",
                parent=self,
            )
            return
        try:
            propostas, resumo = preparar_datas_cte_pva(
                self.referencia_pva, self.previa.inventario.documentos,
                cnpj=self.previa.cnpj, competencia=self.previa.competencia,
                uf=self.previa.uf, datas_confirmadas=self.datas_entrada,
            )
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(
                "Conferencia DT_A_P bloqueada", str(exc), parent=self,
            )
            return
        if not propostas:
            messagebox.showinfo(
                "Datas ja registradas",
                f"Todos os {resumo['ctes_conciliados']} CT-e ja possuem "
                "DT_A_P confirmada; nenhuma foi sobrescrita.",
                parent=self,
            )
            return
        detalhes = "\n".join(
            f"CT-e {item['numero']} | XML {item['dt_doc_xml']} "
            f"| PVA {item['dt_a_p_pva']}"
            for item in resumo["detalhes"] if item["status"] == "PROPOSTA"
        )
        if not messagebox.askyesno(
            "Confirmacao documental DT_A_P",
            f"Empresa {self.previa.cnpj} | {self.previa.competencia}\n\n"
            f"{len(propostas)} datas propostas, "
            f"{resumo['datas_preservadas']} datas ja preservadas.\n\n"
            + detalhes
            + "\n\nDT_DOC, XML e PVA coincidem, mas a emissao nao prova "
            "sozinha a data de prestacao/aquisicao. Confirma que "
            "as datas efetivas destes CT-e foram conferidas com a "
            "documentacao original?\n\n"
            "Nenhuma data, credito E110 ou XML sera alterado sem o aceite.",
            default="no", icon="warning", parent=self,
        ):
            return
        anteriores = dict(self.datas_entrada)
        self.datas_entrada.update(propostas)
        self.gerar_previa()
        if self.previa is None:
            self.datas_entrada = anteriores
            return
        self.status_var.set(
            f"DT_A_P: {len(propostas)} datas confirmadas pela revisao; "
            "XMLs e creditos preservados."
        )
        self.conferir_montagem_integrada()

    def confirmar_datas_nfe_lote(self) -> None:
        """Revisao por CFOP e dia, sem assumir recebimento com base na emissao."""
        if self.previa is None:
            return
        grupos = agrupar_datas_nfe_entrada_emissao(
            self.previa.inventario.documentos, self.previa.competencia,
            self.datas_entrada,
        )
        if not grupos:
            messagebox.showinfo(
                "Sem NF-e a revisar",
                "Nao ha NF-e autorizada com um unico CFOP e sem data confirmada.",
                parent=self,
            )
            return
        opcoes = list(grupos)
        texto = "\n".join(
            f"{i+1:2d}. CFOP {cfop} / emissao {dia}: {len(grupos[(cfop, dia)])} NF-e"
            for i, (cfop, dia) in enumerate(opcoes)
        )
        resposta = simpledialog.askstring(
            "Selecionar grupo NF-e (sem alterar datas)",
            "Grupos sugeridos por CFOP e dia da EMISSAO do XML:\n\n"
            + texto
            + "\n\nDigite o numero de UM grupo para revisar. "
            "Cancelar nao altera nada.",
            parent=self,
        )
        if resposta is None:
            return
        try:
            numero = int(resposta.strip())
            if not (1 <= numero <= len(opcoes)):
                raise ValueError("Selecao fora da lista")
        except ValueError:
            messagebox.showwarning(
                "Grupo invalido", "Informe um numero valido da lista.",
                parent=self,
            )
            return
        cfop, dia_emissao = opcoes[numero - 1]
        candidatas = grupos[(cfop, dia_emissao)]
        amostra = []
        for doc in self.previa.inventario.documentos:
            if doc.chave in candidatas and len(amostra) < 8:
                amostra.append(f"NF-e {doc.numero} / chave final {doc.chave[-8:]}")
        digitada = simpledialog.askstring(
            "Data efetiva documentada para o grupo",
            f"CFOP {cfop} | {len(candidatas)} NF-e emitidas em "
            f"{dia_emissao}\n\n"
            + "\n".join(amostra)
            + ("\n..." if len(candidatas) > len(amostra) else "")
            + "\n\nATENCAO: a emissao NAO comprova a entrada efetiva. "
            "Consulte os documentos da operacao, os registros do operador "
            "logistico e a data aplicavel a cada NF-e. "
            "Confirme somente se TODAS tiveram a MESMA data efetiva.\n\n"
            "Informe a data DOCUMENTADA do grupo no formato DD/MM/AAAA. "
            "Cancelar nao altera nada.",
            initialvalue=dia_emissao, parent=self,
        )
        if digitada is None:
            return
        try:
            data = datetime.strptime(digitada.strip(), "%d/%m/%Y").date()
            if data.strftime("%m/%Y") != self.previa.competencia:
                raise ValueError("A data deve pertencer a competencia da previa")
            documentos = {
                doc.chave: doc for doc in self.previa.inventario.documentos
            }
            for chave in candidatas:
                emissao = datetime.fromisoformat(documentos[chave].emissao[:10]).date()
                if data < emissao:
                    raise ValueError(
                        "Data anterior a emissao para uma NF-e do grupo"
                    )
        except (ValueError, KeyError) as exc:
            messagebox.showerror(
                "Data invalida", str(exc), parent=self,
            )
            return
        if not messagebox.askyesno(
            "Confirmacao documental do grupo",
            f"CFOP {cfop} / emissao {dia_emissao}\n"
            f"{len(candidatas)} NF-e receberao DT_E_S "
            f"{data:%d/%m/%Y}.\n\n"
            "Confirma que TODOS os documentos do grupo foram conferidos "
            "e possuem essa MESMA data efetiva de entrada? "
            "Se algum divergir, clique Nao e registre-o separadamente.",
            icon="warning", default="no", parent=self,
        ):
            return
        anterior = dict(self.datas_entrada)
        self.datas_entrada.update({
            chave: data.strftime("%d/%m/%Y") for chave in candidatas
        })
        self.gerar_previa()
        if self.previa is None:
            self.datas_entrada = anterior
            return
        messagebox.showinfo(
            "Datas registradas para conferencia",
            f"{len(candidatas)} NF-e registradas apos sua confirmacao "
            "documental. Nenhum credito ou imposto foi alterado. "
            "O TXT definitivo permanece bloqueado.",
            parent=self,
        )

    def confirmar_datas_cte_lote(self) -> None:
        """Confere todas as sugestoes com lista rolavel e rodape sempre visivel."""
        if self.previa is None:
            return
        sugeridas = sugerir_datas_cte_emissao(
            self.previa.inventario.documentos,
            self.previa.competencia,
            self.datas_entrada,
        )
        if not sugeridas:
            messagebox.showinfo(
                "Nenhuma data nova",
                "Nao ha CT-e elegivel sem data confirmada.",
                parent=self,
            )
            return

        # Nunca mostrar 136 linhas dentro de uma messagebox nativa: no
        # Windows os botoes Sim/Nao ficavam fora da area visivel da tela.
        janela = Toplevel(self)
        janela.title("Conferir datas CT-e do XML (lote)")
        largura = min(800, max(560, self.winfo_screenwidth() - 100))
        altura = min(620, max(390, self.winfo_screenheight() - 160))
        janela.geometry(f"{largura}x{altura}")
        janela.minsize(560, 390)
        janela.transient(self)

        topo = ttk.Frame(janela, padding=(12, 10, 12, 4))
        topo.pack(fill=X)
        ttk.Label(
            topo,
            text=f"{len(sugeridas)} CT-e com data de emissao sugerida pelo XML",
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            topo,
            text=(
                "A data de emissao (dhEmi) NAO comprova a data efetiva da "
                "aquisicao/prestacao (DT_A_P). Consulte os documentos e "
                "confirme somente se TODAS as datas efetivas coincidirem "
                "com as sugeridas. Se alguma for diferente, cancele e "
                "registre-a individualmente."
            ),
            wraplength=740,
            justify="left",
        ).pack(anchor="w", pady=(6, 0))

        # Montar o rodape ANTES da lista garante que os controles nao sejam
        # empurrados para fora da janela quando houver centenas de CT-e.
        rodape = ttk.Frame(janela, padding=(12, 8, 12, 12))
        rodape.pack(side="bottom", fill=X)
        aceito = BooleanVar(master=janela, value=False)
        botao_confirmar = ttk.Button(
            rodape, text=f"Confirmar {len(sugeridas)} datas",
            state="disabled",
        )

        def atualizar_botao() -> None:
            botao_confirmar.configure(
                state="normal" if aceito.get() else "disabled",
            )

        ttk.Checkbutton(
            rodape,
            text="Conferi os documentos: todas as datas efetivas correspondem as sugeridas.",
            variable=aceito,
            command=atualizar_botao,
        ).pack(anchor="w", pady=(0, 8))
        botoes = ttk.Frame(rodape)
        botoes.pack(fill=X)
        ttk.Button(
            botoes, text="Cancelar (sem alterar datas)",
            command=janela.destroy,
        ).pack(side=RIGHT)
        botao_confirmar.pack(in_=botoes, side=RIGHT, padx=(0, 8))

        corpo = ttk.Frame(janela, padding=(12, 4, 12, 4))
        corpo.pack(fill=BOTH, expand=True)
        tabela = ttk.Treeview(
            corpo, columns=("numero", "data"),
            show="headings", selectmode="browse", height=10,
        )
        tabela.heading("numero", text="Numero do CT-e")
        tabela.heading("data", text="Data de emissao (sugestao)")
        tabela.column("numero", width=240, anchor="w", stretch=True)
        tabela.column("data", width=230, anchor="w", stretch=True)
        rolagem = ttk.Scrollbar(corpo, orient="vertical", command=tabela.yview)
        tabela.configure(yscrollcommand=rolagem.set)
        rolagem.pack(side=RIGHT, fill=Y)
        tabela.pack(side=LEFT, fill=BOTH, expand=True)
        for doc in self.previa.inventario.documentos:
            if doc.chave in sugeridas:
                tabela.insert("", END, values=(doc.numero, sugeridas[doc.chave]))

        def registrar_datas() -> None:
            if not aceito.get():
                return
            anteriores = dict(self.datas_entrada)
            self.datas_entrada.update(sugeridas)
            janela.destroy()
            self.gerar_previa()
            if self.previa is None:
                self.datas_entrada = anteriores
                return
            messagebox.showinfo(
                "Datas confirmadas",
                f"{len(sugeridas)} data(s) confirmada(s) e reaplicada(s) a previa. "
                "O SPED TXT continua indisponivel.",
                parent=self,
            )

        botao_confirmar.configure(command=registrar_datas)
        janela.bind("<Escape>", lambda _event: janela.destroy())
        janela.grab_set()

    def confirmar_data_entrada(self) -> None:
        if self.previa is None or not self.tabela.selection():
            return
        chave = self.tabela.selection()[0]
        doc = next((item for item in self.previa.inventario.documentos if item.chave == chave), None)
        if doc is None or doc.direcao != "ENTRADA":
            return
        anterior = self.datas_entrada.get(chave, "")
        resposta = simpledialog.askstring(
            "Confirmar data de aquisicao do CT-e" if doc.modelo == "57"
            else "Confirmar data de entrada da NF-e",
            (f"CT-e {doc.numero}\nInforme a data confirmada de aquisicao do servico (DD/MM/AAAA).\n"
             if doc.modelo == "57" else
             f"NF-e {doc.numero}\nDigite a data efetiva de entrada (DD/MM/AAAA).\n")
            + "Deixe em branco para remover a confirmacao.",
            initialvalue=anterior, parent=self,
        )
        if resposta is None:
            return
        resposta = resposta.strip()
        if resposta:
            try:
                recebido = datetime.strptime(resposta, "%d/%m/%Y").date()
                emissao = datetime.fromisoformat(doc.emissao[:10]).date()
                if recebido < emissao:
                    raise ValueError("A entrada nao pode ser anterior a emissao.")
                if recebido.strftime("%m/%Y") != self.competencia_var.get():
                    raise ValueError("A data deve pertencer a competencia selecionada.")
            except ValueError as exc:
                messagebox.showerror("Data invalida", str(exc), parent=self)
                return
            self.datas_entrada[chave] = recebido.strftime("%d/%m/%Y")
        else:
            self.datas_entrada.pop(chave, None)
        self.gerar_previa()
        if self.tabela.exists(chave):
            self.tabela.selection_set(chave)
            self.tabela.see(chave)

    def _obter_confirmacoes(self) -> ConfirmacoesICMSXML:
        import re
        cnpj = re.sub(r"\D", "", self.cnpj_var.get())
        competencia = self.competencia_var.get().strip()
        chave = (cnpj, competencia)
        if chave not in self.confirmacoes_por_periodo:
            self.confirmacoes_por_periodo[chave] = ConfirmacoesICMSXML(cnpj, competencia)
        return self.confirmacoes_por_periodo[chave]

    def _aplicar_confirmacoes_na_previa(self) -> None:
        if self.previa is not None:
            confirmacoes = self._obter_confirmacoes()
            self.previa.confirmacoes_apuracao = confirmacoes.como_dict()

    def abrir_auditoria_entradas(self) -> None:
        """Auditoria por CFOP/CST e XML original, sem registrar credito."""
        if self.previa is None:
            messagebox.showwarning(
                "Previa necessaria",
                "Gere a previa de NF-e/CT-e para auditar as entradas.",
                parent=self,
            )
            return
        try:
            resumo = auditar_icms_entradas(
                self.previa, verificar_xml_origem=True,
            )
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Falha auditoria entradas", str(exc), parent=self)
            return
        janela = Toplevel(self)
        janela.title("FiscalPro - Auditoria ICMS entradas por CFOP e CST")
        janela.geometry("1040x740")
        janela.minsize(760, 540)
        janela.transient(self)
        janela.grab_set()
        quadro = ttk.Frame(janela, padding=12)
        quadro.pack(fill=BOTH, expand=True)
        ttk.Label(
            quadro,
            text="Auditoria de entradas de ICMS | "
                 f"{resumo['competencia']} / {resumo['uf']}",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 6))
        ttk.Label(
            quadro,
            text="Somente leitura: compara C100, C170, C190 e XML de origem; "
                 "nao confirma ausencia de credito nem altera o E110.",
            wraplength=940,
        ).pack(anchor="w", pady=(0, 8))
        area = ttk.Frame(quadro)
        area.pack(fill=BOTH, expand=True)
        txt = Text(area, wrap="word", font=("Consolas", 10))
        barra = ttk.Scrollbar(area, command=txt.yview)
        txt.configure(yscrollcommand=barra.set)
        txt.pack(side=LEFT, fill=BOTH, expand=True)
        barra.pack(side=RIGHT, fill=Y)
        txt.insert("1.0", formatar_auditoria_entradas(resumo))
        txt.configure(state="disabled")
        ttk.Button(
            quadro, text="Fechar", command=janela.destroy,
        ).pack(anchor="e", pady=(8, 0))
        janela.bind("<Escape>", lambda _event: janela.destroy())
        self.status_var.set(
            "Entradas auditadas: "
            f"{resumo['contagem']['nfe_entrada']} NF-e; "
            f"{resumo['contagem']['com_inconsistencias']} com inconsistencias. "
            "Nenhum credito apropriado."
        )

    def conferir_origens_credito_e110(self) -> None:
        """Exibe fontes C190/D190 e o credito condicionado; sem lancamentos."""
        if self.previa is None:
            messagebox.showwarning(
                "Sem previa", "Retome a previa para conferir os creditos.",
                parent=self,
            )
            return
        try:
            resultado = auditar_origens_credito_e110(self.previa)
        except (ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Auditoria dos creditos E110", str(exc), parent=self)
            return
        janela = Toplevel(self)
        janela.title("FiscalPro - Origem dos creditos E110 (somente leitura)")
        janela.geometry("1080x740")
        janela.minsize(750, 520)
        janela.transient(self)
        quadro = ttk.Frame(janela, padding=10)
        quadro.pack(fill=BOTH, expand=True)
        ttk.Label(
            quadro,
            text="Auditoria ICMS por CT-e / NF-e - sem lancamentos no E110",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 8))
        area = ttk.Frame(quadro)
        area.pack(fill=BOTH, expand=True)
        texto = Text(area, wrap="word", font=("Consolas", 10))
        barra = ttk.Scrollbar(area, command=texto.yview)
        texto.configure(yscrollcommand=barra.set)
        texto.pack(side=LEFT, fill=BOTH, expand=True)
        barra.pack(side=RIGHT, fill=Y)
        texto.insert("1.0", formatar_auditoria_origens_credito_e110(resultado))
        texto.configure(state="disabled")
        ttk.Button(
            quadro, text="Fechar", command=janela.destroy,
        ).pack(anchor="e", pady=(8, 0))
        janela.bind("<Escape>", lambda _event: janela.destroy())

    def abrir_apuracao_automatica(self) -> None:
        """Demonstra o ICMS calculavel e registra apenas propostas aprovadas."""
        if self.previa is None:
            messagebox.showwarning(
                "Previa necessaria", "Gere a previa XML antes de apurar o ICMS.",
                parent=self,
            )
            return
        try:
            painel = preparar_apuracao_automatica(self.previa)
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Apuracao nao montada", str(exc), parent=self)
            return
        janela = Toplevel(self)
        janela.title("FiscalPro - Demonstrativo automatico de ICMS (pre-apuracao)")
        janela.geometry("950x730")
        janela.minsize(760, 550)
        janela.transient(self)
        janela.grab_set()
        quadro = ttk.Frame(janela, padding=10)
        quadro.pack(fill=BOTH, expand=True)
        ttk.Label(
            quadro, text=f"Pre-apuracao ICMS | {painel['competencia']} / {painel['uf']}",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 5))
        area = ttk.Frame(quadro)
        area.pack(fill=BOTH, expand=True)
        texto = Text(area, wrap="word", font=("Consolas", 10))
        barra = ttk.Scrollbar(area, command=texto.yview)
        texto.configure(yscrollcommand=barra.set)
        texto.pack(side=LEFT, fill=BOTH, expand=True)
        barra.pack(side=RIGHT, fill=Y)
        texto.insert("1.0", formatar_apuracao_automatica(painel))
        texto.configure(state="disabled")
        opcao_debito = BooleanVar(master=janela, value=False)
        opcao_ajustes = BooleanVar(master=janela, value=False)
        ttk.Checkbutton(
            quadro, variable=opcao_debito,
            text="Registrar debito C100/C190 (apos conferir completude das operacoes).",
            state="normal" if painel["debito_documental_c100_c190"] is not None
            else "disabled",
        ).pack(anchor="w", pady=(5, 1))
        ttk.Checkbutton(
            quadro, variable=opcao_ajustes,
            text="Registrar totais E111 revisados (inclui zero se ausencia confirmada).",
            state="normal" if painel["ajustes_e111_revisados"]
            and bool(painel["ajustes_e111_propostos"]) else "disabled",
        ).pack(anchor="w", pady=1)
        if not painel["ajustes_e111_revisados"]:
            ttk.Label(
                quadro,
                text="E111 bloqueado: os ajustes ainda nao foram revisados. "
                     "Nao registrar zero como ausencia sem conferencia.",
                wraplength=875,
            ).pack(anchor="w", pady=(1, 4))
        botoes = ttk.Frame(quadro)
        botoes.pack(fill=X, pady=(10, 1))

        def registrar() -> None:
            debito = opcao_debito.get()
            ajustes = opcao_ajustes.get()
            if not debito and not ajustes:
                messagebox.showwarning(
                    "Escolha uma proposta",
                    "Marque os grupos que foram efetivamente conferidos.",
                    parent=janela,
                )
                return
            if painel["correcoes_cde_bloqueadas"]:
                messagebox.showerror(
                    "C/D bloqueado",
                    "Ha correcoes documentadas bloqueadas; revise antes de registrar E110.",
                    parent=janela,
                )
                return
            ref_debito = ""
            ref_ajustes = ""
            if debito:
                ref_debito = simpledialog.askstring(
                    "Suporte dos debitos",
                    "Referencia da conciliacao completa C100/C190, devolucoes "
                    "e documentos de 12/2026 (8 a 200 caracteres):",
                    parent=janela,
                )
                if ref_debito is None:
                    return
            if ajustes:
                ref_ajustes = simpledialog.askstring(
                    "Suporte dos ajustes",
                    "Referencia documental dos ajustes E111 e revisao de ausencia "
                    "dos demais ajustes da competencia (8 a 200 caracteres):",
                    parent=janela,
                )
                if ref_ajustes is None:
                    return
            if not messagebox.askyesno(
                "Confirmacao fiscal da apuracao",
                "Confirma que os documentos dos grupos selecionados foram "
                "conferidos, incluindo seus zeros? O sistema registra em lote "
                "somente valores apurados, sem presumir creditos fiscais "
                "nem encerrar automaticamente E110/E116. Continuar?",
                default="no", icon="warning", parent=janela,
            ):
                return
            try:
                proposta, resumo = registrar_propostas_apuracao(
                    self.previa, self._obter_confirmacoes(),
                    registrar_debito=debito, registrar_ajustes=ajustes,
                    referencia_debito=ref_debito, referencia_ajustes=ref_ajustes,
                    conferencia_debito_confirmada=debito,
                    conferencia_ajustes_confirmada=ajustes,
                )
                self.confirmacoes_por_periodo[
                    (proposta.cnpj_empresa, proposta.competencia)
                ] = proposta
                self._aplicar_confirmacoes_na_previa()
                self._atualizar_bloco_e()
                janela.destroy()
                self.conferir_montagem_integrada()
                self.status_var.set(
                    f"Pre-apuracao: {resumo['campos_documentados']}/11 campos E110 documentados. "
                    "Creditos fiscais continuam em revisao."
                )
                messagebox.showinfo(
                    "Demonstrativo atualizado",
                    f"{resumo['campos_documentados']} campos E110 documentados. "
                    "Revise os creditos, o saldo anterior e as obrigacoes E116 "
                    "antes de concluir a apuracao. NAO TRANSMITIR.",
                    parent=self,
                )
            except (ValueError, KeyError, TypeError) as exc:
                messagebox.showerror(
                    "Proposta nao registrada", str(exc), parent=janela,
                )

        ttk.Button(botoes, text="Fechar", command=janela.destroy).pack(side=RIGHT)
        ttk.Button(
            botoes, text="Conferir e registrar propostas em lote",
            command=registrar,
        ).pack(side=RIGHT, padx=(0, 8))
        janela.bind("<Escape>", lambda _event: janela.destroy())

    def revisar_e110_local_lote(self) -> None:
        """Preenche de uma vez os 11 campos-base, sem exigir TXT do PVA."""
        if self.previa is None:
            messagebox.showwarning(
                "Falta previa", "Gere a previa XML antes da conferencia E110.",
                parent=self,
            )
            return
        try:
            memoria_corrigida, correcoes = aplicar_correcoes_cde(
                _dados(self.previa), self.previa.correcoes_cde_documentadas,
            )
            if correcoes["quantidade_bloqueadas"]:
                raise ValueError(
                    f"Existem {correcoes['quantidade_bloqueadas']} correcoes C/D bloqueadas."
                )
            confirmado = self._obter_confirmacoes()
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("E110 nao iniciado", str(exc), parent=self)
            return

        janela = Toplevel(self)
        janela.title("FiscalPro - E110 em lote sem TXT do PVA")
        janela.geometry("940x760")
        janela.minsize(780, 650)
        janela.transient(self)
        janela.grab_set()
        quadro = ttk.Frame(janela, padding=12)
        quadro.pack(fill=BOTH, expand=True)
        ttk.Label(
            quadro, text="E110 - revisao por documento | "
                         f"{self.previa.competencia} / {self.previa.uf}",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 6))
        ttk.Label(
            quadro,
            text="Informe somente valores apurados e comprovados. Deixe em branco "
                 "o que ainda nao foi conferido. Zero exige comprovacao. "
                 "Valores de CT-e sao potenciais e NAO viram credito automaticamente.",
            wraplength=890,
        ).pack(anchor="w", pady=(0, 10))

        historico = confirmado.campos_e110_documentados
        entradas: dict[str, StringVar] = {}
        for i, campo in enumerate(CAMPOS_E110):
            linha = ttk.Frame(quadro)
            linha.pack(fill=X, pady=2)
            ttk.Label(linha, text=campo, width=29).pack(side=LEFT)
            val = StringVar(
                master=janela, value=historico.get(campo, {}).get("valor", ""),
            )
            entradas[campo] = val
            entrada = ttk.Entry(linha, textvariable=val, width=18)
            if campo in historico:
                entrada.configure(state="readonly")
            entrada.pack(side=LEFT, padx=(6, 10))
            ttk.Label(linha, text=GRUPO_POR_CAMPO[campo]).pack(side=LEFT)
        ttk.Label(
            quadro, text="Referencias documentais por grupo (8 a 200 caracteres):",
        ).pack(anchor="w", pady=(10, 5))
        referencias: dict[str, StringVar] = {}
        for grupo, titulo in (
            ("apuracao", "Apuracao, NF-e e ajustes:"),
            ("creditos", "Creditos fiscais e CT-e (sem presumir direito):"),
            ("saldo_anterior", "SPED anterior, saldo e transferencias:"),
        ):
            linha = ttk.Frame(quadro)
            linha.pack(fill=X, pady=2)
            ttk.Label(linha, text=titulo, width=47).pack(side=LEFT)
            val = StringVar(master=janela)
            referencias[grupo] = val
            ttk.Entry(linha, textvariable=val).pack(side=LEFT, fill=X, expand=True)
        memoria_e110 = self.previa.memoria_pre_apuracao_e110 or {}
        proposta_debito: dict[str, object] | None = None
        try:
            proposta_debito = calcular_proposta_debitos_xml(
                memoria_e110, cnpj=self.previa.cnpj,
                competencia=self.previa.competencia,
            )
        except ValueError:
            pass
        if proposta_debito:
            ttk.Label(
                quadro,
                text=(
                    "DEBITOS C100/C190 CONCILIADOS: R$ "
                    + str(proposta_debito["valor_documental"])
                    + " em " + str(proposta_debito["nfes_conciliadas"])
                    + " NF-e. Valor candidato; confirmar completude do mes, "
                      "ajustes e outras fontes antes de aceitar no E110."
                ),
                wraplength=875,
            ).pack(anchor="w", pady=(8, 2))
            def sugerir_debito() -> None:
                if "VL_TOT_DEBITOS" in historico:
                    messagebox.showinfo(
                        "Debito ja documentado",
                        "VL_TOT_DEBITOS ja foi documentado. Para substituir, "
                        "retire a comprovacao antiga e reavalie as fontes.",
                        parent=janela,
                    )
                    return
                if messagebox.askyesno(
                    "Adotar debito documental para conferencia",
                    "O somatorio C100/C190 do lote foi calculado. "
                    "Confirma que todas as operacoes, ajustes e fontes "
                    "relevantes de dezembro foram conferidas e que esse total "
                    "corresponde ao VL_TOT_DEBITOS? "
                    "A proposta NAO inclui credito de CT-e.",
                    default="no", parent=janela,
                ):
                    entradas["VL_TOT_DEBITOS"].set(
                        str(proposta_debito["valor_documental"])
                    )
            ttk.Button(
                quadro,
                text="Usar total C100/C190 no debito (apos conferencia)",
                command=sugerir_debito,
            ).pack(anchor="w", pady=(2, 5))
        else:
            ttk.Label(
                quadro,
                text="Debito C100/C190: candidato bloqueado ate a conciliacao "
                     "dos documentos de saida do lote.",
                wraplength=875,
            ).pack(anchor="w", pady=(4, 3))
        ttk.Label(
            quadro,
            text=(
                "Referencia informativa dos XMLs: ICMS saidas R$ "
                + str(memoria_e110.get("total_icms_c190_saidas_xml") or "nao apurado")
                + "; ICMS CT-e POTENCIAL (nao apropriado) R$ "
                + str(memoria_e110.get("credito_potencial_cte_condicionado") or "nao apurado")
            ),
            wraplength=875,
        ).pack(anchor="w", pady=(8, 5))
        confirmado_transferencia = BooleanVar(master=janela, value=False)
        confirmado_documentos = BooleanVar(master=janela, value=False)
        ttk.Checkbutton(
            quadro, variable=confirmado_transferencia,
            text="Conferi o saldo anterior e eventuais transferencias no SPED anterior.",
        ).pack(anchor="w", pady=2)
        ttk.Checkbutton(
            quadro, variable=confirmado_documentos,
            text="Conciliei NF-e, CT-e, ajustes, recolhimentos e fontes externas do mes.",
        ).pack(anchor="w", pady=2)
        rodape = ttk.Frame(quadro)
        rodape.pack(fill=X, pady=(13, 2))

        def salvar() -> None:
            vals = {campo: var.get() for campo, var in entradas.items() if var.get().strip()}
            refs = {grupo: var.get().strip() for grupo, var in referencias.items() if var.get().strip()}
            if not messagebox.askyesno(
                "Conferir lote E110",
                f"{len(vals)} campo(s) informado(s); "
                f"{sum(c not in historico for c in vals)} novo(s).\n"
                "Confirma que cada valor possui documento fiscal de suporte "
                "e que nenhum zero ou credito foi presumido? "
                "A conferência nao homologa a apuracao nem permite transmissao.",
                default="no", parent=janela,
            ):
                return
            try:
                proposta, resumo = preparar_e110_lote_sem_pva(
                    confirmado, previa_corrigida=memoria_corrigida,
                    valores=vals, referencias=refs,
                    conferencia_documental_confirmada=True,
                    transferencia_saldo_conferidos=confirmado_transferencia.get(),
                    documentos_conciliados=confirmado_documentos.get(),
                )
            except (ValueError, KeyError, TypeError) as exc:
                messagebox.showerror("E110 nao salvo", str(exc), parent=janela)
                return
            self.confirmacoes_por_periodo[
                (proposta.cnpj_empresa, proposta.competencia)
            ] = proposta
            self._aplicar_confirmacoes_na_previa()
            self._atualizar_bloco_e()
            janela.destroy()
            self.conferir_montagem_integrada()
            self.status_var.set(
                "E110 em lote documentado: "
                f"{resumo['campos_documentados']}/11 campos; "
                f"{len(resumo['campos_pendentes'])} pendente(s). "
                "TXT definitivo ainda bloqueado."
            )
            messagebox.showinfo(
                "E110 registrado",
                f"{resumo['campos_documentados']}/11 campos-base documentados; "
                f"{len(resumo['campos_pendentes'])} pendentes.\n"
                "Confira E111/E116 e a memoria do bloco E. "
                "Nao assinar nem transmitir.",
                parent=self,
            )

        ttk.Button(rodape, text="Cancelar", command=janela.destroy).pack(side=RIGHT)
        ttk.Button(
            rodape, text="Salvar campos conferidos", command=salvar,
        ).pack(side=RIGHT, padx=(0, 8))
        janela.bind("<Escape>", lambda _event: janela.destroy())

    def revisar_e110_pva_lote(self) -> None:
        """Revisa a memoria E110, exigindo tres aceites e fontes distintas."""
        if self.previa is None or self.referencia_pva is None:
            messagebox.showwarning(
                "Fontes ausentes",
                "Gere a previa e importe o TXT do PVA antes de revisar o E110.",
                parent=self,
            )
            return
        ref = self.referencia_pva
        if not ref.e110:
            messagebox.showerror(
                "E110 ausente", "TXT PVA nao contem apuracao E110.", parent=self,
            )
            return
        try:
            memoria_corrigida, correcoes = aplicar_correcoes_cde(
                _dados(self.previa), self.previa.correcoes_cde_documentadas,
            )
            if correcoes["quantidade_bloqueadas"]:
                raise ValueError("Correcoes C/D bloqueadas; revise os CT-e primeiro")
            confirmado = self._obter_confirmacoes()
            resumo = (
                f"CNPJ {ref.cnpj} | {ref.competencia} | {ref.uf}\n"
                f"E110 PVA: Debitos R$ {ref.e110['debitos']:.2f}, "
                f"Creditos R$ {ref.e110['creditos']:.2f}, "
                f"Recolher R$ {ref.e110['recolher']:.2f}\n\n"
                "Os valores coincidentes NAO provam o direito aos creditos. "
                "A revisao de creditos deve considerar tomador do frete, "
                "contratacao, natureza das operacoes e documentos originais.\n\n"
                "Confirma que TODOS os creditos CT-e informados no E110 "
                "foram revisados fiscalmente, com comprovantes?"
            )
            if not messagebox.askyesno(
                "1/3 - Creditos de CT-e",
                resumo, default="no", icon="warning", parent=self,
            ):
                return
            if not messagebox.askyesno(
                "2/3 - Documentos",
                "Confirma que NF-e/CT-e, eventos, devolucoes, ajustes, "
                "recolhimentos e fretes do periodo foram conciliados "
                "com documentos externos, e nao apenas com este lote XML?",
                default="no", icon="warning", parent=self,
            ):
                return
            if not messagebox.askyesno(
                "3/3 - Saldo e transferencias",
                "Confirma que o saldo credor anterior e eventuais "
                "transferencias entre estabelecimentos foram verificados "
                "no SPED anterior e nos documentos, inclusive os zeros?",
                default="no", icon="warning", parent=self,
            ):
                return
            referencias = []
            for nome, pergunta in (
                ("Apuracao E110", "Referencia da apuracao, NF-e e ajustes conferidos:"),
                ("Creditos CT-e", "Referencia dos CT-e, tomador e direito ao credito conferidos:"),
                ("Saldo/transferencias", "Referencia do SPED anterior, saldo e transferencias conferidos:"),
            ):
                valor = simpledialog.askstring(nome, pergunta, parent=self)
                if valor is None:
                    return
                referencias.append(valor)
            proposta, resultado = preparar_e110_lote_pva(
                ref, confirmado, previa_corrigida=memoria_corrigida,
                referencia_apuracao=referencias[0],
                referencia_creditos=referencias[1],
                referencia_saldo_transferencia=referencias[2],
                revisao_fiscal_creditos_confirmada=True,
                conciliacao_documentos_confirmada=True,
                revisao_transferencia_confirmada=True,
            )
            self.confirmacoes_por_periodo[(ref.cnpj, ref.competencia)] = proposta
            self._aplicar_confirmacoes_na_previa()
            self._atualizar_bloco_e()
            self.status_var.set(
                f"E110: {resultado['campos_e110_documentados']} campos documentados; "
                f"R$ {resultado['e110_recolher']} apenas para conferencia; "
                "nao transmitir."
            )
            self.conferir_montagem_integrada()
        except (ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("Revisao E110 bloqueada", str(exc), parent=self)

    def confirmar_campo_e110(self) -> None:
        """Registra referencia documental; nao considera o campo homologado."""
        try:
            confirmacoes = self._obter_confirmacoes()
            campo = simpledialog.askstring(
                "Campo E110", "Informe o nome do campo base E110:\\n"
                + ", ".join(CAMPOS_E110),
                parent=self,
            )
            if campo is None:
                return
            campo = campo.strip().upper()
            if campo not in CAMPOS_E110:
                raise ValueError("Selecione um dos 11 campos base do E110")
            valor = simpledialog.askstring(
                "Valor documentado E110",
                f"Valor de {campo} (0,00 somente quando comprovado):",
                initialvalue=confirmacoes.campos_e110_declarados().get(campo, ""),
                parent=self,
            )
            if valor is None:
                return
            referencia = simpledialog.askstring(
                "Referencia documental E110",
                "Identifique a origem documental conferida (SPED anterior, "
                "apuração, relatório ou documento). Não informe senhas ou CPFs.",
                parent=self,
            )
            if referencia is None:
                return
            if not messagebox.askyesno(
                "Confirmacao de registro E110",
                f"Confirma o valor de {campo} com a referencia documental informada?\\n"
                "Nao conclui a apuracao, nem libera o TXT.",
                default="no", parent=self,
            ):
                return
            confirmacoes.informar_campo_e110_documentado(campo, valor, referencia)
            self._aplicar_confirmacoes_na_previa()
            if self.previa is not None:
                self.gerar_previa()
            self.status_var.set(f"{campo} documentado para conferencia. TXT definitivo bloqueado.")
        except ValueError as exc:
            messagebox.showerror("E110 invalido", str(exc), parent=self)

    def confirmar_conciliacoes_e110(self) -> None:
        """Pede evidencia separada; nao deduz conclusao pela existencia de XML."""
        try:
            confirmacoes = self._obter_confirmacoes()
            escolha = simpledialog.askstring(
                "Conciliar E110",
                "Qual revisao foi concluida?\n"
                "1 = Creditos da transferencia MG/SP conferidos\n"
                "2 = NF-e/CT-e, devolucoes, referencias e fretes conciliados\n"
                "3 = Retirar revisao de transferencia\n"
                "4 = Retirar revisao de documentos",
                parent=self,
            )
            if escolha is None:
                return
            escolha = escolha.strip()
            if escolha not in ("1", "2", "3", "4"):
                raise ValueError("Escolha 1, 2, 3 ou 4")
            tipo = "TRANSFERENCIA" if escolha in ("1", "3") else "DOCUMENTOS"
            if escolha in ("3", "4"):
                if not messagebox.askyesno(
                    "Remover conciliacao",
                    "Confirma a retirada desta revisao do E110?",
                    default="no", parent=self,
                ):
                    return
                confirmacoes.remover_conciliacao_e110(tipo)
            else:
                referencia = simpledialog.askstring(
                    "Evidencia da conciliacao E110",
                    "Informe a referencia documental conferida (8 a 200 caracteres).\n"
                    "Nao informe dados pessoais sensiveis ou senhas.",
                    parent=self,
                )
                if referencia is None:
                    return
                if not messagebox.askyesno(
                    "Confirmar revisao documental",
                    f"CNPJ: {confirmacoes.cnpj_empresa}\n"
                    f"Competencia: {confirmacoes.competencia}\n"
                    f"Conferencia: {tipo}\n\n"
                    "A revisao dos documentos foi realmente concluida e comprovada?\n"
                    "Nenhuma resposta autoriza credito ou liberacao do TXT.",
                    default="no", parent=self,
                ):
                    return
                confirmacoes.documentar_conciliacao_e110(tipo, referencia)
            self._aplicar_confirmacoes_na_previa()
            if self.previa is not None:
                self.gerar_previa()
            self.status_var.set(
                "Conciliacao E110 atualizada. Saldos derivados somente com "
                "11 campos documentados e ambas as revisoes concluidas."
            )
        except ValueError as exc:
            messagebox.showerror("Conciliacao E110 invalida", str(exc), parent=self)

    def remover_campo_e110(self) -> None:
        try:
            confirmacoes = self._obter_confirmacoes()
            campo = simpledialog.askstring(
                "Retirar referencia E110", "Qual campo E110 deseja desdocumentar?",
                parent=self,
            )
            if campo is None:
                return
            campo = campo.strip().upper()
            if campo not in confirmacoes.campos_e110_com_documentacao():
                raise ValueError("Campo nao possui referencia documental registrada")
            if not messagebox.askyesno(
                "Retirar referencia E110",
                f"Retirar comprovacao declarada de {campo}? O saldo anterior, "
                "quando informado, permanece como declaracao sem comprovacao.",
                default="no", parent=self,
            ):
                return
            confirmacoes.remover_campo_e110_documentado(campo)
            self._aplicar_confirmacoes_na_previa()
            if self.previa is not None:
                self.gerar_previa()
        except ValueError as exc:
            messagebox.showerror("E110 invalido", str(exc), parent=self)

    def confirmar_finalidade_efd(self) -> None:
        """Confirmacao por competencia, sem inferir retificacao de outro mes."""
        try:
            confirmacoes = self._obter_confirmacoes()
        except ValueError as exc:
            messagebox.showerror("Empresa/competencia invalida", str(exc), parent=self)
            return
        if not messagebox.askyesno(
            "Finalidade do arquivo EFD ICMS/IPI",
            f"CNPJ: {confirmacoes.cnpj_empresa}\\n"
            f"Competencia: {confirmacoes.competencia}\\n\\n"
            "Confirma que esta competencia sera entregue pela PRIMEIRA VEZ "
            "(arquivo ORIGINAL, COD_FIN=0)?\\n\\n"
            "Se ja houve transmissao deste mesmo periodo, responda NAO. "
            "Uma entrega de outro mes nao torna esta retificadora.",
            icon="question", default="no", parent=self,
        ):
            return
        confirmacoes.confirmar_finalidade_efd("0")
        self._aplicar_confirmacoes_na_previa()
        if self.previa is not None:
            self.gerar_previa()
        self.status_var.set(
            f"COD_FIN=0 confirmado somente para {confirmacoes.competencia}. "
            "TXT definitivo continua bloqueado."
        )

    def confirmar_saldo_anterior(self) -> None:
        try:
            confirmacoes = self._obter_confirmacoes()
        except ValueError as exc:
            messagebox.showerror("Empresa/competencia invalida", str(exc), parent=self)
            return
        valor = simpledialog.askstring(
            "Saldo credor de ICMS anterior",
            "Informe o saldo credor anterior confirmado (ex.: 0,00).\\n"
            "Nao preenche outros creditos nem encerra a apuracao.",
            initialvalue=confirmacoes.saldo_credor_anterior_informado or "", parent=self,
        )
        if valor is None:
            return
        try:
            confirmacoes.informar_saldo_credor_anterior(valor.replace(",", "."))
        except ValueError as exc:
            messagebox.showerror("Saldo invalido", str(exc), parent=self)
            return
        self._aplicar_confirmacoes_na_previa()
        self.status_var.set("Saldo anterior declarado; falta conciliacao da apuracao.")
        if self.previa is not None:
            self.gerar_previa()

    def confirmar_credito_transferencia(self) -> None:
        if self.previa is None or not self.tabela.selection():
            return
        chave = self.tabela.selection()[0]
        doc = next((item for item in self.previa.inventario.documentos if item.chave == chave), None)
        if (
            doc is None or doc.direcao != "ENTRADA" or doc.modelo != "55"
            or doc.cfop_entrada_sugerido != "2152"
        ):
            return
        try:
            confirmacoes = self._obter_confirmacoes()
        except ValueError as exc:
            messagebox.showerror("Empresa/competencia invalida", str(exc), parent=self)
            return
        anterior = confirmacoes.creditos_transferencia_por_chave.get(chave, "")
        valor = simpledialog.askstring(
            "Credito de transferencia declarado",
            f"NF-e {doc.numero}: valor de credito transferido confirmado.\\n"
            "Informe 0,00 quando nao houver credito; depende de conferencia da origem.",
            initialvalue=anterior, parent=self,
        )
        if valor is None:
            return
        try:
            confirmacoes.informar_credito_transferencia(chave, valor.replace(",", "."))
        except ValueError as exc:
            messagebox.showerror("Valor invalido", str(exc), parent=self)
            return
        self._aplicar_confirmacoes_na_previa()
        self.status_var.set("Credito da transferencia declarado; comprovacao fiscal pendente.")
        self.gerar_previa()
        if self.tabela.exists(chave):
            self.tabela.selection_set(chave)

    def confirmar_custeio_frete_cte(self) -> None:
        """Registra relato do usuario, sem substituir comprovante financeiro."""
        if self.previa is None or not self.tabela.selection():
            return
        chave = self.tabela.selection()[0]
        doc = next((d for d in self.previa.inventario.documentos if d.chave == chave), None)
        if doc is None or doc.modelo != "57" or doc.direcao != "ENTRADA":
            return
        atual = self.custeio_frete_cte_declarado.get(chave, "NAO_INFORMADO")
        resposta = simpledialog.askstring(
            "Custeio do transporte",
            f"CT-e {doc.numero} - atual: {atual}\n"
            "1 = Marketplace desconta frete dos repasses da filial (declarado)\n"
            "2 = Remover declaracao e deixar pendente\n\n"
            "O extrato financeiro continua necessario como comprovacao.",
            parent=self,
        )
        if resposta is None:
            return
        if resposta.strip() == "1":
            self.custeio_frete_cte_declarado[chave] = "DESCONTO_REPASSE_DECLARADO"
        elif resposta.strip() == "2":
            self.custeio_frete_cte_declarado.pop(chave, None)
        else:
            messagebox.showerror("Opcao invalida", "Escolha 1 ou 2.", parent=self)
            return
        self.gerar_previa()
        if self.tabela.exists(chave):
            self.tabela.selection_set(chave)

    def importar_cancelamento_cte(self) -> None:
        """Mescla uma evidencia de cancelamento, preservando a sessao fiscal."""
        if self.previa is None or not self.fontes:
            messagebox.showwarning(
                "Previa necessaria",
                "Retome a sessao e gere a previa dos XMLs antes de importar o cancelamento.",
                parent=self,
            )
            return
        chave_periodo = (self.previa.cnpj, self.previa.competencia)
        if chave_periodo != (
            "".join(c for c in self.cnpj_var.get() if c.isdigit()),
            self.competencia_var.get().strip(),
        ):
            messagebox.showwarning(
                "Estabelecimento ou periodo alterado",
                "Gere novamente a previa antes de importar o cancelamento.", parent=self,
            )
            return
        nome = filedialog.askopenfilename(
            parent=self, title="Importar cancelamento CT-e documentado",
            filetypes=[("Cancelamento CT-e documentado", "*.json")],
        )
        if not nome:
            return
        try:
            origem = _dados(self.previa)
            novos = importar_cancelamento_cte_documentado(origem, nome)
            anteriores = origem.get("cancelamentos_cte_documentados") or {}
            if novos == anteriores:
                messagebox.showinfo(
                    "Cancelamento ja registrado",
                    "Esta evidencia de cancelamento ja esta registrada na sessao atual.",
                    parent=self,
                )
                return
            # A importacao valida empresa, periodo, chave e contexto na previa
            # atual antes de tocar em qualquer declaracao da sessao.
            candidata = {**origem, "cancelamentos_cte_documentados": novos}
            _, diagnostico = aplicar_correcoes_cde(
                candidata, candidata.get("correcoes_cde_documentadas"),
            )
            if diagnostico["quantidade_bloqueadas"]:
                raise ValueError(
                    "Existem correcoes C/D bloqueadas. Revise a auditoria antes "
                    "de importar o cancelamento; as declaracoes atuais foram preservadas."
                )
            chaves_anteriores = {item["chave"] for item in anteriores.get("itens", [])}
            incluidos = [
                item for item in diagnostico["cancelamentos_cte"]["aplicadas"]
                if item["chave"] not in chaves_anteriores
            ]
            if not incluidos:
                raise ValueError("A importacao nao identificou um novo cancelamento aplicavel")
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Cancelamento nao importado", str(exc), parent=self)
            return

        estado_anterior = deepcopy(self.cancelamentos_cte_por_periodo.get(chave_periodo))
        previa_anterior = self.previa
        self.cancelamentos_cte_por_periodo[chave_periodo] = deepcopy(novos)
        try:
            if not self.gerar_previa():
                raise ValueError("Nao foi possivel atualizar a previa com o cancelamento")
        except (OSError, ValueError, TypeError, KeyError) as exc:
            if estado_anterior is None:
                self.cancelamentos_cte_por_periodo.pop(chave_periodo, None)
            else:
                self.cancelamentos_cte_por_periodo[chave_periodo] = estado_anterior
            self.previa = previa_anterior
            messagebox.showerror(
                "Cancelamento nao aplicado",
                str(exc) + "\nAs declaracoes anteriores foram preservadas. Gere a previa novamente.",
                parent=self,
            )
            return
        try:
            self._salvar_progresso_atual()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.status_var.set("Cancelamento registrado nesta sessao; backup pendente.")
            messagebox.showwarning(
                "Backup do cancelamento pendente",
                "O cancelamento foi registrado nesta sessao, mas o backup falhou.\n"
                "Use Salvar previa JSON antes de fechar.\n\n" + str(exc), parent=self,
            )
            return
        numeros = ", ".join(item["numero"] for item in incluidos)
        self.status_var.set(
            f"Cancelamento documentado registrado: CT-e {numeros}. Progresso salvo."
        )
        messagebox.showinfo(
            "Cancelamento CT-e importado",
            f"CT-e: {numeros}\n"
            "D100 registrado como cancelado, sem valores monetarios e sem D190.\n"
            f"Correcoes C/D preservadas: {diagnostico['total_declaradas']}.\n"
            "Progresso salvo. XMLs e valores declarados no E110 foram preservados.\n\n"
            "Confira os totais atualizados em ICMS / E110 / E116.",
            parent=self,
        )

    def classificar_credito_cte(self) -> None:
        """Registro da decisao do usuario, sem assumir credito fiscal."""
        if self.previa is None or not self.tabela.selection():
            return
        chave = self.tabela.selection()[0]
        doc = next(
            (item for item in self.previa.inventario.documentos if item.chave == chave),
            None,
        )
        if doc is None or doc.modelo != "57" or doc.direcao != "ENTRADA":
            return
        opcoes = (
            "1 = SEM CREDITO (confirmado na analise fiscal)\\n"
            "2 = CREDITO A CONFERIR (nao apropriar)\\n"
            "3 = REMOVER CLASSIFICACAO / manter pendente"
        )
        atual = self.classificacoes_credito_cte.get(chave, "NAO_CLASSIFICADO")
        resposta = simpledialog.askstring(
            "Classificar credito de CT-e",
            f"CT-e {doc.numero}\\nSituacao: {atual}\\n\\n{opcoes}\\n\\n"
            "Informe 1, 2 ou 3.",
            parent=self,
        )
        if resposta is None:
            return
        escolha = {"1": "SEM_CREDITO", "2": "CREDITO_A_CONFERIR", "3": "NAO_CLASSIFICADO"}.get(
            resposta.strip()
        )
        if escolha not in TRATAMENTOS_CREDITO_CTE:
            messagebox.showerror("Opcao invalida", "Escolha 1, 2 ou 3.", parent=self)
            return
        if escolha == "NAO_CLASSIFICADO":
            self.classificacoes_credito_cte.pop(chave, None)
        else:
            self.classificacoes_credito_cte[chave] = escolha
        self.gerar_previa()
        if self.tabela.exists(chave):
            self.tabela.selection_set(chave)

    def iniciar_proximo_mes(self) -> None:
        """Abre outra janela vazia, com somente o cadastro do mes anterior."""
        import re
        cnpj = re.sub(r"\D", "", self.cnpj_var.get())
        competencia = self.competencia_var.get().strip()
        uf = self.uf_var.get().strip().upper()
        cadastro = self.cadastro_por_periodo.get((cnpj, competencia))
        if cadastro is None:
            messagebox.showwarning(
                "Falta cadastro do periodo anterior",
                "Recupere a sessao JSON de novembro e confirme o cadastro "
                "antes de iniciar uma nova competencia.",
                parent=self,
            )
            return
        try:
            novo_cadastro = preparar_cadastro_mes_seguinte(
                cadastro, competencia_origem=competencia, cnpj=cnpj, uf=uf,
            )
        except ValueError as exc:
            messagebox.showerror("Nao foi possivel iniciar o mes", str(exc), parent=self)
            return
        nova_competencia = novo_cadastro.competencia
        if not messagebox.askyesno(
            "Iniciar competencia " + nova_competencia,
            f"Empresa {cnpj} | UF {uf}\n"
            f"Origem: {competencia} → Novo periodo: {nova_competencia}\n\n"
            "Reaproveitar SOMENTE dados do estabelecimento e contabilista?\n\n"
            "Nao serao transportados XMLs, datas, correcoes D190/C190, "
            "apuracao E110, creditos, saldo anterior, DIFAL, E116, "
            "revisoes G/H/K/1 ou finalidade da EFD. "
            "Tudo isso exigira nova apuracao documental.\n\n"
            "A janela do periodo anterior sera mantida.",
            default="no", icon="warning", parent=self,
        ):
            return
        try:
            # Nunca abrir um novo periodo quando houver mudancas do anterior
            # ainda nao guardadas, para nao perder trabalho ja documentado.
            self._salvar_progresso_atual()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror(
                "Salve o periodo anterior primeiro",
                f"O backup de {competencia} falhou: {exc}\n"
                "Exporte a previa JSON e tente novamente.",
                parent=self,
            )
            return
        janela = JanelaGeradorSPEDXML(
            self.master, restaurar_automaticamente=False,
        )
        janela.cnpj_var.set(cnpj)
        janela.competencia_var.set(nova_competencia)
        janela.uf_var.set(uf)
        janela.cadastro_por_periodo[(cnpj, nova_competencia)] = novo_cadastro
        janela.status_var.set(
            f"Nova competencia {nova_competencia}: cadastro reaproveitado. "
            "Selecione os XMLs do periodo e gere a previa para conferir."
        )
        janela.lift()
        janela.focus_set()

    def _dados_progresso(self) -> dict[str, object]:
        if self.previa is None:
            raise ValueError("Gere uma previa antes de salvar o progresso")
        prev = self.previa
        chave = (prev.cnpj, prev.competencia)
        cadastro = self.cadastro_por_periodo.get(chave)
        confirmacoes = self.confirmacoes_por_periodo.get(chave)
        if confirmacoes is None:
            raise ValueError("Faltam confirmacoes de apuracao para salvar sessao")
        return {
            "cnpj": prev.cnpj, "competencia": prev.competencia, "uf": prev.uf,
            "cadastro_preliminar": cadastro.como_dict() if cadastro else {},
            "confirmacoes_apuracao": confirmacoes.como_dict(),
            "confirmacoes_bloco_e": self.bloco_e_por_periodo.get(chave, {}),
            "confirmacoes_aplicabilidade": self.aplicabilidade_por_periodo.get(chave, {}),
            "confirmacoes_difal_por_uf": self.difal_por_periodo.get(chave, {}),
            "correcoes_cde_documentadas": self.correcoes_cde_por_periodo.get(chave, {}),
            "cancelamentos_cte_documentados": self.cancelamentos_cte_por_periodo.get(chave, {}),
            "datas_entrada": self.datas_entrada,
            "classificacoes_credito_cte": self.classificacoes_credito_cte,
            "custeio_frete_cte_declarado": self.custeio_frete_cte_declarado,
            "tipos_item_confirmados": self.tipos_item_confirmados,
            "reaproveitamento_0200": self.reaproveitamento_0200_por_periodo.get(chave, {}),
            "descricoes_unidades_confirmadas": self.descricoes_unidades_confirmadas,
            "conferencia_catalogo_olist": self.conferencia_catalogo_olist,
        }

    def _salvar_progresso_atual(self) -> None:
        if self.previa is None or self._restaurando_progresso or not self.fontes:
            return
        dados = self._dados_progresso()
        assinatura = hashlib.sha256(json.dumps(
            {"dados": dados, "fontes": sorted(self.fontes)},
            ensure_ascii=False, sort_keys=True,
        ).encode("utf-8")).hexdigest()
        if assinatura == self._ultimo_progresso_hash:
            return
        salvar_progresso(dados, list(self.fontes))
        self._ultimo_progresso_hash = assinatura
        self._falha_progresso_avisada = False

    def _salvamento_periodico(self) -> None:
        try:
            if self.winfo_exists():
                self._salvar_progresso_atual()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            if not self._falha_progresso_avisada:
                self._falha_progresso_avisada = True
                self.status_var.set("Falha no backup automatico. Exporte previa JSON. " + str(exc))
        finally:
            if self.winfo_exists():
                self.after(15000, self._salvamento_periodico)

    def _fechar_com_progresso(self) -> None:
        try:
            self._salvar_progresso_atual()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            if not messagebox.askyesno(
                "Progresso nao salvo",
                "O backup automatico falhou: " + str(exc)
                + "\n\nExporte a previa JSON antes de fechar. Deseja fechar mesmo assim?",
                default="no", icon="warning", parent=self,
            ):
                return
        self.destroy()

    def _aplicar_estado_restaurado(self, estado: object) -> None:
        self.cnpj_var.set(estado.cnpj)
        self.competencia_var.set(estado.competencia)
        self.uf_var.set(estado.uf)
        chave_periodo = (estado.cnpj, estado.competencia)
        if estado.cadastro:
            self.cadastro_por_periodo[chave_periodo] = estado.cadastro
        self.confirmacoes_por_periodo[chave_periodo] = estado.confirmacoes
        if estado.confirmacoes_bloco_e:
            self.bloco_e_por_periodo[chave_periodo] = dict(estado.confirmacoes_bloco_e)
        if estado.confirmacoes_aplicabilidade:
            self.aplicabilidade_por_periodo[chave_periodo] = dict(estado.confirmacoes_aplicabilidade)
        if estado.confirmacoes_difal_por_uf:
            self.difal_por_periodo[chave_periodo] = dict(estado.confirmacoes_difal_por_uf)
        if estado.correcoes_cde_documentadas.get("itens"):
            self.correcoes_cde_por_periodo[chave_periodo] = dict(estado.correcoes_cde_documentadas)
        cancelamentos = getattr(estado, "cancelamentos_cte_documentados", {})
        # A retomada deve respeitar inclusive um snapshot sem cancelamentos.
        # Nao herdar silenciosamente evidencias de outra sessao da janela.
        self.cancelamentos_cte_por_periodo[chave_periodo] = deepcopy(cancelamentos)
        self.datas_entrada.update(estado.datas_entrada)
        self.classificacoes_credito_cte.update(estado.classificacoes_credito_cte)
        self.custeio_frete_cte_declarado.update(estado.custeio_frete_cte_declarado)
        self.tipos_item_confirmados.update(estado.tipos_item_confirmados)
        if estado.reaproveitamento_0200:
            self.reaproveitamento_0200_por_periodo[chave_periodo] = dict(
                estado.reaproveitamento_0200
            )
        self.descricoes_unidades_confirmadas.update(estado.descricoes_unidades_confirmadas)
        self.conferencia_catalogo_olist = dict(estado.conferencia_catalogo_olist)

    def _oferecer_retomada_auto(self) -> None:
        if self.previa is not None or self.fontes:
            return
        try:
            arquivo = ultimo_progresso()
            if arquivo is None:
                return
            if not messagebox.askyesno(
                "Retomar trabalho anterior?",
                "Foi encontrado um backup local do Gerador SPED.\n"
                "Deseja recuperar as correcoes D190, o E110 e as outras "
                "declaracoes ja conferidas?\n\n"
                "Nenhum XML sera alterado e o TXT continua de teste.",
                default="yes", parent=self,
            ):
                return
            estado, fontes = recuperar_progresso(arquivo)
            self._restaurando_progresso = True
            try:
                self._aplicar_estado_restaurado(estado)
                self.fontes = list(fontes)
                self.lista_fontes.delete(0, END)
                for item in fontes:
                    self.lista_fontes.insert(END, item)
                self.gerar_previa()
                if self.previa is None:
                    raise ValueError("Nao foi possivel remontar a previa XML com o backup")
                self.status_var.set(
                    f"Sessao {estado.competencia} retomada; correcoes e E110 preservados. "
                    "Confira o fechamento antes do PVA."
                )
            finally:
                self._restaurando_progresso = False
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showwarning(
                "Backup nao restaurado",
                "O progresso anterior permanece guardado.\n"
                + str(exc) + "\n\nUse Retomar sessao JSON ou revise as fontes.",
                parent=self,
            )

    def retomar_teste_json(self) -> None:
        nome = filedialog.askopenfilename(
            parent=self, title="Retomar teste a partir de sessao ou previa JSON",
            filetypes=[("Arquivos de teste JSON", "*.json")],
        )
        if not nome:
            return
        try:
            estado = carregar_estado_teste(nome)
            import re
            cnpj_atual = re.sub(r"\D", "", self.cnpj_var.get())
            competencia_atual = self.competencia_var.get().strip()
            uf_atual = self.uf_var.get().strip().upper()
            bloqueado = bool(self.fontes or self.previa is not None)
            if (
                (cnpj_atual and cnpj_atual != estado.cnpj) or
                (bloqueado and competencia_atual and competencia_atual != estado.competencia) or
                (uf_atual and uf_atual != estado.uf)
            ):
                raise ValueError(
                    "A sessao nao corresponde ao estabelecimento/competencia atual. "
                    "Abra outra janela de teste para essa empresa."
                )
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Nao foi possivel retomar o teste", str(exc), parent=self)
            return

        # Se o JSON e um checkpoint completo, recuperar tambem as fontes
        # originais, desde que o hash de cada arquivo/pasta seja IDENTICO.
        # A previa JSON simples nao contem fontes e nao habilita TXT por si.
        fontes_checkpoint: list[str] = []
        aviso_fontes = ""
        if estado.formato_origem == "SESSAO_GERADOR_SPED_XML" and not self.fontes:
            try:
                _, fontes_checkpoint = recuperar_progresso(nome)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                aviso_fontes = str(exc)

        self._restaurando_progresso = True
        try:
            self._aplicar_estado_restaurado(estado)
            if fontes_checkpoint:
                self.fontes = list(fontes_checkpoint)
                self.lista_fontes.delete(0, END)
                for fonte in fontes_checkpoint:
                    self.lista_fontes.insert(END, fonte)
            # Mesmo se o usuario selecionou as fontes MANUALMENTE antes
            # do JSON, recompor a previa. Antes, a condicao testava
            # apenas self.previa e uma sessao vazia nunca era reconstruida.
            if self.fontes:
                if not self.gerar_previa():
                    self.status_var.set(
                        "Declaracoes do JSON recuperadas, mas a previa XML falhou. "
                        "Confira as fontes sem apagar o backup original."
                    )
                    return
                qtd = len(estado.correcoes_cde_documentadas.get("itens", []))
                self.status_var.set(
                    f"Sessao {estado.competencia} remontada; {qtd} "
                    "correcao(oes) C/D declaradas. Confira aplicadas/bloqueadas."
                )
                messagebox.showinfo(
                    "Sessao e XMLs recuperados",
                    f"CNPJ {estado.cnpj} | {estado.competencia}\n"
                    f"{len(self.fontes)} fonte(s) XML/ZIP na previa.\n"
                    f"{qtd} correcao(oes) C/D recuperadas do JSON.\n\n"
                    "Confira o painel C/D: quantidade APLICADA e BLOQUEADA "
                    "antes de acrescentar XMLs novos. "
                    "Credito, E310/E316 e transmissao nao foram aprovados.",
                    parent=self,
                )
                return
        finally:
            self._restaurando_progresso = False

        # Sem fontes nao ha previa: declarar o motivo, nunca fingir que
        # a restauracao integral ocorreu ou habilitar a exportacao.
        qtd = len(estado.correcoes_cde_documentadas.get("itens", []))
        self.status_var.set(
            f"JSON lido: {qtd} correcao(oes) C/D em memoria, mas sem fontes XML."
        )
        messagebox.showwarning(
            "Declaracoes recuperadas - XMLs ainda faltando",
            f"{qtd} correcao(oes) C/D foram lidas do JSON, mas o gerador "
            "nao pode montar a previa sem os XMLs/ZIPs originais.\n\n"
            + (f"Motivo: {aviso_fontes}\n\n" if aviso_fontes else "")
            + "Adicione os arquivos e pastas originais com 'Adicionar XML/ZIP' "
            "ou 'Adicionar pasta' e clique em '1. Conferir XMLs'. "
            "Nao substitua nem apague o checkpoint. Nao transmitir.",
            parent=self,
        )

    def importar_cadastro_efd(self) -> None:
        nome = filedialog.askopenfilename(
            parent=self, title="Importar cadastro preliminar EFD",
            filetypes=[("Cadastro JSON", "*.json")],
        )
        if not nome:
            return
        try:
            cadastro = CadastroEFDPreliminar.carregar_json(nome)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror("Cadastro invalido", str(exc), parent=self)
            return
        import re
        cnpj_atual = re.sub(r"\D", "", self.cnpj_var.get())
        competencia_atual = self.competencia_var.get().strip()
        uf_atual = self.uf_var.get().strip().upper()
        # Competencia inicial vem do relogio; permite substitui-la quando
        # ainda nao existem fontes/previa nem CNPJ de outra empresa.
        competencia_bloqueada = bool(self.fontes or self.previa is not None or cnpj_atual)
        if (cnpj_atual and cnpj_atual != cadastro.cnpj_empresa) or (
            competencia_bloqueada and competencia_atual and competencia_atual != cadastro.competencia
        ) or (uf_atual and uf_atual != cadastro.uf):
            messagebox.showerror(
                "Estabelecimento ou competencia divergente",
                "O cadastro nao corresponde ao CNPJ, UF ou competencia selecionados. "
                "Nao foi importado para evitar mistura de empresas.",
                parent=self,
            )
            return
        self.cnpj_var.set(cadastro.cnpj_empresa)
        self.competencia_var.set(cadastro.competencia)
        self.uf_var.set(cadastro.uf)
        self.cadastro_por_periodo[(cadastro.cnpj_empresa, cadastro.competencia)] = cadastro
        self.status_var.set(
            "Cadastro preliminar importado. Perfil EFD e contabilista precisam "
            "ser confirmados; nenhum dado foi enviado ao PVA."
        )
        if self.previa is not None:
            self.gerar_previa()

    def iniciar_teste_pva_rapido(self) -> None:
        """Um clique: validar apenas requisitos do arquivo de teste e exportar.

        Pendencias fiscais nao se confundem com impedimentos estruturais.
        Nunca supor COD_FIN, 0005 ou qualquer valor tributario.
        """
        if self.previa is None:
            messagebox.showwarning(
                "Sem previa", "Gere ou retome a previa dos XMLs primeiro.",
                parent=self,
            )
            return
        try:
            relatorio = preparar_exportacao_integral(self.previa)
            requisitos = conferir_requisitos_teste_pva(self.previa, relatorio)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            messagebox.showerror("Teste PVA indisponivel", str(exc), parent=self)
            return
        self._set_texto_montagem_integrada(
            formatar_requisitos_teste_pva(requisitos)
        )
        self.abas_resultados.select(self.aba_montagem_integrada)
        if not requisitos["pode_gerar_txt_teste"]:
            messagebox.showwarning(
                "Apenas requisitos de exportacao",
                "Ainda faltam estes requisitos para gerar o TXT de TESTE:\n\n"
                + "\n".join(
                    f"{i}. {acao}" for i, acao in
                    enumerate(requisitos["acoes_para_exportar"], 1)
                )
                + "\n\nAs correcoes C/D ja aplicadas continuam preservadas. "
                "Nao precisa preencher E310 ou E316 para realizar somente "
                "o diagnostico no PVA.",
                parent=self,
            )
            self.status_var.set(
                "TXT teste: corrigir apenas os requisitos mostrados na aba Fechamento."
            )
            return
        try:
            # Impedir perda silenciosa das correcoes do usuario caso o
            # aplicativo seja fechado logo depois de salvar o TXT.
            self._salvar_progresso_atual()
        except (OSError, ValueError, TypeError, KeyError) as exc:
            messagebox.showerror(
                "Backup da sessao falhou",
                "Nao foi possivel guardar o progresso antes do teste: "
                + str(exc)
                + "\nO TXT nao foi gerado. Verifique o backup local.",
                parent=self,
            )
            return
        self.exportar_txt_teste()

    def exportar_txt_teste(self) -> None:
        """Gera arquivo de teste importavel no PVA, nao transmissivel."""
        if self.previa is None:
            messagebox.showwarning("Sem previa", "Gere a previa antes de exportar.", parent=self)
            return
        try:
            relatorio = preparar_exportacao_integral(self.previa)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            messagebox.showerror("Fechamento invalido", str(exc), parent=self)
            return
        if not relatorio["estruturalmente_montado"]:
            messagebox.showwarning(
                "Estrutura integral incompleta",
                "Blocos ou registros complementares nao foram montados. "
                "Abra Conferir fechamento para TXT antes de testar no PVA.",
                parent=self,
            )
            return
        # O PVA rejeita 0000.COD_FIN vazio antes da validacao.
        # Confirmar a finalidade apenas quando o usuario conhece a situacao
        # do mesmo CNPJ e periodo; NUNCA presumir retificacao ou original.
        try:
            from src.sped.gerador_xml_apuracao import obter_cod_fin_efd_confirmado
            finalidade = obter_cod_fin_efd_confirmado(
                self.previa.confirmacoes_apuracao,
                cnpj=self.previa.cnpj,
                competencia=self.previa.competencia,
            )
        except ValueError as exc:
            messagebox.showerror("COD_FIN invalido", str(exc), parent=self)
            return
        if not finalidade:
            messagebox.showwarning(
                "Falta finalidade da EFD (COD_FIN)",
                "O PVA rejeitou o registro 0000 porque COD_FIN estava vazio.\n\n"
                "Em Ferramentas e correcoes, use "
                "'Confirmar finalidade 0000 (original)' somente se nao houve "
                "EFD recepcionada para este mesmo CNPJ e competencia.\n\n"
                "Se ja houve EFD recepcionada neste periodo, o arquivo sera "
                "substituto (COD_FIN=1) e requer conferencia especifica.\n"
                "Nenhum valor foi assumido automaticamente.",
                parent=self,
            )
            return
        if not messagebox.askyesno(
            "TXT de TESTE para PVA - NAO TRANSMITIR",
            "Este TXT contem os blocos e totalizadores 0 a 9, mas AINDA "
            "TEM PENDENCIAS TRIBUTARIAS.\\n\\n"
            f"Ocorrencias tecnicas: {relatorio['total_pendencias']}.\\n"
            "Sera gerado um TXT apenas com linhas SPED e um relatorio separado.\\n\\n"
            "Importe o TXT no PVA SOMENTE para obter a lista de erros.\\n"
            "NAO ASSINE, NAO TRANSMITA e NAO trate um eventual sucesso "
            "estrutural como homologacao fiscal. Deseja gerar?",
            icon="warning", default="no", parent=self,
        ):
            return
        padrao = (
            f"TESTE_PVA_NAO_TRANSMITIR_{self.previa.cnpj}_"
            f"{self.previa.competencia.replace('/', '-')}.txt"
        )
        destino = filedialog.asksaveasfilename(
            parent=self, title="Salvar TXT apenas para teste no PVA",
            defaultextension=".txt", initialfile=padrao,
            filetypes=[("TXT para diagnostico PVA", "*.txt")],
        )
        if not destino:
            return
        try:
            salvo, checklist = salvar_txt_teste_pva(self.previa, destino)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            messagebox.showerror("Erro ao gerar TXT de teste PVA", str(exc), parent=self)
            return
        self.status_var.set("TXT para diagnostico no PVA gerado; NAO transmitir.")
        messagebox.showinfo(
            "Teste no PVA",
            f"Arquivo para importar no PVA:\\n{salvo}\\n\\n"
            f"Pendencias em separado:\\n{checklist}\\n\\n"
            "Abra o TXT no PVA, execute a validacao e exporte os erros. "
            "NAO ASSINE E NAO TRANSMITA.",
            parent=self,
        )

    def exportar_json(self) -> None:
        if self.previa is None:
            messagebox.showwarning("Sem previa", "Gere a previa antes de exportar.", parent=self)
            return
        padrao = f"PREVIA_SPED_{self.previa.cnpj}_{self.previa.competencia.replace('/', '-')}.json"
        destino = filedialog.asksaveasfilename(
            parent=self, title="Exportar previa (NAO TRANSMITIR)",
            defaultextension=".json", initialfile=padrao,
            filetypes=[("JSON de previa", "*.json")],
        )
        if not destino:
            return
        try:
            salvo = self.previa.salvar_json(destino)
        except OSError as exc:
            messagebox.showerror("Erro de exportacao", str(exc), parent=self)
            return
        self.status_var.set(f"Previa salva: {salvo}")
        messagebox.showinfo(
            "Previa exportada",
            f"Arquivo salvo em:\n{salvo}\n\nNAO e um SPED TXT para o PVA.",
            parent=self,
        )

