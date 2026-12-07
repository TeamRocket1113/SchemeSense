"""Relationship graph API (Phase 9, CLAUDE.md rule 17, feature E3).

`unlocks` ranks documents by how many of the given schemes (or of a profile's likely and possibly
eligible schemes) require them; `subgraph` returns a capped node/edge set for the checklist page.
A profile travels only in the POST body and is never stored or logged (rule 19).
"""

from __future__ import annotations

from typing import Literal

import networkx as nx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.eligibility import Filters, effective_profile, json_response, selected_ids
from app.eligibility.engine import EligibilityEngine
from app.eligibility.models import EligibilityStatus, Profile
from app.eligibility.service import get_catalog, get_eligibility_engine, get_graph
from app.graph.build import MAX_SUBGRAPH_NODES, subgraph, unlocks
from app.schemes.catalog import Catalog

router = APIRouter(prefix="/api/graph", tags=["graph"])

MAX_SCHEMES = 200
MAX_SUBGRAPH_SCHEMES = 25
UNLOCK_STATUSES = {EligibilityStatus.ELIGIBLE, EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED,
                   EligibilityStatus.POSSIBLY_ELIGIBLE}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UnlocksRequest(_Strict):
    scheme_ids: list[str] | None = Field(None, min_length=1, max_length=MAX_SCHEMES)
    profile: Profile | None = None
    filters: Filters | None = None

    @model_validator(mode="after")
    def _one_basis(self) -> UnlocksRequest:
        if (self.scheme_ids is None) == (self.profile is None):
            raise ValueError("give exactly one of scheme_ids or profile")
        if self.filters is not None and self.profile is None:
            raise ValueError("filters apply only with a profile")
        return self


class SubgraphRequest(_Strict):
    scheme_ids: list[str] = Field(min_length=1, max_length=MAX_SUBGRAPH_SCHEMES)


class UnlockScheme(BaseModel):
    scheme_id: str
    scheme_name: str
    slug: str
    requirement_type: Literal["mandatory", "conditional", "optional"]


class Evidence(BaseModel):
    attribute: str
    label: str
    conditions_count: int
    condition_ids: list[str]
    scheme_ids: list[str]


class UnlockItem(BaseModel):
    checklist_key: str
    display_name: str
    unlocks_count: int
    mandatory_count: int
    schemes: list[UnlockScheme]
    evidences: list[Evidence]


class UnlocksResponse(BaseModel):
    basis: Literal["scheme_ids", "profile_likely_possibly"]
    scheme_count: int
    items: list[UnlockItem]


class GraphNode(BaseModel):
    id: str
    type: Literal["scheme", "document", "attribute"]
    key: str
    label: str
    scheme_count: int | None = None


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    kind: Literal["requires", "has_condition", "evidences"]
    requirement_type: Literal["mandatory", "conditional", "optional"] | None = None
    conditions_count: int | None = None
    mandatory: bool | None = None


class SubgraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    truncated: bool
    total_nodes: int
    max_nodes: int


def _resolve(catalog: Catalog, raw_ids: list[str]) -> list[str]:
    resolved = {raw: catalog.resolve(raw) for raw in raw_ids}
    unknown = [raw for raw, sid in resolved.items() if sid is None]
    if unknown:
        raise HTTPException(status_code=404, detail={"message": "Unknown scheme ids.", "scheme_ids": unknown})
    return list(dict.fromkeys(sid for sid in resolved.values() if sid is not None))


@router.post("/unlocks", response_model=UnlocksResponse)
def graph_unlocks(req: UnlocksRequest, g: nx.DiGraph = Depends(get_graph), catalog: Catalog = Depends(get_catalog),
                  engine: EligibilityEngine = Depends(get_eligibility_engine)) -> Response:
    if req.scheme_ids is not None:
        basis, ids = "scheme_ids", _resolve(catalog, req.scheme_ids)
    else:
        assert req.profile is not None
        profile = effective_profile(req.profile, req.filters)
        results = engine.evaluate_all(profile, scheme_ids=selected_ids(req.filters, engine, catalog))
        basis, ids = "profile_likely_possibly", [sid for sid, r in results.items() if r.status in UNLOCK_STATUSES]
    return json_response({"basis": basis, "scheme_count": len(ids), "items": unlocks(g, catalog, ids)})


@router.post("/subgraph", response_model=SubgraphResponse)
def graph_subgraph(req: SubgraphRequest, g: nx.DiGraph = Depends(get_graph),
                   catalog: Catalog = Depends(get_catalog)) -> Response:
    return json_response(subgraph(g, _resolve(catalog, req.scheme_ids), MAX_SUBGRAPH_NODES))
