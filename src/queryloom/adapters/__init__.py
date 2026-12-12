"""Provider-specific query adapters."""

from .base import ProviderField
from .censys import Censys
from .fofa import Fofa
from .leakix import LeakIX
from .netlas import Netlas
from .shodan import Shodan
from .zoomeye import ZoomEye

shodan = Shodan()
censys = Censys()
leakix = LeakIX()
zoomeye = ZoomEye()
fofa = Fofa()
netlas = Netlas()

__all__ = [
    "Censys",
    "Fofa",
    "LeakIX",
    "Netlas",
    "ProviderField",
    "Shodan",
    "ZoomEye",
    "censys",
    "fofa",
    "leakix",
    "netlas",
    "shodan",
    "zoomeye",
]
