"""Domínios (choices) usados em todo o sistema."""

TIPO_TRANSACAO = {"entrada": "Entrada", "saida": "Saída"}
STATUS_TRANSACAO = {"pendente": "Pendente", "realizado": "Realizado"}
TIPO_CATEGORIA = {"entrada": "Entrada", "saida": "Saída", "ambos": "Ambos"}
RECORRENCIA = {
    "": "Sem recorrência", "semanal": "Semanal", "quinzenal": "Quinzenal", "mensal": "Mensal",
    "bimestral": "Bimestral", "trimestral": "Trimestral", "semestral": "Semestral", "anual": "Anual",
}

STATUS_PROJETO = {
    "rascunho": "Rascunho", "em_aprovacao": "Em Aprovação", "planejamento": "Planejamento",
    "execucao": "Execução", "monitoramento": "Monitoramento", "encerrado": "Encerrado", "suspenso": "Suspenso",
}
STATUS_TAREFA = {"nao-iniciado": "Não iniciado", "em-andamento": "Em andamento", "concluido": "Concluído", "atrasado": "Atrasado"}
STATUS_DOC_CONTROLE = {
    "nao_iniciado": "Não iniciado", "em_andamento": "Em andamento - Kilovera", "em_analise": "Em análise - Cliente",
    "em_revisao": "Em revisão - Kilovera", "concluido": "Concluído", "cancelado": "Cancelado",
}

STATUS_PROPOSTA = {
    "rascunho": "Rascunho", "enviada": "Enviada", "negociacao": "Em Negociação",
    "aprovada": "Aprovada", "perdida": "Perdida", "cancelada": "Cancelada",
}
ESTAGIO_LEAD = {"prospeccao": "Prospecção", "proposta": "Proposta Enviada", "fechamento": "Fechamento (Ganho)", "perdido": "Perdido"}
TEMPERATURA_LEAD = {"quente": "🔥 Quente", "medio": "🟡 Médio", "frio": "🧊 Frio"}
CATEGORIA_LEAD = {
    "": "—", "transmissora": "Transmissora", "distribuidora": "Distribuidora", "empreiteira": "Empreiteira",
    "construtora": "Construtora", "eolica": "Eólica", "solar": "Solar", "epc": "EPC",
    "industrial": "Industrial", "engenharia": "Engenharia",
}

STATUS_PEDIDO = {
    "aberta": "Aberta", "aprovacao": "Aguardando Aprovação", "aprovada": "Aprovada", "entregue": "Entregue",
    "recebida": "Recebida", "encerrada": "Encerrada", "cancelada": "Cancelada",
}
TIPO_ITEM = {"material": "📦 Material", "equipamento": "🔧 Equipamento", "veiculo": "🚗 Veículo", "software": "💻 Software", "outro": "📁 Outro"}
TIPO_SERVICO = {"servico": "Serviço", "produto": "Produto", "ambos": "Ambos"}

TIPO_DOCUMENTO = {
    "contrato": "Contratos", "empresa": "Doc. Empresa", "seguro": "Seguros", "funcionario": "Doc. Funcionários",
    "cat": "CATs", "art": "ARTs", "procedimento": "Procedimentos", "medicao": "Medições", "nota": "Notas Fiscais",
    "proposta": "Propostas", "outro": "Outros",
}

REGIME = {"clt": "CLT", "pj": "PJ", "estagio": "Estágio", "autonomo": "Autônomo", "temporario": "Temporário"}
ESTADO_CIVIL = {"": "—", "solteiro": "Solteiro(a)", "casado": "Casado(a)", "divorciado": "Divorciado(a)", "viuvo": "Viúvo(a)", "uniao_estavel": "União Estável"}
STATUS_COLAB = {"ativo": "Ativo", "afastado": "Afastado", "ferias": "Em Férias", "desligado": "Desligado"}
SEXO = {"": "—", "M": "Masculino", "F": "Feminino", "O": "Outro"}
STATUS_FERIAS = {"agendada": "Agendada", "aprovada": "Aprovada", "em_gozo": "Em Gozo", "concluida": "Concluída", "cancelada": "Cancelada"}

UF = {"": "—", **{u: u for u in "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()}}
