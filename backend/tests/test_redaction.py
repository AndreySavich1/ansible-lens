from app.security.redaction import SECRET_PLACEHOLDER, redact_log_text, redact_value


def test_redact_value_vault_key() -> None:
    assert redact_value("vault_grafana_admin_password", "s3cret") == SECRET_PLACEHOLDER
    assert redact_value("grafana_port", 3200) == 3200


def test_redact_log_text_password_and_vault() -> None:
    raw = """
ok: [host] => {"grafana_admin_password": "hunter2", "port": 3200}
vault_grafana_admin_password: !vault |
          $ANSIBLE_VAULT;1.1;AES256
          deadbeefcafe
token=abc123xyz
"""
    out = redact_log_text(raw)
    assert "hunter2" not in out
    assert "abc123xyz" not in out
    assert "deadbeefcafe" not in out
    assert SECRET_PLACEHOLDER in out
    assert "3200" in out


def test_redact_git_url_userinfo() -> None:
    from app.security.redaction import (
        redact_embedded_credentials,
        split_git_url_credentials,
        strip_git_url_userinfo,
    )

    leaked = "https://oauth2:glpat-SECRET@gitlab.com/group/repo.git"
    assert strip_git_url_userinfo(leaked) == "https://gitlab.com/group/repo.git"
    clean, token = split_git_url_credentials(leaked)
    assert clean == "https://gitlab.com/group/repo.git"
    assert token == "glpat-SECRET"
    text = redact_embedded_credentials(f"fatal: could not read '{leaked}'")
    assert text is not None
    assert "glpat-SECRET" not in text
    assert "https://gitlab.com/group/repo.git" in text
