from datetime import date

import pandas as pd
import streamlit as st

from core import db
from core.choices import STATUS_PEDIDO, TIPO_ITEM
from core.crud import F, crud
from core.ui import typed, brl, brl_short, kpi, kpi_row, page_header, section

page_header("Compras", "Pedidos de compra, aprovação, recebimento e integração com estoque e financeiro", "shopping_cart", "Suprimentos")


def prox_codigo():
    ano = date.today().year
    return f"PC-{ano}-{db.scalar('SELECT COUNT(*) FROM pedidos_compra WHERE codigo LIKE :p', {'p': f'PC-{ano}-%'}) + 1:03d}"


FIELDS = [
    F("codigo", "Código", help="Em branco = automático (PC-AAAA-NNN)", width="small"),
    F("fornecedor_id", "Fornecedor", "fk", fk="fornecedores", fk_where="ativo"),
    F("status", "Status", "select", options=STATUS_PEDIDO, default="aberta"),
    F("centro_custo_id", "Centro de custo", "fk", fk="centros_custo"),
    F("projeto_nome", "Projeto / obra"),
    F("data_pedido", "Data do pedido", "date", required=True, default="today"),
    F("data_entrega_prevista", "Entrega prevista", "date"),
    F("data_entrega_real", "Entrega real", "date", list=False),
    F("valor_total", "Valor total", "money", help="Atualizado automaticamente pelos itens"),
    F("observacoes", "Observações", "textarea", list=False),
]


def before_save(v, rid):
    if not v.get("codigo"):
        v["codigo"] = prox_codigo()
    return v


def receber(rid, rec):
    def _body():
        itens = db.query("SELECT * FROM pedido_itens WHERE pedido_id=:p", {"p": rid})
        st.markdown(f"Pedido **{rec['codigo']}** · {len(itens)} item(ns) · {brl(rec['valor_total'])}")
        with st.form("rec"):
            d = st.date_input("Data de recebimento", date.today(), format="DD/MM/YYYY")
            ests = st.toggle("Lançar itens no estoque", True)
            fin = st.toggle("Gerar conta a pagar no financeiro", True)
            venc = st.date_input("Vencimento do pagamento", date.today(), format="DD/MM/YYYY")
            if st.form_submit_button("Confirmar recebimento", type="primary", width="stretch"):
                if ests and len(itens):
                    db.insert_many("estoque", [{"codigo": r.codigo_material, "tipo": r.tipo, "descricao": r.descricao, "unidade": r.unidade,
                                                "qtd_comprada": r.quantidade, "preco_unitario": r.preco_unitario,
                                                "fornecedor_id": rec.get("fornecedor_id"), "centro_custo_id": rec.get("centro_custo_id"),
                                                "projeto_nome": rec.get("projeto_nome") or "", "data_compra": d, "pedido_origem_id": rid}
                                               for _, r in itens.iterrows()])
                if fin and float(rec["valor_total"] or 0) > 0:
                    db.insert_row("transacoes", {"descricao": f"Compra {rec['codigo']}", "tipo": "saida", "valor": float(rec["valor_total"]),
                                                 "data_competencia": d, "data_vencimento": venc, "status": "pendente",
                                                 "fornecedor_id": rec.get("fornecedor_id"), "centro_custo_id": rec.get("centro_custo_id"),
                                                 "referencia": rec["codigo"]})
                db.update_row("pedidos_compra", rid, {"status": "recebida", "data_entrega_real": d})
                st.session_state["_toast"] = "Pedido recebido e integrado."
                st.rerun()

    if rec["status"] in ("recebida", "encerrada", "cancelada"):
        st.toast("Pedido já recebido/encerrado.", icon=":material/info:")
        return
    st.dialog("Receber pedido")(_body)()


df = db.query("SELECT * FROM pedidos_compra ORDER BY data_pedido DESC, id DESC")
abertos = df[df.status.isin(["aberta", "aprovacao", "aprovada", "entregue"])]
atras = abertos[pd.to_datetime(abertos.data_entrega_prevista).dt.date.fillna(date.max) < date.today()]
mes = df[pd.to_datetime(df.data_pedido).dt.strftime("%Y-%m") == date.today().strftime("%Y-%m")]
kpi_row([
    kpi("Pedidos em aberto", str(len(abertos)), "pending_actions", "blue", brl_short(abertos.valor_total.sum())),
    kpi("Aguardando aprovação", str((df.status == "aprovacao").sum()), "approval", "orange"),
    kpi("Entregas atrasadas", str(len(atras)), "local_shipping", "red" if len(atras) else "green"),
    kpi("Compras no mês", brl_short(mes.valor_total.sum()), "shopping_bag", "teal", f"{len(mes)} pedido(s)"),
])

sel = crud("pedidos_compra", FIELDS, "Pedido", df=df, label_field="codigo", search=["codigo", "projeto_nome", "observacoes"],
           filters=["status", "fornecedor_id"], before_save=before_save, actions=[("Receber", ":material/move_to_inbox:", receber)])

if sel:
    rid = int(sel["id"])
    section(f"Itens do pedido {sel['codigo']}", "list_alt")
    itens = typed(db.query("SELECT id, tipo, codigo_material, descricao, unidade, quantidade, preco_unitario FROM pedido_itens WHERE pedido_id=:p ORDER BY id", {"p": rid}),
                  text=["tipo", "codigo_material", "descricao", "unidade"], num=["id", "quantidade", "preco_unitario"])
    ed = st.data_editor(itens.assign(total=itens.quantidade * itens.preco_unitario), num_rows="dynamic", hide_index=True, width="stretch", key=f"pc_it_{rid}",
                        column_config={
                            "id": None,
                            "tipo": st.column_config.SelectboxColumn("Tipo", options=list(TIPO_ITEM), default="material", format_func=lambda v: TIPO_ITEM.get(v, v)),
                            "codigo_material": st.column_config.TextColumn("Código"),
                            "descricao": st.column_config.TextColumn("Descrição", width="large", required=True),
                            "unidade": st.column_config.TextColumn("Un", default="un", width="small"),
                            "quantidade": st.column_config.NumberColumn("Qtd", min_value=0, default=1.0, format="localized"),
                            "preco_unitario": st.column_config.NumberColumn("Preço unit. (R$)", min_value=0, default=0.0, format="localized"),
                            "total": st.column_config.NumberColumn("Total (R$)", disabled=True, format="localized"),
                        })
    c1, c2 = st.columns([1, 3])
    if c1.button("Salvar itens", type="primary", icon=":material/save:", width="stretch"):
        db.delete_where("pedido_itens", pedido_id=rid)
        rows = [{"pedido_id": rid, "tipo": r.tipo or "material", "codigo_material": r.codigo_material or "", "descricao": r.descricao,
                 "unidade": r.unidade or "un", "quantidade": float(r.quantidade or 0), "preco_unitario": float(r.preco_unitario or 0)}
                for _, r in ed.iterrows() if isinstance(r.descricao, str) and r.descricao.strip()]
        db.insert_many("pedido_itens", rows)
        db.update_row("pedidos_compra", rid, {"valor_total": sum(r["quantidade"] * r["preco_unitario"] for r in rows)})
        st.session_state["_toast"] = "Itens salvos."
        st.rerun()
    c2.markdown(f"<div style='text-align:right;font-size:1.15rem;padding-top:.3rem'>Total: <b>{brl((ed.quantidade.fillna(0) * ed.preco_unitario.fillna(0)).sum())}</b></div>", unsafe_allow_html=True)
