import mimetypes
from datetime import date

import pandas as pd
import streamlit as st
from dateutil.relativedelta import relativedelta

from core import db
from core.auth import current_user
from core.choices import TIPO_DOCUMENTO
from core.crud import F, crud
from core.ui import kpi, kpi_row, page_header, section

page_header("Documentos", "Repositório com versionamento, validade e vínculo com clientes, fornecedores e projetos", "folder_open", "Cadastros")

FIELDS = [
    F("titulo", "Título", required=True, full=True, width="large"),
    F("tipo", "Tipo", "select", options=TIPO_DOCUMENTO, default="outro"),
    F("data_validade", "Validade", "date", help="Deixe em branco se o documento não vence"),
    F("cliente_id", "Cliente", "fk", fk="clientes"),
    F("fornecedor_id", "Fornecedor", "fk", fk="fornecedores", list=False),
    F("projeto_nome", "Projeto"),
    F("tags", "Tags", list=False, help="Palavras-chave separadas por vírgula"),
    F("versao", "Versão", "int", form=False, width="small"),
    F("arquivo_nome", "Arquivo", form=False),
    F("observacoes", "Observações", "textarea", list=False),
]

hoje = date.today()
df = db.query("""SELECT id, titulo, tipo, tags, observacoes, cliente_id, fornecedor_id, projeto_nome, arquivo_nome, arquivo_tipo,
                 data_validade, enviado_por, documento_original_id, versao, vigente, criado_em FROM documentos WHERE vigente ORDER BY criado_em DESC""")
val = pd.to_datetime(df.data_validade).dt.date
vencidos = df[val.notna() & (val < hoje)]
vencendo = df[val.notna() & (val >= hoje) & (val <= hoje + relativedelta(days=30))]
kpi_row([
    kpi("Documentos vigentes", str(len(df)), "description", "blue"),
    kpi("Vencendo em 30 dias", str(len(vencendo)), "event_upcoming", "orange" if len(vencendo) else "green"),
    kpi("Vencidos", str(len(vencidos)), "event_busy", "red" if len(vencidos) else "green"),
    kpi("Tipos", str(df.tipo.nunique()), "category", "purple"),
])

sit = pd.Series("", index=df.index)
sit[vencendo.index] = "🟠 vence em breve"
sit[vencidos.index] = "🔴 vencido"


def stamp(v, rid):
    if not rid:
        v["enviado_por"] = current_user()["username"]
        v["versao"] = 1
        v["vigente"] = True
    return v


sel = crud("documentos", FIELDS, "Documento", df=df, label_field="titulo", search=["titulo", "tags", "projeto_nome", "arquivo_nome"],
           filters=["tipo", "cliente_id"], before_save=stamp,
           extra_cols={"Situação": (sit, st.column_config.TextColumn("Situação", width="small"))})

if sel:
    did = int(sel["id"])
    row = db.get_row("documentos", did)
    raiz = row["documento_original_id"] or did
    c1, c2 = st.columns([1, 1])
    with c1.container(border=True):
        section("Arquivo", "attach_file")
        if row.get("arquivo"):
            st.download_button(f"Baixar {row['arquivo_nome']}", row["arquivo"], file_name=row["arquivo_nome"],
                               mime=row.get("arquivo_tipo") or None, icon=":material/download:", width="stretch")
            if (row.get("arquivo_tipo") or "").startswith("image/"):
                st.image(row["arquivo"], width="stretch")
        else:
            st.caption("Nenhum arquivo enviado ainda.")
        up = st.file_uploader("Enviar arquivo", key=f"doc_up_{did}")
        nova = st.toggle("Salvar como nova versão (mantém histórico)", value=bool(row.get("arquivo")), key=f"doc_nv_{did}")
        if up and st.button("Salvar arquivo", type="primary", icon=":material/upload:", key=f"doc_sv_{did}"):
            tipo = up.type or mimetypes.guess_type(up.name)[0] or ""
            if nova and row.get("arquivo"):
                db.execute("UPDATE documentos SET vigente=:f WHERE id=:r OR documento_original_id=:r", {"f": False, "r": raiz})
                ultima = db.scalar("SELECT MAX(versao) FROM documentos WHERE id=:r OR documento_original_id=:r", {"r": raiz}, 1)
                novo = {k: row[k] for k in ("titulo", "tipo", "tags", "observacoes", "cliente_id", "fornecedor_id", "projeto_nome", "data_validade")}
                novo.update({"arquivo": up.getvalue(), "arquivo_nome": up.name, "arquivo_tipo": tipo, "documento_original_id": raiz,
                             "versao": int(ultima) + 1, "vigente": True, "enviado_por": current_user()["username"]})
                db.insert_row("documentos", novo)
                st.session_state["_toast"] = f"Nova versão v{int(ultima) + 1} salva."
            else:
                db.update_row("documentos", did, {"arquivo": up.getvalue(), "arquivo_nome": up.name, "arquivo_tipo": tipo})
                st.session_state["_toast"] = "Arquivo salvo."
            st.rerun()
    with c2.container(border=True):
        section("Histórico de versões", "history")
        hist = db.query("SELECT id, versao, arquivo_nome, enviado_por, criado_em, vigente FROM documentos WHERE id=:r OR documento_original_id=:r ORDER BY versao DESC", {"r": raiz})
        st.dataframe(hist, hide_index=True, width="stretch", column_config={
            "id": None, "versao": st.column_config.NumberColumn("Versão", format="v%d"), "arquivo_nome": "Arquivo", "enviado_por": "Enviado por",
            "criado_em": st.column_config.DatetimeColumn("Data", format="DD/MM/YYYY HH:mm"), "vigente": st.column_config.CheckboxColumn("Vigente")})
        antigas = hist[~hist.vigente.astype(bool)]
        if len(antigas):
            v = st.selectbox("Baixar versão anterior", antigas.id.tolist(), format_func=lambda i: f"v{int(antigas.set_index('id').loc[i, 'versao'])} · {antigas.set_index('id').loc[i, 'arquivo_nome']}", key=f"doc_hv_{did}")
            r = db.get_row("documentos", v)
            if r and r.get("arquivo"):
                st.download_button("Baixar versão", r["arquivo"], file_name=r["arquivo_nome"], icon=":material/download:", key=f"doc_hd_{did}")
