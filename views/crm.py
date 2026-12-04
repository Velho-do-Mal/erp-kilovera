import html

import plotly.graph_objects as go
import streamlit as st

from core import db
from core.choices import CATEGORIA_LEAD, ESTAGIO_LEAD, TEMPERATURA_LEAD
from core.crud import F, crud, open_form
from core.ui import C, brl, brl_short, chart, kpi, kpi_row, page_header, pct, section

page_header("Leads & Pipeline", "Prospecção, qualificação e conversão de oportunidades", "filter_alt", "Comercial")

FIELDS = [
    F("nome", "Nome do contato / oportunidade", required=True, full=True, width="large"),
    F("empresa_nome", "Empresa"),
    F("contato", "Telefone / contato"),
    F("email", "E-mail", "email"),
    F("categoria", "Segmento", "select", options=CATEGORIA_LEAD, default=""),
    F("estagio", "Estágio", "select", options=ESTAGIO_LEAD, default="prospeccao"),
    F("temperatura", "Temperatura", "select", options=TEMPERATURA_LEAD, default="medio"),
    F("valor_estimado", "Valor estimado", "money"),
    F("servicos_interesse", "Serviços de interesse", "textarea", list=False),
    F("observacoes", "Observações", "textarea", list=False),
]


def converter_cliente(lead: dict) -> int:
    nome = lead.get("empresa_nome") or lead["nome"]
    ex = db.query("SELECT id FROM clientes WHERE LOWER(nome)=LOWER(:n)", {"n": nome})
    if len(ex):
        cid = int(ex.id.iloc[0])
    else:
        cid = db.insert_row("clientes", {"nome": nome, "email": lead.get("email") or "", "telefone": lead.get("contato") or "",
                                         "observacoes": lead.get("observacoes") or "", "ativo": True})
    db.execute("UPDATE propostas SET cliente_id=:c WHERE lead_id=:l AND cliente_id IS NULL", {"c": cid, "l": int(lead["id"])})
    return cid


def after_save(rid, v, created):
    if v.get("estagio") == "fechamento":
        converter_cliente({**v, "id": rid})
        st.session_state["_toast"] = "Lead ganho! Cliente criado/vinculado automaticamente."


df = db.query("SELECT * FROM leads ORDER BY criado_em DESC")
ganhos = df[df.estagio == "fechamento"]
fechados = df[df.estagio.isin(["fechamento", "perdido"])]
taxa = len(ganhos) / len(fechados) * 100 if len(fechados) else 0
kpi_row([
    kpi("Leads ativos", str(df.estagio.isin(["prospeccao", "proposta"]).sum()), "person_search", "blue"),
    kpi("Pipeline", brl_short(df[df.estagio.isin(["prospeccao", "proposta"])].valor_estimado.sum()), "trending_up", "teal"),
    kpi("Ganhos", brl_short(ganhos.valor_estimado.sum()), "emoji_events", "green", f"{len(ganhos)} negócio(s)"),
    kpi("Taxa de conversão", pct(taxa), "percent", "purple", f"{len(fechados)} lead(s) concluídos"),
    kpi("Leads quentes", str((df.temperatura == "quente").sum()), "local_fire_department", "red"),
])

view = st.segmented_control("Visualização", [":material/view_kanban: Kanban", ":material/table_rows: Lista", ":material/insights: Análise"],
                            default=":material/view_kanban: Kanban", key="crm_view", label_visibility="collapsed")

if view and "Kanban" in view:
    top = st.columns([4, 1])
    q = top[0].text_input("Buscar", placeholder="🔎  Buscar lead ou empresa…", label_visibility="collapsed", key="kb_q")
    if top[1].button("Novo lead", type="primary", icon=":material/add:", width="stretch"):
        open_form("leads", FIELDS, "Lead", None, after_save=after_save, key="frm_kb")
    if q:
        df = df[df.nome.str.contains(q, case=False, na=False) | df.empresa_nome.str.contains(q, case=False, na=False)]
    cols = st.columns(4)
    accs = {"prospeccao": C["blue"], "proposta": C["purple"], "fechamento": C["green"], "perdido": C["red"]}
    est_keys = list(ESTAGIO_LEAD.keys())
    for col, (est, label) in zip(cols, ESTAGIO_LEAD.items()):
        sub = df[df.estagio == est]
        with col:
            st.html(f'<div class="bk-col-h" style="--acc:{accs[est]}"><b>{label}</b><small>{len(sub)} · {brl_short(sub.valor_estimado.sum())}</small></div>')
            with st.container(height=560, border=False):
                for _, r in sub.iterrows():
                    temp = TEMPERATURA_LEAD.get(r.temperatura, "")
                    st.html(f"""<div class="bk-card"><div class="bk-card-t">{html.escape(r.nome)}</div>
                      <div class="bk-card-s">{html.escape(r.empresa_nome or '—')} · {CATEGORIA_LEAD.get(r.categoria or '', '') or '—'}</div>
                      <div style="display:flex;justify-content:space-between;align-items:center">
                      <div class="bk-card-v">{brl(r.valor_estimado)}</div><div style="font-size:.75rem">{temp}</div></div></div>""")
                    b1, b2, b3 = st.columns(3)
                    i = est_keys.index(est)
                    if i > 0 and est != "perdido" and b1.button("", icon=":material/chevron_left:", key=f"l_{r.id}", help="Voltar estágio", width="stretch"):
                        db.update_row("leads", r.id, {"estagio": est_keys[i - 1]})
                        st.rerun()
                    if b2.button("", icon=":material/edit:", key=f"e_{r.id}", help="Editar", width="stretch"):
                        open_form("leads", FIELDS, "Lead", int(r.id), after_save=after_save, key=f"frm_kb{r.id}")
                    if i < 2 and b3.button("", icon=":material/chevron_right:", key=f"r_{r.id}", help="Avançar estágio", width="stretch"):
                        nxt = est_keys[i + 1]
                        db.update_row("leads", r.id, {"estagio": nxt})
                        if nxt == "fechamento":
                            converter_cliente(r.to_dict())
                            st.session_state["_toast"] = "Lead ganho! Cliente criado/vinculado."
                        st.rerun()
                if not len(sub):
                    st.caption("Sem leads neste estágio.")
elif view and "Lista" in view:
    crud("leads", FIELDS, "Lead", df=df, search=["nome", "empresa_nome", "email", "servicos_interesse"],
         filters=["estagio", "temperatura", "categoria"], after_save=after_save)
else:
    c1, c2 = st.columns(2)
    with c1.container(border=True):
        section("Pipeline por segmento", "pie_chart")
        g = df[df.estagio.isin(["prospeccao", "proposta"])].groupby("categoria").valor_estimado.sum().sort_values()
        if len(g):
            fig = go.Figure(go.Bar(x=g.values, y=[CATEGORIA_LEAD.get(k, k) or "—" for k in g.index], orientation="h",
                                   marker_color=C["blue"], marker_cornerradius=6))
            fig.update_layout(xaxis_tickprefix="R$ ")
            chart(fig, 320)
        else:
            st.info("Sem dados.")
    with c2.container(border=True):
        section("Leads por temperatura", "device_thermostat")
        g = df.groupby("temperatura").size()
        if len(g):
            fig = go.Figure(go.Pie(labels=[TEMPERATURA_LEAD.get(k, k) for k in g.index], values=g.values, hole=.6,
                                   marker=dict(colors=[{"quente": C["red"], "medio": C["orange"], "frio": C["blue"]}.get(k, C["gray"]) for k in g.index])))
            chart(fig, 320)
        else:
            st.info("Sem dados.")
    with st.container(border=True):
        section("Novos leads por mês", "show_chart")
        if len(df):
            m = df.assign(m=df.criado_em.dt.to_period("M").astype(str)).groupby("m").size()
            fig = go.Figure(go.Scatter(x=m.index, y=m.values, mode="lines+markers", fill="tozeroy",
                                       line=dict(color=C["teal"], width=3, shape="spline"), fillcolor="rgba(20,184,166,.12)"))
            chart(fig, 260)
