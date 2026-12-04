from datetime import date

import pandas as pd
import streamlit as st
from dateutil.relativedelta import relativedelta

from core import db, fin
from core.choices import RECORRENCIA, STATUS_TRANSACAO, TIPO_TRANSACAO
from core.crud import F, crud
from core.ui import MESES_FULL, brl, kpi, kpi_row, page_header

page_header("Lançamentos", "Contas a pagar e a receber, baixas, recorrências e anexos", "receipt_long", "Financeiro")

FIELDS = [
    F("descricao", "Descrição", required=True, full=True, width="large"),
    F("tipo", "Tipo", "select", options=TIPO_TRANSACAO, default="saida"),
    F("status", "Status", "select", options=STATUS_TRANSACAO, default="pendente"),
    F("valor", "Valor", "money", required=True),
    F("valor_pago", "Valor pago", "money", list=False, help="Preencha se o valor efetivamente pago/recebido for diferente"),
    F("data_competencia", "Competência", "date", required=True, default="today"),
    F("data_vencimento", "Vencimento", "date"),
    F("data_pagamento", "Pagamento", "date"),
    F("conta_id", "Conta", "fk", fk="contas", fk_where="ativa"),
    F("categoria_id", "Categoria", "fk", fk="categorias"),
    F("centro_custo_id", "Centro de custo", "fk", fk="centros_custo", list=False),
    F("cliente_id", "Cliente", "fk", fk="clientes"),
    F("fornecedor_id", "Fornecedor", "fk", fk="fornecedores"),
    F("colaborador_id", "Colaborador", "fk", fk="colaboradores", list=False),
    F("projeto_id", "Projeto", "fk", fk="projetos", list=False),
    F("referencia", "Referência / NF", list=False),
    F("recorrencia", "Recorrência", "select", options=RECORRENCIA, default="", list=False),
    F("parcelas", "Nº de repetições", "int", default=1, list=False, help="Usado na criação: gera lançamentos futuros conforme a recorrência"),
    F("observacoes", "Observações", "textarea", list=False),
]


def before_save(v, rid):
    if v["status"] == "realizado" and not v.get("data_pagamento"):
        v["data_pagamento"] = date.today()
    if v["status"] == "pendente":
        v["data_pagamento"] = None
    if v.get("valor") is not None and v["valor"] <= 0:
        raise ValueError("O valor deve ser maior que zero.")
    if not v.get("valor_pago"):
        v["valor_pago"] = None
    return v


def after_save(rid, v, created):
    if created and v.get("recorrencia") and int(v.get("parcelas") or 1) > 1:
        n = fin.gerar_recorrencias(rid, v, int(v["parcelas"]))
        st.session_state["_toast"] = f"Lançamento criado + {n} recorrência(s) geradas."


def baixar(rid, rec):
    def _body():
        st.markdown(f"**{rec['descricao']}** · {brl(rec['valor'])}")
        with st.form("baixa"):
            c1, c2 = st.columns(2)
            d = c1.date_input("Data do pagamento", date.today(), format="DD/MM/YYYY")
            v = c2.number_input("Valor pago", value=float(rec["valor"]), step=0.01, format="%.2f")
            contas = db.options("contas", where="ativa")
            cur = int(rec["conta_id"]) if pd.notna(rec.get("conta_id")) else None
            keys = list(contas.keys())
            conta = st.selectbox("Conta", keys, index=keys.index(cur) if cur in keys else 0, format_func=contas.get) if keys else None
            if st.form_submit_button("Confirmar baixa", type="primary", icon=":material/task_alt:", width="stretch"):
                db.update_row("transacoes", rid, {"status": "realizado", "data_pagamento": d,
                                                  "valor_pago": v if abs(v - float(rec["valor"])) > 0.001 else None, "conta_id": conta})
                st.session_state["_toast"] = "Baixa registrada."
                st.rerun()

    if rec["status"] == "realizado":
        st.toast("Este lançamento já está realizado.", icon=":material/info:")
        return
    st.dialog("Registrar baixa")(_body)()


def duplicar(rid, rec):
    row = db.get_row("transacoes", rid)
    row.pop("id")
    row.update({"status": "pendente", "data_pagamento": None, "valor_pago": None, "descricao": row["descricao"] + " (cópia)",
                "recorrencia_grupo": "", "anexo": None, "anexo_nome": ""})
    db.insert_row("transacoes", row)
    st.session_state["_toast"] = "Lançamento duplicado."
    st.rerun()


# ── período ──
hoje = date.today()
c1, c2, c3 = st.columns([1.3, 1, 2])
modo = c1.segmented_control("Período", ["Mês", "Ano", "Tudo"], default="Mês", key="lan_modo")
if modo == "Mês":
    ref = c2.date_input("Mês de referência", hoje.replace(day=1), format="DD/MM/YYYY", key="lan_ref")
    ini = ref.replace(day=1)
    fim = ini + relativedelta(months=1) - relativedelta(days=1)
    c3.markdown(f"<div style='padding-top:2rem;color:#64748B'>Exibindo <b>{MESES_FULL[ini.month-1]} de {ini.year}</b> (por vencimento)</div>", unsafe_allow_html=True)
elif modo == "Ano":
    ano = c2.number_input("Ano", 2015, 2100, hoje.year, key="lan_ano")
    ini, fim = date(int(ano), 1, 1), date(int(ano), 12, 31)
else:
    ini, fim = date(1900, 1, 1), date(2999, 12, 31)

visao = st.segmented_control("Visão", ["Todos", "A receber", "A pagar", "Vencidos"], default="Todos", key="lan_visao")

df = db.query(f"""SELECT id, descricao, tipo, status, valor, valor_pago, data_competencia, data_vencimento, data_pagamento,
    conta_id, categoria_id, centro_custo_id, cliente_id, fornecedor_id, colaborador_id, projeto_id, referencia,
    recorrencia, observacoes, anexo_nome FROM transacoes
    WHERE {fin.DT_PREV} BETWEEN :i AND :f ORDER BY {fin.DT_PREV} DESC, id DESC""", {"i": ini, "f": fim})

venc = pd.to_datetime(df["data_vencimento"].fillna(df["data_competencia"]))
df["situacao"] = "Pendente"
df.loc[df["status"] == "realizado", "situacao"] = "Realizado"
df.loc[(df["status"] == "pendente") & (venc.dt.date < hoje), "situacao"] = "Vencido"

if visao == "A receber":
    df = df[(df.tipo == "entrada") & (df.status == "pendente")]
elif visao == "A pagar":
    df = df[(df.tipo == "saida") & (df.status == "pendente")]
elif visao == "Vencidos":
    df = df[df.situacao == "Vencido"]

ent = df[(df.tipo == "entrada")]
sai = df[(df.tipo == "saida")]
kpi_row([
    kpi("Entradas no período", brl(ent.valor.sum()), "trending_up", "green", f"{len(ent)} lançamento(s)"),
    kpi("Saídas no período", brl(sai.valor.sum()), "trending_down", "red", f"{len(sai)} lançamento(s)"),
    kpi("Resultado", brl(ent.valor.sum() - sai.valor.sum()), "balance", "blue"),
    kpi("Vencidos", brl(df[df.situacao == "Vencido"].valor.sum()), "warning", "orange", f"{(df.situacao == 'Vencido').sum()} em atraso"),
])

ICON = {"Realizado": "✅ Realizado", "Pendente": "🕒 Pendente", "Vencido": "⛔ Vencido"}
sel = crud(
    "transacoes", FIELDS, "Lançamento", key="lanc", df=df, label_field="descricao",
    search=["descricao", "referencia", "observacoes"], filters=["tipo", "categoria_id", "conta_id"],
    before_save=before_save, after_save=after_save,
    actions=[("Baixar", ":material/task_alt:", baixar), ("Duplicar", ":material/content_copy:", duplicar)],
    extra_cols={"Situação": (df["situacao"].map(ICON), st.column_config.TextColumn("Situação", width="small"))},
)

if sel:
    rid = int(sel["id"])
    with st.expander(":material/attach_file: Anexo do lançamento", expanded=bool(sel.get("anexo_nome"))):
        row = db.get_row("transacoes", rid)
        if row.get("anexo"):
            st.download_button(f"Baixar {row['anexo_nome']}", row["anexo"], file_name=row["anexo_nome"], icon=":material/download:")
        up = st.file_uploader("Enviar/substituir anexo (NF, boleto, comprovante)", key=f"up_tr_{rid}")
        if up and st.button("Salvar anexo", type="primary", icon=":material/upload:"):
            db.update_row("transacoes", rid, {"anexo": up.getvalue(), "anexo_nome": up.name})
            st.session_state["_toast"] = "Anexo salvo."
            st.rerun()
        if row.get("recorrencia_grupo"):
            grp = db.query("SELECT descricao, data_vencimento, valor, status FROM transacoes WHERE recorrencia_grupo=:g ORDER BY data_competencia",
                           {"g": row["recorrencia_grupo"]})
            st.caption(f"Série recorrente · {len(grp)} lançamentos")
            st.dataframe(grp, hide_index=True, width="stretch", column_config={
                "data_vencimento": st.column_config.DateColumn("Vencimento", format="DD/MM/YYYY"),
                "valor": st.column_config.NumberColumn("Valor (R$)", format="localized")})
