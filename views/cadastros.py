import streamlit as st

from core import db
from core.choices import UF
from core.crud import F, crud
from core.ui import brl, kpi, kpi_row, page_header

page_header("Clientes & Fornecedores", "Base cadastral única usada por todos os módulos", "contacts", "Cadastros")

n_cli = db.scalar("SELECT COUNT(*) FROM clientes WHERE ativo")
n_for = db.scalar("SELECT COUNT(*) FROM fornecedores WHERE ativo")
n_cc = db.scalar("SELECT COUNT(*) FROM centros_custo WHERE ativo")
receita_cli = db.scalar("SELECT SUM(valor) FROM transacoes WHERE tipo='entrada' AND status='realizado' AND cliente_id IS NOT NULL")
kpi_row([
    kpi("Clientes ativos", str(n_cli), "handshake", "blue"),
    kpi("Fornecedores ativos", str(n_for), "local_shipping", "teal"),
    kpi("Centros de custo", str(n_cc), "hub", "purple"),
    kpi("Receita de clientes", brl(receita_cli), "payments", "green", "lançamentos realizados"),
])

PESSOA = [
    F("nome", "Nome / Razão social", required=True, full=True, width="large"),
    F("documento", "CPF / CNPJ"),
    F("email", "E-mail", "email"),
    F("telefone", "Telefone"),
    F("cidade", "Cidade"),
    F("estado", "UF", "select", options=UF, default=""),
    F("ativo", "Ativo", "bool", default=True),
    F("observacoes", "Observações", "textarea", list=False),
]

t1, t2, t3 = st.tabs([":material/handshake: Clientes", ":material/local_shipping: Fornecedores", ":material/hub: Centros de custo"])
with t1:
    sel = crud("clientes", PESSOA, "Cliente", search=["nome", "documento", "email", "cidade"], filters=["ativo"], order="nome")
    if sel:
        cid = int(sel["id"])
        c1, c2, c3 = st.columns(3)
        c1.metric("Recebido", brl(db.scalar("SELECT SUM(valor) FROM transacoes WHERE cliente_id=:i AND tipo='entrada' AND status='realizado'", {"i": cid})), border=True)
        c2.metric("A receber", brl(db.scalar("SELECT SUM(valor) FROM transacoes WHERE cliente_id=:i AND tipo='entrada' AND status='pendente'", {"i": cid})), border=True)
        c3.metric("Propostas", db.scalar("SELECT COUNT(*) FROM propostas WHERE cliente_id=:i", {"i": cid}), border=True)
with t2:
    sel = crud("fornecedores", PESSOA, "Fornecedor", search=["nome", "documento", "email", "cidade"], filters=["ativo"], order="nome")
    if sel:
        fid = int(sel["id"])
        c1, c2, c3 = st.columns(3)
        c1.metric("Pago", brl(db.scalar("SELECT SUM(valor) FROM transacoes WHERE fornecedor_id=:i AND tipo='saida' AND status='realizado'", {"i": fid})), border=True)
        c2.metric("A pagar", brl(db.scalar("SELECT SUM(valor) FROM transacoes WHERE fornecedor_id=:i AND tipo='saida' AND status='pendente'", {"i": fid})), border=True)
        c3.metric("Pedidos de compra", db.scalar("SELECT COUNT(*) FROM pedidos_compra WHERE fornecedor_id=:i", {"i": fid}), border=True)
with t3:
    crud("centros_custo", [
        F("nome", "Nome", required=True, full=True),
        F("ativo", "Ativo", "bool", default=True),
        F("observacoes", "Observações", "textarea"),
    ], "Centro de custo", filters=["ativo"], order="nome")
