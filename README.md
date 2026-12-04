# Kilovera ERP — Streamlit

Versão Streamlit do Kilovera ERP (empresa única, sem multi-tenant), com interface padronizada
e todos os módulos do sistema Django original.

## Executar localmente

```powershell
pip install -r requirements.txt
streamlit run app.py
```

Abra http://localhost:8501 e entre com **admin / velhodomal1976**
(troque a senha em *Sistema › Configurações* após o primeiro acesso).

> Rode a partir da raiz do repositório para que o tema em `.streamlit/config.toml` seja aplicado.

## Banco de dados

- **Neon (Postgres):** copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e coloque a URL em `DATABASE_URL`
  (ou defina a variável de ambiente `DATABASE_URL`). As tabelas do app são criadas na primeira execução.
- **Sem configuração:** usa SQLite local em `data/kilovera.db`.

### Importar dados do ERP Django

```powershell
# origem = base do Django (Postgres da Neon ou um db.sqlite3); destino = banco configurado no app
python importar_django.py "postgresql://...neon.tech/neondb?sslmode=require" --empresa=1
python importar_django.py caminho\db.sqlite3 --empresa=1 --limpar
```

Sem `--empresa`, o importador lista as empresas da base multi-tenant para você escolher.

Copia clientes, fornecedores, financeiro, projetos, CRM, compras, estoque, RH, documentos,
orçamentos e medições preservando os IDs. Arquivos que estavam no storage do Django (media/S3)
não são copiados.

## Módulos

| Área | Telas |
|---|---|
| Visão geral | Painel executivo com KPIs, receitas x despesas, funil, projetos, vencimentos e alertas |
| Comercial | Leads (Kanban, lista, análise; ganho → cria cliente) · Propostas (itens, Word, aprovação → recebível/projeto) |
| Engenharia | Projetos (TAP, EAP com cronograma por predecessoras, Gantt, matriz de riscos, curva S, KPIs, plano de ação, controle de documentos, encerramento) · Medições (itens, BMs, consolidado) · Orçamentos de obra (materiais, serviços, BDI) |
| Financeiro | Painel (saldo, fluxo projetado, categorias) · Lançamentos (baixa, recorrência, anexos) · Contas, categorias e orçamento anual x realizado |
| Suprimentos | Compras (itens, recebimento → estoque + conta a pagar) · Estoque (saldo, mínimo, movimentação) · Catálogo de produtos & serviços |
| Pessoas | Colaboradores, férias (calendário), departamentos, cargos, indicadores, lançamento de pagamento |
| Cadastros | Clientes, fornecedores, centros de custo · Documentos com versionamento e validade |
| Análises | DRE (competência/caixa), fluxo de caixa, contas a pagar/receber (aging), inadimplência, comercial, projetos — exportação Excel |
| Sistema | Troca de senha, usuários, auditoria, backup do banco |

## Estrutura

```
erp-kilovera/
├── app.py               # entrada: login, navegação e layout
├── core/
│   ├── db.py            # esquema SQLAlchemy (SQLite/Postgres) e helpers
│   ├── auth.py          # login PBKDF2
│   ├── crud.py          # componente CRUD padronizado (tabela, filtros, diálogos, Excel)
│   ├── ui.py            # design system: CSS, KPIs, badges, gráficos, formatação BR
│   ├── fin.py           # regras financeiras (saldo, fluxo, DRE, recorrências)
│   └── choices.py       # domínios
├── views/               # uma tela por arquivo
├── assets/icon.png
└── .streamlit/config.toml
```

## Deploy (Railway)

Start command (defina `DATABASE_URL` nas variáveis do serviço):

```
streamlit run app.py --server.port $PORT --server.address 0.0.0.0
```
