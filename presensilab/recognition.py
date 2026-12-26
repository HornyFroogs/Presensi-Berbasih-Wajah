"""Boundary for a local, server-controlled camera and recognition engine."""

from enum import StrEnum
from typing import Protocol


class Rejection(StrEnum):
    NO_FACE = "no_face"
    MULTIPLE_FACES = "multiple_faces"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"


class Recognizer(Protocol):
    def identify(self) -> str | Rejection:
        """Return a participant ID or a rejection. Never accept an ID from HTTP."""
        ...


class DisabledRecognizer:
    def identify(self) -> Rejection:
        return Rejection.UNAVAILABLE
