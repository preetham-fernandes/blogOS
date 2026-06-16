"""
wp.py – WordPress REST API interactions.
Handles JWT authentication, media upload, and post creation.
"""

import requests
from typing import Optional, Tuple


# ── Authentication ─────────────────────────────────────────────────────────────

def authenticate(base_url: str, username: str, password: str) -> Tuple[bool, str]:
    """
    Obtain a JWT token from the WordPress site.
    Returns (success: bool, token_or_error_message: str)
    """
    endpoint = f"{base_url}/wp-json/jwt-auth/v1/token"
    try:
        resp = requests.post(
            endpoint,
            json={"username": username, "password": password},
            timeout=15,
            headers={"User-Agent": "Mozilla/5.0 (compatible; BlogAutomation/1.0)"},
        )
        if resp.status_code == 200:
            data = resp.json()
            token = data.get("token") or data.get("data", {}).get("token")
            if token:
                return True, token
            return False, "JWT response did not contain a token. Check the plugin configuration."
        else:
            try:
                body = resp.json()
                code = body.get("code", "")
                msg  = body.get("message", resp.text)
                # Give actionable hints based on WP error codes
                hints = {
                    "invalid_username": (
                        "\n\n💡 Hint: 'invalid_username' means the username field does not match any "
                        "WordPress login name. Note: this must be the LOGIN username (e.g. 'postmantest'), "
                        "NOT the Display Name (e.g. 'Postman Test'). Check wp-admin → Users."
                    ),
                    "incorrect_password": "\n\n💡 Hint: Username was found but the password is wrong.",
                    "invalid_email":     "\n\n💡 Hint: Try using the account email address instead of username.",
                    "jwt_auth_bad_config": (
                        "\n\n💡 Hint: JWT plugin is not configured. Add to wp-config.php:\n"
                        "define('JWT_AUTH_SECRET_KEY', 'some-random-secret');\n"
                        "define('JWT_AUTH_CORS_ENABLE', true);"
                    ),
                }
                hint = next((v for k, v in hints.items() if k in code), "")
                full_msg = f"Authentication failed ({resp.status_code}) [{code}]: {msg}{hint}"
            except Exception:
                full_msg = f"Authentication failed ({resp.status_code}): {resp.text}"
            return False, full_msg
    except requests.exceptions.ConnectionError:
        return False, f"Could not connect to {base_url}. Check the URL."
    except requests.exceptions.Timeout:
        return False, "Request timed out. The WordPress site may be slow or unreachable."
    except Exception as e:
        return False, f"Unexpected error during authentication: {e}"


# ── Media Upload ───────────────────────────────────────────────────────────────

def upload_media(
    base_url: str,
    token: str,
    image_bytes: bytes,
    filename: str,
    mime_type: str = "image/jpeg",
) -> Tuple[bool, str]:
    """
    Upload an image to WordPress media library.
    Returns (success: bool, media_id_or_error: str)
    """
    endpoint = f"{base_url}/wp-json/wp/v2/media"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Type": mime_type,
        "User-Agent": "Mozilla/5.0 (compatible; BlogAutomation/1.0)",
    }
    try:
        resp = requests.post(endpoint, headers=headers, data=image_bytes, timeout=30)
        if resp.status_code in (200, 201):
            media_id = resp.json().get("id")
            return True, str(media_id)
        else:
            try:
                msg = resp.json().get("message", resp.text)
            except Exception:
                msg = resp.text
            return False, f"Media upload failed ({resp.status_code}): {msg}"
    except requests.exceptions.Timeout:
        return False, "Media upload timed out."
    except Exception as e:
        return False, f"Unexpected error during media upload: {e}"


# ── Post Creation ──────────────────────────────────────────────────────────────

def create_post(
    base_url: str,
    token: str,
    title: str,
    content: str,
    status: str,
    categories: list,
    meta_description: str = "",
    featured_media_id: Optional[int] = None,
    author_id: Optional[int] = None,
) -> Tuple[bool, dict]:
    """
    Create a WordPress post.
    Returns (success: bool, result_dict)
    result_dict contains 'id', 'link' on success, or 'error' on failure.
    """
    endpoint = f"{base_url}/wp-json/wp/v2/posts"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (compatible; BlogAutomation/1.0)",
    }
    payload = {
        "title": title,
        "content": content,
        "status": status,
        "categories": categories,
    }
    if featured_media_id:
        payload["featured_media"] = featured_media_id
    if author_id:
        payload["author"] = author_id
    # Yoast / standard meta description via excerpt fallback
    if meta_description:
        payload["excerpt"] = meta_description

    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=20)
        if resp.status_code in (200, 201):
            data = resp.json()
            return True, {"id": data.get("id"), "link": data.get("link", "")}
        else:
            try:
                msg = resp.json().get("message", resp.text)
            except Exception:
                msg = resp.text
            return False, {"error": f"Post creation failed ({resp.status_code}): {msg}"}
    except requests.exceptions.Timeout:
        return False, {"error": "Post creation timed out."}
    except Exception as e:
        return False, {"error": f"Unexpected error during post creation: {e}"}
