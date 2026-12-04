import json
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dateutil.relativedelta import relativedelta

from core import db, fin
from core.choices import ESTAGIO_LEAD, STATUS_PROJETO, STATUS_PROPOSTA
from core.ui import C, brl, chart, kpi, kpi_row, page_header, pct, section, to_excel, ym_label

page_header("Relatórios", "DRE, fluxo de caixa, contas, inadimplência, comercial e projetos — com exportação Excel", "analytics", "Análises")

hoje = date.today()
tabs = st.tabs([":material/table_chart: DRE", ":material/waterfall_chart: Fluxo de caixa", ":material/call_made: Contas a pagar",
                ":material/call_received: Contas a receber", ":material/money_off: Inadimplência", ":material/handshake: Comercial",
                ":material/account_tree: Projetos"])


def periodo(key, default_months=12):
    c1, c2, c3 = st.columns([1, 1, 2])
    i = c1.date_input("De", (hoje.replace(day=1) - relativedelta(months=default_months - 1)), format="DD/MM/YYYY", key=f"{key}_i")
    f = c2.date_input("Até", hoje.replace(day=1) + relativedelta(months=1, days=-1), format="DD/MM/YYYY", key=f"{key}_f")
    return i, f, c3


# ── DRE ──
with tabs[0]:
    i, f, c3 = periodo("dre")
    regime = c3.segmented_control("Regime", ["Competência", "Caixa"], default="Competência", key="dre_reg")
    d = fin.dre(i, f, "competencia" if regime == "Competência" else "caixa")
    rec = d[d.tipo == "entrada"]
    des = d[d.tipo == "saida"]
    tr, td = rec.valor.sum(), des.valor.sum()
    kpi_row([kpi("Receita bruta", brl(tr), "trending_up", "green"), kpi("Despesas", brl(td), "trending_down", "red"),
             kpi("Resultado líquido", brl(tr - td), "balance", "blue" if tr >= td else "red"),
             kpi("Margem", pct((tr - td) / tr * 100 if tr else 0), "percent", "purple")])
    linhas = ([("RECEITAS", tr, True)] + [(f"   {r.categoria}", r.valor, False) for _, r in rec.iterrows()] +
              [("(−) DESPESAS", -td, True)] + [(f"   {r.categoria}", -r.valor, False) for _, r in des.iterrows()] +
              [("(=) RESULTADO LÍQUIDO", tr - td, True)])
    tab = pd.DataFrame(linhas, columns=["Conta", "Valor", "neg"])
    tab["% Receita"] = (tab.Valor / tr * 100).round(1) if tr else 0.0
    c1, c2 = st.columns([1, 1])
    with c1:
        st.dataframe(tab.drop(columns="neg").style.apply(lambda r: ["font-weight:700;background:#F1F5F9" if tab.loc[r.name, "neg"] else ""] * len(r), axis=1),
                     hide_index=True, width="stretch", height=min(40 + 35 * len(tab), 600),
                     column_config={"Valor": st.column_config.NumberColumn("Valor (R$)", format="localized"),
                                    "% Receita": st.column_config.NumberColumn("% Receita", format="%.1f%%")})
        st.download_button("Exportar DRE", to_excel({"DRE": tab.drop(columns="neg")}), file_name=f"dre_{i:%Y%m}_{f:%Y%m}.xlsx", icon=":material/download:")
    with c2:
        fig = go.Figure(go.Waterfall(x=["Receitas"] + des.categoria.tolist() + ["Resultado"], measure=["absolute"] + ["relative"] * len(des) + ["total"],
                                     y=[tr] + (-des.valor).tolist() + [0], increasing=dict(marker_color=C["green"]),
                                     decreasing=dict(marker_color=C["red"]), totals=dict(marker_color=C["blue"]), connector=dict(line=dict(color="#CBD5E1"))))
        fig.update_layout(yaxis_tickprefix="R$ ", title="Cascata do resultado")
        chart(fig, 420)

# ── Fluxo ──
with tabs[1]:
    c1, c2 = st.columns([1, 3])
    ini = c1.date_input("Mês inicial", hoje.replace(day=1) - relativedelta(months=5), format="DD/MM/YYYY", key="fx_i").replace(day=1)
    meses = c2.slider("Meses", 3, 24, 12, key="fx_m")
    fx = fin.fluxo_mensal(ini, meses)
    tab = pd.DataFrame({"Mês": [ym_label(m) for m in fx.mes], "Entradas realizadas": fx.entradas, "Saídas realizadas": fx.saidas,
                        "Entradas previstas": fx.entradas_prev, "Saídas previstas": fx.saidas_prev, "Resultado projetado": fx.resultado_proj,
                        "Saldo acumulado": fx.saldo})
    fig = go.Figure()
    fig.add_bar(x=tab["Mês"], y=fx.entradas + fx.entradas_prev, name="Entradas", marker_color=C["green"], marker_cornerradius=5)
    fig.add_bar(x=tab["Mês"], y=fx.saidas + fx.saidas_prev, name="Saídas", marker_color=C["red"], marker_cornerradius=5)
    fig.add_scatter(x=tab["Mês"], y=fx.saldo, name="Saldo acumulado", line=dict(color=C["blue"], width=3, shape="spline"), mode="lines+markers")
    fig.update_layout(barmode="group", yaxis_tickprefix="R$ ")
    chart(fig, 340)
    st.dataframe(tab, hide_index=True, width="stretch", column_config={c: st.column_config.NumberColumn(c + " (R$)", format="localized") for c in tab.columns[1:]})
    st.download_button("Exportar fluxo de caixa", to_excel({"Fluxo": tab}), file_name=f"fluxo_{ini:%Y%m}.xlsx", icon=":material/download:")


def contas(tipo, key):
    parte = "cl.nome" if tipo == "entrada" else "f.nome"
    df = db.query(f"""SELECT t.id, t.descricao, {parte} AS parte, c.nome AS categoria, t.valor, {fin.DT_PREV} AS vencimento, t.referencia
        FROM transacoes t LEFT JOIN clientes cl ON cl.id=t.cliente_id LEFT JOIN fornecedores f ON f.id=t.fornecedor_id
        LEFT JOIN categorias c ON c.id=t.categoria_id WHERE t.tipo=:t AND t.status='pendente' ORDER BY {fin.DT_PREV}""", {"t": tipo})
    df["vencimento"] = pd.to_datetime(df.vencimento)
    df["dias"] = (pd.Timestamp(hoje) - df.vencimento).dt.days
    df["faixa"] = pd.cut(df.dias, [-10_000, -31, -1, 0, 30, 60, 90, 10_000],
                         labels=["> 30 dias", "Próx. 30 dias", "Hoje", "1–30 atraso", "31–60 atraso", "61–90 atraso", "> 90 atraso"])
    venc = df[df.dias > 0]
    kpi_row([kpi("Total em aberto", brl(df.valor.sum()), "account_balance_wallet", "blue", f"{len(df)} título(s)"),
             kpi("Vencido", brl(venc.valor.sum()), "warning", "red", f"{len(venc)} título(s)"),
             kpi("Vence em 7 dias", brl(df[(df.dias <= 0) & (df.dias >= -7)].valor.sum()), "event_upcoming", "orange"),
             kpi("A vencer (>7 dias)", brl(df[df.dias < -7].valor.sum()), "schedule", "teal")])
    g = df.groupby("faixa", observed=False).valor.sum()
    fig = go.Figure(go.Bar(x=g.index.astype(str), y=g.values, marker_color=[C["teal"], C["blue"], C["orange"], "#F97316", C["red"], "#B91C1C", "#7F1D1D"], marker_cornerradius=5))
    fig.update_layout(yaxis_tickprefix="R$ ", title="Aging (por faixa de vencimento)")
    chart(fig, 280, key=f"aging_{key}")
    st.dataframe(df.drop(columns=["id", "faixa"]), hide_index=True, width="stretch", column_config={
        "descricao": st.column_config.TextColumn("Descrição", width="large"), "parte": "Cliente" if tipo == "entrada" else "Fornecedor",
        "categoria": "Categoria", "valor": st.column_config.NumberColumn("Valor (R$)", format="localized"),
        "vencimento": st.column_config.DateColumn("Vencimento", format="DD/MM/YYYY"), "referencia": "Ref.",
        "dias": st.column_config.NumberColumn("Dias em atraso", help="Negativo = dias até o vencimento")})
    st.download_button("Exportar", to_excel({key: df.drop(columns=["id"])}), file_name=f"{key}_{hoje:%Y%m%d}.xlsx", icon=":material/download:", key=f"xl_{key}")


with tabs[2]:
    contas("saida", "contas_pagar")
with tabs[3]:
    contas("entrada", "contas_receber")

with tabs[4]:
    df = db.query(f"""SELECT COALESCE(cl.nome,'Sem cliente') AS cliente, COUNT(*) AS titulos, SUM(t.valor) AS valor, MIN({fin.DT_PREV}) AS mais_antigo
        FROM transacoes t LEFT JOIN clientes cl ON cl.id=t.cliente_id WHERE t.tipo='entrada' AND t.status='pendente' AND {fin.DT_PREV} < :h
        GROUP BY COALESCE(cl.nome,'Sem cliente') ORDER BY valor DESC""", {"h": hoje})
    total_rec = float(db.scalar("SELECT SUM(valor) FROM transacoes WHERE tipo='entrada'"))
    kpi_row([kpi("Valor inadimplente", brl(df.valor.sum()), "money_off", "red"), kpi("Clientes inadimplentes", str(len(df)), "person_off", "orange"),
             kpi("Índice de inadimplência", pct(df.valor.sum() / total_rec * 100 if total_rec else 0), "percent", "purple", "sobre o total faturado")])
    if len(df):
        df["mais_antigo"] = pd.to_datetime(df.mais_antigo)
        df["dias"] = (pd.Timestamp(hoje) - df.mais_antigo).dt.days
        st.dataframe(df, hide_index=True, width="stretch", column_config={
            "cliente": st.column_config.TextColumn("Cliente", width="large"), "titulos": "Títulos",
            "valor": st.column_config.NumberColumn("Valor vencido (R$)", format="localized"),
            "mais_antigo": st.column_config.DateColumn("Vencimento mais antigo", format="DD/MM/YYYY"), "dias": "Dias de atraso"})
        st.download_button("Exportar", to_excel({"Inadimplencia": df}), file_name=f"inadimplencia_{hoje:%Y%m%d}.xlsx", icon=":material/download:")
    else:
        st.success("Nenhum cliente inadimplente. 🎉")

with tabs[5]:
    pr = db.query("""SELECT p.codigo, p.titulo, COALESCE(c.nome, l.empresa_nome, l.nome, '') AS cliente, p.status, p.data_emissao, p.data_validade, p.valor_total
        FROM propostas p LEFT JOIN clientes c ON c.id=p.cliente_id LEFT JOIN leads l ON l.id=p.lead_id ORDER BY p.data_emissao DESC""")
    ld = db.query("SELECT nome, empresa_nome, estagio, temperatura, categoria, valor_estimado, criado_em FROM leads ORDER BY criado_em DESC")
    c1, c2 = st.columns(2)
    with c1.container(border=True):
        section("Propostas por status", "request_quote")
        g = pr.groupby("status").valor_total.agg(["count", "sum"]).reindex(list(STATUS_PROPOSTA)).dropna()
        if len(g):
            fig = go.Figure(go.Bar(x=[STATUS_PROPOSTA[s] for s in g.index], y=g["sum"], text=g["count"].astype(int), textposition="outside",
                                   marker_color=[{"aprovada": C["green"], "perdida": C["red"], "negociacao": C["orange"], "enviada": C["blue"]}.get(s, C["gray"]) for s in g.index],
                                   marker_cornerradius=5))
            fig.update_layout(yaxis_tickprefix="R$ ")
            chart(fig, 280)
        else:
            st.info("Sem propostas.")
    with c2.container(border=True):
        section("Leads por estágio", "filter_alt")
        g = ld.groupby("estagio").valor_estimado.agg(["count", "sum"]).reindex(list(ESTAGIO_LEAD)).dropna()
        if len(g):
            fig = go.Figure(go.Bar(x=[ESTAGIO_LEAD[s] for s in g.index], y=g["count"], marker_color=C["purple"], marker_cornerradius=5))
            chart(fig, 280)
        else:
            st.info("Sem leads.")
    pr_x = pr.assign(status=pr.status.map(STATUS_PROPOSTA))
    ld_x = ld.assign(estagio=ld.estagio.map(ESTAGIO_LEAD))
    st.dataframe(pr_x, hide_index=True, width="stretch", column_config={
        "data_emissao": st.column_config.DateColumn("Emissão", format="DD/MM/YYYY"), "data_validade": st.column_config.DateColumn("Validade", format="DD/MM/YYYY"),
        "valor_total": st.column_config.NumberColumn("Valor (R$)", format="localized")})
    st.download_button("Exportar comercial", to_excel({"Propostas": pr_x, "Leads": ld_x}), file_name=f"comercial_{hoje:%Y%m%d}.xlsx", icon=":material/download:")

with tabs[6]:
    pj = db.query("""SELECT p.id, p.codigo, p.nome, COALESCE(c.nome,'') AS cliente, p.status, p.gerente, p.data_inicio, p.data_conclusao, p.orcamento, p.dados
                     FROM projetos p LEFT JOIN clientes c ON c.id=p.cliente_id ORDER BY p.criado_em DESC""")
    if len(pj):
        def prog(dados):
            t = json.loads(dados or "{}").get("eapTasks", [])
            return sum(float(x.get("percentualConcluido") or 0) for x in t) / len(t) if t else 0.0

        def custo(dados):
            fz = json.loads(dados or "{}").get("finances", [])
            return sum(float(x.get("valor") or 0) for x in fz if x.get("tipo") == "saida" and x.get("realizado"))

        pj["progresso"] = pj.dados.map(prog)
        pj["custo_realizado"] = pj.dados.map(custo)
        pj["situacao"] = pj.apply(lambda r: "Encerrado" if r.status == "encerrado" else (
            "Atrasado" if pd.notna(r.data_conclusao) and r.data_conclusao.date() < hoje else "No prazo"), axis=1)
        pj["status"] = pj.status.map(STATUS_PROJETO)
        out = pj.drop(columns=["id", "dados"])
        kpi_row([kpi("Projetos", str(len(pj)), "account_tree", "blue"), kpi("Atrasados", str((pj.situacao == "Atrasado").sum()), "schedule", "red"),
                 kpi("Orçamento total", brl(pj.orcamento.sum()), "account_balance", "purple"), kpi("Custo realizado", brl(pj.custo_realizado.sum()), "paid", "orange")])
        st.dataframe(out, hide_index=True, width="stretch", column_config={
            "nome": st.column_config.TextColumn("Projeto", width="large"),
            "data_inicio": st.column_config.DateColumn("Início", format="DD/MM/YYYY"), "data_conclusao": st.column_config.DateColumn("Conclusão", format="DD/MM/YYYY"),
            "orcamento": st.column_config.NumberColumn("Orçamento (R$)", format="localized"),
            "custo_realizado": st.column_config.NumberColumn("Custo realizado (R$)", format="localized"),
            "progresso": st.column_config.ProgressColumn("Progresso", min_value=0, max_value=100, format="%.0f%%")})
        st.download_button("Exportar projetos", to_excel({"Projetos": out}), file_name=f"projetos_{hoje:%Y%m%d}.xlsx", icon=":material/download:")
    else:
        st.info("Sem projetos cadastrados.")
