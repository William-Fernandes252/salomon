"""AuthProvider and CredentialProvider adapters binding each request to a Workspace-scoped Member."""

from decimal import Decimal

from salomon_core.ports import (
    AuthenticatedMember,
    AuthProvider,
    CredentialProvider,
    WorkspaceQuotaDecision,
)
from salomon_core.settings import SalomonSettings


class AuthNotConfiguredError(RuntimeError):
    """Raised when the configured auth mode has no registered AuthProvider (fails closed)."""


class LocalSingleUserAuthProvider:
    """Default AuthProvider for solo self-hosted deployments (`SALOMON_AUTH_MODE=local_single_user`)."""

    def __init__(self, settings: SalomonSettings) -> None:
        self._workspace_id = settings.default_workspace_id

    async def authenticate(self, authorization_header: str | None) -> AuthenticatedMember:
        _ = authorization_header
        return AuthenticatedMember(
            member_id="local-owner",
            workspace_id=self._workspace_id,
            role="owner",
        )


def create_auth_provider(
    settings: SalomonSettings,
    *,
    auth_provider: AuthProvider | None = None,
) -> AuthProvider:
    """Selects the AuthProvider for `settings.auth_mode` without branching on deployment mode.

    An explicitly supplied `auth_provider` always wins: it is the JWT/`Authorization` header hook
    point where an OIDC/JWT verifier implementing the `AuthProvider` port (e.g., an `ee/` SSO
    adapter or a self-hosted Authentik/Keycloak integration) is plugged in. With
    `SALOMON_AUTH_MODE=oidc` and no provider, the app refuses to start rather than silently
    falling back to single-user access.
    """
    if auth_provider is not None:
        return auth_provider
    if settings.auth_mode == "local_single_user":
        return LocalSingleUserAuthProvider(settings)
    msg = (
        "SALOMON_AUTH_MODE=oidc requires an AuthProvider implementation "
        "(pass `auth_provider=` to create_app)."
    )
    raise AuthNotConfiguredError(msg)


class EnvironmentCredentialProvider:
    """Default CredentialProvider: one operator-supplied Anthropic key shared by all Workspaces.

    Platform-managed per-Workspace keys, metered quotas, and BYOK live behind the same port in `ee/`.
    """

    def __init__(self, settings: SalomonSettings) -> None:
        secret = settings.anthropic_api_key
        key = secret.get_secret_value().strip() if secret is not None else ""
        self._api_key: str | None = key or None

    async def resolve_inference_access(
        self, workspace_id: str, *, estimated_cost_usd: Decimal
    ) -> WorkspaceQuotaDecision:
        _ = (workspace_id, estimated_cost_usd)
        if self._api_key is None:
            return WorkspaceQuotaDecision(
                allowed=False,
                api_key=None,
                remaining_budget_usd=None,
                reason=(
                    "Anthropic API key is not configured. "
                    "Set ANTHROPIC_API_KEY (or SALOMON_ANTHROPIC_API_KEY)."
                ),
            )
        return WorkspaceQuotaDecision(
            allowed=True, api_key=self._api_key, remaining_budget_usd=None
        )


def create_credential_provider(settings: SalomonSettings) -> CredentialProvider:
    """Returns the MIT default CredentialProvider (operator environment key)."""
    return EnvironmentCredentialProvider(settings)
