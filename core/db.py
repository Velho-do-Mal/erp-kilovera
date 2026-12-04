"""Camada de dados do Kilovera ERP (Streamlit).

SQLAlchemy Core com esquema portátil: roda em SQLite (padrão, arquivo local)
ou Postgres (Railway/Neon) definindo a variável de ambiente DATABASE_URL.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, LargeBinary,
    MetaData, String, Table, Text, create_engine, delete, insert, select, text,
    update,
)
from sqlalchemy.engine import Engine

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

metadata = MetaData()


def _money(name: str, **kw) -> Column:
    return Column(name, Float, default=0, **kw)


def _ts() -> Column:
    return Column("criado_em", DateTime, default=datetime.now)


# ── Acesso ──────────────────────────────────────────────────────────────────
usuarios = Table(
    "usuarios", metadata,
    Column("id", Integer, primary_key=True),
    Column("username", String(80), unique=True, nullable=False),
    Column("nome", String(150), default=""),
    Column("email", String(200), default=""),
    Column("senha_hash", String(300), nullable=False),
    Column("admin", Boolean, default=False),
    Column("ativo", Boolean, default=True),
    Column("ultimo_login", DateTime),
    _ts(),
)

# ── Cadastros ───────────────────────────────────────────────────────────────
clientes = Table(
    "clientes", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("documento", String(30), default=""),
    Column("email", String(200), default=""),
    Column("telefone", String(30), default=""),
    Column("cidade", String(100), default=""),
    Column("estado", String(2), default=""),
    Column("observacoes", Text, default=""),
    Column("ativo", Boolean, default=True),
    _ts(),
)

fornecedores = Table(
    "fornecedores", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("documento", String(30), default=""),
    Column("email", String(200), default=""),
    Column("telefone", String(30), default=""),
    Column("cidade", String(100), default=""),
    Column("estado", String(2), default=""),
    Column("observacoes", Text, default=""),
    Column("ativo", Boolean, default=True),
    _ts(),
)

centros_custo = Table(
    "centros_custo", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("observacoes", Text, default=""),
    Column("ativo", Boolean, default=True),
)

# ── Financeiro ──────────────────────────────────────────────────────────────
contas = Table(
    "contas", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("banco", String(100), default=""),
    _money("saldo_inicial"),
    Column("ativa", Boolean, default=True),
    Column("observacoes", Text, default=""),
)

categorias = Table(
    "categorias", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("tipo", String(10), default="ambos"),
    Column("pai_id", Integer, ForeignKey("categorias.id", ondelete="SET NULL")),
    Column("observacoes", Text, default=""),
)

transacoes = Table(
    "transacoes", metadata,
    Column("id", Integer, primary_key=True),
    Column("descricao", String(300), nullable=False),
    Column("tipo", String(10), nullable=False),
    _money("valor"),
    Column("valor_pago", Float),
    Column("data_competencia", Date, nullable=False),
    Column("data_vencimento", Date),
    Column("data_pagamento", Date),
    Column("status", String(10), default="pendente"),
    Column("conta_id", Integer, ForeignKey("contas.id", ondelete="SET NULL")),
    Column("categoria_id", Integer, ForeignKey("categorias.id", ondelete="SET NULL")),
    Column("cliente_id", Integer, ForeignKey("clientes.id", ondelete="SET NULL")),
    Column("fornecedor_id", Integer, ForeignKey("fornecedores.id", ondelete="SET NULL")),
    Column("colaborador_id", Integer, ForeignKey("colaboradores.id", ondelete="SET NULL")),
    Column("centro_custo_id", Integer, ForeignKey("centros_custo.id", ondelete="SET NULL")),
    Column("projeto_id", Integer, ForeignKey("projetos.id", ondelete="SET NULL")),
    Column("referencia", String(100), default=""),
    Column("observacoes", Text, default=""),
    Column("recorrencia", String(15), default=""),
    Column("recorrencia_grupo", String(50), default=""),
    Column("anexo_nome", String(300), default=""),
    Column("anexo", LargeBinary),
    _ts(),
)

orcamento_fin = Table(
    "orcamento_financeiro", metadata,
    Column("id", Integer, primary_key=True),
    Column("categoria_id", Integer, ForeignKey("categorias.id", ondelete="CASCADE")),
    Column("ano", Integer, nullable=False),
    Column("mes", Integer, nullable=False),
    _money("valor"),
)

# ── RH ──────────────────────────────────────────────────────────────────────
departamentos = Table(
    "departamentos", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(100), nullable=False),
    Column("descricao", Text, default=""),
    Column("ativo", Boolean, default=True),
    _ts(),
)

cargos = Table(
    "cargos", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(100), nullable=False),
    Column("departamento_id", Integer, ForeignKey("departamentos.id", ondelete="SET NULL")),
    _money("salario_base"),
    Column("descricao", Text, default=""),
    Column("ativo", Boolean, default=True),
    _ts(),
)

colaboradores = Table(
    "colaboradores", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("cpf", String(14), default=""),
    Column("rg", String(20), default=""),
    Column("data_nascimento", Date),
    Column("sexo", String(1), default=""),
    Column("estado_civil", String(20), default=""),
    Column("email", String(200), default=""),
    Column("telefone", String(20), default=""),
    Column("endereco", String(300), default=""),
    Column("cep", String(9), default=""),
    Column("cidade", String(100), default=""),
    Column("estado", String(2), default=""),
    Column("matricula", String(30), default=""),
    Column("cargo_id", Integer, ForeignKey("cargos.id", ondelete="SET NULL")),
    Column("departamento_id", Integer, ForeignKey("departamentos.id", ondelete="SET NULL")),
    Column("regime", String(20), default="clt"),
    Column("data_admissao", Date),
    Column("data_demissao", Date),
    _money("salario"),
    Column("status", String(20), default="ativo"),
    Column("banco", String(100), default=""),
    Column("agencia", String(20), default=""),
    Column("conta", String(30), default=""),
    Column("pix", String(100), default=""),
    Column("observacoes", Text, default=""),
    _ts(),
)

ferias = Table(
    "ferias", metadata,
    Column("id", Integer, primary_key=True),
    Column("colaborador_id", Integer, ForeignKey("colaboradores.id", ondelete="CASCADE"), nullable=False),
    Column("data_inicio", Date, nullable=False),
    Column("data_fim", Date, nullable=False),
    Column("dias", Integer, default=30),
    Column("status", String(20), default="agendada"),
    Column("observacoes", Text, default=""),
    _ts(),
)

# ── Projetos ────────────────────────────────────────────────────────────────
projetos = Table(
    "projetos", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(300), nullable=False),
    Column("codigo", String(60), default=""),
    Column("cliente_id", Integer, ForeignKey("clientes.id", ondelete="SET NULL")),
    Column("status", String(30), default="rascunho"),
    Column("data_inicio", Date),
    Column("data_conclusao", Date),
    Column("gerente", String(200), default=""),
    Column("patrocinador", String(200), default=""),
    _money("orcamento"),
    Column("dados", Text, default="{}"),
    _ts(),
    Column("atualizado_em", DateTime, default=datetime.now, onupdate=datetime.now),
)

projeto_documentos = Table(
    "projeto_documentos", metadata,
    Column("id", Integer, primary_key=True),
    Column("projeto_id", Integer, ForeignKey("projetos.id", ondelete="CASCADE"), nullable=False),
    Column("servico_nome", String(200), default=""),
    Column("doc_nome", String(300), default=""),
    Column("doc_numero", String(100), default=""),
    Column("revisao", String(20), default="R0A"),
    Column("responsavel_bk", String(200), default=""),
    Column("data_inicio", Date),
    Column("data_conclusao", Date),
    Column("status", String(20), default="nao_iniciado"),
    Column("percentual_concluido", Integer, default=0),
    Column("observacao", Text, default=""),
    _ts(),
)

# ── Vendas / CRM ────────────────────────────────────────────────────────────
leads = Table(
    "leads", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(200), nullable=False),
    Column("empresa_nome", String(200), default=""),
    Column("contato", String(200), default=""),
    Column("email", String(200), default=""),
    Column("estagio", String(20), default="prospeccao"),
    Column("temperatura", String(10), default="medio"),
    _money("valor_estimado"),
    Column("categoria", String(20), default=""),
    Column("servicos_interesse", Text, default=""),
    Column("observacoes", Text, default=""),
    _ts(),
)

propostas = Table(
    "propostas", metadata,
    Column("id", Integer, primary_key=True),
    Column("codigo", String(100), nullable=False),
    Column("titulo", String(300), nullable=False),
    Column("cliente_id", Integer, ForeignKey("clientes.id", ondelete="SET NULL")),
    Column("lead_id", Integer, ForeignKey("leads.id", ondelete="SET NULL")),
    Column("projeto_nome", String(200), default=""),
    Column("data_emissao", Date, nullable=False),
    Column("data_validade", Date),
    Column("status", String(15), default="rascunho"),
    _money("valor_total"),
    Column("condicoes_pagamento", String(200), default=""),
    Column("prazo_execucao", String(100), default=""),
    Column("observacoes", Text, default=""),
    Column("notas_tecnicas", Text, default=""),
    _ts(),
)

proposta_itens = Table(
    "proposta_itens", metadata,
    Column("id", Integer, primary_key=True),
    Column("proposta_id", Integer, ForeignKey("propostas.id", ondelete="CASCADE"), nullable=False),
    Column("descricao", String(300), nullable=False),
    Column("unidade", String(20), default="un"),
    Column("quantidade", Float, default=1),
    _money("preco_unitario"),
    Column("ordem", Integer, default=0),
)

# ── Suprimentos ─────────────────────────────────────────────────────────────
servicos = Table(
    "servicos", metadata,
    Column("id", Integer, primary_key=True),
    Column("codigo", String(100), default=""),
    Column("tipo", String(10), default="servico"),
    Column("nome", String(300), nullable=False),
    Column("descricao", Text, default=""),
    Column("unidade", String(30), default="un"),
    _money("preco_unitario"),
    Column("ativo", Boolean, default=True),
    _ts(),
)

pedidos_compra = Table(
    "pedidos_compra", metadata,
    Column("id", Integer, primary_key=True),
    Column("codigo", String(100), nullable=False),
    Column("fornecedor_id", Integer, ForeignKey("fornecedores.id", ondelete="SET NULL")),
    Column("centro_custo_id", Integer, ForeignKey("centros_custo.id", ondelete="SET NULL")),
    Column("projeto_nome", String(200), default=""),
    Column("data_pedido", Date, nullable=False),
    Column("data_entrega_prevista", Date),
    Column("data_entrega_real", Date),
    _money("valor_total"),
    Column("status", String(15), default="aberta"),
    Column("observacoes", Text, default=""),
    _ts(),
)

pedido_itens = Table(
    "pedido_itens", metadata,
    Column("id", Integer, primary_key=True),
    Column("pedido_id", Integer, ForeignKey("pedidos_compra.id", ondelete="CASCADE"), nullable=False),
    Column("tipo", String(15), default="material"),
    Column("descricao", String(300), nullable=False),
    Column("codigo_material", String(100), default=""),
    Column("unidade", String(20), default="un"),
    Column("quantidade", Float, default=1),
    _money("preco_unitario"),
)

estoque = Table(
    "estoque", metadata,
    Column("id", Integer, primary_key=True),
    Column("codigo", String(100), default=""),
    Column("tipo", String(15), default="material"),
    Column("descricao", String(300), nullable=False),
    Column("unidade", String(20), default="un"),
    Column("fornecedor_id", Integer, ForeignKey("fornecedores.id", ondelete="SET NULL")),
    Column("centro_custo_id", Integer, ForeignKey("centros_custo.id", ondelete="SET NULL")),
    Column("projeto_nome", String(200), default=""),
    Column("qtd_comprada", Float, default=0),
    Column("qtd_utilizada", Float, default=0),
    Column("estoque_minimo", Float, default=0),
    _money("preco_unitario"),
    Column("data_compra", Date),
    Column("data_validade", Date),
    Column("pedido_origem_id", Integer, ForeignKey("pedidos_compra.id", ondelete="SET NULL")),
    Column("observacoes", Text, default=""),
    _ts(),
)

# ── Documentos ──────────────────────────────────────────────────────────────
documentos = Table(
    "documentos", metadata,
    Column("id", Integer, primary_key=True),
    Column("titulo", String(300), nullable=False),
    Column("tipo", String(20), default="outro"),
    Column("tags", String(300), default=""),
    Column("observacoes", Text, default=""),
    Column("cliente_id", Integer, ForeignKey("clientes.id", ondelete="SET NULL")),
    Column("fornecedor_id", Integer, ForeignKey("fornecedores.id", ondelete="SET NULL")),
    Column("projeto_nome", String(200), default=""),
    Column("arquivo_nome", String(300), default=""),
    Column("arquivo_tipo", String(100), default=""),
    Column("arquivo", LargeBinary),
    Column("data_validade", Date),
    Column("enviado_por", String(150), default=""),
    Column("documento_original_id", Integer, ForeignKey("documentos.id", ondelete="CASCADE")),
    Column("versao", Integer, default=1),
    Column("vigente", Boolean, default=True),
    _ts(),
)

# ── Orçamentos de obra ──────────────────────────────────────────────────────
obras = Table(
    "obras", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(300), nullable=False),
    Column("cliente_id", Integer, ForeignKey("clientes.id", ondelete="SET NULL")),
    Column("projeto_id", Integer, ForeignKey("projetos.id", ondelete="SET NULL")),
    _ts(),
)

orcamentos = Table(
    "orcamentos", metadata,
    Column("id", Integer, primary_key=True),
    Column("obra_id", Integer, ForeignKey("obras.id", ondelete="CASCADE"), nullable=False),
    Column("nome", String(200), default="Orçamento"),
    Column("bdi", Float, default=0),
    _ts(),
)

orcamento_itens = Table(
    "orcamento_itens", metadata,
    Column("id", Integer, primary_key=True),
    Column("orcamento_id", Integer, ForeignKey("orcamentos.id", ondelete="CASCADE"), nullable=False),
    Column("tipo", String(10), default="servico"),  # material | servico
    Column("servico_id", Integer, ForeignKey("servicos.id", ondelete="SET NULL")),
    Column("descricao", String(300), default=""),
    Column("unidade", String(30), default="un"),
    Column("quantidade", Float, default=1),
    _money("valor_unitario"),
)

# ── Medição ─────────────────────────────────────────────────────────────────
boletins = Table(
    "boletins", metadata,
    Column("id", Integer, primary_key=True),
    Column("nome", String(300), nullable=False),
    Column("cliente_id", Integer, ForeignKey("clientes.id", ondelete="SET NULL")),
    Column("projeto_id", Integer, ForeignKey("projetos.id", ondelete="SET NULL")),
    Column("contrato", String(200), default=""),
    Column("codigo_obra", String(100), default=""),
    _ts(),
)

bm_itens = Table(
    "bm_itens", metadata,
    Column("id", Integer, primary_key=True),
    Column("boletim_id", Integer, ForeignKey("boletins.id", ondelete="CASCADE"), nullable=False),
    Column("codigo", String(100), default=""),
    Column("descricao", String(500), nullable=False),
    Column("unidade", String(30), default="un"),
    Column("quantidade_total", Float, default=1),
    _money("preco_unitario"),
    Column("ordem", Integer, default=0),
)

bm_periodos = Table(
    "bm_periodos", metadata,
    Column("id", Integer, primary_key=True),
    Column("boletim_id", Integer, ForeignKey("boletins.id", ondelete="CASCADE"), nullable=False),
    Column("numero", Integer, nullable=False),
    Column("data_inicio", Date, nullable=False),
    Column("data_fim", Date, nullable=False),
    _ts(),
)

bm_medicoes = Table(
    "bm_medicoes", metadata,
    Column("id", Integer, primary_key=True),
    Column("periodo_id", Integer, ForeignKey("bm_periodos.id", ondelete="CASCADE"), nullable=False),
    Column("item_id", Integer, ForeignKey("bm_itens.id", ondelete="CASCADE"), nullable=False),
    Column("quantidade_medida", Float, default=0),
)

# ── Auditoria ───────────────────────────────────────────────────────────────
auditoria = Table(
    "auditoria", metadata,
    Column("id", Integer, primary_key=True),
    Column("usuario", String(80), default=""),
    Column("acao", String(20), default=""),
    Column("tabela", String(60), default=""),
    Column("registro_id", Integer),
    Column("resumo", String(400), default=""),
    _ts(),
)

TABLES: dict[str, Table] = {t.name: t for t in metadata.sorted_tables}


# ── Engine ──────────────────────────────────────────────────────────────────
def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        try:
            url = str(st.secrets.get("DATABASE_URL", "")).strip()
        except Exception:
            url = ""
    if url:
        if url.startswith("postgres://"):
            url = "postgresql+psycopg2://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg2://" + url[len("postgresql://"):]
        return url
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(DATA_DIR / 'kilovera.db').as_posix()}"


@st.cache_resource(show_spinner=False)
def get_engine() -> Engine:
    url = _database_url()
    if url.startswith("sqlite"):
        eng = create_engine(url, connect_args={"check_same_thread": False})

        from sqlalchemy import event

        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _):  # pragma: no cover
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
    else:
        eng = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)
    metadata.create_all(eng)
    _seed(eng)
    return eng


def _seed(eng: Engine) -> None:
    from core.auth import hash_password

    with eng.begin() as c:
        if not c.execute(select(usuarios.c.id).where(usuarios.c.username == "admin")).first():
            c.execute(insert(usuarios).values(
                username="admin", nome="Administrador", senha_hash=hash_password("velhodomal1976"),
                admin=True, ativo=True,
            ))
        if not c.execute(select(contas.c.id).limit(1)).first():
            c.execute(insert(contas).values(nome="Caixa Principal", banco="", saldo_inicial=0, ativa=True))
        if not c.execute(select(categorias.c.id).limit(1)).first():
            base = [
                ("Receita de Serviços", "entrada"), ("Receita de Produtos", "entrada"),
                ("Outras Receitas", "entrada"), ("Salários e Encargos", "saida"),
                ("Impostos e Taxas", "saida"), ("Fornecedores", "saida"),
                ("Aluguel e Infraestrutura", "saida"), ("Software e TI", "saida"),
                ("Viagens e Deslocamentos", "saida"), ("Despesas Administrativas", "saida"),
            ]
            c.execute(insert(categorias), [{"nome": n, "tipo": t} for n, t in base])


# ── Helpers de consulta ─────────────────────────────────────────────────────
DATE_HINTS = ("data_", "_em", "prazo")


def _coerce_dates(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        if col.startswith("data_") or col in ("criado_em", "atualizado_em", "ultimo_login"):
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def query(sql: str, params: dict | None = None) -> pd.DataFrame:
    with get_engine().connect() as c:
        df = pd.read_sql(text(sql), c, params=params or {})
    return _coerce_dates(df)


def scalar(sql: str, params: dict | None = None, default: Any = 0) -> Any:
    with get_engine().connect() as c:
        v = c.execute(text(sql), params or {}).scalar()
    return default if v is None else v


def execute(sql: str, params: dict | None = None) -> None:
    with get_engine().begin() as c:
        c.execute(text(sql), params or {})


def _clean(table: Table, values: dict) -> dict:
    out = {}
    for k, v in values.items():
        if k not in table.c or k == "id":
            continue
        if isinstance(v, float) and pd.isna(v):
            v = None
        elif v is pd.NaT:
            v = None
        elif isinstance(v, pd.Timestamp):
            v = v.date() if isinstance(table.c[k].type, Date) else v.to_pydatetime()
        elif isinstance(v, datetime) and isinstance(table.c[k].type, Date):
            v = v.date()
        out[k] = v
    return out


def _audit(c, acao: str, table: str, rid: int | None, resumo: str = "") -> None:
    user = st.session_state.get("user", {}).get("username", "sistema") if hasattr(st, "session_state") else "sistema"
    c.execute(insert(auditoria).values(usuario=user, acao=acao, tabela=table, registro_id=rid, resumo=resumo[:400]))


def insert_row(table_name: str, values: dict) -> int:
    t = TABLES[table_name]
    with get_engine().begin() as c:
        res = c.execute(insert(t).values(**_clean(t, values)))
        rid = int(res.inserted_primary_key[0])
        _audit(c, "criar", table_name, rid, str(values.get("nome") or values.get("descricao") or values.get("titulo") or ""))
    return rid


def insert_many(table_name: str, rows: list[dict]) -> None:
    if not rows:
        return
    t = TABLES[table_name]
    with get_engine().begin() as c:
        c.execute(insert(t), [_clean(t, r) for r in rows])


def update_row(table_name: str, row_id: int, values: dict) -> None:
    t = TABLES[table_name]
    with get_engine().begin() as c:
        c.execute(update(t).where(t.c.id == int(row_id)).values(**_clean(t, values)))
        _audit(c, "editar", table_name, int(row_id))


def delete_row(table_name: str, row_id: int) -> None:
    t = TABLES[table_name]
    with get_engine().begin() as c:
        c.execute(delete(t).where(t.c.id == int(row_id)))
        _audit(c, "excluir", table_name, int(row_id))


def delete_where(table_name: str, **where) -> None:
    t = TABLES[table_name]
    cond = [t.c[k] == v for k, v in where.items()]
    with get_engine().begin() as c:
        c.execute(delete(t).where(*cond))


def get_row(table_name: str, row_id: int) -> dict | None:
    t = TABLES[table_name]
    with get_engine().connect() as c:
        r = c.execute(select(t).where(t.c.id == int(row_id))).mappings().first()
    return dict(r) if r else None


def options(table_name: str, label: str = "nome", where: str = "", order: str | None = None) -> dict[int, str]:
    """{id: rótulo} para selects de chave estrangeira."""
    sql = f"SELECT id, {label} AS rotulo FROM {table_name}"
    if where:
        sql += f" WHERE {where}"
    sql += f" ORDER BY {order or label}"
    with get_engine().connect() as c:
        rows = c.execute(text(sql)).all()
    return {int(r[0]): str(r[1]) for r in rows}


def is_sqlite() -> bool:
    return get_engine().dialect.name == "sqlite"


def ym(col: str) -> str:
    """Expressão SQL 'YYYY-MM' portátil."""
    if is_sqlite():
        return f"strftime('%Y-%m', {col})"
    return f"to_char({col}, 'YYYY-MM')"


def today() -> date:
    return date.today()
