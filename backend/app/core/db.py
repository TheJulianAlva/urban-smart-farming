"""Utilidades de consulta sobre Supabase."""


def fetch_one(query) -> dict | None:
    """
    Ejecuta una consulta de una sola fila.
    maybe_single().execute() devuelve None (no un objeto) cuando no hay filas.
    """
    response = query.maybe_single().execute()
    return response.data if response else None
