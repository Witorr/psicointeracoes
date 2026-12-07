import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.core.keycloak import AuthenticatedPrincipal, get_current_principal
from app.core.security import FieldCipher, mask_cpf, mask_email, mask_phone
from app.main import app


def override_principal(principal: AuthenticatedPrincipal):
    app.dependency_overrides[get_current_principal] = lambda: principal


def clear_overrides():
    app.dependency_overrides.clear()


def test_health_and_all_16_modules_in_openapi():
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["phase"] == "fase-1-fundacao"

    openapi = client.get("/api/v1/openapi.json").json()
    paths = " ".join(openapi["paths"].keys())
    for prefix in (
        "/auth/",
        "/users/",
        "/patients",
        "/professionals",
        "/administration/",
        "/access-management/",
        "/medications",
        "/treatments",
        "/interactions/",
        "/questionnaires",
        "/assessments/",
        "/schedules",
        "/patient-history/",
        "/alerts/",
        "/notifications",
        "/audit/",
    ):
        assert prefix in paths, f"Módulo ausente no OpenAPI: {prefix}"


def test_lgpd_field_encryption_and_masking():
    cipher = FieldCipher()
    secret = "Paciente Exemplo da Silva"
    enc = cipher.encrypt(secret)
    assert enc != secret
    assert cipher.decrypt(enc) == secret
    assert cipher.blind_index("12345678900") == cipher.blind_index("12345678900")
    assert mask_cpf("123.456.789-00") == "***.456.789-**"
    assert mask_email("clinica@alento.com.br") == "cl***@alento.com.br"
    assert mask_phone("(11) 98765-4321") == "***-**4321"


def test_admin_cannot_access_clinical_history_unrestrictedly():
    override_principal(
        AuthenticatedPrincipal(
            sub="admin-1",
            email="admin@alento.com.br",
            roles=["administrador"],
            mfa_verified=True,
        )
    )
    client = TestClient(app)
    res = client.get("/api/v1/patient-history/pac-1?has_active_link=true")
    assert res.status_code == 403
    clear_overrides()


def test_professional_requires_mfa_and_active_link():
    client = TestClient(app)

    # Sem MFA
    override_principal(
        AuthenticatedPrincipal(
            sub="prof-1",
            roles=["profissional"],
            mfa_verified=False,
            categoria_profissional="psiquiatra",
            profissao_origem="medico",
            situacao_cadastral="ativo",
        )
    )
    assert client.get("/api/v1/patient-history/pac-1?has_active_link=true").status_code == 403

    # Com MFA, mas sem vínculo ativo
    override_principal(
        AuthenticatedPrincipal(
            sub="prof-1",
            roles=["profissional"],
            mfa_verified=True,
            categoria_profissional="psiquiatra",
            profissao_origem="medico",
            situacao_cadastral="ativo",
        )
    )
    assert client.get("/api/v1/patient-history/pac-1?has_active_link=false").status_code == 403

    # Com MFA e vínculo ativo
    res = client.get("/api/v1/patient-history/pac-1?has_active_link=true")
    assert res.status_code == 200
    assert res.json()["visao"] == "profissional_longitudinal"
    clear_overrides()


def test_prescription_rbac_and_especialista_rules():
    client = TestClient(app)
    payload = {
        "paciente_id": "pac-1",
        "medicamento_id": "med-1",
        "dose": "50mg",
        "frequencia": "1x ao dia",
        "data_inicio": "2026-12-06",
        "has_active_link": True,
    }

    # Psicólogo não pode prescrever
    override_principal(
        AuthenticatedPrincipal(
            sub="psic-1",
            roles=["profissional"],
            mfa_verified=True,
            categoria_profissional="psicologo",
            profissao_origem="psicologo",
            situacao_cadastral="ativo",
        )
    )
    assert client.post("/api/v1/treatments", json=payload).status_code == 403

    # Especialista sem habilitação explícita não pode prescrever
    override_principal(
        AuthenticatedPrincipal(
            sub="esp-1",
            roles=["profissional"],
            mfa_verified=True,
            categoria_profissional="especialista",
            profissao_origem="medico",
            especialidade="neurologia",
            situacao_cadastral="ativo",
            habilitacoes_adicionais=[],
        )
    )
    assert client.post("/api/v1/treatments", json=payload).status_code == 403

    # Especialista médico com especialidade e habilitação explícita pode prescrever
    override_principal(
        AuthenticatedPrincipal(
            sub="esp-1",
            roles=["profissional"],
            mfa_verified=True,
            categoria_profissional="especialista",
            profissao_origem="medico",
            especialidade="neurologia",
            situacao_cadastral="ativo",
            habilitacoes_adicionais=["prescricao_habilitada"],
        )
    )
    assert client.post("/api/v1/treatments", json=payload).status_code == 201
    clear_overrides()


def test_psychotropic_scope_and_interaction_disclaimer():
    client = TestClient(app)
    override_principal(
        AuthenticatedPrincipal(
            sub="psiq-1",
            roles=["profissional"],
            mfa_verified=True,
            categoria_profissional="psiquiatra",
            profissao_origem="medico",
            situacao_cadastral="ativo",
        )
    )

    # Fora do escopo psicotrópico (ex: A10BA - metformina) deve ser rejeitado
    res_non_psy = client.post(
        "/api/v1/medications",
        json={
            "principio_ativo": "Metformina",
            "codigo_atc": "A10BA02",
            "forma_farmaceutica": "Comprimido",
            "concentracao": "500mg",
            "via_administracao": "Oral",
        },
    )
    assert res_non_psy.status_code == 422

    # Dentro do escopo psicotrópico (N06AB06 - sertralina)
    res_psy = client.post(
        "/api/v1/medications",
        json={
            "principio_ativo": "Sertralina",
            "codigo_atc": "N06AB06",
            "forma_farmaceutica": "Comprimido",
            "concentracao": "50mg",
            "via_administracao": "Oral",
        },
    )
    assert res_psy.status_code == 201

    # Verificador de interações sempre exibe aviso de não ausência de risco
    res_int = client.post(
        "/api/v1/interactions/check",
        json={"principios_ativos": ["Sertralina", "Lítio", "Quetiapina"]},
    )
    assert res_int.status_code == 200
    assert "não significa ausência de risco" in res_int.json()["aviso_clinico"]
    clear_overrides()
