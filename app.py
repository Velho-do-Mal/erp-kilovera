"""Kilovera ERP — aplicação Streamlit.

Executar:  streamlit run app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import auth, db  # noqa: E402
from core.crud import show_toast  # noqa: E402
from core.ui import LOGO_PATH, inject_css, sidebar_user  # noqa: E402

st.set_page_config(page_title="Kilovera ERP", page_icon=LOGO_PATH, layout="wide", initial_sidebar_state="expanded")

db.get_engine()  # cria esquema e usuário admin na primeira execução

if not auth.current_user():
    auth.login_screen()

inject_css()
V = ROOT / "views"


def P(file: str, title: str, icon: str, default: bool = False) -> st.Page:
    return st.Page(str(V / file), title=title, icon=f":material/{icon}:", default=default,
                   url_path=file.removesuffix(".py"))


pages = {
    "Visão geral": [
        P("dashboard.py", "Painel", "space_dashboard", default=True),
    ],
    "Comercial": [
        P("crm.py", "Leads & Pipeline", "filter_alt"),
        P("propostas.py", "Propostas", "request_quote"),
    ],
    "Engenharia": [
        P("projetos.py", "Projetos", "account_tree"),
        P("medicao.py", "Medições", "straighten"),
        P("orcamentos.py", "Orçamentos de Obra", "calculate"),
    ],
    "Financeiro": [
        P("financeiro.py", "Painel Financeiro", "monitoring"),
        P("lancamentos.py", "Lançamentos", "receipt_long"),
        P("fin_config.py", "Contas & Categorias", "account_balance"),
    ],
    "Suprimentos": [
        P("compras.py", "Compras", "shopping_cart"),
        P("estoque.py", "Estoque", "inventory_2"),
        P("servicos.py", "Produtos & Serviços", "category"),
    ],
    "Pessoas": [
        P("rh.py", "Recursos Humanos", "groups"),
    ],
    "Cadastros": [
        P("cadastros.py", "Clientes & Fornecedores", "contacts"),
        P("documentos.py", "Documentos", "folder_open"),
    ],
    "Análises": [
        P("relatorios.py", "Relatórios", "analytics"),
    ],
    "Sistema": [
        P("configuracoes.py", "Configurações", "settings"),
    ],
}

user = auth.current_user()
st.logo(LOGO_PATH, size="large")

nav = st.navigation(pages, position="sidebar", expanded=True)

with st.sidebar:
    st.divider()
    sidebar_user(user)
    if st.button("Sair", icon=":material/logout:", width="stretch", key="logout_btn"):
        auth.logout()

show_toast()
nav.run()
