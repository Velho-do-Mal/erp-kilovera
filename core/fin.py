"""Regras financeiras compartilhadas (saldo, fluxo de caixa, DRE, recorrências)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pandas as pd
from dateutil.relativedelta import relativedelta

from core import db

VAL_REAL = "COALESCE(valor_pago, valor)"
DT_REAL = "COALESCE(data_pagamento, data_competencia)"
DT_PREV = "COALESCE(data_vencimento, data_competencia)"


def saldo_inicial_total() -> float:
    return float(db.scalar("SELECT SUM(saldo_inicial) FROM contas WHERE ativa"))


def saldo_atual(ate: date | None = None) -> float:
    cond, p = "", {}
    if ate:
        cond, p = f" AND {DT_REAL} <= :ate", {"ate": ate}
    ent = db.scalar(f"SELECT SUM({VAL_REAL}) FROM transacoes WHERE status='realizado' AND tipo='entrada'{cond}", p)
    sai = db.scalar(f"SELECT SUM({VAL_REAL}) FROM transacoes WHERE status='realizado' AND tipo='saida'{cond}", p)
    return saldo_inicial_total() + float(ent) - float(sai)


def saldos_por_conta() -> pd.DataFrame:
    df = db.query(f"""
        SELECT c.id, c.nome, c.banco, c.saldo_inicial,
          COALESCE(SUM(CASE WHEN t.tipo='entrada' AND t.status='realizado' THEN COALESCE(t.valor_pago,t.valor) END),0) AS entradas,
          COALESCE(SUM(CASE WHEN t.tipo='saida' AND t.status='realizado' THEN COALESCE(t.valor_pago,t.valor) END),0) AS saidas
        FROM contas c LEFT JOIN transacoes t ON t.conta_id = c.id
        WHERE c.ativa GROUP BY c.id, c.nome, c.banco, c.saldo_inicial ORDER BY c.nome""")
    df["saldo"] = df["saldo_inicial"] + df["entradas"] - df["saidas"]
    return df


def month_range(start: date, months: int) -> list[str]:
    return [(start + relativedelta(months=i)).strftime("%Y-%m") for i in range(months)]


def fluxo_mensal(inicio: date, meses: int) -> pd.DataFrame:
    """Entradas/saídas realizadas e previstas por mês, com saldo acumulado projetado."""
    fim = inicio + relativedelta(months=meses)
    real = db.query(f"""
        SELECT {db.ym(DT_REAL)} AS mes, tipo, SUM({VAL_REAL}) AS v FROM transacoes
        WHERE status='realizado' AND {DT_REAL} >= :i AND {DT_REAL} < :f GROUP BY 1, 2""", {"i": inicio, "f": fim})
    prev = db.query(f"""
        SELECT {db.ym(DT_PREV)} AS mes, tipo, SUM(valor) AS v FROM transacoes
        WHERE status='pendente' AND {DT_PREV} < :f GROUP BY 1, 2""", {"f": fim})
    # pendências vencidas continuam esperadas: entram no mês corrente (não "no passado")
    cur = date.today().strftime("%Y-%m")
    if len(prev):
        prev["mes"] = prev["mes"].where(prev["mes"] >= cur, cur)
        prev = prev.groupby(["mes", "tipo"], as_index=False)["v"].sum()
    meses_l = month_range(inicio, meses)
    out = pd.DataFrame({"mes": meses_l})

    def piv(df, tipo):
        s = df[df["tipo"] == tipo].set_index("mes")["v"] if len(df) else pd.Series(dtype=float)
        return out["mes"].map(s).fillna(0.0).astype(float)

    out["entradas"] = piv(real, "entrada")
    out["saidas"] = piv(real, "saida")
    out["entradas_prev"] = piv(prev, "entrada")
    out["saidas_prev"] = piv(prev, "saida")
    out["resultado"] = out["entradas"] - out["saidas"]
    out["resultado_proj"] = out["resultado"] + out["entradas_prev"] - out["saidas_prev"]
    base = saldo_atual(inicio - timedelta(days=1))
    out["saldo"] = base + out["resultado_proj"].cumsum()
    return out


def proximo(d: date, rec: str) -> date:
    return {
        "semanal": d + timedelta(weeks=1), "quinzenal": d + timedelta(days=15),
        "mensal": d + relativedelta(months=1), "bimestral": d + relativedelta(months=2),
        "trimestral": d + relativedelta(months=3), "semestral": d + relativedelta(months=6),
        "anual": d + relativedelta(years=1),
    }[rec]


def gerar_recorrencias(base_id: int, values: dict, parcelas: int) -> int:
    """Cria (parcelas-1) cópias futuras de um lançamento recorrente."""
    rec = values.get("recorrencia") or ""
    if not rec or parcelas <= 1:
        return 0
    grupo = values.get("recorrencia_grupo") or uuid.uuid4().hex[:12]
    db.update_row("transacoes", base_id, {"recorrencia_grupo": grupo})
    comp = values["data_competencia"]
    venc = values.get("data_vencimento")
    rows = []
    for i in range(1, parcelas):
        comp = proximo(comp, rec)
        venc = proximo(venc, rec) if venc else None
        r = {k: v for k, v in values.items() if k not in ("id", "data_pagamento", "valor_pago", "anexo", "anexo_nome")}
        r.update({"data_competencia": comp, "data_vencimento": venc, "status": "pendente",
                  "recorrencia_grupo": grupo, "descricao": f"{values['descricao']} ({i + 1}/{parcelas})"})
        rows.append(r)
    db.insert_many("transacoes", rows)
    return len(rows)


def dre(inicio: date, fim: date, regime: str = "competencia") -> pd.DataFrame:
    col = "data_competencia" if regime == "competencia" else DT_REAL
    cond = "" if regime == "competencia" else " AND t.status='realizado'"
    return db.query(f"""
        SELECT t.tipo, COALESCE(c.nome, 'Sem categoria') AS categoria, SUM(t.valor) AS valor
        FROM transacoes t LEFT JOIN categorias c ON c.id = t.categoria_id
        WHERE {col} >= :i AND {col} <= :f{cond}
        GROUP BY t.tipo, COALESCE(c.nome, 'Sem categoria') ORDER BY t.tipo, valor DESC""", {"i": inicio, "f": fim})
