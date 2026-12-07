-- ============================================================================
-- Migration 0002: Seeds iniciais (Papéis, Classes Psicotrópicas ATC/DDD, Fontes)
-- ============================================================================

INSERT INTO papeis (codigo, nome, descricao) VALUES
    ('paciente', 'Paciente', 'Titular do histórico longitudinal; consulta seu perfil e responde acompanhamentos.'),
    ('profissional', 'Profissional de Saúde', 'Acesso clínico condicionado a vínculo ativo, categoria, profissão e habilitação.'),
    ('administrador', 'Administrador', 'Gestão operacional, vínculos, questionários e auditoria sem acesso irrestrito a dados clínicos.'),
    ('administrador_tecnico', 'Administrador Técnico', 'Operação técnica e parâmetros de sistema.')
ON CONFLICT (codigo) DO NOTHING;

-- Escopo clínico inicial: exclusivamente psicotrópicos (ATC N05 e N06)
INSERT INTO classes_medicamentos (codigo_atc, nome, escopo_psicotropico, descricao) VALUES
    ('N05A', 'Antipsicóticos', TRUE, 'Classe terapêutica ATC N05A'),
    ('N05B', 'Ansiolíticos', TRUE, 'Classe terapêutica ATC N05B'),
    ('N05C', 'Hipnóticos e sedativos', TRUE, 'Classe terapêutica ATC N05C'),
    ('N06A', 'Antidepressivos', TRUE, 'Classe terapêutica ATC N06A'),
    ('N06B', 'Psicoestimulantes e nootrópicos', TRUE, 'Classe terapêutica ATC N06B'),
    ('N03A', 'Antiepilépticos / Estabilizadores do humor', TRUE, 'Classe ATC N03A quando em escopo psicotrópico')
ON CONFLICT (codigo_atc) DO NOTHING;

-- Fontes clínicas de referência (licença/validação controlada pela equipe)
INSERT INTO fontes_clinicas (nome, versao, url_referencia, licenca_validada, ativo) VALUES
    ('ANVISA Bulário Eletrônico', '2026.1', 'https://consultas.anvisa.gov.br/#/bulario/', TRUE, TRUE),
    ('OMS ATC/DDD Index', '2026', 'https://atcddd.fhi.no/atc_ddd_index/', TRUE, TRUE),
    ('DailyMed NLM', '2026.1', 'https://dailymed.nlm.nih.gov/dailymed/', TRUE, TRUE),
    ('DDInter 2.0', '2.0', 'https://pubmed.ncbi.nlm.nih.gov/39180399/', FALSE, FALSE),
    ('CredibleMeds', '2026', 'https://crediblemeds.org/', FALSE, FALSE)
ON CONFLICT (nome, versao) DO NOTHING;

-- Termos LGPD separados por finalidade (sem checkbox único genérico)
INSERT INTO termos_consentimento (tipo, versao, base_legal, conteudo) VALUES
    ('termo_uso', '1.0', 'Execução de contrato / Procedimentos preliminares', 'Regras gerais de utilização da plataforma alento.'),
    ('aviso_privacidade', '1.0', 'Transparência (Art. 9º LGPD)', 'Informações sobre tratamento de dados pessoais e direitos do titular.'),
    ('dados_saude', '1.0', 'Tutela da saúde / Consentimento destacado (Art. 11 LGPD)', 'Tratamento de dados pessoais sensíveis de saúde para acompanhamento terapêutico.'),
    ('compartilhamento_assistencial', '1.0', 'Tutela da saúde / Autorização específica', 'Compartilhamento do histórico longitudinal entre profissionais autorizados mediante vínculo.'),
    ('responsabilidade_profissional', '1.0', 'Obrigação legal e sigilo profissional', 'Termo de sigilo, rastreabilidade e responsabilidade clínica do profissional.'),
    ('responsabilidade_administrativa', '1.0', 'Segurança e controle de acesso', 'Limites operacionais e proibição de acesso irrestrito ao conteúdo clínico.')
ON CONFLICT (tipo, versao) DO NOTHING;
