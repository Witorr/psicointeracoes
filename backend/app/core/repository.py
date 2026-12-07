from typing import Any, Dict, List, Optional
from uuid import uuid4
from supabase import Client

from app.core.database import get_supabase
from app.core.security import FieldCipher, mask_cpf, mask_email
from app.core.store import now_iso, store


class DataRepository:
    """
    Camada de acesso a dados unificada:
    - Usa o Supabase (PostgreSQL) real quando SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY estão configurados.
    - Mantém fallback para InMemoryStore quando executado sem credenciais (ex.: testes unitários).
    """

    def __init__(self) -> None:
        self._cipher = FieldCipher()

    @property
    def client(self) -> Optional[Client]:
        return get_supabase()

    @property
    def is_supabase_active(self) -> bool:
        return self.client is not None

    # ------------------------------------------------------------------
    # Auditoria e Indicadores
    # ------------------------------------------------------------------
    def log_audit(
        self,
        *,
        usuario_id: Optional[str],
        recurso: str,
        acao: str,
        permitido: bool,
        motivo: str,
        paciente_id: Optional[str] = None,
    ) -> None:
        if self.client is not None:
            try:
                self.client.table("auditoria_acessos").insert(
                    {
                        "usuario_id": usuario_id,
                        "paciente_id": paciente_id,
                        "recurso": recurso,
                        "acao": acao,
                        "permitido": permitido,
                        "motivo": motivo,
                    }
                ).execute()
                return
            except Exception:
                pass
        store.log_audit(usuario_id or "sistema", recurso, acao, permitido, motivo)

    def list_audit_logs(self) -> List[Dict[str, Any]]:
        if self.client is not None:
            res = (
                self.client.table("auditoria_acessos")
                .select("*")
                .order("criado_em", desc=True)
                .limit(100)
                .execute()
            )
            return res.data or []
        return store.audit_logs

    def get_indicators(self) -> Dict[str, int]:
        if self.client is not None:
            def _count(table: str, col: Optional[str] = None, val: Any = None) -> int:
                q = self.client.table(table).select("id", count="exact")
                if col is not None:
                    q = q.eq(col, val)
                return q.execute().count or 0

            return {
                "pacientes_ativos": _count("pacientes", "ativo", True),
                "profissionais_ativos": _count("profissionais", "situacao_cadastral", "ativo"),
                "vinculos_ativos": _count("vinculos_profissionais", "status", "ativo"),
                "solicitacoes_pendentes": _count("solicitacoes_vinculo", "status", "pendente"),
                "questionarios_publicados": _count("questionario_versoes", "status", "publicada"),
                "regras_alerta_ativas": _count("regras_alertas", "ativo", True),
                "eventos_auditoria": _count("auditoria_acessos"),
            }
        return {
            "pacientes_ativos": sum(1 for p in store.patients if p["ativo"]),
            "profissionais_ativos": sum(1 for p in store.professionals if p["situacao_cadastral"] == "ativo"),
            "vinculos_ativos": sum(1 for v in store.links if v["status"] == "ativo"),
            "solicitacoes_pendentes": sum(1 for s in store.link_requests if s["status"] == "pendente"),
            "questionarios_publicados": sum(1 for q in store.questionnaires if q["status"] == "publicada"),
            "regras_alerta_ativas": sum(1 for r in store.alert_rules if r["ativo"]),
            "eventos_auditoria": len(store.audit_logs),
        }

    # ------------------------------------------------------------------
    # Pacientes e Profissionais
    # ------------------------------------------------------------------
    def _assign_role(self, usuario_id: str, codigo: str) -> None:
        if self.client is None:
            return
        role_rows = self.client.table("papeis").select("id").eq("codigo", codigo).limit(1).execute().data or []
        if not role_rows:
            raise RuntimeError(f"Papel '{codigo}' nao encontrado no catalogo.")
        self.client.table("usuarios_papeis").upsert(
            {"usuario_id": usuario_id, "papel_id": role_rows[0]["id"], "ativo": True},
            on_conflict="usuario_id,papel_id",
        ).execute()

    def profile_exists_for_email(self, email: str) -> bool:
        if self.client is None:
            return False
        email_hash = self._cipher.blind_index(email)
        return bool(self.client.table("usuarios").select("id").eq("email_hash", email_hash).limit(1).execute().data)

    def patient_exists_for_cpf(self, cpf: str) -> bool:
        if self.client is None:
            return False
        return bool(self.client.table("pacientes").select("id").eq("cpf_hash", self._cipher.blind_index(cpf)).limit(1).execute().data)

    def add_profile_to_user(self, *, usuario_id: str, role: str, actor_user_id: str,
                            patient: Optional[Dict[str, Any]] = None,
                            professional: Optional[Dict[str, Any]] = None) -> str:
        """Attach a second role and its required profile to an existing identity."""
        if self.client is None:
            raise RuntimeError("Supabase nao configurado.")
        table = {"paciente": "pacientes", "profissional": "profissionais"}.get(role)
        if not table:
            raise ValueError("Papel adicional invalido.")
        if self.client.table(table).select("id").eq("usuario_id", usuario_id).limit(1).execute().data:
            raise ValueError("Este perfil ja esta vinculado a conta.")
        if role == "paciente":
            data = {"usuario_id": usuario_id, "cpf_hash": self._cipher.blind_index(patient["cpf"]),
                    "cpf_cifrado": self._cipher.encrypt(patient["cpf"]), "data_nascimento": patient["data_nascimento"]}
        else:
            data = {"usuario_id": usuario_id, "categoria_profissional": professional["categoria_profissional"],
                    "profissao_origem": professional["profissao_origem"], "especialidade": professional.get("especialidade"),
                    "registro_profissional": professional["registro_profissional"], "uf_registro": professional["uf_registro"].upper(),
                    "situacao_cadastral": "pendente", "habilitacoes_adicionais": []}
        profile_id = self.client.table(table).insert(data).execute().data[0]["id"]
        try:
            role_rows = self.client.table("papeis").select("id").eq("codigo", role).limit(1).execute().data or []
            if not role_rows:
                raise RuntimeError("Papel nao encontrado no catalogo.")
            self.client.table("usuarios_papeis").upsert(
                {"usuario_id": usuario_id, "papel_id": role_rows[0]["id"], "atribuido_por": actor_user_id, "ativo": True},
                on_conflict="usuario_id,papel_id").execute()
        except Exception:
            self.client.table(table).delete().eq("id", profile_id).execute()
            raise
        return profile_id

    def create_managed_account_profile(
        self,
        *,
        auth_user_id: str,
        email: str,
        name: str,
        role: str,
        actor_user_id: Optional[str],
        patient: Optional[Dict[str, Any]] = None,
        professional: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Create a role-specific application profile linked to a Supabase Auth identity."""
        if self.client is None:
            raise RuntimeError("Criacao de conta requer Supabase conectado.")
        user_row = self.client.table("usuarios").insert({
            "keycloak_sub": f"supabase-{auth_user_id}",
            "supabase_auth_id": auth_user_id,
            "email_hash": self._cipher.blind_index(email),
            "email_cifrado": self._cipher.encrypt(email),
            "nome_cifrado": self._cipher.encrypt(name),
        }).execute().data[0]
        user_id = user_row["id"]
        profile_id = None
        try:
            if role == "paciente":
                patient_row = self.client.table("pacientes").insert({
                    "usuario_id": user_id,
                    "cpf_hash": self._cipher.blind_index(patient["cpf"]),
                    "cpf_cifrado": self._cipher.encrypt(patient["cpf"]),
                    "data_nascimento": patient["data_nascimento"],
                }).execute().data[0]
                profile_id = patient_row["id"]
            elif role == "profissional":
                professional_row = self.client.table("profissionais").insert({
                    "usuario_id": user_id,
                    "categoria_profissional": professional["categoria_profissional"],
                    "profissao_origem": professional["profissao_origem"],
                    "especialidade": professional.get("especialidade"),
                    "registro_profissional": professional["registro_profissional"],
                    "uf_registro": professional["uf_registro"].upper(),
                    "situacao_cadastral": "pendente",
                    "habilitacoes_adicionais": professional.get("habilitacoes_adicionais", []),
                }).execute().data[0]
                profile_id = professional_row["id"]
            elif role == "administrador":
                admin_row = self.client.table("administradores").insert({
                    "usuario_id": user_id,
                    "tipo_administrador": "operacional",
                    "ativo": True,
                }).execute().data[0]
                profile_id = admin_row["id"]
            else:
                raise ValueError("Papel de conta invalido.")

            role_rows = self.client.table("papeis").select("id").eq("codigo", role).limit(1).execute().data or []
            if not role_rows:
                raise RuntimeError(f"Papel '{role}' nao encontrado no catalogo.")
            self.client.table("usuarios_papeis").insert({
                "usuario_id": user_id,
                "papel_id": role_rows[0]["id"],
                "atribuido_por": actor_user_id,
                "ativo": True,
            }).execute()
        except Exception:
            # Compensate partial profile writes; never leave an unassigned account behind.
            for table in ("usuarios_papeis", "pacientes", "profissionais", "administradores"):
                self.client.table(table).delete().eq("usuario_id", user_id).execute()
            self.client.table("usuarios").delete().eq("id", user_id).execute()
            raise

        return {"usuario_id": user_id, "perfil_id": profile_id, "role": role}

    def list_patients(self) -> List[Dict[str, Any]]:
        if self.client is not None:
            res = (
                self.client.table("pacientes")
                .select("id, cpf_cifrado, data_nascimento, ativo, criado_em, usuario:usuarios(nome_cifrado,email_cifrado)")
                .order("criado_em", desc=True)
                .limit(100)
                .execute()
            )
            items = []
            for row in res.data or []:
                cpf_plain = self._cipher.decrypt(row["cpf_cifrado"]) if row.get("cpf_cifrado") else ""
                user = row.get("usuario") or {}
                name = self._cipher.decrypt(user["nome_cifrado"]) if user.get("nome_cifrado") else ""
                email = self._cipher.decrypt(user["email_cifrado"]) if user.get("email_cifrado") else ""
                parts = name.strip().split()
                masked_name = f"{parts[0][0]}. {parts[-1]}" if len(parts) > 1 else (name[:2] + "***" if name else "Titular Protegido")
                items.append(
                    {
                        "id": row["id"],
                        "nome_mascarado": masked_name,
                        "cpf_mascarado": mask_cpf(cpf_plain),
                        "email_mascarado": mask_email(email),
                        "data_nascimento": row.get("data_nascimento"),
                        "ativo": row.get("ativo", True),
                        "criado_em": row.get("criado_em"),
                    }
                )
            return items
        return store.patients

    def create_patient(self, *, nome: str, cpf: str, email: str, data_nascimento: str) -> Dict[str, Any]:
        nome_cifrado = self._cipher.encrypt(nome)
        cpf_cifrado = self._cipher.encrypt(cpf)
        cpf_hash = self._cipher.blind_index(cpf)
        email_cifrado = self._cipher.encrypt(email)
        email_hash = self._cipher.blind_index(email)

        if self.client is not None:
            user_res = (
                self.client.table("usuarios")
                .insert(
                    {
                        "keycloak_sub": f"supabase-pending-{uuid4()}",
                        "email_hash": email_hash,
                        "email_cifrado": email_cifrado,
                        "nome_cifrado": nome_cifrado,
                    }
                )
                .execute()
            )
            usuario_id = user_res.data[0]["id"]
            pat_res = (
                self.client.table("pacientes")
                .insert(
                    {
                        "usuario_id": usuario_id,
                        "cpf_hash": cpf_hash,
                        "cpf_cifrado": cpf_cifrado,
                        "data_nascimento": data_nascimento,
                    }
                )
                .execute()
            )
            pat_id = pat_res.data[0]["id"]
            self._assign_role(usuario_id, "paciente")
            return {
                "status": "criado",
                "id": pat_id,
                "nome_cifrado": nome_cifrado,
                "cpf_hash": cpf_hash,
                "cpf_masked": mask_cpf(cpf),
                "email_masked": mask_email(email),
            }

        parts = nome.strip().split()
        masked_name = f"{parts[0][0]}. {parts[-1]}" if len(parts) > 1 else f"{nome[:2]}***"
        patient = {
            "id": f"pac-{cpf_hash[:6]}",
            "nome_mascarado": masked_name,
            "nome_cifrado": nome_cifrado,
            "cpf_hash": cpf_hash,
            "cpf_mascarado": mask_cpf(cpf),
            "email_mascarado": mask_email(email),
            "data_nascimento": data_nascimento,
            "ativo": True,
            "criado_em": now_iso(),
        }
        store.patients.insert(0, patient)
        return {
            "status": "criado",
            "id": patient["id"],
            "nome_cifrado": nome_cifrado,
            "cpf_hash": cpf_hash,
            "cpf_masked": patient["cpf_mascarado"],
            "email_masked": patient["email_mascarado"],
        }

    def list_professionals(self) -> List[Dict[str, Any]]:
        if self.client is not None:
            res = self.client.table("profissionais").select("*, usuario:usuarios(nome_cifrado,email_cifrado)").order("criado_em", desc=True).limit(100).execute()
            items = []
            for row in res.data or []:
                user = row.get("usuario") or {}
                item = {**row, "nome": self._cipher.decrypt(user["nome_cifrado"]) if user.get("nome_cifrado") else "Profissional"}
                item.pop("usuario", None)
                items.append(item)
            return items
        return store.professionals

    def create_professional(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if self.client is not None:
            user_res = (
                self.client.table("usuarios")
                .insert(
                    {
                        "keycloak_sub": f"supabase-pending-{uuid4()}",
                        "email_hash": self._cipher.blind_index(payload["email"]),
                        "email_cifrado": self._cipher.encrypt(payload["email"]),
                        "nome_cifrado": self._cipher.encrypt(payload["nome"]),
                    }
                )
                .execute()
            )
            usuario_id = user_res.data[0]["id"]
            prof_res = (
                self.client.table("profissionais")
                .insert(
                    {
                        "usuario_id": usuario_id,
                        "categoria_profissional": payload["categoria_profissional"],
                        "profissao_origem": payload["profissao_origem"],
                        "especialidade": payload.get("especialidade"),
                        "registro_profissional": payload["registro_profissional"],
                        "uf_registro": payload["uf_registro"].upper(),
                        "situacao_cadastral": "pendente",
                        "habilitacoes_adicionais": payload.get("habilitacoes_adicionais", []),
                    }
                )
                .execute()
            )
            self._assign_role(usuario_id, "profissional")
            return prof_res.data[0]

        prof = {
            "id": f"prof-{str(uuid4())[:6]}",
            "nome": payload["nome"],
            "categoria_profissional": payload["categoria_profissional"],
            "profissao_origem": payload["profissao_origem"],
            "especialidade": payload.get("especialidade"),
            "registro_profissional": payload["registro_profissional"],
            "uf_registro": payload["uf_registro"].upper(),
            "situacao_cadastral": "pendente",
            "habilitacoes_adicionais": payload.get("habilitacoes_adicionais", []),
            "criado_em": now_iso(),
        }
        store.professionals.insert(0, prof)
        return prof

    def update_professional_status(self, professional_id: str, new_status: str) -> Optional[Dict[str, Any]]:
        if self.client is not None:
            res = (
                self.client.table("profissionais")
                .update({"situacao_cadastral": new_status})
                .eq("id", professional_id)
                .execute()
            )
            return res.data[0] if res.data else None
        prof = next((p for p in store.professionals if p["id"] == professional_id), None)
        if not prof:
            return None
        prof["situacao_cadastral"] = new_status
        return prof

    # ------------------------------------------------------------------
    # Vínculos e Solicitações
    # ------------------------------------------------------------------
    def list_links(self) -> List[Dict[str, Any]]:
        if self.client is not None:
            res = self.client.table("vinculos_profissionais").select("*").order("criado_em", desc=True).limit(100).execute()
            return res.data or []
        return store.links

    def list_link_requests(self) -> List[Dict[str, Any]]:
        if self.client is not None:
            res = self.client.table("solicitacoes_vinculo").select("*").order("criado_em", desc=True).limit(200).execute()
            return res.data or []
        return store.link_requests

    def find_patient_id_by_email(self, email: str) -> Optional[str]:
        if self.client is None:
            return None
        users = self.client.table("usuarios").select("id").eq("email_hash", self._cipher.blind_index(email.strip().lower())).limit(1).execute().data or []
        if not users:
            return None
        patients = self.client.table("pacientes").select("id").eq("usuario_id", users[0]["id"]).eq("ativo", True).limit(1).execute().data or []
        return patients[0]["id"] if patients else None

    def ensure_professional_link_schema(self) -> None:
        if self.client is None:
            raise RuntimeError("Supabase não configurado.")
        self.client.table("solicitacoes_vinculo").select("origem").limit(1).execute()

    def link_request_origin(self, item: Dict[str, Any]) -> str:
        return item.get("origem") or "paciente"

    def get_link_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        if self.client is None:
            return next((item for item in store.link_requests if item["id"] == request_id), None)
        rows = self.client.table("solicitacoes_vinculo").select("*").eq("id", request_id).limit(1).execute().data or []
        return rows[0] if rows else None

    def request_professional_link(self, *, patient_id: str, professional_id: str, requester_user_id: str) -> Dict[str, Any]:
        if self.has_active_link(professional_id, patient_id):
            raise ValueError("Este paciente já possui vínculo ativo com o profissional.")
        if self.client is None:
            pending = next((item for item in store.link_requests if item["paciente_id"] == patient_id and item["profissional_id"] == professional_id and item["status"] == "pendente" and item.get("origem") == "profissional"), None)
        else:
            rows = self.client.table("solicitacoes_vinculo").select("*").eq("paciente_id", patient_id).eq("profissional_id", professional_id).eq("solicitado_por", requester_user_id).eq("origem", "profissional").eq("status", "pendente").limit(1).execute().data or []
            pending = rows[0] if rows else None
        if pending:
            return pending
        request = self.create_link_request(patient_id=patient_id, professional_id=professional_id, requester_user_id=requester_user_id, justification="Vínculo solicitado pelo profissional; aguardando confirmação do paciente.", origin="profissional")
        return request

    def list_professional_link_requests(self, professional_id: str, requester_user_id: str) -> List[Dict[str, Any]]:
        if self.client is None:
            return [item for item in store.link_requests if item["profissional_id"] == professional_id and item.get("origem") == "profissional"]
        rows = self.client.table("solicitacoes_vinculo").select("id,paciente_id,status,criado_em").eq("profissional_id", professional_id).eq("solicitado_por", requester_user_id).eq("origem", "profissional").order("criado_em", desc=True).limit(100).execute().data or []
        return [{"id": row["id"], "status": row["status"], "criado_em": row.get("criado_em")} for row in rows]

    def list_patient_professional_requests(self, patient_id: str) -> List[Dict[str, Any]]:
        if self.client is None:
            return [item for item in store.link_requests if item["paciente_id"] == patient_id and item["status"] == "pendente" and item.get("origem") == "profissional"]
        rows = self.client.table("solicitacoes_vinculo").select("id,profissional_id,status,criado_em").eq("paciente_id", patient_id).eq("origem", "profissional").eq("status", "pendente").order("criado_em", desc=True).execute().data or []
        result = []
        for row in rows:
            professional = self.client.table("profissionais").select("categoria_profissional,usuario:usuarios(nome_cifrado)").eq("id", row["profissional_id"]).limit(1).execute().data or []
            if not professional:
                continue
            user = professional[0].get("usuario") or {}
            result.append({"id": row["id"], "profissional_nome": self._cipher.decrypt(user["nome_cifrado"]) if user.get("nome_cifrado") else "Profissional", "categoria_profissional": professional[0].get("categoria_profissional"), "criado_em": row.get("criado_em")})
        return result

    def decide_professional_link_request(self, *, request_id: str, patient_id: str, actor_user_id: str, decision: str) -> Optional[Dict[str, Any]]:
        item = self.get_link_request(request_id)
        if not item or item.get("paciente_id") != patient_id or item.get("status") != "pendente" or self.link_request_origin(item) != "profissional":
            return None
        if self.client is not None:
            rows = self.client.rpc("decidir_vinculo_profissional", {
                "p_solicitacao_id": request_id,
                "p_paciente_id": patient_id,
                "p_usuario_id": actor_user_id,
                "p_decisao": decision,
            }).execute().data or []
            if not rows:
                return None
            return {"solicitacao": item, "vinculo_criado": {"id": rows[0]["vinculo_id"]} if rows[0].get("vinculo_id") else None}
        if decision == "aprovada":
            professional = next((row for row in store.professionals if row["id"] == item["profissional_id"]), None)
            if not professional or professional.get("situacao_cadastral") != "ativo":
                raise ValueError("O profissional não está ativo para receber este vínculo.")
            link = self.create_link(patient_id, item["profissional_id"], actor_user_id)
        else:
            link = None
        changes = {"status": decision, "analisado_por": actor_user_id, "analisado_em": now_iso(), "motivo_decisao": "Decisão do paciente"}
        item.update(changes)
        return {"solicitacao": item, "vinculo_criado": link}

    def list_professional_patients(self, professional_id: str) -> List[Dict[str, Any]]:
        if self.client is None:
            ids = {link["paciente_id"] for link in store.links if link.get("profissional_id") == professional_id and link.get("status") == "ativo"}
            return [patient for patient in store.patients if patient.get("id") in ids]
        links = self.client.table("vinculos_profissionais").select("paciente_id").eq("profissional_id", professional_id).eq("status", "ativo").execute().data or []
        ids = [link["paciente_id"] for link in links]
        if not ids:
            return []
        patients = self.client.table("pacientes").select("id,ativo,criado_em,usuario:usuarios(nome_cifrado)").in_("id", ids).eq("ativo", True).order("criado_em", desc=True).execute().data or []
        result = []
        for patient in patients:
            user = patient.get("usuario") or {}
            scores = self.list_patient_assessment_scores(patient["id"])
            latest = scores[-1] if scores else None
            latest_label = f"PHQ-9: {latest['value']} ({latest['label'][:10]})" if latest else "Sem avaliacao registrada"
            result.append({"id": patient["id"], "nome": self._cipher.decrypt(user["nome_cifrado"]) if user.get("nome_cifrado") else "Paciente", "ultima_avaliacao": latest_label})
        return result

    def has_active_link(self, professional_id: Optional[str], patient_id: str) -> bool:
        if not professional_id:
            return False
        if self.client is not None:
            res = self.client.table("vinculos_profissionais").select("id").eq("profissional_id", professional_id).eq("paciente_id", patient_id).eq("status", "ativo").limit(1).execute()
            return bool(res.data)
        return any(link.get("profissional_id") == professional_id and link.get("paciente_id") == patient_id and link.get("status") == "ativo" for link in store.links)

    def list_patient_treatments(self, patient_id: str, *, visible_only: bool = False) -> List[Dict[str, Any]]:
        if self.client is None:
            return [item for item in store.treatments if item.get("paciente_id") == patient_id]
        treatments = self.client.table("tratamentos").select("id,status").eq("paciente_id", patient_id).in_("status", ["ativo", "suspenso"]).execute().data or []
        treatment_ids = [item["id"] for item in treatments]
        if not treatment_ids:
            return []
        statuses = {item["id"]: item["status"] for item in treatments}
        res = self.client.table("tratamento_medicamentos").select("*, medicamento:medicamentos(principio_ativo,nome_comercial,codigo_atc,concentracao,fonte_validacao)").in_("tratamento_id", treatment_ids).eq("ativo", True).execute()
        items = []
        for row in res.data or []:
            if visible_only and not row.get("visivel_paciente", False):
                continue
            medication = row.get("medicamento") or {}
            items.append({**row, "paciente_id": patient_id, "principio_ativo": medication.get("principio_ativo", "Medicamento"), "nome_comercial": medication.get("nome_comercial"), "fonte": medication.get("fonte_validacao"), "status": statuses.get(row.get("tratamento_id"), "ativo"), "historico": []})
        return items

    def list_patient_history(self, patient_id: str, *, patient_view: bool = False) -> List[Dict[str, Any]]:
        if self.client is None:
            return [item for item in store.patient_history if item.get("paciente_id") == patient_id and (not patient_view or item.get("visivel_paciente", True))]
        records = self.client.table("registros_acompanhamento").select("*").eq("paciente_id", patient_id).order("ocorrido_em", desc=True).limit(200).execute().data or []
        items = []
        for row in records:
            if patient_view and not row.get("visivel_paciente", True):
                continue
            try:
                detail = self._cipher.decrypt(row["conteudo_cifrado"])
            except (ValueError, KeyError):
                detail = "Registro protegido"
            items.append({"id": row["id"], "paciente_id": patient_id, "tipo": row["categoria"], "origem": row["origem_tipo"], "titulo": row["categoria"].replace("_", " ").capitalize(), "detalhe": detail, "ocorrido_em": row["ocorrido_em"], "data": row["ocorrido_em"], "visivel_paciente": row.get("visivel_paciente", True)})
        note_rows = self.client.table("anotacoes_profissionais").select("*").eq("paciente_id", patient_id).order("criado_em", desc=True).limit(200).execute().data or []
        for row in note_rows:
            if patient_view and not row.get("visivel_paciente", False):
                continue
            try:
                detail = self._cipher.decrypt(row["conteudo_cifrado"])
            except (ValueError, KeyError):
                detail = "Registro protegido"
            items.append({"id": row["id"], "paciente_id": patient_id, "tipo": "evolucao_profissional", "origem": "Profissional", "titulo": "Evolucao profissional assinada", "detalhe": detail, "ocorrido_em": row["criado_em"], "data": row["criado_em"], "visivel_paciente": row.get("visivel_paciente", False)})
        items.sort(key=lambda item: item.get("ocorrido_em") or "", reverse=True)
        return items

    def create_patient_history(self, *, patient_id: str, origin_type: str, origin_user_id: Optional[str], category: str, content: str, visible_to_patient: bool = True) -> Dict[str, Any]:
        encrypted = self._cipher.encrypt(content)
        if self.client is not None:
            res = self.client.table("registros_acompanhamento").insert({"paciente_id": patient_id, "origem_tipo": origin_type, "origem_usuario_id": origin_user_id, "categoria": category, "conteudo_cifrado": encrypted, "visivel_paciente": visible_to_patient}).execute()
            row = res.data[0]
            return {"id": row["id"], "paciente_id": patient_id, "tipo": category, "origem": origin_type, "titulo": category.replace("_", " ").capitalize(), "detalhe": content, "ocorrido_em": row["ocorrido_em"], "data": row["ocorrido_em"], "visivel_paciente": visible_to_patient}
        item = {"id": f"hist-{str(uuid4())[:8]}", "paciente_id": patient_id, "tipo": category, "origem": origin_type, "titulo": category.replace("_", " ").capitalize(), "detalhe": content, "ocorrido_em": now_iso(), "data": now_iso(), "visivel_paciente": visible_to_patient}
        store.patient_history.insert(0, item)
        return item

    def create_alert(self, *, patient_id: str, recipient_user_id: Optional[str], category: str, severity: str, description: str) -> Dict[str, Any]:
        data = {"paciente_id": patient_id, "destinatario_usuario_id": recipient_user_id, "categoria": category, "gravidade": severity, "descricao": description, "status": "gerado"}
        if self.client is not None:
            res = self.client.table("alertas").insert(data).execute()
            return res.data[0]
        item = {"id": f"alerta-{str(uuid4())[:8]}", **data, "gerado_em": now_iso()}
        store.alerts.insert(0, item)
        return item

    def list_questionnaires(self) -> List[Dict[str, Any]]:
        if self.client is None:
            return store.questionnaires
        rows = self.client.table("questionarios").select("id,codigo,titulo,descricao,criado_em,versoes:questionario_versoes(id,versao,status,validado_em,criado_em,perguntas:perguntas(id))").order("criado_em", desc=True).execute().data or []
        items = []
        for row in rows:
            versions = row.pop("versoes", []) or []
            for version in versions:
                items.append({**row, **version, "questionario_id": row["id"], "versao_id": version["id"], "validado": bool(version.get("validado_em")), "perguntas_count": len(version.get("perguntas") or [])})
        return items

    def create_questionnaire(self, *, code: str, title: str, description: str, question_count: int, actor_user_id: Optional[str]) -> Dict[str, Any]:
        if self.client is None:
            existing = next((item for item in store.questionnaires if item.get("codigo", "").upper() == code.upper()), None)
            if existing:
                if existing.get("status") == "rascunho":
                    return {**existing, "already_draft": True}
                next_version = max((int(item.get("versao", 0)) for item in store.questionnaires if item.get("questionario_id", item.get("id")) == existing.get("questionario_id", existing.get("id"))), default=0) + 1
                item = {"id": f"q-{str(uuid4())[:8]}", "questionario_id": existing.get("questionario_id", existing["id"]), "codigo": code, "titulo": title, "versao": next_version, "status": "rascunho", "validado": False, "perguntas_count": question_count}
                store.questionnaires.insert(0, item)
                return item
            item = {"id": f"q-{str(uuid4())[:8]}", "codigo": code, "titulo": title, "versao": 1, "status": "rascunho", "validado": False, "perguntas_count": question_count}
            store.questionnaires.insert(0, item)
            return item
        existing_rows = self.client.table("questionarios").select("id,codigo,titulo,descricao").eq("codigo", code).limit(1).execute().data or []
        if existing_rows:
            questionnaire = existing_rows[0]
            versions = self.client.table("questionario_versoes").select("id,versao,status").eq("questionario_id", questionnaire["id"]).order("versao", desc=True).execute().data or []
            draft = next((item for item in versions if item.get("status") == "rascunho"), None)
            if draft:
                return {**questionnaire, **draft, "validado": False, "perguntas_count": question_count, "already_draft": True}
            next_version = (int(versions[0]["versao"]) + 1) if versions else 1
        else:
            questionnaire = self.client.table("questionarios").insert({"codigo": code, "titulo": title, "descricao": description, "criado_por": actor_user_id}).execute().data[0]
            next_version = 1
        version = self.client.table("questionario_versoes").insert({"questionario_id": questionnaire["id"], "versao": next_version, "status": "rascunho"}).execute().data[0]
        return {**questionnaire, **version, "validado": False, "perguntas_count": question_count}

    def publish_questionnaire(self, version_id: str) -> Optional[Dict[str, Any]]:
        if self.client is None:
            version = next((item for item in store.questionnaires if item.get("versao_id", item.get("id")) == version_id), None)
            if version:
                version.update({"status": "publicada", "publicado_em": now_iso()})
            return version
        result = self.client.table("questionario_versoes").update({"status": "publicada", "publicado_em": now_iso()}).eq("id", version_id).eq("status", "rascunho").execute()
        return result.data[0] if result.data else None

    def list_alert_rules(self) -> List[Dict[str, Any]]:
        if self.client is None:
            return store.alert_rules
        return self.client.table("regras_alertas").select("*").order("criado_em", desc=True).limit(200).execute().data or []

    def create_alert_rule(self, *, code: str, category: str, severity: str, description: str, professional_id: Optional[str]) -> Dict[str, Any]:
        if self.client is None:
            item = {"id": f"regra-{str(uuid4())[:8]}", "codigo": code, "categoria": category, "gravidade": severity, "descricao": description, "versao": 1, "ativo": True}
            store.alert_rules.insert(0, item)
            return item
        result = self.client.table("regras_alertas").insert({"codigo": code, "categoria": category, "gravidade": severity, "criterio_json": {"descricao": description}, "validado_por": professional_id}).execute()
        return {**result.data[0], "descricao": description}

    def list_patient_schedules(self, patient_id: str, professional_id: Optional[str]) -> List[Dict[str, Any]]:
        if self.client is None:
            return [item for item in store.schedules if item.get("paciente_id") == patient_id]
        rows = self.client.table("programacoes_acompanhamento").select("*, versao:questionario_versoes(versao, questionario:questionarios(codigo,titulo))").eq("paciente_id", patient_id).eq("profissional_id", professional_id).order("criado_em", desc=True).execute().data or []
        result = []
        for row in rows:
            version = row.pop("versao", {}) or {}
            questionnaire = version.get("questionario", {}) or {}
            result.append({**row, "questionario": questionnaire.get("codigo", "Questionario"), "titulo": questionnaire.get("titulo")})
        return result

    def create_schedule(self, *, patient_id: str, professional_id: str, version_id: str, frequency_days: int, start_date: str, justification: str) -> Dict[str, Any]:
        if self.client is None:
            item = {"id": f"prog-{str(uuid4())[:8]}", "paciente_id": patient_id, "profissional_id": professional_id, "versao_id": version_id, "frequencia_dias": frequency_days, "data_inicio": start_date, "justificativa": justification, "status": "ativa"}
            store.schedules.insert(0, item)
            return item
        from datetime import date, timedelta
        next_run = date.fromisoformat(start_date) + timedelta(days=frequency_days)
        return self.client.table("programacoes_acompanhamento").insert({"paciente_id": patient_id, "profissional_id": professional_id, "versao_id": version_id, "frequencia_dias": frequency_days, "data_inicio": start_date, "proxima_execucao": f"{next_run.isoformat()}T09:00:00+00:00", "justificativa": justification, "status": "ativa"}).execute().data[0]

    def create_link(self, paciente_id: str, profissional_id: str, criado_por: Optional[str] = None) -> Dict[str, Any]:
        if self.client is not None:
            existing = self.client.table("vinculos_profissionais").select("*").eq("paciente_id", paciente_id).eq("profissional_id", profissional_id).eq("status", "ativo").limit(1).execute().data or []
            if existing:
                return existing[0]
        else:
            existing = next((link for link in store.links if link.get("paciente_id") == paciente_id and link.get("profissional_id") == profissional_id and link.get("status") == "ativo"), None)
            if existing:
                return existing
        if self.client is not None and criado_por:
            res = (
                self.client.table("vinculos_profissionais")
                .insert(
                    {
                        "paciente_id": paciente_id,
                        "profissional_id": profissional_id,
                        "status": "ativo",
                        "criado_por": criado_por,
                    }
                )
                .execute()
            )
            return res.data[0]
        link = {
            "id": f"vinc-{str(uuid4())[:6]}",
            "paciente_id": paciente_id,
            "profissional_id": profissional_id,
            "status": "ativo",
            "data_inicio": now_iso(),
            "data_encerramento": None,
            "motivo_encerramento": None,
            "historico_preservado": True,
        }
        store.links.insert(0, link)
        return link

    def create_link_request(self, *, patient_id: str, professional_id: str, requester_user_id: str, justification: str, origin: str = "paciente") -> Dict[str, Any]:
        data = {"paciente_id": patient_id, "profissional_id": professional_id, "solicitado_por": requester_user_id, "justificativa": justification, "status": "pendente", "origem": origin}
        if self.client is not None:
            res = self.client.table("solicitacoes_vinculo").insert(data).execute()
            return res.data[0]
        item = {"id": f"sol-{str(uuid4())[:8]}", **data, "analisado_por": None, "analisado_em": None, "motivo_decisao": None, "criado_em": now_iso()}
        store.link_requests.insert(0, item)
        return item

    def decide_link_request(self, request_id: str, *, decision: str, reason: str, actor_user_id: str) -> Optional[Dict[str, Any]]:
        if self.client is not None:
            result = self.client.table("solicitacoes_vinculo").update({"status": decision, "analisado_por": actor_user_id, "analisado_em": now_iso(), "motivo_decisao": reason}).eq("id", request_id).eq("status", "pendente").execute()
            if not result.data:
                return None
            request = result.data[0]
            link = self.create_link(request["paciente_id"], request["profissional_id"], actor_user_id) if decision == "aprovada" else None
            return {"solicitacao": request, "vinculo_criado": link}
        request = next((item for item in store.link_requests if item["id"] == request_id and item["status"] == "pendente"), None)
        if not request:
            return None
        request.update({"status": decision, "analisado_por": actor_user_id, "analisado_em": now_iso(), "motivo_decisao": reason})
        link = self.create_link(request["paciente_id"], request["profissional_id"], actor_user_id) if decision == "aprovada" else None
        return {"solicitacao": request, "vinculo_criado": link}

    def revoke_link(self, link_id: str, *, reason: str, actor_user_id: str) -> Optional[Dict[str, Any]]:
        if self.client is not None:
            result = self.client.table("vinculos_profissionais").update({"status": "encerrado", "data_encerramento": now_iso(), "encerrado_por": actor_user_id, "motivo_encerramento": reason}).eq("id", link_id).eq("status", "ativo").execute()
            return result.data[0] if result.data else None
        link = next((item for item in store.links if item["id"] == link_id and item["status"] == "ativo"), None)
        if not link:
            return None
        link.update({"status": "encerrado", "data_encerramento": now_iso(), "encerrado_por": actor_user_id, "motivo_encerramento": reason})
        return link

    # ------------------------------------------------------------------
    # Medicamentos, Tratamentos e Histórico
    # ------------------------------------------------------------------
    def list_medications(self, query: Optional[str] = None) -> List[Dict[str, Any]]:
        if self.client is not None:
            builder = self.client.table("medicamentos").select("*").eq("ativo", True)
            if query:
                builder = builder.or_(
                    f"principio_ativo.ilike.%{query}%,nome_comercial.ilike.%{query}%,codigo_atc.ilike.%{query}%"
                )
            res = builder.order("criado_em", desc=True).limit(100).execute()
            return res.data or []
        if not query:
            return store.medications
        term = query.strip().lower()
        return [
            m
            for m in store.medications
            if term in m["principio_ativo"].lower()
            or (m.get("nome_comercial") and term in m["nome_comercial"].lower())
            or term in m["codigo_atc"].lower()
        ]

    def create_medication(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if self.client is not None:
            res = self.client.table("medicamentos").insert(data).execute()
            return res.data[0]
        med = {"id": f"med-{str(uuid4())[:6]}", **data}
        store.medications.insert(0, med)
        return med

    def list_alerts(self) -> List[Dict[str, Any]]:
        if self.client is not None:
            res = self.client.table("alertas").select("*").order("gerado_em", desc=True).limit(100).execute()
            return res.data or []
        return store.alerts

    def transition_alert(self, alert_id: str, *, new_status: str, actor_user_id: str, reason: str) -> Optional[Dict[str, Any]]:
        update = {"status": new_status}
        if new_status == "tratado":
            update.update({"tratado_por": actor_user_id, "tratado_em": now_iso(), "justificativa_tratativa": reason})
        if self.client is not None:
            result = self.client.table("alertas").update(update).eq("id", alert_id).execute()
            return result.data[0] if result.data else None
        item = next((entry for entry in store.alerts if entry["id"] == alert_id), None)
        if item:
            item.update(update)
        return item

    def create_clinical_note(self, *, patient_id: str, professional_id: str, content: str, parent_id: Optional[str], visible_to_patient: bool) -> Dict[str, Any]:
        encrypted = self._cipher.encrypt(content)
        data = {"paciente_id": patient_id, "profissional_id": professional_id, "registro_pai_id": parent_id, "assinado": True, "conteudo_cifrado": encrypted, "visivel_paciente": visible_to_patient}
        if self.client is not None:
            row = self.client.table("anotacoes_profissionais").insert(data).execute().data[0]
            return {"id": row["id"], "paciente_id": patient_id, "tipo": "evolucao_profissional", "origem": "Profissional", "titulo": "Evolucao profissional assinada", "detalhe": content, "ocorrido_em": row["criado_em"], "data": row["criado_em"], "visivel_paciente": visible_to_patient}
        item = {"id": f"hist-{str(uuid4())[:8]}", **data, "tipo": "evolucao_profissional", "origem": "Profissional", "titulo": "Evolucao profissional assinada", "detalhe": content, "ocorrido_em": now_iso(), "data": now_iso()}
        store.patient_history.insert(0, item)
        return item

    def list_interactions(self) -> List[Dict[str, Any]]:
        if self.client is None:
            return store.known_interactions
        rows = self.client.table("interacoes_medicamentosas").select("*, fonte:fontes_clinicas(nome,versao)").order("atualizado_em", desc=True).limit(500).execute().data or []
        return [{**row, "principio_a": row.get("principio_ativo_a"), "principio_b": row.get("principio_ativo_b"), "risco": row.get("risco_clinico"), "conduta": row.get("conduta_monitoramento"), "tipo": row.get("tipo_interacao"), "fonte": f"{(row.get('fonte') or {}).get('nome', 'Fonte clinica')} {(row.get('fonte') or {}).get('versao', '')}"} for row in rows]

    def list_patient_assessment_scores(self, patient_id: str, questionnaire_code: str = "PHQ-9") -> List[Dict[str, Any]]:
        if self.client is None:
            return []
        sessions = self.client.table("sessoes_acompanhamento").select("id,iniciada_em,concluida_em,versao:questionario_versoes(questionario:questionarios(codigo))").eq("paciente_id", patient_id).eq("status", "concluida").order("iniciada_em").execute().data or []
        scores = []
        for session in sessions:
            questionnaire = ((session.get("versao") or {}).get("questionario") or {}).get("codigo")
            if questionnaire != questionnaire_code:
                continue
            responses = self.client.table("respostas_questionario").select("resposta_cifrada").eq("sessao_id", session["id"]).execute().data or []
            values = []
            try:
                values = [float(self._cipher.decrypt(item["resposta_cifrada"])) for item in responses]
            except (ValueError, TypeError, KeyError):
                continue
            if responses and len(values) == len(responses):
                scores.append({"label": session.get("concluida_em") or session.get("iniciada_em"), "value": sum(values)})
        return scores



repo = DataRepository()
