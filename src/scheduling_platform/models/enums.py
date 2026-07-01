# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Controlled vocabularies for the canonical model."""
from __future__ import annotations

import enum


class RelationshipType(enum.Enum):
    """Precedence relationship types (the only four valid values)."""

    FS = "FS"  # finish-to-start
    SS = "SS"  # start-to-start
    FF = "FF"  # finish-to-finish
    SF = "SF"  # start-to-finish


class ConstraintType(enum.Enum):
    """Activity date constraints (Primavera/MSP semantics)."""

    MSO = "MSO"  # must start on
    MFO = "MFO"  # must finish on
    SNET = "SNET"  # start no earlier than
    FNET = "FNET"  # finish no earlier than
    SNLT = "SNLT"  # start no later than
    FNLT = "FNLT"  # finish no later than
    ALAP = "ALAP"  # as late as possible


class CodeSystem(enum.Enum):
    """Cost-account classification systems."""

    MasterFormat = "MasterFormat"
    UniFormat = "UniFormat"
    OmniClass = "OmniClass"
