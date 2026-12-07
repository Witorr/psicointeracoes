-- Distinguish patient-initiated requests from requests that require the
-- patient's explicit confirmation. Existing requests retain their origin.
ALTER TABLE solicitacoes_vinculo
    ADD COLUMN IF NOT EXISTS origem TEXT NOT NULL DEFAULT 'paciente';

ALTER TABLE solicitacoes_vinculo
    DROP CONSTRAINT IF EXISTS solicitacoes_vinculo_origem_check;

ALTER TABLE solicitacoes_vinculo
    ADD CONSTRAINT solicitacoes_vinculo_origem_check
    CHECK (origem IN ('paciente', 'profissional'));

CREATE INDEX IF NOT EXISTS idx_solicitacoes_vinculo_paciente_pendentes
    ON solicitacoes_vinculo(paciente_id, status, origem)
    WHERE status = 'pendente';

CREATE UNIQUE INDEX IF NOT EXISTS uq_solicitacoes_vinculo_profissional_pendente
    ON solicitacoes_vinculo(paciente_id, profissional_id, solicitado_por)
    WHERE status = 'pendente' AND origem = 'profissional';

-- Called only by the trusted backend after validating the patient's token.
-- The request row is locked so confirmation and link activation commit together.
CREATE OR REPLACE FUNCTION decidir_vinculo_profissional(
    p_solicitacao_id UUID,
    p_paciente_id UUID,
    p_usuario_id UUID,
    p_decisao TEXT
)
RETURNS TABLE (solicitacao_id UUID, decisao_status TEXT, vinculo_id UUID)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE
    pedido solicitacoes_vinculo%ROWTYPE;
    link_id UUID;
BEGIN
    IF p_decisao NOT IN ('aprovada', 'rejeitada') THEN
        RAISE EXCEPTION 'Decisão inválida.';
    END IF;

    SELECT s.* INTO pedido
    FROM solicitacoes_vinculo s
    WHERE s.id = p_solicitacao_id
      AND s.paciente_id = p_paciente_id
      AND s.status = 'pendente'
      AND s.origem = 'profissional'
    FOR UPDATE;
    IF NOT FOUND THEN RETURN; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pacientes p
        WHERE p.id = p_paciente_id AND p.usuario_id = p_usuario_id AND p.ativo = TRUE
    ) THEN RETURN; END IF;

    IF p_decisao = 'aprovada' THEN
        IF NOT EXISTS (
            SELECT 1 FROM profissionais p
            WHERE p.id = pedido.profissional_id AND p.situacao_cadastral = 'ativo'
        ) THEN
            RAISE EXCEPTION 'O profissional não está ativo para receber este vínculo.';
        END IF;
        SELECT v.id INTO link_id
        FROM vinculos_profissionais v
        WHERE v.paciente_id = p_paciente_id
          AND v.profissional_id = pedido.profissional_id
          AND v.status = 'ativo'
        LIMIT 1;
        IF link_id IS NULL THEN
            INSERT INTO vinculos_profissionais (paciente_id, profissional_id, status, criado_por)
            VALUES (p_paciente_id, pedido.profissional_id, 'ativo', p_usuario_id)
            RETURNING id INTO link_id;
        END IF;
    END IF;

    UPDATE solicitacoes_vinculo s
    SET status = p_decisao,
        analisado_por = p_usuario_id,
        analisado_em = now(),
        motivo_decisao = 'Decisão do paciente'
    WHERE s.id = pedido.id;

    RETURN QUERY SELECT pedido.id, p_decisao, link_id;
END;
$$;

REVOKE ALL ON FUNCTION decidir_vinculo_profissional(UUID, UUID, UUID, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION decidir_vinculo_profissional(UUID, UUID, UUID, TEXT) TO service_role;
