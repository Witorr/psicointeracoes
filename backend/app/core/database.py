from typing import Optional
from supabase import Client, create_client

from app.core.config import get_settings

_supabase_client: Optional[Client] = None


def get_supabase() -> Optional[Client]:
    """Retorna cliente Supabase configurado via service_role para o backend."""
    global _supabase_client
    if _supabase_client is not None:
        return _supabase_client

    settings = get_settings()
    if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
        return None

    _supabase_client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
    return _supabase_client
