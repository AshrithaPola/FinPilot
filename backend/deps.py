"""Process-wide singletons shared by the API layer and the graph nodes.

lru_cache gives us lazy, exactly-once construction without a DI framework.
Two independent backends live here on purpose:
  - get_llm():      the LLM gateway (Gemini by default, Anthropic via
                    LLM_PROVIDER) — every reasoning call (grade/generate/verify)
  - get_embeddings(): the embedding provider (EMBEDDING_PROVIDER: local
                    sentence-transformers or Gemini). It is chosen
                    independently of LLM_PROVIDER, so switching LLM providers
                    never invalidates the vector index.
"""
from functools import lru_cache

from config import get_settings
from embeddings import EmbeddingProvider, build_embeddings
from ingestion.store import HybridStore
from llm import ClaudeLLM, GeminiLLM, build_llm


@lru_cache
def get_llm() -> GeminiLLM | ClaudeLLM:
    return build_llm(get_settings())


@lru_cache
def get_embeddings() -> EmbeddingProvider:
    return build_embeddings(get_settings())


@lru_cache
def get_store() -> HybridStore:
    return HybridStore(get_settings(), get_embeddings())


@lru_cache
def get_accounts_tools():
    """The accounts tools, on the store's connection (finpilot_app, under RLS)."""
    from tools.accounts import AccountsTools

    return AccountsTools(get_store().engine)


@lru_cache
def get_token_checker():
    from auth import FirebaseTokenChecker  # auth imports this module

    return FirebaseTokenChecker(get_settings())


@lru_cache
def get_market_tools():
    """The market tools, on the store's connection (read-only reference data)."""
    from tools.market import MarketTools

    return MarketTools(get_store().engine)


@lru_cache
def get_demo_accounts():
    """The demo sign-in's Firebase calls, on the token checker's Firebase app."""
    from demo import FirebaseDemoAccounts

    return FirebaseDemoAccounts(get_token_checker()._app)


@lru_cache
def get_demo_limiter():
    from demo import RateLimiter

    s = get_settings()
    return RateLimiter(s.demo_signin_per_client, s.demo_signin_window_s, s.demo_signin_per_instance_hour)
