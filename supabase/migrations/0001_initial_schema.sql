-- ============================================================================
-- Plataforma Integrada de Acompanhamento Terapêutico, Monitoramento Clínico
-- e Segurança Medicamentosa (alento)
-- Migration 0001: Schema inicial completo (Supabase / PostgreSQL 15+)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- 1. IDENTIDADE E PAPÉIS
-- ============================================================================

CREATE TABLE IF NOT EXISTS usuarios (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    keycloak_sub TEXT UNIQUE NOT NULL,
    email_hash TEXT UNIQUE NOT NULL,
    email_cifrado TEXT NOT NULL,
    nome_cifrado TEXT NOT NULL,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    mfa_habilitado BOOLEAN NOT NULL DEFAULT FALSE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS papeis (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo TEXT UNIQUE NOT NULL, -- paciente, profissional, administrador, administrador_tecnico
    nome TEXT NOT NULL,
    descricao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS usuarios_papeis (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    papel_id UUID NOT NULL REFERENCES papeis(id) ON DELETE RESTRICT,
    atribuido_por UUID REFERENCES usuarios(id),
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (usuario_id, papel_id)
);

CREATE TABLE IF NOT EXISTS pacientes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID UNIQUE NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    cpf_hash TEXT UNIQUE NOT NULL,
    cpf_cifrado TEXT NOT NULL,
    telefone_cifrado TEXT,
    data_nascimento DATE,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS profissionais (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID UNIQUE NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    categoria_profissional TEXT NOT NULL CHECK (
        categoria_profissional IN (
            'psiquiatra',
            'psicologo',
            'farmaceutico',
            'enfermeiro',
            'clinico_geral',
            'especialista'
        )
    ),
    profissao_origem TEXT NOT NULL,       -- ex.: medico, psicologo, farmaceutico, enfermeiro
    especialidade TEXT,                   -- obrigatória na aplicação quando categoria = 'especialista'
    registro_profissional TEXT NOT NULL,  -- CRM, CRP, CRF, COREN
    uf_registro CHAR(2) NOT NULL,
    situacao_cadastral TEXT NOT NULL DEFAULT 'pendente' CHECK (
        situacao_cadastral IN ('pendente', 'ativo', 'suspenso', 'inativo')
    ),
    habilitacoes_adicionais JSONB NOT NULL DEFAULT '[]'::jsonb,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (registro_profissional, uf_registro)
);

CREATE TABLE IF NOT EXISTS administradores (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID UNIQUE NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    tipo_administrador TEXT NOT NULL DEFAULT 'operacional' CHECK (
        tipo_administrador IN ('operacional', 'tecnico')
    ),
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 2. GESTÃO DE ACESSO E VÍNCULOS (N:N sem perda de histórico)
-- ============================================================================

CREATE TABLE IF NOT EXISTS vinculos_profissionais (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    profissional_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'ativo' CHECK (
        status IN ('ativo', 'suspenso', 'encerrado')
    ),
    escopo_acesso JSONB NOT NULL DEFAULT '{"historico": true, "medicamentos": true}'::jsonb,
    data_inicio TIMESTAMPTZ NOT NULL DEFAULT now(),
    data_encerramento TIMESTAMPTZ,
    criado_por UUID NOT NULL REFERENCES usuarios(id),
    encerrado_por UUID REFERENCES usuarios(id),
    motivo_encerramento TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_vinculos_paciente_ativo
    ON vinculos_profissionais(paciente_id, profissional_id, status);

CREATE TABLE IF NOT EXISTS solicitacoes_vinculo (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    profissional_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    solicitado_por UUID NOT NULL REFERENCES usuarios(id),
    justificativa TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente' CHECK (
        status IN ('pendente', 'aprovada', 'rejeitada', 'cancelada')
    ),
    analisado_por UUID REFERENCES usuarios(id),
    analisado_em TIMESTAMPTZ,
    motivo_decisao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS autorizacoes_acesso (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vinculo_id UUID NOT NULL REFERENCES vinculos_profissionais(id) ON DELETE RESTRICT,
    recurso TEXT NOT NULL,
    acao TEXT NOT NULL,
    permitido BOOLEAN NOT NULL DEFAULT TRUE,
    valido_ate TIMESTAMPTZ,
    concedido_por UUID NOT NULL REFERENCES usuarios(id),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS historico_vinculos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vinculo_id UUID NOT NULL REFERENCES vinculos_profissionais(id) ON DELETE RESTRICT,
    evento TEXT NOT NULL,
    estado_anterior JSONB,
    estado_novo JSONB,
    ator_id UUID NOT NULL REFERENCES usuarios(id),
    observacao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 3. MEDICAMENTOS E TRATAMENTOS (Escopo inicial: Psicotrópicos)
-- ============================================================================

CREATE TABLE IF NOT EXISTS classes_medicamentos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo_atc TEXT UNIQUE NOT NULL,
    nome TEXT NOT NULL,
    escopo_psicotropico BOOLEAN NOT NULL DEFAULT TRUE,
    descricao TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS medicamentos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    principio_ativo TEXT NOT NULL,
    nome_comercial TEXT,
    codigo_atc TEXT NOT NULL,
    forma_farmaceutica TEXT NOT NULL,
    concentracao TEXT NOT NULL,
    via_administracao TEXT NOT NULL,
    situacao_registro_brasil TEXT NOT NULL DEFAULT 'ativo',
    bula_referencia_url TEXT,
    bula_atualizada_em DATE,
    contraindicacoes_resumo TEXT,
    advertencias_resumo TEXT,
    fonte_validacao TEXT NOT NULL DEFAULT 'ANVISA/ATC-DDD',
    validado_clinicamente_em TIMESTAMPTZ,
    versao INTEGER NOT NULL DEFAULT 1,
    escopo_psicotropico BOOLEAN NOT NULL DEFAULT TRUE,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    cadastrado_por UUID REFERENCES profissionais(id),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS medicamentos_classes (
    medicamento_id UUID NOT NULL REFERENCES medicamentos(id) ON DELETE RESTRICT,
    classe_id UUID NOT NULL REFERENCES classes_medicamentos(id) ON DELETE RESTRICT,
    PRIMARY KEY (medicamento_id, classe_id)
);

CREATE TABLE IF NOT EXISTS tratamentos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    profissional_responsavel_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'ativo' CHECK (
        status IN ('ativo', 'suspenso', 'encerrado')
    ),
    data_inicio DATE NOT NULL,
    data_encerramento DATE,
    observacoes_cifradas TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tratamento_medicamentos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tratamento_id UUID NOT NULL REFERENCES tratamentos(id) ON DELETE RESTRICT,
    medicamento_id UUID NOT NULL REFERENCES medicamentos(id) ON DELETE RESTRICT,
    dose TEXT NOT NULL,
    frequencia TEXT NOT NULL,
    data_inicio DATE NOT NULL,
    data_encerramento DATE,
    profissional_id UUID NOT NULL REFERENCES profissionais(id),
    visivel_paciente BOOLEAN NOT NULL DEFAULT TRUE,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS historico_medicamentos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tratamento_medicamento_id UUID NOT NULL REFERENCES tratamento_medicamentos(id) ON DELETE RESTRICT,
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    profissional_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    tipo_alteracao TEXT NOT NULL, -- inclusao, ajuste_dose, ajuste_frequencia, suspensao, encerramento
    dados_anteriores JSONB,
    dados_novos JSONB NOT NULL,
    justificativa TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 4. INTERAÇÕES MEDICAMENTOSAS
-- ============================================================================

CREATE TABLE IF NOT EXISTS fontes_clinicas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nome TEXT NOT NULL, -- ANVISA, ATC/DDD, DailyMed, DDInter 2.0, DrugBank, CredibleMeds
    versao TEXT NOT NULL,
    url_referencia TEXT,
    licenca_validada BOOLEAN NOT NULL DEFAULT FALSE,
    atualizada_em DATE,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (nome, versao)
);

CREATE TABLE IF NOT EXISTS interacoes_medicamentosas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    principio_ativo_a TEXT NOT NULL,
    principio_ativo_b TEXT NOT NULL,
    tipo_interacao TEXT NOT NULL CHECK (
        tipo_interacao IN ('farmacocinetica', 'farmacodinamica', 'duplicidade_terapeutica', 'alimento', 'condicao_clinica')
    ),
    gravidade TEXT NOT NULL CHECK (
        gravidade IN ('contraindicada', 'grave', 'moderada', 'leve')
    ),
    mecanismo TEXT,
    risco_clinico TEXT NOT NULL,
    conduta_monitoramento TEXT,
    evidencia_cientifica TEXT,
    fonte_id UUID NOT NULL REFERENCES fontes_clinicas(id) ON DELETE RESTRICT,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS consultas_interacao (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID REFERENCES pacientes(id) ON DELETE RESTRICT,
    profissional_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS itens_consulta_interacao (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    consulta_id UUID NOT NULL REFERENCES consultas_interacao(id) ON DELETE RESTRICT,
    medicamento_id UUID REFERENCES medicamentos(id),
    principio_ativo TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resultados_interacao (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    consulta_id UUID NOT NULL REFERENCES consultas_interacao(id) ON DELETE RESTRICT,
    interacao_id UUID REFERENCES interacoes_medicamentosas(id),
    gravidade TEXT NOT NULL,
    resumo TEXT NOT NULL,
    fonte_nome TEXT NOT NULL,
    fonte_versao TEXT NOT NULL,
    aviso_nao_ausencia_risco TEXT NOT NULL DEFAULT 'Ausência de interação identificada na base consultada não significa ausência de risco.',
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 5. QUESTIONÁRIOS, VERSÕES E RESPOSTAS
-- ============================================================================

CREATE TABLE IF NOT EXISTS questionarios (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo TEXT UNIQUE NOT NULL, -- ex: PHQ-9, GAD-7, C-SSRS, WHO-5, MDQ, ISI
    titulo TEXT NOT NULL,
    descricao TEXT,
    criado_por UUID REFERENCES usuarios(id),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS questionario_versoes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    questionario_id UUID NOT NULL REFERENCES questionarios(id) ON DELETE RESTRICT,
    versao INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'rascunho' CHECK (
        status IN ('rascunho', 'em_validacao', 'publicada', 'desativada')
    ),
    validado_clinicamente_por UUID REFERENCES profissionais(id),
    validado_em TIMESTAMPTZ,
    publicado_em TIMESTAMPTZ,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (questionario_id, versao)
);

CREATE TABLE IF NOT EXISTS perguntas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    versao_id UUID NOT NULL REFERENCES questionario_versoes(id) ON DELETE RESTRICT,
    ordem INTEGER NOT NULL,
    etapa INTEGER NOT NULL DEFAULT 1,
    enunciado TEXT NOT NULL,
    tipo_resposta TEXT NOT NULL CHECK (
        tipo_resposta IN ('escolha_unica', 'multipla_escolha', 'escala', 'texto_livre', 'booleano')
    ),
    obrigatoria BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS opcoes_resposta (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pergunta_id UUID NOT NULL REFERENCES perguntas(id) ON DELETE RESTRICT,
    ordem INTEGER NOT NULL,
    rotulo TEXT NOT NULL,
    valor_referencia TEXT
);

CREATE TABLE IF NOT EXISTS sessoes_acompanhamento (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    versao_id UUID NOT NULL REFERENCES questionario_versoes(id) ON DELETE RESTRICT,
    iniciada_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    concluida_em TIMESTAMPTZ,
    status TEXT NOT NULL DEFAULT 'em_andamento' CHECK (
        status IN ('em_andamento', 'concluida', 'expirada')
    )
);

CREATE TABLE IF NOT EXISTS respostas_questionario (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sessao_id UUID NOT NULL REFERENCES sessoes_acompanhamento(id) ON DELETE RESTRICT,
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    pergunta_id UUID NOT NULL REFERENCES perguntas(id) ON DELETE RESTRICT,
    resposta_cifrada TEXT NOT NULL,
    respondido_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 6. PROGRAMAÇÃO E AGENDAMENTOS
-- ============================================================================

CREATE TABLE IF NOT EXISTS programacoes_acompanhamento (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    profissional_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    versao_id UUID NOT NULL REFERENCES questionario_versoes(id) ON DELETE RESTRICT,
    frequencia_dias INTEGER NOT NULL CHECK (frequencia_dias > 0),
    data_inicio DATE NOT NULL,
    data_encerramento DATE,
    proxima_execucao TIMESTAMPTZ NOT NULL,
    justificativa TEXT,
    status TEXT NOT NULL DEFAULT 'ativa' CHECK (
        status IN ('ativa', 'pausada', 'encerrada')
    ),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS agendamentos_questionarios (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    programacao_id UUID NOT NULL REFERENCES programacoes_acompanhamento(id) ON DELETE RESTRICT,
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    data_prevista TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente' CHECK (
        status IN ('pendente', 'concluido', 'atrasado', 'reprogramado', 'cancelado')
    ),
    sessao_id UUID REFERENCES sessoes_acompanhamento(id),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 7. ATIVIDADES INTERATIVAS
-- ============================================================================

CREATE TABLE IF NOT EXISTS atividades (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    titulo TEXT NOT NULL,
    descricao TEXT,
    tipo TEXT NOT NULL,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS progresso_atividades (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    atividade_id UUID NOT NULL REFERENCES atividades(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'iniciada',
    detalhes_cifrados TEXT,
    registrado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 8. HISTÓRICO LONGITUDINAL (Imutável, centrado no paciente)
-- ============================================================================

CREATE TABLE IF NOT EXISTS registros_acompanhamento (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    origem_tipo TEXT NOT NULL CHECK (origem_tipo IN ('paciente', 'profissional', 'sistema')),
    origem_usuario_id UUID REFERENCES usuarios(id),
    categoria TEXT NOT NULL, -- sintoma, adaptacao_medicamentosa, efeito_adverso, adesao
    conteudo_cifrado TEXT NOT NULL,
    visivel_paciente BOOLEAN NOT NULL DEFAULT TRUE,
    ocorrido_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS eventos_clinicos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    tipo_evento TEXT NOT NULL,
    referencia_id UUID,
    origem_usuario_id UUID REFERENCES usuarios(id),
    resumo_cifrado TEXT NOT NULL,
    ocorrido_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS anotacoes_profissionais (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    profissional_id UUID NOT NULL REFERENCES profissionais(id) ON DELETE RESTRICT,
    versao INTEGER NOT NULL DEFAULT 1,
    registro_pai_id UUID REFERENCES anotacoes_profissionais(id), -- adendo/nova versão; nunca sobrescrever
    assinado BOOLEAN NOT NULL DEFAULT TRUE,
    conteudo_cifrado TEXT NOT NULL,
    visivel_paciente BOOLEAN NOT NULL DEFAULT FALSE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 9. ALERTAS E NOTIFICAÇÕES
-- ============================================================================

CREATE TABLE IF NOT EXISTS regras_alertas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo TEXT UNIQUE NOT NULL,
    categoria TEXT NOT NULL CHECK (
        categoria IN ('seguranca_imediata', 'mudanca_clinica', 'acompanhamento_farmacologico', 'operacional')
    ),
    gravidade TEXT NOT NULL CHECK (gravidade IN ('critica', 'alta', 'media', 'normal')),
    criterio_json JSONB NOT NULL,
    versao INTEGER NOT NULL DEFAULT 1,
    validado_por UUID REFERENCES profissionais(id),
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS alertas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    paciente_id UUID NOT NULL REFERENCES pacientes(id) ON DELETE RESTRICT,
    destinatario_usuario_id UUID REFERENCES usuarios(id),
    regra_id UUID REFERENCES regras_alertas(id),
    categoria TEXT NOT NULL,
    gravidade TEXT NOT NULL,
    descricao TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'gerado' CHECK (
        status IN ('gerado', 'enviado', 'recebido', 'visualizado', 'tratado')
    ),
    gerado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    tratado_por UUID REFERENCES usuarios(id),
    tratado_em TIMESTAMPTZ,
    justificativa_tratativa TEXT
);

CREATE TABLE IF NOT EXISTS notificacoes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    alerta_id UUID REFERENCES alertas(id) ON DELETE RESTRICT,
    destinatario_usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    canal TEXT NOT NULL, -- painel, push, email
    titulo TEXT NOT NULL,
    mensagem TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendente',
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS historico_notificacoes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    notificacao_id UUID NOT NULL REFERENCES notificacoes(id) ON DELETE RESTRICT,
    status TEXT NOT NULL,
    detalhe TEXT,
    registrado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 10. AUDITORIA E CONSENTIMENTOS LGPD
-- ============================================================================

CREATE TABLE IF NOT EXISTS auditoria_acessos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID REFERENCES usuarios(id),
    paciente_id UUID REFERENCES pacientes(id),
    recurso TEXT NOT NULL,
    acao TEXT NOT NULL,
    permitido BOOLEAN NOT NULL,
    motivo TEXT,
    ip_origem TEXT,
    user_agent TEXT,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS auditoria_alteracoes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID REFERENCES usuarios(id),
    entidade TEXT NOT NULL,
    entidade_id UUID NOT NULL,
    operacao TEXT NOT NULL,
    antes JSONB,
    depois JSONB,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS historico_permissoes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_alvo_id UUID NOT NULL REFERENCES usuarios(id),
    alterado_por UUID NOT NULL REFERENCES usuarios(id),
    detalhes JSONB NOT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS termos_consentimento (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo TEXT NOT NULL CHECK (
        tipo IN (
            'termo_uso',
            'aviso_privacidade',
            'dados_saude',
            'compartilhamento_assistencial',
            'responsabilidade_profissional',
            'responsabilidade_administrativa',
            'pesquisa_uso_secundario'
        )
    ),
    versao TEXT NOT NULL,
    base_legal TEXT NOT NULL,
    conteudo TEXT NOT NULL,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tipo, versao)
);

CREATE TABLE IF NOT EXISTS registros_consentimento (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id UUID NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    termo_id UUID NOT NULL REFERENCES termos_consentimento(id) ON DELETE RESTRICT,
    aceito BOOLEAN NOT NULL,
    ip_origem TEXT,
    registrado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    revogado_em TIMESTAMPTZ
);
