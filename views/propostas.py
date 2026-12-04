import io
import json
from datetime import date

import pandas as pd
import streamlit as st
from dateutil.relativedelta import relativedelta

from core import db
from core.choices import STATUS_PROPOSTA
from core.crud import F, crud
from core.ui import typed, brl, brl_short, dt, kpi, kpi_row, page_header, pct, section

page_header("Propostas", "Propostas técnico-comerciais, itens, aprovação e integração", "request_quote", "Comercial")


def proximo_codigo() -> str:
    ano = date.today().year
    n = db.scalar("SELECT COUNT(*) FROM propostas WHERE codigo LIKE :p", {"p": f"PROP-{ano}-%"}) + 1
    return f"PROP-{ano}-{n:03d}"


FIELDS = [
    F("codigo", "Código", help="Deixe em branco para gerar automaticamente (PROP-AAAA-NNN)", width="small"),
    F("titulo", "Título", required=True, width="large"),
    F("cliente_id", "Cliente", "fk", fk="clientes", fk_where="ativo"),
    F("lead_id", "Lead (se ainda não é cliente)", "fk", fk="leads", list=False),
    F("projeto_nome", "Projeto / obra", list=False),
    F("status", "Status", "select", options=STATUS_PROPOSTA, default="rascunho"),
    F("data_emissao", "Emissão", "date", required=True, default="today"),
    F("data_validade", "Validade", "date"),
    F("valor_total", "Valor total", "money", help="Calculado automaticamente a partir dos itens, se houver"),
    F("condicoes_pagamento", "Condições de pagamento", list=False),
    F("prazo_execucao", "Prazo de execução", list=False),
    F("observacoes", "Observações / escopo", "textarea", list=False),
    F("notas_tecnicas", "Notas técnicas", "textarea", list=False),
]


def before_save(v, rid):
    if not v.get("codigo"):
        v["codigo"] = proximo_codigo()
    if not v.get("data_validade") and v.get("data_emissao"):
        v["data_validade"] = v["data_emissao"] + relativedelta(days=30)
    if rid:
        tot = db.scalar("SELECT SUM(quantidade*preco_unitario) FROM proposta_itens WHERE proposta_id=:i", {"i": rid})
        if tot:
            v["valor_total"] = float(tot)
    return v


def after_save(rid, v, created):
    if v.get("status") == "aprovada":
        p = db.get_row("propostas", rid)
        if not p["cliente_id"] and p["lead_id"]:
            lead = db.get_row("leads", p["lead_id"])
            nome = lead["empresa_nome"] or lead["nome"]
            ex = db.query("SELECT id FROM clientes WHERE LOWER(nome)=LOWER(:n)", {"n": nome})
            cid = int(ex.id.iloc[0]) if len(ex) else db.insert_row("clientes", {"nome": nome, "email": lead["email"], "telefone": lead["contato"], "ativo": True})
            db.update_row("propostas", rid, {"cliente_id": cid})
            db.update_row("leads", lead["id"], {"estagio": "fechamento"})
        st.session_state["_toast"] = "Proposta aprovada! Use as ações para gerar o recebível ou o projeto."


def gerar_recebivel(rid, rec):
    def _body():
        p = db.get_row("propostas", rid)
        st.markdown(f"**{p['codigo']} — {p['titulo']}** · {brl(p['valor_total'])}")
        with st.form("rcv"):
            c1, c2, c3 = st.columns(3)
            parcelas = c1.number_input("Parcelas", 1, 60, 1)
            primeiro = c2.date_input("1º vencimento", date.today() + relativedelta(days=30), format="DD/MM/YYYY")
            cats = db.options("categorias", where="tipo IN ('entrada','ambos')")
            cat = c3.selectbox("Categoria", [None] + list(cats), format_func=lambda k: "—" if k is None else cats[k])
            if st.form_submit_button("Gerar lançamentos", type="primary", width="stretch"):
                val = round(float(p["valor_total"]) / parcelas, 2)
                rows = []
                for i in range(int(parcelas)):
                    d = primeiro + relativedelta(months=i)
                    v = val if i < parcelas - 1 else round(float(p["valor_total"]) - val * (parcelas - 1), 2)
                    rows.append({"descricao": f"{p['codigo']} {p['titulo']} ({i + 1}/{int(parcelas)})", "tipo": "entrada",
                                 "valor": v, "data_competencia": d, "data_vencimento": d, "status": "pendente",
                                 "cliente_id": p["cliente_id"], "categoria_id": cat, "referencia": p["codigo"]})
                db.insert_many("transacoes", rows)
                st.session_state["_toast"] = f"{len(rows)} lançamento(s) a receber gerado(s) no Financeiro."
                st.rerun()

    if rec["status"] != "aprovada":
        st.toast("Aprove a proposta antes de gerar o recebível.", icon=":material/info:")
        return
    st.dialog("Gerar contas a receber")(_body)()


def criar_projeto(rid, rec):
    p = db.get_row("propostas", rid)
    if p["status"] != "aprovada":
        st.toast("Aprove a proposta antes de criar o projeto.", icon=":material/info:")
        return
    nome = p["projeto_nome"] or p["titulo"]
    dados = {"tap": {"nome": nome, "objetivo": p["observacoes"] or "", "escopo": p["notas_tecnicas"] or ""},
             "eapTasks": [], "risks": [], "kpis": [], "actionPlan": [], "finances": []}
    pid = db.insert_row("projetos", {"nome": nome, "codigo": p["codigo"], "cliente_id": p["cliente_id"], "status": "planejamento",
                                     "data_inicio": date.today(), "orcamento": p["valor_total"], "dados": json.dumps(dados, ensure_ascii=False)})
    st.session_state["_toast"] = f"Projeto #{pid} criado a partir da proposta."
    st.rerun()


def docx_proposta(p: dict, itens: pd.DataFrame) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    st_ = doc.styles["Normal"]
    st_.font.name = "Calibri"
    st_.font.size = Pt(10.5)
    h = doc.add_heading(f"Proposta {p['codigo']}", 0)
    h.runs[0].font.color.rgb = RGBColor(0x1E, 0x40, 0xAF)
    doc.add_paragraph(p["titulo"]).runs[0].bold = True
    cli = db.get_row("clientes", p["cliente_id"])["nome"] if p.get("cliente_id") else "—"
    t = doc.add_table(rows=0, cols=2)
    t.style = "Light Grid Accent 1"
    for a, b in [("Cliente", cli), ("Emissão", dt(p["data_emissao"])), ("Validade", dt(p["data_validade"])),
                 ("Prazo de execução", p["prazo_execucao"] or "—"), ("Condições de pagamento", p["condicoes_pagamento"] or "—")]:
        r = t.add_row().cells
        r[0].text, r[1].text = a, str(b)
    if p.get("observacoes"):
        doc.add_heading("Escopo", 1)
        doc.add_paragraph(p["observacoes"])
    if len(itens):
        doc.add_heading("Itens", 1)
        t = doc.add_table(rows=1, cols=5)
        t.style = "Light Grid Accent 1"
        for c, txt in zip(t.rows[0].cells, ["Descrição", "Un", "Qtd", "Preço unit.", "Total"]):
            c.text = txt
        for _, it in itens.iterrows():
            r = t.add_row().cells
            r[0].text, r[1].text = str(it.descricao), str(it.unidade or "")
            r[2].text = f"{it.quantidade:g}".replace(".", ",")
            r[3].text, r[4].text = brl(it.preco_unitario), brl(it.quantidade * it.preco_unitario)
    doc.add_paragraph().add_run(f"Valor total: {brl(p['valor_total'])}").bold = True
    if p.get("notas_tecnicas"):
        doc.add_heading("Notas técnicas", 1)
        doc.add_paragraph(p["notas_tecnicas"])
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


df = db.query("SELECT * FROM propostas ORDER BY data_emissao DESC, id DESC")
abertas = df[df.status.isin(["enviada", "negociacao"])]
aprov = df[df.status == "aprovada"]
decid = df[df.status.isin(["aprovada", "perdida"])]
kpi_row([
    kpi("Em aberto", brl_short(abertas.valor_total.sum()), "hourglass_top", "orange", f"{len(abertas)} proposta(s)"),
    kpi("Aprovadas", brl_short(aprov.valor_total.sum()), "verified", "green", f"{len(aprov)} proposta(s)"),
    kpi("Taxa de sucesso", pct(len(aprov) / len(decid) * 100 if len(decid) else 0), "percent", "purple"),
    kpi("Ticket médio", brl_short(df.valor_total.mean() if len(df) else 0), "sell", "blue"),
])

sel = crud("propostas", FIELDS, "Proposta", df=df, label_field="titulo", search=["codigo", "titulo", "projeto_nome"],
           filters=["status", "cliente_id"], before_save=before_save, after_save=after_save,
           actions=[("Recebível", ":material/payments:", gerar_recebivel), ("Projeto", ":material/account_tree:", criar_projeto)])

if sel:
    rid = int(sel["id"])
    section(f"Itens da proposta {sel['codigo']}", "list_alt")
    itens = typed(db.query("SELECT id, descricao, unidade, quantidade, preco_unitario FROM proposta_itens WHERE proposta_id=:i ORDER BY ordem, id", {"i": rid}),
                  text=["descricao", "unidade"], num=["id", "quantidade", "preco_unitario"])
    servs = db.query("SELECT nome, unidade, preco_unitario FROM servicos WHERE ativo ORDER BY nome")
    with st.expander(":material/add_circle: Adicionar item do catálogo de serviços"):
        if len(servs):
            c1, c2, c3 = st.columns([3, 1, 1])
            s = c1.selectbox("Serviço/produto", servs.nome.tolist(), key=f"pi_s_{rid}")
            qtd = c2.number_input("Qtd", 0.0, value=1.0, key=f"pi_q_{rid}")
            if c3.button("Adicionar", icon=":material/add:", width="stretch", key=f"pi_b_{rid}"):
                r = servs[servs.nome == s].iloc[0]
                db.insert_row("proposta_itens", {"proposta_id": rid, "descricao": r.nome, "unidade": r.unidade, "quantidade": qtd,
                                                 "preco_unitario": r.preco_unitario, "ordem": len(itens)})
                st.rerun()
        else:
            st.caption("Cadastre itens em Suprimentos › Produtos & Serviços para usar o catálogo.")
    ed = st.data_editor(itens.assign(total=itens.quantidade * itens.preco_unitario), num_rows="dynamic", hide_index=True, width="stretch",
                        key=f"pi_ed_{rid}", column_config={
                            "id": None,
                            "descricao": st.column_config.TextColumn("Descrição", width="large", required=True),
                            "unidade": st.column_config.TextColumn("Un", width="small", default="un"),
                            "quantidade": st.column_config.NumberColumn("Qtd", min_value=0, default=1.0, format="localized"),
                            "preco_unitario": st.column_config.NumberColumn("Preço unit. (R$)", min_value=0, default=0.0, format="localized"),
                            "total": st.column_config.NumberColumn("Total (R$)", disabled=True, format="localized"),
                        })
    c1, c2, c3 = st.columns([1, 1, 2])
    if c1.button("Salvar itens", type="primary", icon=":material/save:", width="stretch"):
        db.delete_where("proposta_itens", proposta_id=rid)
        rows = [{"proposta_id": rid, "descricao": r.descricao, "unidade": r.unidade or "un", "quantidade": float(r.quantidade or 0),
                 "preco_unitario": float(r.preco_unitario or 0), "ordem": i}
                for i, (_, r) in enumerate(ed.iterrows()) if isinstance(r.descricao, str) and r.descricao.strip()]
        db.insert_many("proposta_itens", rows)
        total = sum(r["quantidade"] * r["preco_unitario"] for r in rows)
        db.update_row("propostas", rid, {"valor_total": total})
        st.session_state["_toast"] = f"Itens salvos. Total: {brl(total)}"
        st.rerun()
    p = db.get_row("propostas", rid)
    c2.download_button("Word (.docx)", docx_proposta(p, itens), file_name=f"{p['codigo']}.docx", icon=":material/description:", width="stretch")
    c3.markdown(f"<div style='text-align:right;font-size:1.2rem;padding-top:.3rem'>Total dos itens: <b>{brl((ed.quantidade.fillna(0) * ed.preco_unitario.fillna(0)).sum())}</b></div>", unsafe_allow_html=True)
