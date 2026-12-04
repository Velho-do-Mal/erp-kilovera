from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dateutil.relativedelta import relativedelta

from core import db, fin
from core.auth import current_user
from core.choices import ESTAGIO_LEAD, STATUS_PROJETO
from core.ui import (C, MESES_FULL, badge, brl, brl_short, chart, dt, kpi, kpi_row, list_items, page_header,
                     progress_html, section, ym_label)

hoje = date.today()
user = current_user()
h = pd.Timestamp.now().hour
saud = "Bom dia" if h < 12 else ("Boa tarde" if h < 18 else "Boa noite")
page_header(f"{saud}, {user['nome'].split()[0]}", f"Resumo da operação · {hoje.day} de {MESES_FULL[hoje.month-1]} de {hoje.year}",
            "space_dashboard", "Visão geral")

ini_mes = hoje.replace(day=1)
saldo = fin.saldo_atual()
rec_m = float(db.scalar(f"SELECT SUM({fin.VAL_REAL}) FROM transacoes WHERE tipo='entrada' AND status='realizado' AND {fin.DT_REAL} >= :i", {"i": ini_mes}))
des_m = float(db.scalar(f"SELECT SUM({fin.VAL_REAL}) FROM transacoes WHERE tipo='saida' AND status='realizado' AND {fin.DT_REAL} >= :i", {"i": ini_mes}))
proj_ativos = db.scalar("SELECT COUNT(*) FROM projetos WHERE status IN ('planejamento','execucao','monitoramento')")
pipeline = float(db.scalar("SELECT SUM(valor_estimado) FROM leads WHERE estagio IN ('prospeccao','proposta')"))
prop_aberto = float(db.scalar("SELECT SUM(valor_total) FROM propostas WHERE status IN ('enviada','negociacao')"))
n_prop_aberto = db.scalar("SELECT COUNT(*) FROM propostas WHERE status IN ('enviada','negociacao')")
colab = db.scalar("SELECT COUNT(*) FROM colaboradores WHERE status <> 'desligado'")

kpi_row([
    kpi("Saldo em caixa", brl(saldo), "account_balance_wallet", "blue"),
    kpi("Resultado do mês", brl(rec_m - des_m), "balance", "green" if rec_m >= des_m else "red",
        f"receitas {brl_short(rec_m)} · despesas {brl_short(des_m)}"),
    kpi("Projetos ativos", str(proj_ativos), "account_tree", "purple"),
    kpi("Propostas em aberto", brl_short(prop_aberto), "request_quote", "orange", f"{n_prop_aberto} proposta(s)"),
    kpi("Pipeline de leads", brl_short(pipeline), "filter_alt", "teal", f"{colab} colaborador(es) ativos"),
])

c1, c2 = st.columns([1.6, 1])
with c1.container(border=True):
    section("Receitas x Despesas · últimos 12 meses", "bar_chart")
    fx = fin.fluxo_mensal(ini_mes - relativedelta(months=11), 12)
    lab = [ym_label(m) for m in fx.mes]
    fig = go.Figure()
    fig.add_bar(x=lab, y=fx.entradas, name="Receitas", marker_color=C["blue"], marker_cornerradius=6)
    fig.add_bar(x=lab, y=fx.saidas, name="Despesas", marker_color="#CBD5E1", marker_cornerradius=6)
    fig.add_scatter(x=lab, y=fx.resultado, name="Resultado", mode="lines+markers", line=dict(color=C["teal"], width=3, shape="spline"))
    fig.update_layout(barmode="group", bargap=.25, yaxis_tickprefix="R$ ")
    chart(fig, 330)

with c2.container(border=True):
    section("Funil comercial", "filter_alt")
    fun = db.query("SELECT estagio, COUNT(*) AS n, SUM(valor_estimado) AS v FROM leads GROUP BY estagio")
    order = ["prospeccao", "proposta", "fechamento"]
    fun = fun.set_index("estagio").reindex(order).fillna(0).reset_index()
    if fun.n.sum():
        fig = go.Figure(go.Funnel(y=[ESTAGIO_LEAD[e] for e in fun.estagio], x=fun.n, textinfo="value+percent initial",
                                  marker=dict(color=[C["blue"], C["purple"], C["green"]]),
                                  customdata=fun.v, hovertemplate="%{y}<br>%{x} leads<br>R$ %{customdata:,.2f}<extra></extra>"))
        fig.update_layout(margin=dict(l=8, r=8, t=8, b=8))
        chart(fig, 330)
    else:
        st.info("Cadastre leads em **Comercial › Leads & Pipeline** para ver o funil.")

c1, c2, c3 = st.columns(3)
with c1.container(border=True):
    section("Projetos em andamento", "account_tree")
    pj = db.query("""SELECT p.id, p.nome, p.status, p.data_conclusao, p.dados FROM projetos p
                     WHERE p.status NOT IN ('encerrado','suspenso') ORDER BY p.data_conclusao IS NULL, p.data_conclusao LIMIT 6""")
    if len(pj):
        import json
        out = []
        for _, r in pj.iterrows():
            tasks = json.loads(r.dados or "{}").get("eapTasks", [])
            prog = sum(float(t.get("percentualConcluido") or 0) for t in tasks) / len(tasks) if tasks else 0
            out.append(f"""<div class="bk-li" style="flex-direction:column;align-items:stretch;gap:6px">
              <div style="display:flex;justify-content:space-between;gap:8px"><div class="bk-li-t">{r.nome}</div>{badge(STATUS_PROJETO.get(r.status, r.status), key=r.status)}</div>
              {progress_html(prog)}<div class="bk-li-s">{prog:.0f}% concluído · prazo {dt(r.data_conclusao)}</div></div>""")
        st.html('<div class="bk-list">' + "".join(out) + "</div>")
    else:
        st.info("Nenhum projeto ativo.")

with c2.container(border=True):
    section("Vencimentos (7 dias)", "event_upcoming")
    vv = db.query(f"""SELECT descricao, tipo, valor, {fin.DT_PREV} AS d FROM transacoes WHERE status='pendente'
        AND {fin.DT_PREV} <= :f ORDER BY {fin.DT_PREV} LIMIT 8""", {"f": hoje + relativedelta(days=7)})
    list_items([(r.descricao, ("⛔ " if pd.to_datetime(r.d).date() < hoje else "") + dt(r.d) + (" · receber" if r.tipo == "entrada" else " · pagar"),
                 brl(r.valor), C["green"] if r.tipo == "entrada" else C["red"]) for _, r in vv.iterrows()])

with c3.container(border=True):
    section("Alertas", "notifications_active")
    alerts = []
    docs = db.scalar("SELECT COUNT(*) FROM documentos WHERE vigente AND data_validade IS NOT NULL AND data_validade <= :f", {"f": hoje + relativedelta(days=30)})
    if docs:
        alerts.append(("Documentos vencendo", "validade em até 30 dias", str(docs), C["orange"]))
    est = db.scalar("SELECT COUNT(*) FROM estoque WHERE estoque_minimo > 0 AND (qtd_comprada - qtd_utilizada) <= estoque_minimo")
    if est:
        alerts.append(("Estoque baixo", "itens abaixo do mínimo", str(est), C["red"]))
    fer = db.scalar("SELECT COUNT(*) FROM ferias WHERE status IN ('agendada','aprovada') AND data_inicio BETWEEN :h AND :f",
                    {"h": hoje, "f": hoje + relativedelta(days=30)})
    if fer:
        alerts.append(("Férias próximas", "início em até 30 dias", str(fer), C["purple"]))
    pv = db.scalar("SELECT COUNT(*) FROM propostas WHERE status IN ('enviada','negociacao') AND data_validade < :h", {"h": hoje})
    if pv:
        alerts.append(("Propostas expiradas", "validade vencida, ainda em aberto", str(pv), C["orange"]))
    venc = db.scalar(f"SELECT COUNT(*) FROM transacoes WHERE status='pendente' AND {fin.DT_PREV} < :h", {"h": hoje})
    if venc:
        alerts.append(("Lançamentos vencidos", "pendentes com vencimento passado", str(venc), C["red"]))
    pc = db.scalar("SELECT COUNT(*) FROM pedidos_compra WHERE status IN ('aprovada','aberta','aprovacao') AND data_entrega_prevista < :h", {"h": hoje})
    if pc:
        alerts.append(("Compras atrasadas", "entrega prevista vencida", str(pc), C["orange"]))
    if alerts:
        list_items(alerts)
    else:
        st.success("Tudo em dia! Nenhum alerta no momento.", icon=":material/verified:")
