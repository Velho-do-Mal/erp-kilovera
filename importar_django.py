"""Importa os dados do ERP Django (db.sqlite3) para o banco do Kilovera ERP Streamlit.

Uso:
    python importar_django.py [origem] [--limpar] [--empresa=ID | --todas]

origem: caminho de um db.sqlite3 ou URL Postgres do Django (ex.: Neon). Sem origem,
usa ../db.sqlite3. O destino é o banco do app (DATABASE_URL / secrets.toml ou SQLite local).
--limpar apaga os dados de negócio do destino antes (usuários são preservados).
--empresa=ID importa só os dados dessa empresa (a base Django é multi-tenant).
Mantém os IDs originais para preservar os relacionamentos.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, insert, text  # noqa: E402

from core import db  # noqa: E402

# destino: (origem, {coluna_destino: coluna_origem})  — colunas homônimas são copiadas automaticamente
MAP: list[tuple[str, str, dict]] = [
    ("clientes", "cadastros_cliente", {}),
    ("fornecedores", "cadastros_fornecedor", {}),
    ("centros_custo", "cadastros_centrosdecusto", {}),
    ("contas", "financeiro_conta", {}),
    ("categorias", "financeiro_categoria", {}),
    ("departamentos", "rh_departamento", {}),
    ("cargos", "rh_cargo", {}),
    ("colaboradores", "rh_colaborador", {}),
    ("ferias", "rh_ferias", {}),
    ("projetos", "projetos_projeto", {}),
    ("projeto_documentos", "projetos_documentocontrole", {}),
    ("leads", "vendas_lead", {}),
    ("propostas", "vendas_proposta", {}),
    ("proposta_itens", "vendas_itemproposta", {}),
    ("servicos", "servicos_produtoservico", {}),
    ("pedidos_compra", "compras_pedidocompra", {}),
    ("pedido_itens", "compras_itempedidocompra", {}),
    ("estoque", "estoque_materialestoque", {}),
    ("transacoes", "financeiro_transacao", {}),
    ("orcamento_financeiro", "financeiro_orcamento", {}),
    ("documentos", "documentos_documento", {}),
    ("obras", "orcamento_obra", {}),
    ("orcamentos", "orcamento_orcamento", {}),
    ("boletins", "medicao_boletimmedicao", {}),
    ("bm_itens", "medicao_itemcontrato", {}),
    ("bm_periodos", "medicao_periodomedicao", {}),
    ("bm_medicoes", "medicao_medicaoitem", {}),
]


def _src_engine(arg: str | None):
    """Origem: caminho de um db.sqlite3 ou URL Postgres (ex.: a base Neon do Django)."""
    from sqlalchemy import create_engine
    if arg and arg.startswith(("postgres://", "postgresql://", "postgresql+")):
        url = arg.replace("postgres://", "postgresql+psycopg2://", 1).replace("postgresql://", "postgresql+psycopg2://", 1)
        return create_engine(url)
    path = Path(arg) if arg else ROOT.parent / "db.sqlite3"
    if not path.exists():
        sys.exit(f"Arquivo não encontrado: {path}")
    return create_engine(f"sqlite:///{path.as_posix()}")


def _to_py(t, row: dict) -> dict:
    from datetime import date, datetime
    from decimal import Decimal
    from sqlalchemy import Date, DateTime
    for k, v in list(row.items()):
        if isinstance(v, Decimal):
            row[k] = float(v)
        elif isinstance(v, str) and isinstance(t.c[k].type, DateTime):
            try:
                row[k] = datetime.fromisoformat(v.replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError:
                row[k] = None
        elif isinstance(v, str) and isinstance(t.c[k].type, Date):
            try:
                row[k] = date.fromisoformat(v[:10])
            except ValueError:
                row[k] = None
        elif isinstance(v, datetime) and v.tzinfo is not None:
            row[k] = v.replace(tzinfo=None)
        elif isinstance(v, datetime) and isinstance(t.c[k].type, Date):
            row[k] = v.date()
    return row


def main() -> None:
    from sqlalchemy import inspect as sa_inspect

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    limpar = "--limpar" in sys.argv
    empresa = next((int(a.split("=", 1)[1]) for a in sys.argv[1:] if a.startswith("--empresa=")), None)
    src = _src_engine(args[0] if args else None)
    existing = set(sa_inspect(src).get_table_names())

    with src.connect() as s:
        if "saas_empresa" in existing:
            emps = s.execute(text("SELECT id, nome FROM saas_empresa ORDER BY id")).all()
            if len(emps) > 1 and empresa is None and "--todas" not in sys.argv:
                print("A origem tem várias empresas. Rode novamente com --empresa=<id> (ou --todas):")
                for e in emps:
                    print(f"   {e[0]:>4}  {e[1]}")
                sys.exit(1)

        eng = db.get_engine()
        imported: dict[str, set] = {}
        with eng.begin() as c:
            if limpar:
                for t in reversed(db.metadata.sorted_tables):
                    if t.name not in ("usuarios", "auditoria"):
                        c.execute(delete(t))
            for dest, origem, ren in MAP:
                if origem not in existing:
                    continue
                t = db.TABLES[dest]
                src_cols = {col["name"] for col in sa_inspect(src).get_columns(origem)}
                sql = f'SELECT * FROM "{origem}"'
                if empresa is not None and "empresa_id" in src_cols:
                    # registros sem empresa (filhos) passam; a checagem de integridade descarta os de outros tenants
                    sql += f" WHERE empresa_id = {int(empresa)} OR empresa_id IS NULL"
                batch_ids = set()
                raw = [dict(r) for r in s.execute(text(sql)).mappings()]
                batch_ids = {r["id"] for r in raw if "id" in r}
                rows = []
                for r in raw:
                    out = {col.name: r[ren.get(col.name, col.name)] for col in t.c if ren.get(col.name, col.name) in src_cols}
                    if dest == "projetos" and isinstance(out.get("dados"), (dict, list)):
                        out["dados"] = json.dumps(out["dados"], ensure_ascii=False, default=str)
                    if dest == "documentos":
                        out["arquivo"] = None  # arquivos do Django ficam no storage (media/S3)
                    if dest == "transacoes":
                        out["anexo"] = None
                        out["anexo_nome"] = r.get("anexo_nome") or ""
                    out = _to_py(t, out)
                    # integridade: referências a registros não importados viram NULL (ou a linha é descartada)
                    ok = True
                    for col in t.c:
                        for fk in col.foreign_keys:
                            ref = fk.column.table.name
                            v = out.get(col.name)
                            if v is None:
                                continue
                            valid = imported.get(ref, set()) | (batch_ids if ref == dest else set())
                            if v not in valid:
                                if col.nullable:
                                    out[col.name] = None
                                else:
                                    ok = False
                    if ok:
                        rows.append(db._clean(t, out) | ({"id": out["id"]} if "id" in out else {}))
                imported[dest] = {r["id"] for r in rows if "id" in r}
                if not rows:
                    continue
                ids = list(imported[dest])
                if ids:
                    c.execute(delete(t).where(t.c.id.in_(ids)))
                if dest in ("categorias", "documentos"):  # auto-referência: insere sem o pai e atualiza depois
                    selfcol = "pai_id" if dest == "categorias" else "documento_original_id"
                    pais = {r["id"]: r.get(selfcol) for r in rows}
                    c.execute(insert(t), [{**r, selfcol: None} for r in rows])
                    for rid, pai in pais.items():
                        if pai is not None:
                            c.execute(t.update().where(t.c.id == rid).values({selfcol: pai}))
                else:
                    c.execute(insert(t), rows)
                print(f"  {dest:<22} <- {origem:<32} {len(rows):>5} registro(s)")

            # orçamentos: itens material/serviço do Django -> orcamento_itens
            for origem, tipo, fk in (("orcamento_itemmaterial", "material", "produto_id"), ("orcamento_itemservico", "servico", "servico_id")):
                if origem not in existing:
                    continue
                for r in s.execute(text(f'SELECT * FROM "{origem}"')).mappings():
                    if r["orcamento_id"] not in imported.get("orcamentos", set()):
                        continue
                    nome = s.execute(text("SELECT nome, unidade FROM servicos_produtoservico WHERE id=:i"), {"i": r[fk]}).first()
                    c.execute(insert(db.orcamento_itens).values(
                        orcamento_id=r["orcamento_id"], tipo=tipo,
                        servico_id=r[fk] if r[fk] in imported.get("servicos", set()) else None,
                        descricao=nome[0] if nome else "", unidade=nome[1] if nome else "un",
                        quantidade=float(r["quantidade"]), valor_unitario=float(r["valor_unitario"])))

            if eng.dialect.name == "postgresql":  # realinha sequences após inserir IDs explícitos
                for t in db.metadata.sorted_tables:
                    c.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}','id'), COALESCE((SELECT MAX(id) FROM {t.name}),1))"))
    print("Importação concluída.")


if __name__ == "__main__":
    main()
