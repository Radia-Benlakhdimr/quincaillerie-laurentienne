"""A-AUTH-05 / ENF-04 : chaque rôle sur chaque point de terminaison protégé.

Matrice : (méthode, chemin) → rôles autorisés. Tout autre rôle doit recevoir 401/403.
Les paramètres pointent vers le magasin 1 ; commis et gérant y sont affectés.
"""

import pytest

API = "/api/v1"

ROLES = ["anonymous", "client", "clerk", "manager", "admin"]

MATRIX = [
    ("GET", "/me", {"client", "clerk", "manager", "admin"}),
    ("GET", "/cart", {"client"}),
    ("POST", "/checkout", {"client"}),
    ("GET", "/orders", {"client"}),
    ("GET", "/me/export", {"client", "clerk", "manager", "admin"}),
    ("GET", "/staff/dashboard?store_id={s1}", {"clerk", "manager", "admin"}),
    ("GET", "/staff/orders?store={s1}", {"clerk", "manager", "admin"}),
    ("GET", "/staff/inventory?store_id={s1}", {"clerk", "manager", "admin"}),
    ("POST", "/staff/inventory/receive", {"manager", "admin"}),
    ("GET", "/staff/inventory/adjustments?store_id={s1}", {"manager", "admin"}),
    ("POST", "/staff/pickups/validate", {"clerk", "manager", "admin"}),
    ("GET", "/admin/products", {"admin"}),
    ("POST", "/admin/products", {"admin"}),
    ("GET", "/admin/users", {"admin"}),
    ("POST", "/admin/users", {"admin"}),
    ("GET", "/admin/promotions", {"admin"}),
    ("GET", "/admin/reports/summary", {"admin"}),
    ("GET", "/admin/audit", {"admin"}),
    ("GET", "/admin/kb", {"admin"}),
    ("POST", "/admin/kb/reindex", {"admin"}),
]


@pytest.fixture
def headers(mk, world):
    out = {"anonymous": {}}
    for role in ROLES[1:]:
        _, h = mk(role, [world["s1"]] if role in ("clerk", "manager") else [])
        out[role] = h
    return out


@pytest.mark.parametrize("method,path,allowed", MATRIX)
def test_role_matrix(client, world, headers, method, path, allowed):
    url = API + path.format(s1=world["s1"].id)
    for role in ROLES:
        r = client.request(method, url, headers=headers[role], json={})
        if role in allowed:
            assert r.status_code not in (401, 403), f"{role} devrait accéder à {method} {path} ({r.status_code})"
        else:
            assert r.status_code in (401, 403), f"{role} ne devrait pas accéder à {method} {path} ({r.status_code})"


def test_staff_token_without_mfa_refused_everywhere(client, db, world):
    from tests.conftest import auth, make_user

    for role in ("clerk", "manager", "admin"):
        u = make_user(db, role, [world["s1"]] if role != "admin" else [])
        h = auth(u, mfa=False)
        path = "/admin/products" if role == "admin" else f"/staff/dashboard?store_id={world['s1'].id}"
        r = client.get(API + path, headers=h)
        assert r.status_code == 403 and r.json()["code"] == "mfa_required"
