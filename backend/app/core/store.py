"""Empty in-memory adapter used only by isolated local unit tests.

Production UI data is read from Supabase. This adapter intentionally starts with
no seeded/demo records so a missing connection can never look like real data.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List
from uuid import uuid4


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class InMemoryStore:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.patients: List[Dict[str, Any]] = []
        self.professionals: List[Dict[str, Any]] = []
        self.links: List[Dict[str, Any]] = []
        self.link_requests: List[Dict[str, Any]] = []
        self.questionnaires: List[Dict[str, Any]] = []
        self.schedules: List[Dict[str, Any]] = []
        self.alert_rules: List[Dict[str, Any]] = []
        self.medications: List[Dict[str, Any]] = []
        self.treatments: List[Dict[str, Any]] = []
        self.known_interactions: List[Dict[str, Any]] = []
        self.patient_history: List[Dict[str, Any]] = []
        self.alerts: List[Dict[str, Any]] = []
        self.audit_logs: List[Dict[str, Any]] = []

    def log_audit(self, ator_sub: str, recurso: str, acao: str, permitido: bool, detalhe: str) -> None:
        self.audit_logs.insert(
            0,
            {
                "id": str(uuid4()),
                "ator_sub": ator_sub,
                "recurso": recurso,
                "acao": acao,
                "permitido": permitido,
                "detalhe": detalhe,
                "criado_em": now_iso(),
            },
        )


store = InMemoryStore()
