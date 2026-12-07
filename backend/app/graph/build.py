"""NetworkX graph of schemes, documents and attributes, built once at startup (read-only afterwards).

Nodes  ("scheme:<scheme_id>", "doc:<checklist_key>", "attr:<attribute>"):
  scheme    every scheme
  document  every checklist_key used by a row with include_in_checklist = true
  attribute every attribute used by a structured (profile_attribute) condition, plus the mapped ones
Edges:
  scheme -> document   kind "requires": strongest requirement_type of that scheme's rows for the key
  scheme -> attribute  kind "has_condition": the structured condition ids on that attribute
  document -> attribute kind "evidences": only from app.graph.mapping.DOCUMENT_EVIDENCES

Used for two things only: "getting this document unlocks N of your schemes" (unlocks) and a small
subgraph for the checklist page (subgraph).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import networkx as nx
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db import SCHEMA
from app.eligibility.explain import attribute_label
from app.graph.mapping import DOCUMENT_EVIDENCES
from app.schemes.catalog import Catalog
from app.schemes.checklist import _RANK, strongest
from app.schemes.labels import document_label

MAX_SUBGRAPH_NODES = 150


def scheme_node(sid: str) -> str:
    return f"scheme:{sid}"


def doc_node(key: str) -> str:
    return f"doc:{key}"


def attr_node(attribute: str) -> str:
    return f"attr:{attribute}"


def build_graph(catalog: Catalog, documents: Iterable[Mapping[str, Any]],
                conditions: Iterable[Mapping[str, Any]]) -> nx.DiGraph:
    """Pure builder. `documents`: include_in_checklist rows (scheme_id, checklist_key, requirement_type);
    `conditions`: structured condition rows (condition_id, scheme_id, attribute, is_mandatory)."""
    g = nx.DiGraph()
    for sid, m in catalog.schemes.items():
        g.add_node(scheme_node(sid), type="scheme", key=sid, label=m.scheme_name)

    req: dict[tuple[str, str], list[str]] = defaultdict(list)
    for d in documents:
        req[(d["scheme_id"], d["checklist_key"])].append(d["requirement_type"])
    for (sid, key), levels in req.items():
        dn = doc_node(key)
        if dn not in g:
            g.add_node(dn, type="document", key=key, label=document_label(key))
        g.add_edge(scheme_node(sid), dn, kind="requires", requirement_type=strongest(levels))

    conds: dict[tuple[str, str], list[tuple[str, bool]]] = defaultdict(list)
    for c in conditions:
        conds[(c["scheme_id"], c["attribute"])].append((c["condition_id"], bool(c["is_mandatory"])))
    for (sid, attribute), items in conds.items():
        an = attr_node(attribute)
        if an not in g:
            g.add_node(an, type="attribute", key=attribute, label=attribute_label(attribute))
        g.add_edge(scheme_node(sid), an, kind="has_condition",
                   condition_ids=tuple(i for i, _ in items),
                   mandatory_condition_ids=tuple(i for i, mand in items if mand))

    for key, attributes in DOCUMENT_EVIDENCES.items():
        dn = doc_node(key)
        if dn not in g:
            continue
        for attribute in attributes:
            an = attr_node(attribute)
            if an not in g:
                g.add_node(an, type="attribute", key=attribute, label=attribute_label(attribute))
            g.add_edge(dn, an, kind="evidences")
    return g


def load_graph(engine: Engine, catalog: Catalog) -> nx.DiGraph:
    with engine.connect() as conn:
        documents = [dict(r._mapping) for r in conn.execute(text(
            f"SELECT scheme_id, checklist_key, requirement_type FROM {SCHEMA}.documents_required "
            f"WHERE include_in_checklist ORDER BY scheme_id, document_id"))]
        conditions = [dict(r._mapping) for r in conn.execute(text(
            f"SELECT condition_id, scheme_id, attribute, is_mandatory FROM {SCHEMA}.scheme_conditions "
            f"WHERE evaluation_mode = 'profile_attribute' ORDER BY scheme_id, condition_id"))]
    return build_graph(catalog, documents, conditions)


# ------------------------------------------------------------------------------------- queries
def shown_label(data: Mapping[str, Any]) -> str:
    """A node label in the request's language. Stored labels are English (they also fix the
    sort order, so rankings never depend on the language); scheme names are never translated."""
    if data["type"] == "document":
        return document_label(data["key"])
    if data["type"] == "attribute":
        return attribute_label(data["key"])
    return data["label"]


def _docs_of(g: nx.DiGraph, sid: str) -> list[tuple[str, dict[str, Any]]]:
    return [(v, d) for v, d in g.adj[scheme_node(sid)].items() if d["kind"] == "requires"]


def unlocks(g: nx.DiGraph, catalog: Catalog, scheme_ids: Sequence[str]) -> list[dict[str, Any]]:
    """Documents ranked by how many of `scheme_ids` require them (include_in_checklist rows only).

    Each item lists those schemes and, per attribute the document evidences, the structured
    conditions on that attribute in those schemes.
    """
    ids = [s for s in dict.fromkeys(scheme_ids) if scheme_node(s) in g]
    needed: dict[str, list[tuple[str, str]]] = defaultdict(list)   # doc node -> [(scheme_id, requirement_type)]
    for sid in ids:
        for dn, data in _docs_of(g, sid):
            needed[dn].append((sid, data["requirement_type"]))

    items = []
    for dn, pairs in needed.items():
        node = g.nodes[dn]
        evidences = []
        for an, edata in g.adj[dn].items():
            if edata["kind"] != "evidences":
                continue
            cond_ids: list[str] = []
            schemes_with: list[str] = []
            for sid, _ in pairs:
                e = g.get_edge_data(scheme_node(sid), an)
                if e:
                    cond_ids.extend(e["condition_ids"])
                    schemes_with.append(sid)
            evidences.append({"attribute": g.nodes[an]["key"], "label": shown_label(g.nodes[an]),
                              "conditions_count": len(cond_ids), "condition_ids": cond_ids,
                              "scheme_ids": schemes_with})
        items.append({
            "checklist_key": node["key"], "display_name": shown_label(node), "_sort": node["label"].casefold(),
            "unlocks_count": len(pairs),
            "mandatory_count": sum(rt == "mandatory" for _, rt in pairs),
            "schemes": [{"scheme_id": sid, "scheme_name": catalog.schemes[sid].scheme_name,
                         "slug": catalog.schemes[sid].slug, "requirement_type": rt} for sid, rt in pairs],
            "evidences": evidences,
        })
    items.sort(key=lambda it: (-it["unlocks_count"], -it["mandatory_count"], it["_sort"]))
    for it in items:
        del it["_sort"]
    return items


def subgraph(g: nx.DiGraph, scheme_ids: Sequence[str], max_nodes: int = MAX_SUBGRAPH_NODES) -> dict[str, Any]:
    """Nodes and edges for the selected schemes, their documents and their condition attributes.

    Priority when the cap is hit: schemes, then documents that evidence an attribute of these schemes,
    then those attributes, then other documents (most schemes first), then other attributes.
    """
    ids = [s for s in dict.fromkeys(scheme_ids) if scheme_node(s) in g]
    doc_count: dict[str, int] = defaultdict(int)
    attr_count: dict[str, int] = defaultdict(int)
    for sid in ids:
        for v, d in g.adj[scheme_node(sid)].items():
            if d["kind"] == "requires":
                doc_count[v] += 1
            else:
                attr_count[v] += 1

    def by_count(counts: Mapping[str, int], nodes: Iterable[str]) -> list[str]:
        return sorted(nodes, key=lambda n: (-counts[n], g.nodes[n]["label"].casefold()))

    linked_docs = {d for d in doc_count if any(a in attr_count for a in g.adj[d])}
    linked_attrs = {a for d in linked_docs for a in g.adj[d] if a in attr_count}
    order = ([scheme_node(s) for s in ids]
             + by_count(doc_count, linked_docs)
             + by_count(attr_count, linked_attrs)
             + by_count(doc_count, set(doc_count) - linked_docs)
             + by_count(attr_count, set(attr_count) - linked_attrs))
    total = len(order)
    keep = order[:max_nodes]
    kept = set(keep)

    nodes = []
    for n in keep:
        data = g.nodes[n]
        node: dict[str, Any] = {"id": n, "type": data["type"], "key": data["key"], "label": shown_label(data)}
        if data["type"] == "document":
            node["scheme_count"] = doc_count[n]
        elif data["type"] == "attribute":
            node["scheme_count"] = attr_count[n]
        nodes.append(node)

    edges = []
    for u in keep:
        for v, d in g.adj[u].items():
            if v not in kept:
                continue
            e: dict[str, Any] = {"id": f"{u}->{v}", "source": u, "target": v, "kind": d["kind"]}
            if d["kind"] == "requires":
                e["requirement_type"] = d["requirement_type"]
            elif d["kind"] == "has_condition":
                e["conditions_count"] = len(d["condition_ids"])
                e["mandatory"] = bool(d["mandatory_condition_ids"])
            edges.append(e)
    edges.sort(key=lambda e: (e["kind"], _RANK.get(e.get("requirement_type", ""), 9), e["id"]))
    return {"nodes": nodes, "edges": edges, "truncated": total > len(keep),
            "total_nodes": total, "max_nodes": max_nodes}
