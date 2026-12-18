"""Excepciones propias del componente."""


class TriageError(Exception):
    """Error base del componente."""


class FallbackError(TriageError):
    """El clasificador externo no respondió de forma utilizable; se debe usar la regla de respaldo."""


class PIIError(TriageError):
    """Se detectó un posible dato personal en un texto que iba a salir del componente."""


class ConfigError(TriageError):
    """La configuración no es válida."""
