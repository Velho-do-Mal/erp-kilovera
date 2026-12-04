from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dateutil.relativedelta import relativedelta

from core import db
from core.crud import F, crud
from core.ui import typed, C, brl, chart, dt, kpi, kpi_row, page_header, pct, section, to_excel

page_header("Medições", "Boletins de medição: itens contratuais, períodos (BM) e consolidado físico-financeiro", "straighten", "Engenharia")

FIELDS = [
    F("nome", "Identificação do boletim", required=True, full=True, width="large"),
    F("cliente_id", "Cliente", "fk", fk="clientes"),
    F("projeto_id", "Projeto", "fk", fk="projetos"),
    F("contrato", "Contrato"),
    F("codigo_obra", "Código da obra"),
]

df = db.query("""SELECT b.*, COALESCE((SELECT SUM(quantidade_total*preco_unitario) FROM bm_itens i WHERE i.boletim_id=b.id),0) AS total_contrato,
    COALESCE((SELECT SUM(m.quantidade_medida*i.preco_unitario) FROM bm_medicoes m JOIN bm_itens i ON i.id=m.item_id WHERE i.boletim_id=b.id),0) AS total_medido
    FROM boletins b ORDER BY b.criado_em DESC""")
kpi_row([
    kpi("Boletins", str(len(df)), "straighten", "blue"),
    kpi("Valor contratado", brl(df.total_contrato.sum()), "description", "purple"),
    kpi("Valor medido", brl(df.total_medido.sum()), "task_alt", "green"),
    kpi("Saldo a medir", brl(df.total_contrato.sum() - df.total_medido.sum()), "hourglass_bottom", "orange"),
])

sel = crud("boletins", FIELDS, "Boletim", df=df, search=["nome", "contrato", "codigo_obra"], filters=["cliente_id"],
           on_delete=None,
           extra_cols={"Contratado": (df.total_contrato, st.column_config.NumberColumn("Contratado (R$)", format="localized")),
                       "Medido": (df.total_medido, st.column_config.NumberColumn("Medido (R$)", format="localized")),
                       "Avanço": ((df.total_medido / df.total_contrato.replace(0, pd.NA) * 100).fillna(0).astype(float),
                                  st.column_config.ProgressColumn("Avanço", min_value=0, max_value=100, format="%.1f%%"))})

if not sel:
    st.info("Selecione um boletim para cadastrar itens do contrato e lançar as medições por período.", icon=":material/touch_app:")
    st.stop()

bid = int(sel["id"])
t1, t2, t3 = st.tabs([":material/list_alt: Itens do contrato", ":material/edit_calendar: Medições por período", ":material/summarize: Consolidado"])

with t1:
    itens = typed(db.query("SELECT id, codigo, descricao, unidade, quantidade_total, preco_unitario FROM bm_itens WHERE boletim_id=:b ORDER BY ordem, id", {"b": bid}),
                  text=["codigo", "descricao", "unidade"], num=["id", "quantidade_total", "preco_unitario"])
    servs = db.query("SELECT codigo, nome, unidade, preco_unitario FROM servicos WHERE ativo ORDER BY nome")
    if len(servs):
        with st.expander(":material/add_circle: Importar do catálogo de serviços"):
            esc = st.multiselect("Serviços", servs.nome.tolist(), key=f"bm_imp_{bid}")
            if st.button("Adicionar selecionados", disabled=not esc, key=f"bm_imp_b_{bid}"):
                s = servs[servs.nome.isin(esc)]
                db.insert_many("bm_itens", [{"boletim_id": bid, "codigo": r.codigo, "descricao": r.nome, "unidade": r.unidade,
                                             "quantidade_total": 1, "preco_unitario": r.preco_unitario, "ordem": len(itens) + i}
                                            for i, (_, r) in enumerate(s.iterrows())])
                st.rerun()
    ed = st.data_editor(itens.assign(total=itens.quantidade_total * itens.preco_unitario), num_rows="dynamic", hide_index=True, width="stretch",
                        key=f"bm_it_{bid}", column_config={
                            "id": None,
                            "codigo": st.column_config.TextColumn("Código", width="small"),
                            "descricao": st.column_config.TextColumn("Descrição", width="large", required=True),
                            "unidade": st.column_config.TextColumn("Un", width="small", default="un"),
                            "quantidade_total": st.column_config.NumberColumn("Qtd contratada", min_value=0, default=1.0, format="localized"),
                            "preco_unitario": st.column_config.NumberColumn("Preço unit. (R$)", min_value=0, default=0.0, format="localized"),
                            "total": st.column_config.NumberColumn("Total (R$)", disabled=True, format="localized"),
                        })
    if st.button("Salvar itens", type="primary", icon=":material/save:", key=f"bm_it_s_{bid}"):
        existentes = set(itens.id.astype(int))
        mantidos = set()
        for i, r in ed.iterrows():
            if not isinstance(r.descricao, str) or not r.descricao.strip():
                continue
            vals = {"boletim_id": bid, "codigo": r.codigo or "", "descricao": r.descricao, "unidade": r.unidade or "un",
                    "quantidade_total": float(r.quantidade_total or 0), "preco_unitario": float(r.preco_unitario or 0), "ordem": int(i)}
            if pd.notna(r.get("id")) and int(r.id) in existentes:
                db.update_row("bm_itens", int(r.id), vals)
                mantidos.add(int(r.id))
            else:
                db.insert_row("bm_itens", vals)
        for rid in existentes - mantidos:
            db.delete_row("bm_itens", rid)
        st.session_state["_toast"] = "Itens do contrato salvos."
        st.rerun()

with t2:
    per = db.query("SELECT * FROM bm_periodos WHERE boletim_id=:b ORDER BY numero", {"b": bid})
    c1, c2, c3, c4 = st.columns([1, 1, 1, 1])
    prox = int(per.numero.max() + 1) if len(per) else 1
    ult_fim = pd.to_datetime(per.data_fim.max()).date() if len(per) else date.today().replace(day=1)
    di = c1.date_input("Início do BM", ult_fim + relativedelta(days=1) if len(per) else ult_fim, format="DD/MM/YYYY", key=f"bm_di_{bid}")
    dfim = c2.date_input("Fim do BM", di + relativedelta(months=1, days=-1), format="DD/MM/YYYY", key=f"bm_df_{bid}")
    c3.markdown(f"<div style='padding-top:2rem'>Próximo: <b>BM-{prox}</b></div>", unsafe_allow_html=True)
    if c4.button(f"Criar BM-{prox}", type="primary", icon=":material/add:", width="stretch", key=f"bm_new_{bid}"):
        db.insert_row("bm_periodos", {"boletim_id": bid, "numero": prox, "data_inicio": di, "data_fim": dfim})
        st.rerun()
    if not len(per):
        st.info("Crie o primeiro período de medição (BM-1).")
    else:
        opts = {int(r.id): f"BM-{r.numero} · {dt(r.data_inicio)} a {dt(r.data_fim)}" for _, r in per.iterrows()}
        pid = st.selectbox("Período", list(opts), index=len(opts) - 1, format_func=opts.get, key=f"bm_per_{bid}")
        num = int(per[per.id == pid].numero.iloc[0])
        grid = db.query("""SELECT i.id AS item_id, i.codigo, i.descricao, i.unidade, i.quantidade_total, i.preco_unitario,
            COALESCE((SELECT SUM(m.quantidade_medida) FROM bm_medicoes m JOIN bm_periodos p ON p.id=m.periodo_id
                      WHERE m.item_id=i.id AND p.numero < :n AND p.boletim_id=:b),0) AS acumulado_anterior,
            COALESCE((SELECT m.quantidade_medida FROM bm_medicoes m WHERE m.item_id=i.id AND m.periodo_id=:p),0) AS medido
            FROM bm_itens i WHERE i.boletim_id=:b ORDER BY i.ordem, i.id""", {"b": bid, "p": pid, "n": num})
        grid["saldo"] = grid.quantidade_total - grid.acumulado_anterior - grid.medido
        grid["valor"] = grid.medido * grid.preco_unitario
        ed = st.data_editor(grid, hide_index=True, width="stretch", key=f"bm_med_{pid}", num_rows="fixed",
                            disabled=["codigo", "descricao", "unidade", "quantidade_total", "preco_unitario", "acumulado_anterior", "saldo", "valor"],
                            column_config={
                                "item_id": None,
                                "codigo": st.column_config.TextColumn("Código", width="small"),
                                "descricao": st.column_config.TextColumn("Descrição", width="large"),
                                "unidade": st.column_config.TextColumn("Un", width="small"),
                                "quantidade_total": st.column_config.NumberColumn("Contratado", format="localized"),
                                "preco_unitario": st.column_config.NumberColumn("P.U. (R$)", format="localized"),
                                "acumulado_anterior": st.column_config.NumberColumn("Acum. anterior", format="localized"),
                                "medido": st.column_config.NumberColumn(f"Medido BM-{num}", min_value=0, format="localized"),
                                "saldo": st.column_config.NumberColumn("Saldo", format="localized"),
                                "valor": st.column_config.NumberColumn("Valor BM (R$)", format="localized"),
                            })
        exced = ed[ed.medido > ed.quantidade_total - ed.acumulado_anterior + 1e-9]
        if len(exced):
            st.warning(f"{len(exced)} item(ns) com medição acima do saldo contratual.", icon=":material/warning:")
        c1, c2, c3 = st.columns([1, 1, 2])
        if c1.button("Salvar medição", type="primary", icon=":material/save:", width="stretch", key=f"bm_med_s_{pid}"):
            db.delete_where("bm_medicoes", periodo_id=pid)
            db.insert_many("bm_medicoes", [{"periodo_id": pid, "item_id": int(r.item_id), "quantidade_medida": float(r.medido or 0)}
                                           for _, r in ed.iterrows() if float(r.medido or 0) > 0])
            st.session_state["_toast"] = f"Medição BM-{num} salva."
            st.rerun()
        if c2.button("Excluir período", icon=":material/delete:", width="stretch", key=f"bm_del_{pid}"):
            db.delete_row("bm_periodos", pid)
            st.rerun()
        c3.markdown(f"<div style='text-align:right;font-size:1.15rem;padding-top:.3rem'>Valor do BM-{num}: <b>{brl((ed.medido * ed.preco_unitario).sum())}</b></div>", unsafe_allow_html=True)

with t3:
    per = db.query("SELECT id, numero FROM bm_periodos WHERE boletim_id=:b ORDER BY numero", {"b": bid})
    itens = db.query("SELECT id, codigo, descricao, unidade, quantidade_total, preco_unitario FROM bm_itens WHERE boletim_id=:b ORDER BY ordem, id", {"b": bid})
    if not len(itens):
        st.info("Cadastre os itens do contrato.")
    else:
        med = db.query("""SELECT m.item_id, p.numero, m.quantidade_medida FROM bm_medicoes m JOIN bm_periodos p ON p.id=m.periodo_id
                          WHERE p.boletim_id=:b""", {"b": bid})
        cons = itens.copy()
        cons["contratado_rs"] = cons.quantidade_total * cons.preco_unitario
        for n in per.numero:
            s = med[med.numero == n].set_index("item_id").quantidade_medida if len(med) else pd.Series(dtype=float)
            cons[f"BM-{n}"] = cons.id.map(s).fillna(0.0)
        bm_cols = [f"BM-{n}" for n in per.numero]
        cons["acumulado"] = cons[bm_cols].sum(axis=1) if bm_cols else 0.0
        cons["medido_rs"] = cons.acumulado * cons.preco_unitario
        cons["avanco"] = (cons.acumulado / cons.quantidade_total.replace(0, pd.NA) * 100).fillna(0).astype(float)
        tot_c, tot_m = cons.contratado_rs.sum(), cons.medido_rs.sum()
        kpi_row([kpi("Contratado", brl(tot_c), "description", "purple"), kpi("Medido acumulado", brl(tot_m), "task_alt", "green"),
                 kpi("Saldo", brl(tot_c - tot_m), "hourglass_bottom", "orange"), kpi("Avanço financeiro", pct(tot_m / tot_c * 100 if tot_c else 0), "speed", "blue")])
        cfg = {"id": None, "codigo": "Código", "descricao": st.column_config.TextColumn("Descrição", width="large"), "unidade": "Un",
               "quantidade_total": st.column_config.NumberColumn("Contratado", format="localized"),
               "preco_unitario": st.column_config.NumberColumn("P.U. (R$)", format="localized"),
               "contratado_rs": st.column_config.NumberColumn("Contratado (R$)", format="localized"),
               "acumulado": st.column_config.NumberColumn("Acumulado", format="localized"),
               "medido_rs": st.column_config.NumberColumn("Medido (R$)", format="localized"),
               "avanco": st.column_config.ProgressColumn("Avanço", min_value=0, max_value=100, format="%.1f%%")}
        for c in bm_cols:
            cfg[c] = st.column_config.NumberColumn(c, format="localized")
        st.dataframe(cons, hide_index=True, width="stretch", column_config=cfg)
        if bm_cols:
            vals = [float((cons[c] * cons.preco_unitario).sum()) for c in bm_cols]
            acc = pd.Series(vals).cumsum()
            fig = go.Figure()
            fig.add_bar(x=bm_cols, y=vals, name="Valor do período", marker_color=C["blue"], marker_cornerradius=6)
            fig.add_scatter(x=bm_cols, y=acc / tot_c * 100 if tot_c else acc * 0, name="% acumulado", yaxis="y2",
                            line=dict(color=C["teal"], width=3), mode="lines+markers")
            fig.update_layout(yaxis_tickprefix="R$ ", yaxis2=dict(overlaying="y", side="right", ticksuffix="%", range=[0, 105], showgrid=False))
            section("Evolução das medições", "show_chart")
            chart(fig, 300)
        st.download_button("Exportar consolidado (Excel)", to_excel({"Consolidado": cons.drop(columns=["id"])}),
                           file_name=f"medicao_{bid}_{date.today():%Y%m%d}.xlsx", icon=":material/download:")
