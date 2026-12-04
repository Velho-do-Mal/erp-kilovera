from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import db, fin
from core.choices import TIPO_CATEGORIA
from core.crud import F, crud
from core.ui import C, MESES, brl, chart, page_header, section

page_header("Contas & Categorias", "Contas bancárias, plano de categorias e orçamento anual", "account_balance", "Financeiro")

t1, t2, t3 = st.tabs([":material/account_balance: Contas", ":material/sell: Categorias", ":material/savings: Orçamento anual"])

with t1:
    saldos = fin.saldos_por_conta()
    if len(saldos):
        cols = st.columns(min(4, len(saldos)))
        for i, r in saldos.iterrows():
            cols[i % len(cols)].metric(r["nome"], brl(r["saldo"]), help=r["banco"] or None, border=True)
    crud("contas", [
        F("nome", "Nome", required=True),
        F("banco", "Banco"),
        F("saldo_inicial", "Saldo inicial", "money"),
        F("ativa", "Ativa", "bool", default=True),
        F("observacoes", "Observações", "textarea", list=False),
    ], "Conta", order="nome")

with t2:
    crud("categorias", [
        F("nome", "Nome", required=True),
        F("tipo", "Tipo", "select", options=TIPO_CATEGORIA, default="ambos"),
        F("pai_id", "Categoria pai", "fk", fk="categorias"),
        F("observacoes", "Observações", "textarea", list=False),
    ], "Categoria", filters=["tipo"], order="tipo, nome")

with t3:
    c1, c2 = st.columns([1, 3])
    ano = c1.number_input("Ano", 2015, 2100, date.today().year, key="orc_ano")
    cats = db.query("SELECT id, nome, tipo FROM categorias ORDER BY tipo, nome")
    orc = db.query("SELECT categoria_id, mes, valor FROM orcamento_financeiro WHERE ano=:a", {"a": int(ano)})
    grid = pd.DataFrame({"categoria_id": cats["id"], "Categoria": cats["nome"], "Tipo": cats["tipo"].map(TIPO_CATEGORIA)})
    for m in range(1, 13):
        s = orc[orc.mes == m].set_index("categoria_id")["valor"] if len(orc) else pd.Series(dtype=float)
        grid[MESES[m - 1]] = grid["categoria_id"].map(s).fillna(0.0)
    st.caption("Edite os valores previstos por categoria e mês e clique em salvar.")
    cfg = {"categoria_id": None, "Categoria": st.column_config.TextColumn(disabled=True), "Tipo": st.column_config.TextColumn(disabled=True, width="small")}
    for m in MESES:
        cfg[m] = st.column_config.NumberColumn(m, format="localized", min_value=0, width="small")
    ed = st.data_editor(grid, hide_index=True, width="stretch", column_config=cfg, key=f"orc_ed_{ano}", num_rows="fixed")
    if st.button("Salvar orçamento", type="primary", icon=":material/save:"):
        db.execute("DELETE FROM orcamento_financeiro WHERE ano=:a", {"a": int(ano)})
        rows = [{"categoria_id": int(r.categoria_id), "ano": int(ano), "mes": m + 1, "valor": float(r[MESES[m]])}
                for _, r in ed.iterrows() for m in range(12) if float(r[MESES[m]] or 0) > 0]
        db.insert_many("orcamento_financeiro", rows)
        st.session_state["_toast"] = "Orçamento salvo."
        st.rerun()

    section("Orçado x Realizado", "compare_arrows")
    real = db.query(f"""SELECT categoria_id, CAST({db.ym('data_competencia')} AS TEXT) AS ym, SUM(valor) AS v FROM transacoes
        WHERE data_competencia BETWEEN :i AND :f GROUP BY 1, 2""", {"i": date(int(ano), 1, 1), "f": date(int(ano), 12, 31)})
    tot_orc = [float(ed[m].sum()) for m in MESES]
    tot_real = [float(real[real.ym.str.endswith(f"-{i:02d}")].v.sum()) if len(real) else 0.0 for i in range(1, 13)]
    fig = go.Figure()
    fig.add_bar(x=MESES, y=tot_orc, name="Orçado", marker_color="#CBD5E1")
    fig.add_bar(x=MESES, y=tot_real, name="Realizado", marker_color=C["blue"])
    fig.update_layout(barmode="group", yaxis_tickprefix="R$ ")
    chart(fig, 320)
