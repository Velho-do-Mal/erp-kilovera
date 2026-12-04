from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import db
from core.choices import ESTADO_CIVIL, REGIME, SEXO, STATUS_COLAB, STATUS_FERIAS, UF
from core.crud import F, crud
from core.ui import C, brl, chart, kpi, kpi_row, page_header, section

page_header("Recursos Humanos", "Colaboradores, departamentos, cargos e férias", "groups", "Pessoas")

COLAB = [
    F("nome", "Nome completo", required=True, full=True, width="large"),
    F("matricula", "Matrícula", width="small"),
    F("cpf", "CPF", list=False),
    F("rg", "RG", list=False),
    F("data_nascimento", "Nascimento", "date", list=False),
    F("sexo", "Sexo", "select", options=SEXO, default="", list=False),
    F("estado_civil", "Estado civil", "select", options=ESTADO_CIVIL, default="", list=False),
    F("email", "E-mail", "email"),
    F("telefone", "Telefone"),
    F("departamento_id", "Departamento", "fk", fk="departamentos"),
    F("cargo_id", "Cargo", "fk", fk="cargos"),
    F("regime", "Regime", "select", options=REGIME, default="clt"),
    F("status", "Status", "select", options=STATUS_COLAB, default="ativo"),
    F("salario", "Salário / honorário", "money"),
    F("data_admissao", "Admissão", "date"),
    F("data_demissao", "Desligamento", "date", list=False),
    F("endereco", "Endereço", list=False, full=True),
    F("cep", "CEP", list=False),
    F("cidade", "Cidade", list=False),
    F("estado", "UF", "select", options=UF, default="", list=False),
    F("banco", "Banco", list=False),
    F("agencia", "Agência", list=False),
    F("conta", "Conta", list=False),
    F("pix", "Chave PIX", list=False),
    F("observacoes", "Observações", "textarea", list=False),
]

df = db.query("SELECT * FROM colaboradores ORDER BY nome")
ativos = df[df.status != "desligado"]
hoje = date.today()
fer_prox = db.scalar("SELECT COUNT(*) FROM ferias WHERE status IN ('agendada','aprovada') AND data_inicio >= :h", {"h": hoje})
aniv = ativos[pd.to_datetime(ativos.data_nascimento).dt.month == hoje.month] if len(ativos) else ativos
kpi_row([
    kpi("Colaboradores ativos", str(len(ativos)), "badge", "blue", f"{(ativos.regime == 'clt').sum()} CLT · {(ativos.regime == 'pj').sum()} PJ"),
    kpi("Folha mensal", brl(ativos.salario.sum()), "payments", "purple", "salários/honorários base"),
    kpi("Em férias / afastados", str(df.status.isin(["ferias", "afastado"]).sum()), "beach_access", "orange"),
    kpi("Férias agendadas", str(fer_prox), "event", "teal"),
    kpi("Aniversariantes do mês", str(len(aniv)), "cake", "red", ", ".join(aniv.nome.str.split().str[0].head(3)) if len(aniv) else ""),
])

t1, t2, t3, t4, t5 = st.tabs([":material/badge: Colaboradores", ":material/beach_access: Férias", ":material/apartment: Departamentos",
                              ":material/work: Cargos", ":material/insights: Indicadores"])
with t1:
    def lancar_pagamento(rid, rec):
        db.insert_row("transacoes", {"descricao": f"Pagamento {rec['nome']} — {hoje:%m/%Y}", "tipo": "saida", "valor": float(rec["salario"] or 0),
                                     "data_competencia": hoje, "data_vencimento": hoje.replace(day=min(5, 28)), "status": "pendente",
                                     "colaborador_id": rid, "referencia": f"FOLHA-{hoje:%Y%m}"})
        st.session_state["_toast"] = "Pagamento lançado como conta a pagar."
        st.rerun()

    crud("colaboradores", COLAB, "Colaborador", df=df, search=["nome", "matricula", "cpf", "email"], filters=["status", "departamento_id", "regime"],
         actions=[("Lançar pgto", ":material/payments:", lancar_pagamento)])
with t2:
    def valida_ferias(v, rid):
        if not v.get("data_inicio") or not v.get("data_fim") or v["data_fim"] < v["data_inicio"]:
            raise ValueError("A data final deve ser igual ou posterior à data inicial.")
        v["dias"] = (v["data_fim"] - v["data_inicio"]).days + 1
        return v

    fdf = db.query("SELECT f.*, c.nome FROM ferias f JOIN colaboradores c ON c.id = f.colaborador_id ORDER BY f.data_inicio DESC")
    crud("ferias", [
        F("colaborador_id", "Colaborador", "fk", fk="colaboradores", fk_where="status <> 'desligado'", required=True),
        F("status", "Status", "select", options=STATUS_FERIAS, default="agendada"),
        F("data_inicio", "Início", "date", required=True),
        F("data_fim", "Fim", "date", required=True),
        F("dias", "Dias", "int", default=30, form=False),
        F("observacoes", "Observações", "textarea", list=False),
    ], "Férias", key="ferias", df=fdf, label_field="nome", search=["nome"], filters=["status", "colaborador_id"],
        before_save=valida_ferias)
    fer = db.query("""SELECT f.*, c.nome FROM ferias f JOIN colaboradores c ON c.id=f.colaborador_id
                      WHERE f.status <> 'cancelada' AND f.data_fim >= :i ORDER BY f.data_inicio""", {"i": date(hoje.year, 1, 1)})
    if len(fer):
        section("Calendário de férias", "calendar_month")
        import plotly.express as px
        fer["fim_plot"] = fer.data_fim + pd.Timedelta(days=1)
        fer["st"] = fer.status.map(STATUS_FERIAS)
        fig = px.timeline(fer, x_start="data_inicio", x_end="fim_plot", y="nome", color="st")
        fig.update_yaxes(autorange="reversed", title=None)
        fig.update_xaxes(tickformat="%d/%m/%y", title=None)
        fig.update_traces(marker_cornerradius=5)
        fig.update_layout(legend_title_text="")
        chart(fig, max(220, 40 * fer.nome.nunique() + 90))
with t3:
    crud("departamentos", [F("nome", "Nome", required=True), F("ativo", "Ativo", "bool", default=True),
                           F("descricao", "Descrição", "textarea", list=False)], "Departamento", order="nome")
with t4:
    crud("cargos", [F("nome", "Nome", required=True), F("departamento_id", "Departamento", "fk", fk="departamentos"),
                    F("salario_base", "Salário base", "money"), F("ativo", "Ativo", "bool", default=True),
                    F("descricao", "Descrição", "textarea", list=False)], "Cargo", filters=["departamento_id"], order="nome")
with t5:
    if not len(ativos):
        st.info("Sem colaboradores ativos.")
    else:
        c1, c2 = st.columns(2)
        deps = db.options("departamentos")
        with c1.container(border=True):
            section("Colaboradores por departamento", "apartment")
            g = ativos.departamento_id.map(lambda v: deps.get(int(v)) if pd.notna(v) else "Sem departamento").value_counts().sort_values()
            fig = go.Figure(go.Bar(x=g.values, y=g.index, orientation="h", marker_color=C["blue"], marker_cornerradius=5))
            chart(fig, 280)
        with c2.container(border=True):
            section("Regime de contratação", "donut_small")
            g = ativos.regime.map(REGIME).value_counts()
            chart(go.Figure(go.Pie(labels=g.index, values=g.values, hole=.6)), 280)
        with st.container(border=True):
            section("Custo de folha por departamento", "payments")
            g = ativos.assign(dep=ativos.departamento_id.map(lambda v: deps.get(int(v)) if pd.notna(v) else "Sem departamento")).groupby("dep").salario.sum().sort_values()
            fig = go.Figure(go.Bar(x=g.values, y=g.index, orientation="h", marker_color=C["purple"], marker_cornerradius=5,
                                   text=[brl(v) for v in g.values], textposition="outside"))
            fig.update_layout(xaxis_tickprefix="R$ ")
            chart(fig, 280)
