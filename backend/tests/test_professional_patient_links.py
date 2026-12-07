import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.store import store
from app.main import app


def _principal(*, user_id, role, patient_id=None, professional_id=None):
    return AuthenticatedPrincipal(
        sub=user_id,
        user_id=user_id,
        roles=[role],
        patient_id=patient_id,
        professional_id=professional_id,
        situacao_cadastral="ativo" if professional_id else None,
    )


def test_professional_request_needs_patient_confirmation():
    store.reset()
    store.professionals.append({"id": "prof-1", "situacao_cadastral": "ativo"})
    client = TestClient(app)
    supabase_override = patch("app.core.repository.get_supabase", return_value=None)
    supabase_override.start()
    try:
        app.dependency_overrides[get_current_principal] = lambda: _principal(user_id="user-prof", role="profissional", professional_id="prof-1")
        with patch("app.modules.patients.router.repo.ensure_professional_link_schema"), patch("app.modules.patients.router.repo.find_patient_id_by_email", return_value="patient-1"):
            requested = client.post("/api/v1/patients/professional-link-requests", json={"email": "patient@example.com"})
        assert requested.status_code == 202
        assert store.links == []
        request_id = store.link_requests[0]["id"]

        app.dependency_overrides[get_current_principal] = lambda: _principal(user_id="admin-1", role="administrador")
        admin_attempt = client.post(f"/api/v1/access-management/requests/{request_id}/decision", json={"decisao": "aprovada", "motivo_decisao": "Aprovação administrativa"})
        assert admin_attempt.status_code == 409
        assert store.links == []

        app.dependency_overrides[get_current_principal] = lambda: _principal(user_id="other-patient", role="paciente", patient_id="patient-2")
        wrong_patient = client.post(f"/api/v1/access-management/my-professional-requests/{request_id}/decision", json={"decisao": "aprovada"})
        assert wrong_patient.status_code == 404
        assert store.links == []

        app.dependency_overrides[get_current_principal] = lambda: _principal(user_id="user-patient", role="paciente", patient_id="patient-1")
        accepted = client.post(f"/api/v1/access-management/my-professional-requests/{request_id}/decision", json={"decisao": "aprovada"})
        assert accepted.status_code == 200
        assert accepted.json()["vinculo_criado"] is True
        assert len(store.links) == 1
        assert store.links[0]["status"] == "ativo"
    finally:
        app.dependency_overrides.clear()
        store.reset()
        supabase_override.stop()
