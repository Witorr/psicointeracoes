-- ============================================================================
-- Migration 0003: Supabase Row Level Security (RLS) e Proteção de Imutabilidade
-- ============================================================================

-- Habilita RLS nas tabelas clínicas e de auditoria (acesso via backend service_role
-- autenticado pelo Keycloak + RBAC/ABAC, bloqueando acesso direto anônimo).
ALTER TABLE usuarios ENABLE ROW LEVEL SECURITY;
ALTER TABLE pacientes ENABLE ROW LEVEL SECURITY;
ALTER TABLE profissionais ENABLE ROW LEVEL SECURITY;
ALTER TABLE vinculos_profissionais ENABLE ROW LEVEL SECURITY;
ALTER TABLE tratamentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE tratamento_medicamentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE historico_medicamentos ENABLE ROW LEVEL SECURITY;
ALTER TABLE respostas_questionario ENABLE ROW LEVEL SECURITY;
ALTER TABLE registros_acompanhamento ENABLE ROW LEVEL SECURITY;
ALTER TABLE eventos_clinicos ENABLE ROW LEVEL SECURITY;
ALTER TABLE anotacoes_profissionais ENABLE ROW LEVEL SECURITY;
ALTER TABLE alertas ENABLE ROW LEVEL SECURITY;
ALTER TABLE auditoria_acessos ENABLE ROW LEVEL SECURITY;
ALTER TABLE auditoria_alteracoes ENABLE ROW LEVEL SECURITY;

-- Função auxiliar para bloquear DELETE em tabelas imutáveis (histórico e auditoria)
CREATE OR REPLACE FUNCTION impedir_exclusao_registro()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Exclusão física não permitida em registros históricos ou de auditoria (%).', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_no_delete_historico_medicamentos ON historico_medicamentos;
CREATE TRIGGER trg_no_delete_historico_medicamentos
    BEFORE DELETE ON historico_medicamentos
    FOR EACH ROW EXECUTE FUNCTION impedir_exclusao_registro();

DROP TRIGGER IF EXISTS trg_no_delete_registros_acompanhamento ON registros_acompanhamento;
CREATE TRIGGER trg_no_delete_registros_acompanhamento
    BEFORE DELETE ON registros_acompanhamento
    FOR EACH ROW EXECUTE FUNCTION impedir_exclusao_registro();

DROP TRIGGER IF EXISTS trg_no_delete_anotacoes_profissionais ON anotacoes_profissionais;
CREATE TRIGGER trg_no_delete_anotacoes_profissionais
    BEFORE DELETE ON anotacoes_profissionais
    FOR EACH ROW EXECUTE FUNCTION impedir_exclusao_registro();

DROP TRIGGER IF EXISTS trg_no_delete_auditoria_acessos ON auditoria_acessos;
CREATE TRIGGER trg_no_delete_auditoria_acessos
    BEFORE DELETE ON auditoria_acessos
    FOR EACH ROW EXECUTE FUNCTION impedir_exclusao_registro();

DROP TRIGGER IF EXISTS trg_no_delete_auditoria_alteracoes ON auditoria_alteracoes;
CREATE TRIGGER trg_no_delete_auditoria_alteracoes
    BEFORE DELETE ON auditoria_alteracoes
    FOR EACH ROW EXECUTE FUNCTION impedir_exclusao_registro();
