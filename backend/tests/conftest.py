import os
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config, database


@pytest.fixture(autouse=True, scope="session")
def isolate_unit_tests_from_live_supabase():
    """Garante que a suíte de testes unitários rode isolada do Supabase de produção."""
    os.environ["SUPABASE_URL"] = ""
    os.environ["SUPABASE_SERVICE_ROLE_KEY"] = ""
    config.get_settings.cache_clear()
    database._supabase_client = None
    yield
