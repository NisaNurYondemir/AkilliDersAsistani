from functools import lru_cache

from supabase import Client, create_client

from .config import Settings


@lru_cache
def _client(url: str, key: str) -> Client:
    return create_client(url, key)


def get_client(settings: Settings) -> Client:
    if not settings.supabase_url or not settings.supabase_service_key:
        raise RuntimeError("SUPABASE_URL ve SUPABASE_SERVICE_KEY ayarlanmalı.")
    return _client(settings.supabase_url, settings.supabase_service_key)
