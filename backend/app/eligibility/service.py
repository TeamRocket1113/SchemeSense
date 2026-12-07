"""Process-wide engine and scheme catalog: loaded once at startup, read-only afterwards."""

import gc
import logging
import time

import networkx as nx

from fastapi import HTTPException

from app.db import get_engine
from app.eligibility.engine import EligibilityEngine
from app.eligibility.loader import load_rulebook
from app.graph.build import load_graph
from app.scholarships.index import ScholarshipIndex, load_index
from app.schemes.catalog import Catalog, load_catalog

log = logging.getLogger(__name__)

_engine: EligibilityEngine | None = None
_catalog: Catalog | None = None
_scholarships: ScholarshipIndex | None = None
_graph: nx.DiGraph | None = None


def load_engine() -> EligibilityEngine:
    global _engine, _catalog, _scholarships, _graph
    t0 = time.perf_counter()
    rb = load_rulebook(get_engine())
    _catalog = load_catalog(get_engine())
    _scholarships = load_index(get_engine())
    _graph = load_graph(get_engine(), _catalog)
    _engine = EligibilityEngine(rb)
    # The rulebook is immutable for the life of the process: move it out of cyclic-GC scanning,
    # otherwise every collection walks ~100k long-lived objects during request handling.
    gc.collect()
    gc.freeze()
    log.info("eligibility engine loaded: %d schemes, %d groups, %d conditions, %d scholarships, "
             "graph %d nodes / %d edges in %.2fs", len(rb.schemes), len(rb.groups), rb.condition_count,
             len(_scholarships.scholarship_ids), _graph.number_of_nodes(), _graph.number_of_edges(),
             time.perf_counter() - t0)
    return _engine


def engine_loaded() -> bool:
    return _engine is not None


def get_eligibility_engine() -> EligibilityEngine:
    """FastAPI dependency."""
    if _engine is None:
        raise HTTPException(status_code=503, detail="Eligibility engine is not loaded.")
    return _engine


def get_catalog() -> Catalog:
    """FastAPI dependency."""
    if _catalog is None:
        raise HTTPException(status_code=503, detail="Scheme catalog is not loaded.")
    return _catalog


def get_scholarship_index() -> ScholarshipIndex:
    """FastAPI dependency."""
    if _scholarships is None:
        raise HTTPException(status_code=503, detail="Scholarship index is not loaded.")
    return _scholarships


def get_graph() -> nx.DiGraph:
    """FastAPI dependency."""
    if _graph is None:
        raise HTTPException(status_code=503, detail="Relationship graph is not loaded.")
    return _graph
