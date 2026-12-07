import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.store import store
from app.main import app


def _set_psychiatrist():
    store.reset()
    app.dependency_overrides[get_current_principal] = lambda: AuthenticatedPrincipal(
        sub="prof-001",
        email="helena@alento.local",
        roles=["profissional"],
        mfa_verified=True,
        categoria_profissional="psiquiatra",
        profissao_origem="medico",
        especialidade="Psiquiatria",
        situacao_cadastral="ativo",
        habilitacoes_adicionais=["prescricao_habilitada"],
    )


def _clear():
    app.dependency_overrides.clear()


def test_professional_search_meds_and_update_treatment_preserves_history():
    _set_psychiatrist()
    client = TestClient(app)

    res_search = client.get("/api/v1/medications?q=sertralina")
    assert res_search.status_code == 200
    assert len(res_search.json()["items"]) >= 1

    res_upd = client.patch(
        "/api/v1/treatments/trat-001",
        json={
            "dose": "75 mg",
            "frequencia": "1x ao dia (manhã)",
            "justificativa": "Titulação gradual após 4 semanas",
            "has_active_link": True,
        },
    )
    assert res_upd.status_code == 200
    assert len(res_upd.json()["historico_alteracoes"]) == 2
    _clear()


def test_professional_multi_drug_interaction_check_and_clinical_notes():
    _set_psychiatrist()
    client = TestClient(app)

    res_int = client.post(
        "/api/v1/interactions/check",
        json={
            "paciente_id": "pac-001",
            "principios_ativos": ["Sertralina", "Carbonato de Lítio", "Quetiapina"],
        },
    )
    assert res_int.status_code == 200
    body = res_int.json()
    assert len(body["resultados"]) >= 1
    assert body["resultados"][0]["gravidade"] == "grave"
    assert "não significa ausência de risco" in body["aviso_clinico"]

    res_note = client.post(
        "/api/v1/patient-history/pac-001/notes",
        json={
            "conteudo": "Paciente refere melhora do padrão de sono.",
            "visivel_paciente": False,
            "has_active_link": True,
        },
    )
    assert res_note.status_code == 201
    assert "assinada" in res_note.json()["titulo"]
    _clear()


def test_professional_alert_state_transitions():
    _set_psychiatrist()
    client = TestClient(app)

    res_list = client.get("/api/v1/alerts?has_active_link=true")
    assert res_list.status_code == 200
    assert len(res_list.json()["items"]) >= 1

    res_tr = client.post(
        "/api/v1/alerts/alerta-001/transition",
        json={
            "novo_status": "tratado",
            "justificativa_tratativa": "Orientado ajuste de horário da medicação.",
            "has_active_link": True,
        },
    )
    assert res_tr.status_code == 200
    assert res_tr.json()["status"] == "tratado"
    assert res_tr.json()["diagnostico_automatico"] is False
    _clear()
