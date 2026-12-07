import { apiJson } from "../../shared/api.js";

export const ROLE_CONFIG = {
  psiquiatra: { label: "Psiquiatra", canPrescribe: true, hint: "Acesso conforme vinculos ativos e habilitacoes cadastradas." },
  psicologo: { label: "Psicologo", canPrescribe: false, hint: "Acesso conforme vinculos ativos e habilitacoes cadastradas." },
  farmaceutico: { label: "Farmaceutico", canPrescribe: false, hint: "Acesso conforme vinculos ativos e habilitacoes cadastradas." },
  enfermeiro: { label: "Enfermeiro", canPrescribe: false, hint: "Acesso conforme vinculos ativos e habilitacoes cadastradas." },
  clinico_geral: { label: "Clinico geral", canPrescribe: true, hint: "Acesso conforme vinculos ativos e habilitacoes cadastradas." },
  especialista: { label: "Especialista", canPrescribe: false, hint: "Permissoes dependem da profissao de origem e das habilitacoes cadastradas." }
};

export const clinicalState = {
  activeRole: null,
  profissaoOrigem: null,
  habilitacoes: [],
  professionalId: null,
  activePatientId: null,
  patients: [],
  medications: [],
  treatments: [],
  knownInteractions: [],
  questionnaires: [],
  assessmentScores: [],
  history: [],
  alerts: [],
  schedules: []
};

export async function initializeProfessionalWorkspace(patientId = null) {
  const selected = patientId || sessionStorage.getItem("alento-selected-patient") || "";
  const query = selected ? `?patient_id=${encodeURIComponent(selected)}` : "";
  const workspace = await apiJson(`/professionals/workspace${query}`);
  clinicalState.activeRole = workspace.active_role;
  clinicalState.profissaoOrigem = workspace.profissao_origem;
  clinicalState.habilitacoes = workspace.habilitacoes_adicionais || [];
  clinicalState.professionalId = workspace.professional_id;
  clinicalState.patients = workspace.patients || [];
  clinicalState.activePatientId = workspace.active_patient_id || null;
  clinicalState.medications = workspace.medications || [];
  clinicalState.alerts = (workspace.alerts || []).map((item) => ({ ...item, justificativa: item.justificativa_tratativa || "" }));
  clinicalState.treatments = (workspace.treatments || []).map((item) => ({ ...item, historico: item.historico || [] }));
  clinicalState.history = workspace.history || [];
  clinicalState.assessmentScores = workspace.assessment_scores || [];
  clinicalState.schedules = workspace.schedules || [];
  clinicalState.knownInteractions = (workspace.known_interactions || []).map((item) => ({
    ...item,
    a: item.principio_a || item.principio_ativo_a,
    b: item.principio_b || item.principio_ativo_b,
    risco: item.risco || item.risco_clinico,
    conduta: item.conduta || item.conduta_monitoramento
  }));
  clinicalState.questionnaires = workspace.questionnaires || [];
  if (clinicalState.activePatientId) sessionStorage.setItem("alento-selected-patient", clinicalState.activePatientId);
  else sessionStorage.removeItem("alento-selected-patient");
  return clinicalState;
}

export function persistState() {
  if (clinicalState.activePatientId) sessionStorage.setItem("alento-selected-patient", clinicalState.activePatientId);
}
