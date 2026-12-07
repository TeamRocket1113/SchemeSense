"""Reference deterministic three-valued eligibility engine for the SchemeSense dataset.
No LLM is involved in any decision. Works over the exported CSVs (or Postgres tables with the same columns)."""
import json, collections
import pandas as pd

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
EDU_RANK = {"class_1": 1, "class_2": 2, "class_3": 3, "class_4": 4, "class_5": 5, "class_6": 6, "class_7": 7, "class_8": 8,
            "class_9": 9, "class_10": 10, "class_11": 11, "class_12": 12, "diploma_or_iti": 13, "undergraduate": 14,
            "postgraduate": 15, "mphil": 16, "phd": 17, "postdoctoral": 18}
UNIT_TO_HECTARE = {"hectare": 1.0, "acre": 0.404686}  # only universally fixed units; local units -> UNKNOWN
FIXED_ATTRIBUTES = {"age", "gender", "social_category", "disability", "disability_percentage", "domicile", "state", "citizenship",
                    "minority_community", "religion", "marital_status", "orphan_status"}
WHAT_IF_DISCLAIMER = ("What-if results are informational only. They show how the scheme rules work and are not advice to "
                      "change or misstate any fact about yourself.")
INDIVIDUAL_TYPES = {"individual"}


def AND(vals):
    vals = list(vals)
    if any(v == FAIL for v in vals): return FAIL
    if vals and all(v == PASS for v in vals): return PASS
    return UNKNOWN if vals else PASS


def OR(vals):
    vals = list(vals)
    if any(v == PASS for v in vals): return PASS
    if vals and all(v == FAIL for v in vals): return FAIL
    return UNKNOWN if vals else PASS


class Engine:
    def __init__(self, folder):
        self.s = pd.read_csv(f"{folder}/schemes.csv", keep_default_na=False, dtype=str).set_index("scheme_id")
        c = pd.read_csv(f"{folder}/scheme_conditions.csv", keep_default_na=False, dtype=str)
        g = pd.read_csv(f"{folder}/scheme_condition_groups.csv", keep_default_na=False, dtype=str)
        self.docs = pd.read_csv(f"{folder}/documents_required.csv", keep_default_na=False, dtype=str)
        self.steps = pd.read_csv(f"{folder}/scheme_application_steps.csv", keep_default_na=False, low_memory=False)
        self.cond_by_group = collections.defaultdict(list)
        for r in c.to_dict("records"):
            r["value"] = json.loads(r["comparison_value"]) if r["comparison_value"] not in ("", None) else None
            r["is_mandatory"] = str(r["is_mandatory"]).lower() == "true"
            self.cond_by_group[r["logical_group_id"]].append(r)
        self.groups = {r["group_id"]: r for r in g.to_dict("records")}
        self.children = collections.defaultdict(list)
        self.roots = collections.defaultdict(list)
        for r in g.to_dict("records"):
            r["is_mandatory"] = str(r["is_mandatory"]).lower() == "true"
            if r["parent_group_id"]:
                self.children[r["parent_group_id"]].append(r["group_id"])
            else:
                self.roots[r["scheme_id"]].append(r["group_id"])
        self.cond_count = c.groupby("scheme_id").size().to_dict()

    # ------------------------------------------------------------------ condition
    def eval_condition(self, c, p):
        decl = p.get("declarations", {})
        if c["evaluation_mode"] == "self_declaration":
            v = decl.get(c["condition_id"])
            return (UNKNOWN, None, "self-declaration not answered") if v is None else ((PASS if v else FAIL), v, "self-declared")
        a, op, req = c["attribute"], c["operator"], c["value"]
        if a not in p or p[a] is None:
            return UNKNOWN, None, f"profile has no value for '{a}'"
        v = p[a]
        try:
            if c["value_type"] == "ordinal" or a == "education_level" and isinstance(req, str):
                if v not in EDU_RANK or req not in EDU_RANK: return UNKNOWN, v, "ordinal value not on scale"
                v_, r_ = EDU_RANK[v], EDU_RANK[req]
                return self._cmp(op, v_, r_), v, "ordinal comparison"
            if a == "land_holding_area":
                unit = c["unit"] or "hectare"
                if unit not in UNIT_TO_HECTARE: return UNKNOWN, v, f"unit '{unit}' has no fixed conversion"
                req = req * UNIT_TO_HECTARE[unit]
            if op in ("in", "not_in"):
                reqset = set(req if isinstance(req, list) else [req])
                vals = set(v) if isinstance(v, (list, tuple, set)) else {v}
                hit = bool(vals & reqset)
                return (PASS if hit else FAIL) if op == "in" else (FAIL if hit else PASS), v, None
            if op in ("equals", "not_equals"):
                eq = (v == req) if not isinstance(v, list) else (req in v)
                return (PASS if eq else FAIL) if op == "equals" else (FAIL if eq else PASS), v, None
            if op == "between":
                return (PASS if req[0] <= float(v) <= req[1] else FAIL), v, None
            if op in ("exists", "not_exists"):
                has = bool(v)
                return (PASS if has else FAIL) if op == "exists" else (FAIL if has else PASS), v, None
            return self._cmp(op, float(v), float(req)), v, None
        except (TypeError, ValueError) as e:
            return UNKNOWN, v, f"type mismatch: {e}"

    @staticmethod
    def _cmp(op, v, r):
        return PASS if {"greater_than": v > r, "greater_than_or_equal": v >= r, "less_than": v < r,
                        "less_than_or_equal": v <= r, "equals": v == r, "not_equals": v != r}[op] else FAIL

    # ------------------------------------------------------------------ group / scheme
    def eval_group(self, gid, p, trace):
        g = self.groups[gid]
        results = []
        for c in self.cond_by_group.get(gid, []):
            res, val, why = self.eval_condition(c, p)
            trace.append(dict(condition_id=c["condition_id"], group_id=gid, attribute=c["attribute"], operator=c["operator"],
                              requirement=c["value"], unit=c["unit"] or None, user_value=val, result=res, note=why,
                              is_mandatory=c["is_mandatory"], is_exclusion=str(c["is_exclusion"]).lower() == "true",
                              source_sentence=c["original_source_sentence"], source_section_id=c["source_section_id"],
                              confidence=float(c["extraction_confidence"] or 0), verification_status=c["verification_status"],
                              evaluation_mode=c["evaluation_mode"]))
            if c["is_mandatory"]:
                results.append(res)
        for ch in self.children.get(gid, []):
            r = self.eval_group(ch, p, trace)
            if self.groups[ch]["is_mandatory"]:
                results.append(r)
        return OR(results) if g["logical_operator"] == "OR" else AND(results)

    def applicable_roots(self, sid, applicant_type):
        out = []
        for gid in self.roots.get(sid, []):
            grp = set(self.groups[gid]["applicant_group"].split("|"))
            if applicant_type in grp or ("unspecified" in grp and applicant_type == "individual"):
                out.append(gid)
        return out

    def evaluate(self, sid, p):
        s = self.s.loc[sid]
        atype = p.get("applicant_type", "individual")
        if atype == "individual" and str(s["evaluate_for_individual_profile"]).lower() != "true" and not p.get("include_non_individual"):
            return dict(scheme_id=sid, status="NOT_APPLICABLE", reason="scheme targets non-individual applicants", trace=[])
        roots = self.applicable_roots(sid, atype)
        if not roots:
            return dict(scheme_id=sid, status="NOT_APPLICABLE", reason=f"no eligibility rules for applicant type '{atype}'", trace=[])
        trace = []
        res = AND(self.eval_group(g, p, trace) for g in roots)
        if not any(t["is_mandatory"] for t in trace):
            res = UNKNOWN  # guard: no mandatory rule extracted -> never claim eligibility
        verified = s["verification_status"] == "VERIFIED"
        if res == PASS:
            status = "ELIGIBLE" if verified else "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED"
        elif res == FAIL:
            status = "NOT_ELIGIBLE"
        else:
            status = "POSSIBLY_ELIGIBLE"
        if not trace:
            status = "POSSIBLY_ELIGIBLE"
        return dict(scheme_id=sid, scheme_name=s["scheme_name"], status=status, no_rules_extracted=not any(t["is_mandatory"] for t in trace), logic_result=res, verification_status=s["verification_status"],
                    failed=[t for t in trace if t["result"] == FAIL and t["is_mandatory"]],
                    unknown=[t for t in trace if t["result"] == UNKNOWN and t["is_mandatory"]], trace=trace)

    def evaluate_all(self, p, scheme_ids=None):
        ids = scheme_ids if scheme_ids is not None else list(self.s.index)
        if "state" in p and p.get("restrict_to_state", True):
            ids = [i for i in ids if self.s.loc[i, "state"] in ("Pan India", p["state"])]
        return {i: self.evaluate(i, p) for i in ids}

    # ------------------------------------------------------------------ what-if & follow-up
    def what_if(self, p, attribute, value, base=None):
        base = base or self.evaluate_all(p)
        p2 = dict(p); p2[attribute] = value
        new = self.evaluate_all(p2, list(base))
        changed = [dict(scheme_id=k, before=base[k]["status"], after=new[k]["status"]) for k in base if base[k]["status"] != new[k]["status"]]
        return dict(attribute=attribute, hypothetical_value=value, is_fixed_attribute=attribute in FIXED_ATTRIBUTES,
                    disclaimer=WHAT_IF_DISCLAIMER, changes=changed)

    def smallest_changes(self, p, base=None):
        """For failing mandatory numeric conditions, the threshold value that would satisfy each, ranked by schemes unlocked."""
        base = base or self.evaluate_all(p)
        cands = collections.Counter()
        for r in base.values():
            for t in r.get("failed", []):
                if t["evaluation_mode"] != "profile_attribute":
                    continue
                if isinstance(t["requirement"], (int, float)) and t["operator"] in ("less_than_or_equal", "greater_than_or_equal"):
                    cands[(t["attribute"], t["requirement"])] += 1
                elif t["operator"] == "less_than" and isinstance(t["requirement"], (int, float)):
                    cands[(t["attribute"], t["requirement"] - 1)] += 1
        out = []
        for (a, v), _ in cands.most_common(8):
            w = self.what_if(p, a, v, base)
            gained = [c for c in w["changes"] if c["before"] == "NOT_ELIGIBLE" and c["after"] != "NOT_ELIGIBLE"]
            out.append(dict(attribute=a, value=v, schemes_no_longer_failing=len(gained), is_fixed_attribute=a in FIXED_ATTRIBUTES))
        return dict(disclaimer=WHAT_IF_DISCLAIMER, suggestions=sorted(out, key=lambda x: -x["schemes_no_longer_failing"]))

    def follow_up(self, p, base=None):
        base = base or self.evaluate_all(p)
        cnt = collections.Counter()
        for r in base.values():
            if r["status"] in ("POSSIBLY_ELIGIBLE",):
                for a in {t["attribute"] for t in r["unknown"] if t["evaluation_mode"] == "profile_attribute"}:
                    cnt[a] += 1
        return cnt.most_common(5)

    # ------------------------------------------------------------------ readiness
    def checklist(self, scheme_ids):
        d = self.docs[self.docs.scheme_id.isin(scheme_ids) & (self.docs.include_in_checklist.astype(str).str.lower() == "true")]
        items = []
        for key, g in d.groupby("checklist_key"):
            items.append(dict(checklist_key=key, required_by=sorted(set(g.scheme_id)),
                              requirement_types=sorted(set(g.requirement_type)),
                              alternatives=sorted({a for x in g.alternative_document_types if x for a in x.split("|")}),
                              example_wording=g.document_name.iloc[0], source_sections=sorted(set(g.source_section_id)), have=False))
        return sorted(items, key=lambda x: (-len(x["required_by"]), x["checklist_key"]))
