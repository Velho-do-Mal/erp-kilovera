from core import db
from core.choices import TIPO_SERVICO
from core.crud import F, crud
from core.ui import brl, kpi, kpi_row, page_header

page_header("Produtos & Serviços", "Catálogo padronizado usado em propostas, orçamentos e medições", "category", "Suprimentos")

df = db.query("SELECT * FROM servicos ORDER BY nome")
kpi_row([
    kpi("Itens ativos", str(int(df.ativo.astype(bool).sum()) if len(df) else 0), "category", "blue"),
    kpi("Serviços", str((df.tipo == "servico").sum()), "engineering", "teal"),
    kpi("Produtos", str((df.tipo == "produto").sum()), "inventory_2", "purple"),
    kpi("Preço médio", brl(df.preco_unitario.mean() if len(df) else 0), "sell", "orange"),
])

crud("servicos", [
    F("codigo", "Código", width="small"),
    F("nome", "Nome", required=True, width="large"),
    F("tipo", "Tipo", "select", options=TIPO_SERVICO, default="servico"),
    F("unidade", "Unidade", default="un", width="small"),
    F("preco_unitario", "Preço unitário", "money"),
    F("ativo", "Ativo", "bool", default=True),
    F("descricao", "Descrição", "textarea", list=False),
], "Item", df=df, search=["codigo", "nome", "descricao"], filters=["tipo", "ativo"])
