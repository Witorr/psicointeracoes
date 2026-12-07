from enum import Enum
from typing import Dict, Set
from fastapi import HTTPException, status

from app.core.keycloak import AuthenticatedPrincipal


class Role(str, Enum):
    PACIENTE = "paciente"
    PROFISSIONAL = "profissional"
    ADMINISTRADOR = "administrador"
    ADMINISTRADOR_TECNICO = "administrador_tecnico"


class ProfessionalCategory(str, Enum):
    PSIQUIATRA = "psiquiatra"
    PSICOLOGO = "psicologo"
    FARMACEUTICO = "farmaceutico"
    ENFERMEIRO = "enfermeiro"
    CLINICO_GERAL = "clinico_geral"
    ESPECIALISTA = "especialista"


class ClinicalAction(str, Enum):
    VIEW_PATIENT_DEMOGRAPHICS = "view_patient_demographics"
    VIEW_HISTORY = "view_history"
    VIEW_QUESTIONNAIRE_RESPONSES = "view_questionnaire_responses"
    RECORD_OWN_EVOLUTION = "record_own_evolution"
    VIEW_OTHER_EVOLUTIONS = "view_other_evolutions"
    VIEW_MEDICATIONS_IN_USE = "view_medications_in_use"
    CREATE_PRESCRIPTION = "create_prescription"
    UPDATE_TREATMENT = "update_treatment"
    RECORD_MEDICATION_RECONCILIATION = "record_medication_reconciliation"
    RECORD_ADVERSE_EFFECTS = "record_adverse_effects"
    CHECK_INTERACTIONS = "check_interactions"
    RECORD_CARE_PLAN = "record_care_plan"
    CONFIGURE_SCHEDULE_FREQUENCY = "configure_schedule_frequency"
    ACCESS_CLINICAL_ALERTS = "access_clinical_alerts"
    EDIT_PROJECT_QUESTIONNAIRES = "edit_project_questionnaires"


# Matriz inicial de permissões por categoria profissional (item 2.2)
BASE_CATEGORY_PERMISSIONS: Dict[ProfessionalCategory, Set[ClinicalAction]] = {
    ProfessionalCategory.PSIQUIATRA: {
        ClinicalAction.VIEW_PATIENT_DEMOGRAPHICS,
        ClinicalAction.VIEW_HISTORY,
        ClinicalAction.VIEW_QUESTIONNAIRE_RESPONSES,
        ClinicalAction.RECORD_OWN_EVOLUTION,
        ClinicalAction.VIEW_OTHER_EVOLUTIONS,
        ClinicalAction.VIEW_MEDICATIONS_IN_USE,
        ClinicalAction.CREATE_PRESCRIPTION,
        ClinicalAction.UPDATE_TREATMENT,
        ClinicalAction.RECORD_MEDICATION_RECONCILIATION,
        ClinicalAction.RECORD_ADVERSE_EFFECTS,
        ClinicalAction.CHECK_INTERACTIONS,
        ClinicalAction.RECORD_CARE_PLAN,
        ClinicalAction.CONFIGURE_SCHEDULE_FREQUENCY,
        ClinicalAction.ACCESS_CLINICAL_ALERTS,
    },
    ProfessionalCategory.PSICOLOGO: {
        ClinicalAction.VIEW_PATIENT_DEMOGRAPHICS,
        ClinicalAction.VIEW_HISTORY,
        ClinicalAction.VIEW_QUESTIONNAIRE_RESPONSES,
        ClinicalAction.RECORD_OWN_EVOLUTION,
        ClinicalAction.VIEW_OTHER_EVOLUTIONS,
        ClinicalAction.VIEW_MEDICATIONS_IN_USE,
        ClinicalAction.RECORD_ADVERSE_EFFECTS,
        ClinicalAction.CHECK_INTERACTIONS,
        ClinicalAction.RECORD_CARE_PLAN,
        ClinicalAction.CONFIGURE_SCHEDULE_FREQUENCY,
        ClinicalAction.ACCESS_CLINICAL_ALERTS,
    },
    ProfessionalCategory.FARMACEUTICO: {
        ClinicalAction.VIEW_PATIENT_DEMOGRAPHICS,
        ClinicalAction.VIEW_HISTORY,
        ClinicalAction.VIEW_QUESTIONNAIRE_RESPONSES,
        ClinicalAction.RECORD_OWN_EVOLUTION,
        ClinicalAction.VIEW_OTHER_EVOLUTIONS,
        ClinicalAction.VIEW_MEDICATIONS_IN_USE,
        ClinicalAction.RECORD_MEDICATION_RECONCILIATION,
        ClinicalAction.RECORD_ADVERSE_EFFECTS,
        ClinicalAction.CHECK_INTERACTIONS,
        ClinicalAction.RECORD_CARE_PLAN,
        ClinicalAction.ACCESS_CLINICAL_ALERTS,
    },
    ProfessionalCategory.ENFERMEIRO: {
        ClinicalAction.VIEW_PATIENT_DEMOGRAPHICS,
        ClinicalAction.VIEW_HISTORY,
        ClinicalAction.VIEW_QUESTIONNAIRE_RESPONSES,
        ClinicalAction.RECORD_OWN_EVOLUTION,
        ClinicalAction.VIEW_OTHER_EVOLUTIONS,
        ClinicalAction.VIEW_MEDICATIONS_IN_USE,
        ClinicalAction.RECORD_MEDICATION_RECONCILIATION,
        ClinicalAction.RECORD_ADVERSE_EFFECTS,
        ClinicalAction.CHECK_INTERACTIONS,
        ClinicalAction.RECORD_CARE_PLAN,
        ClinicalAction.ACCESS_CLINICAL_ALERTS,
    },
    ProfessionalCategory.CLINICO_GERAL: {
        ClinicalAction.VIEW_PATIENT_DEMOGRAPHICS,
        ClinicalAction.VIEW_HISTORY,
        ClinicalAction.VIEW_QUESTIONNAIRE_RESPONSES,
        ClinicalAction.RECORD_OWN_EVOLUTION,
        ClinicalAction.VIEW_OTHER_EVOLUTIONS,
        ClinicalAction.VIEW_MEDICATIONS_IN_USE,
        ClinicalAction.CREATE_PRESCRIPTION,
        ClinicalAction.UPDATE_TREATMENT,
        ClinicalAction.RECORD_MEDICATION_RECONCILIATION,
        ClinicalAction.RECORD_ADVERSE_EFFECTS,
        ClinicalAction.CHECK_INTERACTIONS,
        ClinicalAction.RECORD_CARE_PLAN,
        ClinicalAction.CONFIGURE_SCHEDULE_FREQUENCY,
        ClinicalAction.ACCESS_CLINICAL_ALERTS,
    },
    ProfessionalCategory.ESPECIALISTA: {
        ClinicalAction.VIEW_PATIENT_DEMOGRAPHICS,
        ClinicalAction.VIEW_HISTORY,
        ClinicalAction.VIEW_QUESTIONNAIRE_RESPONSES,
        ClinicalAction.RECORD_OWN_EVOLUTION,
        ClinicalAction.VIEW_OTHER_EVOLUTIONS,
        ClinicalAction.VIEW_MEDICATIONS_IN_USE,
        ClinicalAction.RECORD_ADVERSE_EFFECTS,
        ClinicalAction.CHECK_INTERACTIONS,
        ClinicalAction.RECORD_CARE_PLAN,
        ClinicalAction.ACCESS_CLINICAL_ALERTS,
    },
}


def authorize_clinical_action(
    principal: AuthenticatedPrincipal,
    action: ClinicalAction,
    *,
    has_active_link: bool,
) -> None:
    """
    Aplica RBAC + ABAC para ações clínicas:
    - Administrador não tem acesso irrestrito ao conteúdo clínico.
    - Profissional precisa de situação cadastral ativa e vínculo ativo com o paciente.
    - Categoria 'especialista' exige profissao_origem e especialidade, e NÃO concede prescrição
      automaticamente sem habilitação explícita.
    """
    if Role.PROFISSIONAL.value not in principal.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso clínico restrito a profissionais de saúde autorizados.",
        )

    if principal.situacao_cadastral != "ativo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Situação cadastral do profissional não está ativa.",
        )

    if not has_active_link:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Profissional não possui vínculo ativo ou autorização válida para este paciente.",
        )

    if not principal.categoria_profissional:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Categoria profissional não informada.",
        )

    try:
        category = ProfessionalCategory(principal.categoria_profissional)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Categoria profissional desconhecida.",
        ) from exc

    if category == ProfessionalCategory.ESPECIALISTA and (
        not principal.profissao_origem or not principal.especialidade
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Categoria 'especialista' exige profissão de origem e especialidade cadastradas.",
        )

    allowed = set(BASE_CATEGORY_PERMISSIONS.get(category, set()))

    # Ações restritas dependem de habilitação explícita / profissão de origem
    if action in {ClinicalAction.CREATE_PRESCRIPTION, ClinicalAction.UPDATE_TREATMENT}:
        if category == ProfessionalCategory.ESPECIALISTA:
            if (
                principal.profissao_origem == "medico"
                and "prescricao_habilitada" in principal.habilitacoes_adicionais
            ):
                allowed.add(action)
        elif category in {ProfessionalCategory.FARMACEUTICO, ProfessionalCategory.ENFERMEIRO}:
            if "prescricao_protocolo" in principal.habilitacoes_adicionais:
                allowed.add(action)

    if action not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Ação '{action.value}' não permitida para a categoria '{category.value}'.",
        )
