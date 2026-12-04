from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import db
from core.crud import F, crud
from core.ui import typed, C, brl, chart, kpi, kpi_row, page_header, section, to_excel

page_header("Orçamentos de Obra", "Composição de custos por obra: materiais, serviços e BDI", "calculate", "Engenharia")

OBRA = [
    F("nome", "Nome da obra", required=True, full=True, width="large"),
    F("cliente_id", "Cliente", "fk", fk="clientes"),
    F("projeto_id", "Projeto vinculado", "fk", fk="projetos"),
]

obras = db.query("""SELECT o.*, (SELECT COUNT(*) FROM orcamentos x WHERE x.obra_id=o.id) AS n_orc,
    COALESCE((SELECT SUM(i.quantidade*i.valor_unitario) FROM orcamento_itens i JOIN orcamentos x ON x.id=i.orcamento_id WHERE x.obra_id=o.id),0) AS custo
    FROM obras o ORDER BY o.criado_em DESC""")
kpi_row([kpi("Obras", str(len(obras)), "domain", "blue"), kpi("Orçamentos", str(int(obras.n_orc.sum()) if len(obras) else 0), "calculate", "purple"),
         kpi("Custo direto orçado", brl(obras.custo.sum()), "payments", "teal")])

sel = crud("obras", OBRA, "Obra", df=obras, search=["nome"], filters=["cliente_id"],
           extra_cols={"Orçamentos": (obras.n_orc, st.column_config.NumberColumn("Orçamentos")),
                       "Custo": (obras.custo, st.column_config.NumberColumn("Custo direto (R$)", format="localized"))})
if not sel:
    st.info("Selecione uma obra para criar e compor orçamentos.", icon=":material/touch_app:")
    st.stop()

oid = int(sel["id"])
section(f"Orçamentos da obra · {sel['nome']}", "calculate")
orcs = db.query("SELECT * FROM orcamentos WHERE obra_id=:o ORDER BY criado_em", {"o": oid})
c1, c2, c3 = st.columns([2, 1, 1])
nome_novo = c1.text_input("Novo orçamento", placeholder="Ex.: Revisão 0 — Proposta", label_visibility="collapsed", key=f"on_{oid}")
if c2.button("Criar orçamento", icon=":material/add:", width="stretch", key=f"onb_{oid}"):
    db.insert_row("orcamentos", {"obra_id": oid, "nome": nome_novo or f"Orçamento {len(orcs) + 1}", "bdi": 0})
    st.rerun()
if not len(orcs):
    st.stop()
opts = {int(r.id): r.nome for _, r in orcs.iterrows()}
orc_id = st.segmented_control("Orçamento", list(opts), format_func=opts.get, default=list(opts)[-1], key=f"os_{oid}")
if orc_id is None:
    st.stop()
if c3.button("Excluir orçamento", icon=":material/delete:", width="stretch", key=f"od_{oid}"):
    db.delete_row("orcamentos", orc_id)
    st.rerun()

orc = db.get_row("orcamentos", orc_id)
servs = db.query("SELECT id, codigo, nome, tipo, unidade, preco_unitario FROM servicos WHERE ativo ORDER BY nome")
itens = typed(db.query("SELECT id, tipo, servico_id, descricao, unidade, quantidade, valor_unitario FROM orcamento_itens WHERE orcamento_id=:o ORDER BY tipo, id", {"o": orc_id}),
              text=["tipo", "descricao", "unidade"], num=["id", "servico_id", "quantidade", "valor_unitario"])

with st.expander(":material/add_circle: Adicionar do catálogo de produtos & serviços", expanded=not len(itens)):
    if len(servs):
        c1, c2, c3 = st.columns([3, 1, 1])
        esc = c1.selectbox("Item", servs.id.tolist(), format_func=lambda i: f"{servs.set_index('id').loc[i, 'nome']} · {brl(servs.set_index('id').loc[i, 'preco_unitario'])}/{servs.set_index('id').loc[i, 'unidade']}", key=f"oi_s_{orc_id}")
        q = c2.number_input("Quantidade", 0.0, value=1.0, key=f"oi_q_{orc_id}")
        if c3.button("Adicionar", icon=":material/add:", width="stretch", key=f"oi_b_{orc_id}"):
            s = servs.set_index("id").loc[esc]
            db.insert_row("orcamento_itens", {"orcamento_id": orc_id, "tipo": "material" if s.tipo == "produto" else "servico", "servico_id": int(esc),
                                              "descricao": s.nome, "unidade": s.unidade, "quantidade": q, "valor_unitario": s.preco_unitario})
            st.rerun()
    else:
        st.caption("Cadastre itens em Suprimentos › Produtos & Serviços. Você também pode digitar itens livres na tabela abaixo.")

ed = st.data_editor(itens.assign(total=itens.quantidade * itens.valor_unitario), num_rows="dynamic", hide_index=True, width="stretch", key=f"oi_ed_{orc_id}",
                    column_config={
                        "id": None, "servico_id": None,
                        "tipo": st.column_config.SelectboxColumn("Tipo", options=["material", "servico"], default="servico",
                                                                 format_func=lambda v: {"material": "📦 Material", "servico": "🛠️ Serviço"}.get(v, v)),
                        "descricao": st.column_config.TextColumn("Descrição", width="large", required=True),
                        "unidade": st.column_config.TextColumn("Un", width="small", default="un"),
                        "quantidade": st.column_config.NumberColumn("Qtd", min_value=0, default=1.0, format="localized"),
                        "valor_unitario": st.column_config.NumberColumn("Valor unit. (R$)", min_value=0, default=0.0, format="localized"),
                        "total": st.column_config.NumberColumn("Total (R$)", disabled=True, format="localized"),
                    })
c1, c2 = st.columns([1, 3])
bdi = c1.number_input("BDI (%)", 0.0, 100.0, float(orc.get("bdi") or 0), step=0.5, key=f"bdi_{orc_id}")
if c1.button("Salvar orçamento", type="primary", icon=":material/save:", width="stretch", key=f"oi_sv_{orc_id}"):
    db.delete_where("orcamento_itens", orcamento_id=orc_id)
    db.insert_many("orcamento_itens", [{"orcamento_id": orc_id, "tipo": r.tipo or "servico",
                                        "servico_id": int(r.servico_id) if pd.notna(r.servico_id) else None,
                                        "descricao": r.descricao, "unidade": r.unidade or "un", "quantidade": float(r.quantidade or 0),
                                        "valor_unitario": float(r.valor_unitario or 0)}
                                       for _, r in ed.iterrows() if isinstance(r.descricao, str) and r.descricao.strip()])
    db.update_row("orcamentos", orc_id, {"bdi": bdi})
    st.session_state["_toast"] = "Orçamento salvo."
    st.rerun()

e = ed.assign(total=ed.quantidade.fillna(0) * ed.valor_unitario.fillna(0))
mat, srv = e[e.tipo == "material"].total.sum(), e[e.tipo != "material"].total.sum()
direto = mat + srv
with c2:
    kpi_row([kpi("Materiais", brl(mat), "inventory_2", "purple"), kpi("Serviços", brl(srv), "engineering", "teal"),
             kpi("Custo direto", brl(direto), "functions", "blue"), kpi(f"Preço de venda (BDI {bdi:g}%)", brl(direto * (1 + bdi / 100)), "sell", "green")])
if direto:
    fig = go.Figure(go.Pie(labels=["Materiais", "Serviços", "BDI"], values=[mat, srv, direto * bdi / 100], hole=.62,
                           marker=dict(colors=[C["purple"], C["teal"], C["orange"]])))
    cc1, cc2 = st.columns([1, 1])
    with cc1:
        chart(fig, 260)
    cc2.download_button("Exportar orçamento (Excel)", to_excel({"Itens": e.drop(columns=["id", "servico_id"])}),
                        file_name=f"orcamento_{orc_id}_{date.today():%Y%m%d}.xlsx", icon=":material/download:")
