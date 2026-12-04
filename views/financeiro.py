from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dateutil.relativedelta import relativedelta

from core import db, fin
from core.ui import C, brl, brl_short, chart, delta_html, dt, kpi, kpi_row, list_items, page_header, section, ym_label

page_header("Painel Financeiro", "Saldo, fluxo de caixa, receitas, despesas e vencimentos", "monitoring", "Financeiro")

hoje = date.today()
ini_mes = hoje.replace(day=1)
ini_ant = ini_mes - relativedelta(months=1)


def soma(tipo, i, f, status="realizado"):
    col = fin.DT_REAL if status == "realizado" else fin.DT_PREV
    val = fin.VAL_REAL if status == "realizado" else "valor"
    return float(db.scalar(f"SELECT SUM({val}) FROM transacoes WHERE tipo=:t AND status=:s AND {col} >= :i AND {col} < :f",
                           {"t": tipo, "s": status, "i": i, "f": f}))


rec_m, rec_a = soma("entrada", ini_mes, ini_mes + relativedelta(months=1)), soma("entrada", ini_ant, ini_mes)
des_m, des_a = soma("saida", ini_mes, ini_mes + relativedelta(months=1)), soma("saida", ini_ant, ini_mes)
a_receber = float(db.scalar("SELECT SUM(valor) FROM transacoes WHERE tipo='entrada' AND status='pendente'"))
a_pagar = float(db.scalar("SELECT SUM(valor) FROM transacoes WHERE tipo='saida' AND status='pendente'"))
vencidos = float(db.scalar(f"SELECT SUM(valor) FROM transacoes WHERE status='pendente' AND tipo='entrada' AND {fin.DT_PREV} < :h", {"h": hoje}))
saldo = fin.saldo_atual()

kpi_row([
    kpi("Saldo em caixa", brl(saldo), "account_balance_wallet", "blue", "todas as contas ativas"),
    kpi("Receitas do mês", brl(rec_m), "trending_up", "green", delta_html(rec_m, rec_a)),
    kpi("Despesas do mês", brl(des_m), "trending_down", "red", delta_html(des_m, des_a, invert=True)),
    kpi("A receber", brl(a_receber), "call_received", "teal", f"<span class='bk-down'>{brl(vencidos)}</span> vencido" if vencidos else "nada vencido"),
    kpi("A pagar", brl(a_pagar), "call_made", "orange", f"saldo projetado {brl_short(saldo + a_receber - a_pagar)}"),
])

c1, c2 = st.columns([1.1, 1])
with c1.container(border=True):
    section("Fluxo de caixa · 6 meses passados + 6 futuros", "waterfall_chart")
    fx = fin.fluxo_mensal(ini_mes - relativedelta(months=6), 12)
    labels = [ym_label(m) for m in fx["mes"]]
    fig = go.Figure()
    fig.add_bar(x=labels, y=fx["entradas"], name="Entradas", marker_color=C["green"])
    fig.add_bar(x=labels, y=fx["entradas_prev"], name="Entradas previstas", marker_color="rgba(16,185,129,.35)")
    fig.add_bar(x=labels, y=-fx["saidas"], name="Saídas", marker_color=C["red"])
    fig.add_bar(x=labels, y=-fx["saidas_prev"], name="Saídas previstas", marker_color="rgba(239,68,68,.35)")
    fig.add_scatter(x=labels, y=fx["saldo"], name="Saldo projetado", mode="lines+markers",
                    line=dict(color=C["blue"], width=3, shape="spline"))
    fig.update_layout(barmode="relative", yaxis=dict(tickprefix="R$ ", title=None, zeroline=True, zerolinecolor="#CBD5E1"),
                      xaxis=dict(tickangle=0), legend=dict(font=dict(size=10)))
    fig.add_vline(x=6 - 0.5, line_dash="dot", line_color="#94A3B8")
    chart(fig, 360)

with c2.container(border=True):
    section("Despesas por categoria · últimos 90 dias", "donut_large")
    cat = db.query(f"""SELECT COALESCE(c.nome,'Sem categoria') AS categoria, SUM(t.valor) AS valor FROM transacoes t
        LEFT JOIN categorias c ON c.id=t.categoria_id WHERE t.tipo='saida' AND t.data_competencia >= :i
        GROUP BY 1 ORDER BY 2 DESC""", {"i": hoje - timedelta(days=90)})
    if len(cat):
        if len(cat) > 7:
            cat = pd.concat([cat.head(6), pd.DataFrame([{"categoria": "Outras", "valor": cat.valor.iloc[6:].sum()}])])
        fig = go.Figure(go.Pie(labels=cat.categoria, values=cat.valor, hole=.62, sort=False,
                               textinfo="percent", hovertemplate="%{label}<br>R$ %{value:,.2f}<extra></extra>"))
        fig.update_layout(showlegend=True, legend=dict(orientation="v", x=1, y=.5, yanchor="middle"),
                          annotations=[dict(text=f"<b>{brl_short(cat.valor.sum())}</b><br><span style='font-size:11px;color:#64748B'>total</span>",
                                            showarrow=False, font=dict(size=15, family="Sora"))])
        chart(fig, 360)
    else:
        st.info("Sem despesas no período.")

c1, c2, c3 = st.columns(3)


def proximos(tipo, titulo, icon, color):
    df = db.query(f"""SELECT t.descricao, t.valor, {fin.DT_PREV} AS data_venc, COALESCE(cl.nome, f.nome, '') AS parte
        FROM transacoes t LEFT JOIN clientes cl ON cl.id=t.cliente_id LEFT JOIN fornecedores f ON f.id=t.fornecedor_id
        WHERE t.status='pendente' AND t.tipo=:t ORDER BY {fin.DT_PREV} LIMIT 7""", {"t": tipo})
    section(titulo, icon)
    rows = []
    for _, r in df.iterrows():
        d = pd.to_datetime(r.data_venc)
        late = d.date() < hoje if pd.notna(d) else False
        rows.append((r.descricao, f"{'⛔ ' if late else ''}{dt(d)} · {r.parte}".strip(" ·"), brl(r.valor), C["red"] if late else color))
    list_items(rows)


with c1.container(border=True):
    proximos("entrada", "Próximos recebimentos", "call_received", C["green"])
with c2.container(border=True):
    proximos("saida", "Próximos pagamentos", "call_made", C["red"])
with c3.container(border=True):
    section("Saldo por conta", "account_balance")
    sc = fin.saldos_por_conta()
    list_items([(r.nome, r.banco or "—", brl(r.saldo), C["ink"] if r.saldo >= 0 else C["red"]) for _, r in sc.iterrows()])
