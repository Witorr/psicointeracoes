import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.store import store
from app.main import app


def _set_patient(patient_id: str = "pac-001"):
    store.reset()
    app.dependency_overrides[get_current_principal] = lambda: AuthenticatedPrincipal(
        sub=patient_id,
        email="maria@alento.local",
        roles=["paciente"],
        mfa_verified=False,
    )


def _clear():
    app.dependency_overrides.clear()


def test_patient_checkin_and_adaptation_with_alert():
    _set_patient("pac-001")
    client = TestClient(app)

    res_ci = client.post(
        "/api/v1/assessments/check-in",
        json={"humor": "bem", "sentimentos": ["Calmo(a)"], "observacao": "Dia tranquilo."},
    )
    assert res_ci.status_code == 201
    assert "Obrigado por compartilhar" in res_ci.json()["mensagem_acolhedora"]

    res_adp = client.post(
        "/api/v1/assessments/medication-adaptation",
        json={
            "percepcao": "Com algum desconforto",
            "efeito_indesejado": True,
            "observacao": "Sonolência leve pela manhã.",
        },
    )
    assert res_adp.status_code == 201
    body = res_adp.json()
    assert body["alerta_profissional_gerado"] is True
    assert body["sugere_interrupcao"] is False
    assert body["diagnostico_automatico"] is False

    # Paciente consulta seu histórico sem ver anotações internas profissionais
    res_hist = client.get("/api/v1/patient-history/pac-001")
    assert res_hist.status_code == 200
    assert res_hist.json()["anotacoes_internas_ocultas"] is True
    _clear()


def test_patient_cannot_create_medication():
    _set_patient("pac-001")
    client = TestClient(app)
    res = client.post(
        "/api/v1/medications",
        json={
            "principio_ativo": "Sertralina",
            "codigo_atc": "N06AB06",
            "forma_farmaceutica": "Comprimido",
            "concentracao": "50mg",
            "via_administracao": "Oral",
        },
    )
    assert res.status_code == 403
    _clear()
