"""Tipos del dominio que viajan entre módulos (nada de dicts sueltos)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final, Literal, get_args

Especialidad = Literal[
    "Cardiología", "Traumatología", "Dermatología", "Gastroenterología", "Salud mental", "Otra"
]
Urgencia = Literal["Urgente", "Preferente", "Regular"]
UrgenciaSalida = Literal["Urgente", "Preferente", "Regular", "Revisión humana"]

ESPECIALIDADES: Final[tuple[Especialidad, ...]] = get_args(Especialidad)
URGENCIAS: Final[tuple[Urgencia, ...]] = get_args(Urgencia)
REVISION_HUMANA: Final = "Revisión humana"

_RANGO: Final[dict[Urgencia, int]] = {"Regular": 0, "Preferente": 1, "Urgente": 2}


def rango(urgencia: Urgencia) -> int:
    """Orden de gravedad: Regular < Preferente < Urgente."""
    return _RANGO[urgencia]


def mas_alta(*urgencias: Urgencia) -> Urgencia:
    """La urgencia más grave entre las entregadas."""
    return max(urgencias, key=rango)


@dataclass(frozen=True, slots=True)
class Derivacion:
    id: str
    texto: str
    edad_rango: str = ""


@dataclass(frozen=True, slots=True)
class Etiqueta:
    id: str
    especialidad: Especialidad
    urgencia: Urgencia
    senal_de_alarma: bool


@dataclass(frozen=True, slots=True)
class TextoEnmascarado:
    texto: str
    conteos: dict[str, int]

    @property
    def total(self) -> int:
        return sum(self.conteos.values())


@dataclass(frozen=True, slots=True)
class Senal:
    """Señal de alarma afirmada (no negada) encontrada en el texto."""

    id: str
    nivel: Urgencia
    inicio: int
    fin: int


@dataclass(frozen=True, slots=True)
class ResultadoAlarmas:
    senales: tuple[Senal, ...] = ()
    inyeccion: tuple[str, ...] = ()

    @property
    def nivel_max(self) -> Urgencia | None:
        return mas_alta(*(s.nivel for s in self.senales)) if self.senales else None

    @property
    def hay_urgente(self) -> bool:
        return any(s.nivel == "Urgente" for s in self.senales)


@dataclass(frozen=True, slots=True)
class Coincidencia:
    termino: str
    inicio: int
    fin: int


@dataclass(frozen=True, slots=True)
class ResultadoRegla:
    especialidad: Especialidad
    urgencia: Urgencia
    coincidencias_especialidad: tuple[Coincidencia, ...]
    coincidencias_urgencia: tuple[Coincidencia, ...]


@dataclass(frozen=True, slots=True)
class Clasificacion:
    """Salida normalizada de cualquier backend de clasificación."""

    especialidad: Especialidad
    conf_especialidad: float
    urgencia: Urgencia
    p_urgencia: dict[Urgencia, float]
    senal_afirmada: bool
    evidencia: tuple[str, ...]
    backend: str
    modelo: str
    probabilistica: bool = True
    latencia_ms: float = 0.0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    desde_cache: bool = False

    @property
    def conf_urgencia(self) -> float:
        return self.p_urgencia[self.urgencia]

    @property
    def p_urgente(self) -> float:
        return self.p_urgencia["Urgente"]


@dataclass(frozen=True, slots=True)
class Decision:
    especialidad: Especialidad
    urgencia: UrgenciaSalida
    urgencia_sugerida: Urgencia
    confianza: float
    motivos: tuple[str, ...]
    respaldo: bool
    subida_por_regla: bool


@dataclass(frozen=True, slots=True)
class Propuesta:
    """Fila de salida + trazabilidad para el detalle y la evaluación."""

    derivacion_id: str
    especialidad: Especialidad
    urgencia: UrgenciaSalida
    explicacion: str
    confianza: float
    urgencia_sugerida: Urgencia
    motivos: tuple[str, ...] = ()
    respaldo: bool = False
    error_respaldo: str = ""
    backend: str = ""
    modelo: str = ""
    senales: tuple[str, ...] = ()
    pii_enmascarados: int = 0
    latencia_ms: float = 0.0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    desde_cache: bool = False
    urgencia_modelo: Urgencia | None = None
    especialidad_modelo: Especialidad | None = None
    p_urgente_modelo: float | None = None
    extras: dict[str, str] = field(default_factory=dict)
