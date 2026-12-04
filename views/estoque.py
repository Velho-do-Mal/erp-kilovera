from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import db
from core.choices import TIPO_ITEM
from core.crud import F, crud
from core.ui import C, brl_short, chart, kpi, kpi_row, page_header, section

page_header("Estoque", "Materiais, equipamentos e ativos com saldo, consumo e alertas", "inventory_2", "Suprimentos")

FIELDS = [
    F("codigo", "Código", width="small"),
    F("descricao", "Descrição", required=True, width="large"),
    F("tipo", "Tipo", "select", options=TIPO_ITEM, default="material"),
    F("unidade", "Unidade", default="un", width="small"),
    F("qtd_comprada", "Qtd. comprada", "float"),
    F("qtd_utilizada", "Qtd. utilizada", "float"),
    F("estoque_minimo", "Estoque mínimo", "float", list=False),
    F("preco_unitario", "Preço unitário", "money"),
    F("fornecedor_id", "Fornecedor", "fk", fk="fornecedores", list=False),
    F("centro_custo_id", "Centro de custo", "fk", fk="centros_custo", list=False),
    F("projeto_nome", "Projeto / obra"),
    F("data_compra", "Data da compra", "date", list=False),
    F("data_validade", "Validade", "date", list=False),
    F("observacoes", "Observações", "textarea", list=False),
]

df = db.query("SELECT * FROM estoque ORDER BY descricao")
df["saldo"] = df.qtd_comprada.fillna(0) - df.qtd_utilizada.fillna(0)
df["valor_saldo"] = df.saldo * df.preco_unitario.fillna(0)
baixo = df[(df.estoque_minimo > 0) & (df.saldo <= df.estoque_minimo)]
venc = df[pd.to_datetime(df.data_validade).dt.date.fillna(date.max) <= date.today()]
kpi_row([
    kpi("Itens cadastrados", str(len(df)), "inventory_2", "blue"),
    kpi("Valor em estoque", brl_short(df.valor_saldo.sum()), "account_balance", "teal"),
    kpi("Abaixo do mínimo", str(len(baixo)), "trending_down", "red" if len(baixo) else "green"),
    kpi("Vencidos", str(len(venc)), "event_busy", "orange" if len(venc) else "green"),
])


def movimentar(rid, rec):
    def _body():
        st.markdown(f"**{rec['descricao']}** · saldo atual **{rec['saldo']:g} {rec.get('unidade') or ''}**")
        with st.form("mov"):
            tipo = st.radio("Movimento", ["Saída (consumo)", "Entrada (compra)"], horizontal=True)
            q = st.number_input("Quantidade", min_value=0.0, step=1.0)
            if st.form_submit_button("Confirmar", type="primary", width="stretch"):
                if tipo.startswith("Saída"):
                    if q > rec["saldo"]:
                        st.error("Quantidade maior que o saldo disponível.")
                        return
                    db.update_row("estoque", rid, {"qtd_utilizada": float(rec["qtd_utilizada"] or 0) + q})
                else:
                    db.update_row("estoque", rid, {"qtd_comprada": float(rec["qtd_comprada"] or 0) + q})
                st.session_state["_toast"] = "Movimentação registrada."
                st.rerun()

    st.dialog("Movimentar estoque")(_body)()


sel = crud("estoque", FIELDS, "Item de estoque", df=df, label_field="descricao", search=["codigo", "descricao", "projeto_nome"],
           filters=["tipo", "fornecedor_id"], actions=[("Movimentar", ":material/swap_vert:", movimentar)],
           extra_cols={
               "Saldo": (df.saldo, st.column_config.NumberColumn("Saldo", format="localized")),
               "Valor saldo": (df.valor_saldo, st.column_config.NumberColumn("Valor saldo (R$)", format="localized")),
               "Alerta": (pd.Series(["⚠️ baixo" if i in baixo.index else "" for i in df.index], index=df.index), st.column_config.TextColumn("Alerta", width="small")),
           })

if len(df):
    c1, c2 = st.columns(2)
    with c1.container(border=True):
        section("Valor em estoque por tipo", "donut_small")
        g = df.groupby("tipo").valor_saldo.sum()
        fig = go.Figure(go.Pie(labels=[TIPO_ITEM.get(k, k) for k in g.index], values=g.values, hole=.6))
        chart(fig, 280)
    with c2.container(border=True):
        section("Maiores saldos (R$)", "bar_chart")
        t = df.nlargest(8, "valor_saldo").iloc[::-1]
        fig = go.Figure(go.Bar(x=t.valor_saldo, y=t.descricao.str[:30], orientation="h", marker_color=C["teal"], marker_cornerradius=5))
        fig.update_layout(xaxis_tickprefix="R$ ")
        chart(fig, 280)
