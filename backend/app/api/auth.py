from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse

from app.indexing.store import store
from app.persistence.audit import record_audit
from app.schemas.models import (
    AuthConfigOut,
    AuthConfigUpdateRequest,
    AuthProviderConfigOut,
    AuthProvidersOut,
    ChangePasswordRequest,
    PasswordLoginRequest,
    RegisterRequest,
    WriteResult,
)
from app.security.oauth import OAuthError, authorize_url, exchange_identity
from app.security.passwords import is_default_password
from app.security.oauth_config import (
    admin_config_view,
    auth_is_required,
    public_provider_list,
    registration_allowed,
    save_oauth_store,
)
from app.security.public_url import resolve_public_url
from app.security.rbac import (
    User,
    authenticate_local,
    change_own_password,
    ensure_admin,
    get_user,
    register_local_user,
    require_user,
    skip_password_change,
    upsert_oauth_user,
    user_to_dict,
)
from app.security.session import (
    STATE_COOKIE,
    clear_session_cookie,
    clear_state_cookie,
    cookie_should_be_secure,
    issue_oauth_state,
    read_oauth_state,
    set_session_cookie,
    set_state_cookie,
)

router = APIRouter(prefix="/auth", tags=["auth"])
CurrentUser = User  # filled via Depends at call sites


def _session_response(request: Request, user: User) -> JSONResponse:
    payload = WriteResult(status="ok", result=user_to_dict(user)).model_dump()
    response = JSONResponse(payload)
    set_session_cookie(response, user.id, secure=cookie_should_be_secure(request))
    return response


def _frontend_login(public_url: str, **params: str) -> str:
    from urllib.parse import urlencode

    query = urlencode({k: v for k, v in params.items() if v})
    base = f"{public_url.rstrip('/')}/login"
    return f"{base}?{query}" if query else base


@router.get("/providers", response_model=AuthProvidersOut)
def list_auth_providers() -> AuthProvidersOut:
    return AuthProvidersOut(
        required=auth_is_required(),
        password=True,
        allow_registration=registration_allowed(),
        providers=public_provider_list(),
        default_credentials=_default_admin_active(),
    )


def _default_admin_active() -> bool:
    admin = get_user("admin")
    return admin is not None and is_default_password(admin.password_hash)


@router.post("/login", response_model=WriteResult)
def login_with_password(
    body: PasswordLoginRequest,
    request: Request,
) -> JSONResponse:
    try:
        user = authenticate_local(body.username, body.password)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="auth.login",
        object_type="user",
        object_id=user.id,
        after={"provider": "local", **user_to_dict(user)},
        git_revision=store.get().git.commit,
    )
    return _session_response(request, user)


@router.post("/register", response_model=WriteResult)
def register_with_password(
    body: RegisterRequest,
    request: Request,
) -> JSONResponse:
    try:
        user = register_local_user(
            username=body.username,
            password=body.password,
            display_name=body.display_name,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=user.id,
        action="auth.register",
        object_type="user",
        object_id=user.id,
        after=user_to_dict(user),
        git_revision=store.get().git.commit,
    )
    return _session_response(request, user)


@router.post("/password", response_model=WriteResult)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: User = Depends(require_user),
) -> WriteResult:
    try:
        updated = change_own_password(
            user,
            current_password=body.current_password,
            new_password=body.new_password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=updated.id,
        action="auth.password.change",
        object_type="user",
        object_id=updated.id,
        git_revision=store.get().git.commit,
    )
    set_session_cookie(response, updated.id, secure=cookie_should_be_secure(request))
    return WriteResult(status="ok", result=user_to_dict(updated))


@router.post("/password/skip", response_model=WriteResult)
def skip_password_change_endpoint(
    request: Request,
    response: Response,
    user: User = Depends(require_user),
) -> WriteResult:
    if not user.must_change_password:
        return WriteResult(status="ok", result=user_to_dict(user))
    try:
        updated = skip_password_change(user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit(
        user_id=updated.id,
        action="auth.password.skip",
        object_type="user",
        object_id=updated.id,
        git_revision=store.get().git.commit,
    )
    set_session_cookie(response, updated.id, secure=cookie_should_be_secure(request))
    return WriteResult(status="ok", result=user_to_dict(updated))


@router.get("/config", response_model=AuthConfigOut)
def get_auth_config(user: User = Depends(require_user)) -> AuthConfigOut:
    ensure_admin(user)
    view = admin_config_view()
    providers = {
        key: AuthProviderConfigOut(**value) for key, value in view["providers"].items()
    }
    return AuthConfigOut(
        public_url=str(view.get("public_url") or ""),
        default_role=str(view.get("default_role") or "viewer"),
        required=bool(view.get("required")),
        allow_registration=bool(view.get("allow_registration", True)),
        providers=providers,
    )


@router.put("/config", response_model=AuthConfigOut)
def update_auth_config(
    body: AuthConfigUpdateRequest,
    request: Request,
    response: Response,
    user: User = Depends(require_user),
) -> AuthConfigOut:
    ensure_admin(user)
    payload = body.model_dump()
    if not str(payload.get("public_url") or "").strip():
        payload["public_url"] = resolve_public_url(request)
    save_oauth_store(payload)
    record_audit(
        user_id=user.id,
        action="auth.config.update",
        object_type="auth",
        object_id="oauth",
        after={"providers": list(body.providers.keys()), "required": auth_is_required()},
        git_revision=store.get().git.commit,
    )
    set_session_cookie(response, user.id, secure=cookie_should_be_secure(request))
    return get_auth_config(user)


@router.get("/login/{provider}")
def login_with_provider(
    provider: str,
    request: Request,
    redirect_origin: str | None = None,
) -> RedirectResponse:
    public_url = resolve_public_url(request, redirect_origin)
    try:
        state = issue_oauth_state(provider, public_url)
        url = authorize_url(provider=provider, public_url=public_url, state=state)
    except OAuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    response = RedirectResponse(url=url, status_code=302)
    set_state_cookie(response, state)
    return response


@router.get("/callback/{provider}")
def auth_callback(
    provider: str,
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    cookie_state = request.cookies.get(STATE_COOKIE) or ""
    parsed = read_oauth_state(cookie_state) if cookie_state else None
    public_url = parsed[1] if parsed else resolve_public_url(request)
    secure = cookie_should_be_secure(request)
    if error:
        response = RedirectResponse(_frontend_login(public_url, error=error), status_code=302)
        clear_state_cookie(response)
        return response
    if not code or not state or not parsed or parsed[0] != provider or state != cookie_state:
        response = RedirectResponse(_frontend_login(public_url, error="invalid_state"), status_code=302)
        clear_state_cookie(response)
        return response
    try:
        identity = exchange_identity(provider=provider, public_url=public_url, code=code)
        user = upsert_oauth_user(identity)
    except (OAuthError, ValueError) as exc:
        response = RedirectResponse(_frontend_login(public_url, error=str(exc)), status_code=302)
        clear_state_cookie(response)
        return response
    record_audit(
        user_id=user.id,
        action="auth.login",
        object_type="user",
        object_id=user.id,
        after={"provider": provider, **user_to_dict(user)},
        git_revision=store.get().git.commit,
    )
    response = RedirectResponse(f"{public_url.rstrip('/')}/", status_code=302)
    set_session_cookie(response, user.id, secure=secure)
    clear_state_cookie(response)
    return response


@router.post("/logout", response_model=WriteResult)
def logout(request: Request, response: Response, user: User = Depends(require_user)) -> WriteResult:
    record_audit(
        user_id=user.id,
        action="auth.logout",
        object_type="user",
        object_id=user.id,
        git_revision=store.get().git.commit,
    )
    clear_session_cookie(response, request)
    return WriteResult(status="ok", result={"id": user.id})
