from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.permissions import ClinicalAction, Role, authorize_clinical_action
from app.core.repository import repo

router = APIRouter(prefix="/treatments", tags=["treatments"])


class TreatmentCreateRequest(BaseModel):
    paciente_id: str
    medicamento_id: str
    dose: str
    frequencia: str
    data_inicio: str


class TreatmentUpdateRequest(BaseModel):
    dose: str
    frequencia: str
    justificativa: str


@router.get("/patient/{patient_id}", summary="Consultar tratamentos de paciente autorizado")
async def list_patient_treatments(patient_id: str, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if Role.PACIENTE.value in principal.roles and principal.patient_id == patient_id:
        return {"items": repo.list_patient_treatments(patient_id, visible_only=True)}
    linked = repo.has_active_link(principal.professional_id, patient_id)
    authorize_clinical_action(principal, ClinicalAction.VIEW_MEDICATIONS_IN_USE, has_active_link=linked)
    return {"items": repo.list_patient_treatments(patient_id)}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Registrar tratamento medicamentoso")
async def create_treatment(payload: TreatmentCreateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    linked = repo.has_active_link(principal.professional_id, payload.paciente_id)
    authorize_clinical_action(principal, ClinicalAction.CREATE_PRESCRIPTION, has_active_link=linked)
    if repo.client is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Cadastro de tratamento requer Supabase conectado.")

    medication_rows = repo.client.table("medicamentos").select("id,principio_ativo").eq("id", payload.medicamento_id).eq("ativo", True).limit(1).execute().data or []
    if not medication_rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicamento ativo nao encontrado no catalogo.")
    treatment = repo.client.table("tratamentos").insert({"paciente_id": payload.paciente_id, "profissional_responsavel_id": principal.professional_id, "status": "ativo", "data_inicio": payload.data_inicio}).execute().data[0]
    item = repo.client.table("tratamento_medicamentos").insert({"tratamento_id": treatment["id"], "medicamento_id": payload.medicamento_id, "dose": payload.dose, "frequencia": payload.frequencia, "data_inicio": payload.data_inicio, "profissional_id": principal.professional_id, "visivel_paciente": True, "ativo": True}).execute().data[0]
    repo.client.table("historico_medicamentos").insert({"tratamento_medicamento_id": item["id"], "paciente_id": payload.paciente_id, "profissional_id": principal.professional_id, "tipo_alteracao": "inclusao", "dados_novos": {"dose": payload.dose, "frequencia": payload.frequencia, "medicamento_id": payload.medicamento_id}}).execute()
    repo.log_audit(usuario_id=principal.user_id, recurso="treatments", acao="criar_tratamento", permitido=True, motivo="Tratamento criado", paciente_id=payload.paciente_id)
    return {"id": item["id"], "tratamento_id": treatment["id"], "paciente_id": payload.paciente_id, "medicamento_id": payload.medicamento_id, "principio_ativo": medication_rows[0]["principio_ativo"], "dose": payload.dose, "frequencia": payload.frequencia, "status": "ativo", "historico_alteracoes_preservado": True}


@router.patch("/{treatment_id}", summary="Atualizar prescricao com historico imutavel")
async def update_treatment(treatment_id: str, payload: TreatmentUpdateRequest, principal: AuthenticatedPrincipal = Depends(get_current_principal)):
    if repo.client is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Edicao de tratamento requer Supabase conectado.")
    rows = repo.client.table("tratamento_medicamentos").select("*, tratamento:tratamentos(paciente_id)").eq("id", treatment_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tratamento nao encontrado.")
    row = rows[0]
    patient_id = (row.get("tratamento") or {}).get("paciente_id")
    linked = repo.has_active_link(principal.professional_id, patient_id)
    authorize_clinical_action(principal, ClinicalAction.UPDATE_TREATMENT, has_active_link=linked)
    previous = {"dose": row["dose"], "frequencia": row["frequencia"]}
    repo.client.table("historico_medicamentos").insert({"tratamento_medicamento_id": treatment_id, "paciente_id": patient_id, "profissional_id": principal.professional_id, "tipo_alteracao": "ajuste_dose", "dados_anteriores": previous, "dados_novos": {"dose": payload.dose, "frequencia": payload.frequencia}, "justificativa": payload.justificativa}).execute()
    result = repo.client.table("tratamento_medicamentos").update({"dose": payload.dose, "frequencia": payload.frequencia}).eq("id", treatment_id).execute().data
    repo.log_audit(usuario_id=principal.user_id, recurso="treatments", acao="alterar_tratamento", permitido=True, motivo=payload.justificativa, paciente_id=patient_id)
    return result[0] if result else {"id": treatment_id, "dose": payload.dose, "frequencia": payload.frequencia}
