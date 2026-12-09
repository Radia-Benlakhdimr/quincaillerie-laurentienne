"""Erreurs d'API uniformes : {"detail": "...", "code": "..."}.

Les clients (web, mobile, bureau) traduisent `code` avec leurs fichiers i18n ;
`detail` reste lisible pour le débogage.
"""

from fastapi import HTTPException


class ApiError(HTTPException):
    def __init__(self, status_code: int, code: str, detail: str | None = None, extra: dict | None = None):
        super().__init__(status_code=status_code, detail=detail or code)
        self.code = code
        self.extra = extra or {}


def not_found(code: str = "not_found") -> ApiError:
    # Pour l'IDOR on renvoie 404 (et non 403) : on ne confirme pas l'existence de la ressource.
    return ApiError(404, code, "Ressource introuvable")


def forbidden(code: str = "forbidden", detail: str = "Accès refusé") -> ApiError:
    return ApiError(403, code, detail)


def conflict(code: str, detail: str, extra: dict | None = None) -> ApiError:
    return ApiError(409, code, detail, extra)


def bad_request(code: str, detail: str, extra: dict | None = None) -> ApiError:
    return ApiError(400, code, detail, extra)
