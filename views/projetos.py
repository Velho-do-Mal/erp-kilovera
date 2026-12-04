import json
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import db
from core.choices import STATUS_DOC_CONTROLE, STATUS_PROJETO, STATUS_TAREFA
from core.crud import F, crud
from core.ui import C, typed, badge, brl, brl_short, chart, dt, kpi, kpi_row, page_header, pct, progress_html, section

page_header("Projetos", "Gestão de projetos PMBOK: TAP, EAP, cronograma, riscos, custos e documentos", "account_tree", "Engenharia")

FIELDS = [
    F("nome", "Nome do projeto", required=True, full=True, width="large"),
    F("codigo", "Código", width="small"),
    F("cliente_id", "Cliente", "fk", fk="clientes"),
    F("status", "Status", "select", options=STATUS_PROJETO, default="planejamento"),
    F("gerente", "Gerente"),
    F("patrocinador", "Patrocinador", list=False),
    F("orcamento", "Orçamento", "money"),
    F("data_inicio", "Início", "date"),
    F("data_conclusao", "Conclusão prevista", "date"),
]


def load(pid) -> dict:
    row = db.get_row("projetos", pid)
    try:
        d = json.loads(row.get("dados") or "{}")
    except json.JSONDecodeError:
        d = {}
    for k in ("eapTasks", "risks", "kpis", "actionPlan", "finances", "lessons"):
        d.setdefault(k, [])
    d.setdefault("tap", {})
    d.setdefault("close", {})
    return d


def save(pid, d: dict, msg="Projeto salvo."):
    db.update_row("projetos", pid, {"dados": json.dumps(d, ensure_ascii=False, default=str)})
    st.session_state["_toast"] = msg
    st.rerun()


def progresso(tasks: list) -> float:
    if not tasks:
        return 0.0
    tot_d = sum(max(float(t.get("duracao") or 1), 1) for t in tasks)
    return sum(float(t.get("percentualConcluido") or 0) * max(float(t.get("duracao") or 1), 1) for t in tasks) / tot_d


def cronograma(tasks: list, inicio: date) -> pd.DataFrame:
    """Calcula datas pelo método do caminho (fim→início) a partir de duração e predecessoras."""
    by = {str(t.get("codigo")): t for t in tasks}
    fim: dict[str, date] = {}
    ini: dict[str, date] = {}

    def calc(cod, stack=()):
        if cod in fim:
            return fim[cod]
        t = by[cod]
        preds = [p.strip() for p in str(t.get("predecessoras") or "").replace(";", ",").split(",") if p.strip()]
        start = inicio
        for p in preds:
            if p in by and p not in stack:
                start = max(start, calc(p, stack + (cod,)) + timedelta(days=1))
        if t.get("inicio"):
            try:
                start = max(start, pd.to_datetime(t["inicio"]).date()) if preds else pd.to_datetime(t["inicio"]).date()
            except Exception:
                pass
        dur = max(int(float(t.get("duracao") or 1)), 1)
        ini[cod], fim[cod] = start, start + timedelta(days=dur - 1)
        return fim[cod]

    rows = []
    for t in tasks:
        c = str(t.get("codigo"))
        calc(c)
        rows.append({"responsavel": "", "status": "nao-iniciado", "percentualConcluido": 0, "duracao": 1, **t,
                     "codigo": c, "ini": ini[c], "fim": fim[c]})
    return pd.DataFrame(rows)


df = db.query("SELECT * FROM projetos ORDER BY criado_em DESC")
prog = {int(r.id): progresso(json.loads(r.dados or "{}").get("eapTasks", [])) for _, r in df.iterrows()}
ativos = df[df.status.isin(["planejamento", "execucao", "monitoramento"])]
hoje = date.today()
atrasados = ativos[pd.to_datetime(ativos.data_conclusao).dt.date.fillna(date.max) < hoje] if len(ativos) else ativos
kpi_row([
    kpi("Projetos ativos", str(len(ativos)), "rocket_launch", "blue", f"{len(df)} no total"),
    kpi("Em execução", str((df.status == "execucao").sum()), "construction", "teal"),
    kpi("Atrasados", str(len(atrasados)), "schedule", "red" if len(atrasados) else "green", "prazo de conclusão vencido"),
    kpi("Carteira (orçamento)", brl_short(ativos.orcamento.sum()), "account_balance", "purple"),
    kpi("Progresso médio", pct(sum(prog.get(int(i), 0) for i in ativos.id) / len(ativos) if len(ativos) else 0), "donut_small", "orange"),
])


def novo_dados(v, rid):
    if not rid:
        v["dados"] = json.dumps({"tap": {"nome": v["nome"]}, "eapTasks": [], "risks": [], "kpis": [], "actionPlan": [], "finances": []})
    return v


sel = crud("projetos", FIELDS, "Projeto", df=df, search=["nome", "codigo", "gerente"], filters=["status", "cliente_id"],
           before_save=novo_dados, extra_cols={"Progresso": (pd.Series({i: prog.get(int(r), 0) for i, r in df.id.items()}),
                                                             st.column_config.ProgressColumn("Progresso", min_value=0, max_value=100, format="%.0f%%"))})

if not sel:
    st.info("Selecione um projeto na tabela para abrir TAP, EAP, Gantt, riscos, custos e controle de documentos.", icon=":material/touch_app:")
    st.stop()

pid = int(sel["id"])
d = load(pid)
proj = db.get_row("projetos", pid)
st.html(f"""<div style="display:flex;align-items:center;gap:12px;margin:.6rem 0 .2rem">
  <div style="font-family:Sora;font-size:1.25rem;font-weight:650">#{pid} · {proj['nome']}</div>{badge(STATUS_PROJETO.get(proj['status'], proj['status']), key=proj['status'])}
  <div style="flex:1;max-width:260px">{progress_html(progresso(d['eapTasks']))}</div><small style="color:#64748B">{progresso(d['eapTasks']):.0f}% concluído</small></div>""")

tabs = st.tabs([":material/description: TAP", ":material/account_tree: EAP & Gantt", ":material/warning: Riscos", ":material/payments: Custos",
                ":material/speed: KPIs", ":material/checklist: Plano de ação", ":material/folder_managed: Controle de documentos",
                ":material/flag: Encerramento"])

# ── TAP ──
with tabs[0]:
    tap = d["tap"]
    with st.form(f"tap_{pid}"):
        c1, c2 = st.columns(2)
        tap["objetivo"] = c1.text_area("Objetivo", tap.get("objetivo", ""), height=110)
        tap["justificativa"] = c2.text_area("Justificativa", tap.get("justificativa", ""), height=110)
        tap["escopo"] = c1.text_area("Escopo", tap.get("escopo", ""), height=110)
        tap["naoEscopo"] = c2.text_area("Fora do escopo", tap.get("naoEscopo", ""), height=110)
        tap["premissas"] = c1.text_area("Premissas", tap.get("premissas", ""), height=90)
        tap["restricoes"] = c2.text_area("Restrições", tap.get("restricoes", ""), height=90)
        tap["requisitos"] = c1.text_area("Requisitos", tap.get("requisitos", ""), height=90)
        tap["partesInteressadas"] = c2.text_area("Partes interessadas", tap.get("partesInteressadas", ""), height=90)
        tap["marcos"] = st.text_area("Marcos principais", tap.get("marcos", ""), height=80)
        if st.form_submit_button("Salvar TAP", type="primary", icon=":material/save:"):
            d["tap"] = tap
            save(pid, d, "Termo de Abertura salvo.")

# ── EAP & Gantt ──
with tabs[1]:
    inicio = pd.to_datetime(proj["data_inicio"]).date() if proj.get("data_inicio") else hoje
    tasks = typed(pd.DataFrame(d["eapTasks"], columns=["codigo", "nome", "responsavel", "duracao", "predecessoras", "status", "percentualConcluido"]),
                  text=["codigo", "nome", "responsavel", "predecessoras", "status"], num=["duracao", "percentualConcluido"])
    st.caption(f"Cronograma calculado a partir do início do projeto ({dt(inicio)}), duração em dias corridos e predecessoras (códigos separados por vírgula).")
    ed = st.data_editor(tasks, num_rows="dynamic", hide_index=True, width="stretch", key=f"eap_{pid}", column_config={
        "codigo": st.column_config.TextColumn("Código", width="small", help="Ex.: 1, 1.1, 1.2"),
        "nome": st.column_config.TextColumn("Atividade", width="large", required=True),
        "responsavel": st.column_config.TextColumn("Responsável"),
        "duracao": st.column_config.NumberColumn("Duração (d)", min_value=1, default=5, step=1),
        "predecessoras": st.column_config.TextColumn("Predecessoras", width="small"),
        "status": st.column_config.SelectboxColumn("Status", options=list(STATUS_TAREFA), default="nao-iniciado",
                                                   format_func=lambda v: STATUS_TAREFA.get(v, v)),
        "percentualConcluido": st.column_config.NumberColumn("% concl.", min_value=0, max_value=100, default=0, step=5),
    })
    if st.button("Salvar EAP", type="primary", icon=":material/save:", key=f"eap_s_{pid}"):
        rows = []
        for i, r in ed.iterrows():
            if not isinstance(r.nome, str) or not r.nome.strip():
                continue
            rows.append({"codigo": str(r.codigo or len(rows) + 1), "nome": r.nome, "responsavel": r.responsavel or "",
                         "duracao": int(r.duracao or 1), "predecessoras": r.predecessoras or "", "status": r.status or "nao-iniciado",
                         "percentualConcluido": int(r.percentualConcluido or 0)})
        d["eapTasks"] = rows
        save(pid, d, "EAP salva.")
    if d["eapTasks"]:
        cr = cronograma(d["eapTasks"], inicio)
        cr["fim_plot"] = pd.to_datetime(cr["fim"]) + pd.Timedelta(days=1)
        cr["rotulo"] = cr["codigo"] + " · " + cr["nome"]
        cr["st"] = cr["status"].map(STATUS_TAREFA).fillna("Não iniciado")
        fig = px.timeline(cr, x_start="ini", x_end="fim_plot", y="rotulo", color="st",
                          color_discrete_map={"Não iniciado": "#CBD5E1", "Em andamento": C["blue"], "Concluído": C["green"], "Atrasado": C["red"]},
                          custom_data=["responsavel", "percentualConcluido", "duracao"])
        fig.update_traces(marker_cornerradius=5, hovertemplate="<b>%{y}</b><br>%{base|%d/%m/%Y} → %{x|%d/%m/%Y}<br>%{customdata[2]} dias · %{customdata[1]}%<br>%{customdata[0]}<extra></extra>")
        fig.update_yaxes(autorange="reversed", title=None)
        fig.update_xaxes(tickformat="%d/%m", title=None)
        fig.add_vline(x=pd.Timestamp(hoje).timestamp() * 1000, line_dash="dot", line_color=C["red"])
        fig.update_layout(legend_title_text="")
        section("Gráfico de Gantt", "view_timeline")
        chart(fig, max(260, 34 * len(cr) + 90), key=f"gantt_{pid}")
        st.caption(f"Término calculado: **{dt(cr.fim.max())}** · {(cr.fim.max() - inicio).days + 1} dias")

# ── Riscos ──
with tabs[2]:
    rk = typed(pd.DataFrame(d["risks"], columns=["descricao", "categoria", "probabilidade", "impacto", "resposta", "responsavel"]),
               text=["descricao", "categoria", "resposta", "responsavel"], num=["probabilidade", "impacto"])
    ed = st.data_editor(rk, num_rows="dynamic", hide_index=True, width="stretch", key=f"rk_{pid}", column_config={
        "descricao": st.column_config.TextColumn("Risco", width="large", required=True),
        "categoria": st.column_config.SelectboxColumn("Categoria", options=["Técnico", "Prazo", "Custo", "Qualidade", "Externo", "Segurança", "Ambiental"]),
        "probabilidade": st.column_config.NumberColumn("Prob. (1-5)", min_value=1, max_value=5, default=2, step=1),
        "impacto": st.column_config.NumberColumn("Impacto (1-5)", min_value=1, max_value=5, default=2, step=1),
        "resposta": st.column_config.TextColumn("Resposta / mitigação", width="large"),
        "responsavel": st.column_config.TextColumn("Responsável"),
    })
    if st.button("Salvar riscos", type="primary", icon=":material/save:", key=f"rk_s_{pid}"):
        d["risks"] = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in ed.to_dict("records") if r.get("descricao")]
        save(pid, d, "Riscos salvos.")
    if d["risks"]:
        z = [[0] * 5 for _ in range(5)]
        for r in d["risks"]:
            p, i = int(r.get("probabilidade") or 1), int(r.get("impacto") or 1)
            z[p - 1][i - 1] += 1
        sev = [[(p + 1) * (i + 1) for i in range(5)] for p in range(5)]
        fig = go.Figure(go.Heatmap(z=sev, x=["Muito baixo", "Baixo", "Médio", "Alto", "Muito alto"], y=["Rara", "Improvável", "Possível", "Provável", "Quase certa"],
                                   colorscale=[[0, "#D1FAE5"], [.35, "#FEF3C7"], [.65, "#FED7AA"], [1, "#FECACA"]], showscale=False,
                                   text=[[str(v) if v else "" for v in row] for row in z], texttemplate="<b>%{text}</b>", textfont=dict(size=16),
                                   hovertemplate="Prob.: %{y}<br>Impacto: %{x}<extra></extra>", xgap=3, ygap=3))
        fig.update_layout(xaxis_title="Impacto", yaxis_title="Probabilidade")
        c1, _ = st.columns([1, 1])
        with c1:
            section("Matriz de riscos", "grid_on")
            chart(fig, 330, key=f"mx_{pid}")

# ── Custos ──
with tabs[3]:
    fz = typed(pd.DataFrame(d["finances"], columns=["tipo", "descricao", "categoria", "valor", "dataPrevista", "realizado", "dataRealizada"]),
               text=["tipo", "descricao", "categoria"], num=["valor"], date=["dataPrevista", "dataRealizada"], boolean=["realizado"])
    ed = st.data_editor(fz, num_rows="dynamic", hide_index=True, width="stretch", key=f"fz_{pid}", column_config={
        "tipo": st.column_config.SelectboxColumn("Tipo", options=["saida", "entrada"], default="saida"),
        "descricao": st.column_config.TextColumn("Descrição", width="large", required=True),
        "categoria": st.column_config.SelectboxColumn("Categoria", options=["Mão de obra", "Materiais", "Equipamentos", "Serviços terceiros", "Viagens", "Impostos", "Faturamento", "Outros"]),
        "valor": st.column_config.NumberColumn("Valor (R$)", min_value=0, format="localized"),
        "dataPrevista": st.column_config.DateColumn("Previsto em", format="DD/MM/YYYY"),
        "realizado": st.column_config.CheckboxColumn("Realizado"),
        "dataRealizada": st.column_config.DateColumn("Realizado em", format="DD/MM/YYYY"),
    })
    if st.button("Salvar custos", type="primary", icon=":material/save:", key=f"fz_s_{pid}"):
        recs = []
        for r in ed.to_dict("records"):
            if not r.get("descricao"):
                continue
            r["dataPrevista"] = r["dataPrevista"].date().isoformat() if pd.notna(r.get("dataPrevista")) else ""
            r["dataRealizada"] = r["dataRealizada"].date().isoformat() if pd.notna(r.get("dataRealizada")) else ""
            r["valor"] = float(r.get("valor") or 0)
            recs.append(r)
        d["finances"] = recs
        save(pid, d, "Custos salvos.")
    if d["finances"]:
        f = pd.DataFrame(d["finances"])
        f["valor"] = pd.to_numeric(f["valor"], errors="coerce").fillna(0)
        sai = f[f.tipo == "saida"]
        orc = float(proj.get("orcamento") or 0)
        real = sai[sai.realizado.astype(bool)].valor.sum()
        lanc_fin = float(db.scalar("SELECT SUM(valor) FROM transacoes WHERE projeto_id=:p AND tipo='saida' AND status='realizado'", {"p": pid}))
        kpi_row([kpi("Orçamento", brl(orc), "account_balance", "blue"),
                 kpi("Custo previsto", brl(sai.valor.sum()), "request_quote", "purple"),
                 kpi("Custo realizado", brl(real), "paid", "orange", f"{pct(real / orc * 100 if orc else 0)} do orçamento"),
                 kpi("Lançado no Financeiro", brl(lanc_fin), "receipt_long", "teal", "transações vinculadas ao projeto"),
                 kpi("Faturamento previsto", brl(f[f.tipo == "entrada"].valor.sum()), "trending_up", "green")])
        sai = sai.assign(dp=pd.to_datetime(sai.dataPrevista, errors="coerce"), dr=pd.to_datetime(sai.dataRealizada, errors="coerce"))
        prev = sai.dropna(subset=["dp"]).sort_values("dp")
        rr = sai[sai.realizado.astype(bool)].dropna(subset=["dr"]).sort_values("dr")
        fig = go.Figure()
        fig.add_scatter(x=prev.dp, y=prev.valor.cumsum(), name="Previsto (curva S)", line=dict(color=C["gray"], dash="dash", width=2), line_shape="hv")
        fig.add_scatter(x=rr.dr, y=rr.valor.cumsum(), name="Realizado", line=dict(color=C["blue"], width=3), line_shape="hv", fill="tozeroy", fillcolor="rgba(37,99,235,.08)")
        if orc:
            fig.add_hline(y=orc, line_dash="dot", line_color=C["red"], annotation_text="Orçamento")
        fig.update_layout(yaxis_tickprefix="R$ ")
        section("Curva S de custos", "show_chart")
        chart(fig, 300, key=f"cs_{pid}")

# ── KPIs ──
with tabs[4]:
    kp = typed(pd.DataFrame(d["kpis"], columns=["nome", "unidade", "mes", "previsto", "realizado"]),
               text=["nome", "unidade", "mes"], num=["previsto", "realizado"])
    ed = st.data_editor(kp, num_rows="dynamic", hide_index=True, width="stretch", key=f"kp_{pid}", column_config={
        "nome": st.column_config.TextColumn("Indicador", required=True, width="large"),
        "unidade": st.column_config.TextColumn("Unidade", width="small"),
        "mes": st.column_config.TextColumn("Mês (AAAA-MM)", width="small"),
        "previsto": st.column_config.NumberColumn("Previsto"),
        "realizado": st.column_config.NumberColumn("Realizado"),
    })
    if st.button("Salvar KPIs", type="primary", icon=":material/save:", key=f"kp_s_{pid}"):
        d["kpis"] = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in ed.to_dict("records") if r.get("nome")]
        save(pid, d, "KPIs salvos.")
    if d["kpis"]:
        k = pd.DataFrame(d["kpis"])
        for nome, g in k.groupby("nome"):
            g = g.sort_values("mes")
            fig = go.Figure()
            fig.add_bar(x=g.mes, y=g.previsto, name="Previsto", marker_color="#CBD5E1", marker_cornerradius=5)
            fig.add_bar(x=g.mes, y=g.realizado, name="Realizado", marker_color=C["teal"], marker_cornerradius=5)
            fig.update_layout(title=f"{nome} ({g.unidade.iloc[0] or ''})", barmode="group")
            chart(fig, 250, key=f"kpi_{pid}_{nome}")

# ── Plano de ação ──
with tabs[5]:
    ap = typed(pd.DataFrame(d["actionPlan"], columns=["descricao", "responsavel", "prazo", "status", "risco_relacionado"]),
               text=["descricao", "responsavel", "status", "risco_relacionado"], date=["prazo"])
    ed = st.data_editor(ap, num_rows="dynamic", hide_index=True, width="stretch", key=f"ap_{pid}", column_config={
        "descricao": st.column_config.TextColumn("Ação", width="large", required=True),
        "responsavel": st.column_config.TextColumn("Responsável"),
        "prazo": st.column_config.DateColumn("Prazo", format="DD/MM/YYYY"),
        "status": st.column_config.SelectboxColumn("Status", options=["Pendente", "Em andamento", "Concluída", "Cancelada"], default="Pendente"),
        "risco_relacionado": st.column_config.TextColumn("Risco relacionado"),
    })
    if st.button("Salvar plano de ação", type="primary", icon=":material/save:", key=f"ap_s_{pid}"):
        recs = []
        for r in ed.to_dict("records"):
            if r.get("descricao"):
                r["prazo"] = r["prazo"].date().isoformat() if pd.notna(r.get("prazo")) else ""
                recs.append({k: ("" if (not isinstance(v, str) and pd.isna(v)) else v) for k, v in r.items()})
        d["actionPlan"] = recs
        save(pid, d, "Plano de ação salvo.")

# ── Controle de documentos ──
with tabs[6]:
    docs = db.query("""SELECT id, servico_nome, doc_numero, doc_nome, revisao, responsavel_bk, data_inicio, data_conclusao, status,
                       percentual_concluido, observacao FROM projeto_documentos WHERE projeto_id=:p ORDER BY id""", {"p": pid})
    if len(docs):
        tot = len(docs)
        conc = (docs.status == "concluido").sum()
        kpi_row([kpi("Documentos", str(tot), "description", "blue"),
                 kpi("Concluídos", f"{conc} ({pct(conc / tot * 100, 0)})", "task_alt", "green"),
                 kpi("Com o cliente", str((docs.status == "em_analise").sum()), "person", "orange"),
                 kpi("Avanço físico", pct(docs.percentual_concluido.mean()), "trending_up", "purple")])
    docs = typed(docs, text=["servico_nome", "doc_numero", "doc_nome", "revisao", "responsavel_bk", "status", "observacao"],
                 num=["percentual_concluido"], date=["data_inicio", "data_conclusao"])
    ed = st.data_editor(docs, num_rows="dynamic", hide_index=True, width="stretch", key=f"dc_{pid}", column_config={
        "id": None,
        "servico_nome": st.column_config.TextColumn("Serviço"),
        "doc_numero": st.column_config.TextColumn("Nº documento"),
        "doc_nome": st.column_config.TextColumn("Título", width="large", required=True),
        "revisao": st.column_config.TextColumn("Rev.", width="small", default="R0A"),
        "responsavel_bk": st.column_config.TextColumn("Responsável"),
        "data_inicio": st.column_config.DateColumn("Início", format="DD/MM/YYYY"),
        "data_conclusao": st.column_config.DateColumn("Conclusão", format="DD/MM/YYYY"),
        "status": st.column_config.SelectboxColumn("Status", options=list(STATUS_DOC_CONTROLE), default="nao_iniciado", width="medium",
                                                   format_func=lambda v: STATUS_DOC_CONTROLE.get(v, v)),
        "percentual_concluido": st.column_config.NumberColumn("%", min_value=0, max_value=100, step=5, default=0, width="small"),
        "observacao": st.column_config.TextColumn("Observação"),
    })
    if st.button("Salvar controle de documentos", type="primary", icon=":material/save:", key=f"dc_s_{pid}"):
        db.delete_where("projeto_documentos", projeto_id=pid)
        rows = []
        for r in ed.to_dict("records"):
            if not r.get("doc_nome"):
                continue
            r.pop("id", None)
            r = {k: (None if (not isinstance(v, str) and pd.isna(v)) else v) for k, v in r.items()}
            r["projeto_id"] = pid
            r["percentual_concluido"] = int(r.get("percentual_concluido") or (100 if r.get("status") == "concluido" else 0))
            rows.append(r)
        db.insert_many("projeto_documentos", rows)
        st.session_state["_toast"] = "Controle de documentos salvo."
        st.rerun()

# ── Encerramento ──
with tabs[7]:
    cl = d["close"]
    with st.form(f"close_{pid}"):
        c1, c2 = st.columns(2)
        cl["resultados"] = c1.text_area("Resultados alcançados", cl.get("resultados", ""), height=110)
        cl["licoes"] = c2.text_area("Lições aprendidas", cl.get("licoes", ""), height=110)
        cl["pendencias"] = c1.text_area("Pendências", cl.get("pendencias", ""), height=90)
        cl["aceite"] = c2.text_input("Aceite do cliente (responsável / data)", cl.get("aceite", ""))
        encerrar = st.checkbox("Marcar projeto como encerrado", value=proj["status"] == "encerrado")
        if st.form_submit_button("Salvar encerramento", type="primary", icon=":material/save:"):
            d["close"] = cl
            if encerrar and proj["status"] != "encerrado":
                db.update_row("projetos", pid, {"status": "encerrado", "data_conclusao": proj.get("data_conclusao") or hoje})
            save(pid, d, "Encerramento salvo.")
