"""Smart Lab Equipment Kit Allocator - core logic (no GUI code here).

CSP model
    Variable   : each lab group
    Domain     : (time_slot, kit) pairs where the kit is working, is permitted
                 for the group, and contains every required tool
    Constraint : two groups can never share the same (time_slot, kit) pair

Search
    Backtracking with MRV (smallest domain first) and forward checking.
    If not every group can be served, it finds the largest partial allocation.
"""
from dataclasses import dataclass, field

import pandas as pd

GROUP_COLUMNS = ["group_id", "experiment", "required_tools", "available_kit", "time_slot"]
KIT_COLUMNS = ["kit_id", "kit_name", "tools", "status"]
NODE_LIMIT = 200_000  # safety limit so the window never freezes


# ---------------------------------------------------------------- data
def split_list(text):
    """'Arduino; LED Set' -> ['Arduino', 'LED Set']"""
    return [part.strip() for part in str(text).split(";") if part.strip()]


def tool_set(text):
    """Lower-case set, so 'Arduino' and 'arduino' are the same tool."""
    return {tool.lower() for tool in split_list(text)}


def load_csv(path, columns):
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError("Missing column(s): " + ", ".join(missing))
    df = df[columns].apply(lambda col: col.str.strip())
    key = columns[0]
    if (df[key] == "").any():
        raise ValueError(f"Every row needs a {key}")
    repeated = df[key][df[key].duplicated()].unique()
    if len(repeated):
        raise ValueError(f"Duplicate {key}: " + ", ".join(repeated))
    needed = "required_tools" if key == "group_id" else "tools"
    empty = df[key][df[needed].map(lambda t: not split_list(t))]
    if len(empty):
        raise ValueError(f"Empty {needed} for: " + ", ".join(empty))
    if key == "group_id" and (df["time_slot"] == "").any():
        raise ValueError("Every group needs a time_slot")
    return df


def load_groups(path):
    return load_csv(path, GROUP_COLUMNS)


def load_kits(path):
    return load_csv(path, KIT_COLUMNS)


# ---------------------------------------------------------------- CSP model
def is_working(kit):
    return kit["status"].strip().lower() == "available"


def permitted_kits(group, kits):
    """Kits this group may use. 'ANY' or blank means all kits."""
    names = {k.upper() for k in split_list(group["available_kit"])}
    if not names or "ANY" in names:
        return kits
    return [k for k in kits if k["kit_id"].upper() in names]


def build_domains(groups, kits, flexible=False):
    """Return {group_id: [(slot, kit_id), ...]} with the best choice first."""
    all_slots = sorted({g["time_slot"] for g in groups})
    domains = {}
    for g in groups:
        need = tool_set(g["required_tools"])
        fits = [k for k in permitted_kits(g, kits)
                if is_working(k) and need <= tool_set(k["tools"])]
        # Kit with the fewest extra tools first: saves special kits for others.
        fits.sort(key=lambda k: (len(tool_set(k["tools"])), k["kit_id"]))
        slots = [g["time_slot"]]
        if flexible:
            slots += [s for s in all_slots if s != g["time_slot"]]
        domains[g["group_id"]] = [(s, k["kit_id"]) for s in slots for k in fits]
    return domains


# ---------------------------------------------------------------- backtracking
class Backtracker:
    def __init__(self, domains, node_limit=NODE_LIMIT):
        self.domains = {g: list(d) for g, d in domains.items() if d}
        self.node_limit = node_limit
        self.nodes = 0
        self.backtracks = 0
        self.best = {}
        self.limit_hit = False
        distinct = {v for d in self.domains.values() for v in d}
        # No allocation can ever be larger than this.
        self.target = min(len(self.domains), len(distinct))

    def solve(self):
        self._search({}, self.domains)
        return self.best

    def _search(self, assigned, domains):
        """Return True when the search can stop."""
        self.nodes += 1
        if self.nodes > self.node_limit:
            self.limit_hit = True
            return True
        if len(assigned) > len(self.best):
            self.best = dict(assigned)
        if len(self.best) == self.target:
            return True

        # Prune: even serving everyone still possible cannot beat the best.
        open_groups = {g: d for g, d in domains.items() if d}
        if len(assigned) + len(open_groups) <= len(self.best):
            return False

        # MRV: the group with the fewest remaining choices goes first.
        group = min(open_groups, key=lambda g: len(open_groups[g]))
        others = {g: d for g, d in open_groups.items() if g != group}

        for value in open_groups[group]:
            # Forward checking: nobody else may use this kit in this slot.
            reduced = {g: [v for v in d if v != value] for g, d in others.items()}
            assigned[group] = value
            if self._search(assigned, reduced):
                return True
            del assigned[group]          # undo = backtrack
            self.backtracks += 1

        # Last option: leave this group out and try to serve the others.
        return self._search(assigned, others)


# ---------------------------------------------------------------- result
@dataclass
class Result:
    allocated: list = field(default_factory=list)
    unallocated: list = field(default_factory=list)
    nodes: int = 0
    backtracks: int = 0
    limit_hit: bool = False


def explain_failure(group, kits, domain, users):
    """Return (missing tools, reason) for a group that got no kit."""
    if domain:
        busy = ", ".join(f"{k} ({s}) used by {users[(s, k)]}"
                         for s, k in domain if (s, k) in users)
        return "", "Conflict: " + (busy or "no free kit")

    tools = split_list(group["required_tools"])
    working = [k for k in kits if is_working(k)]
    in_working = set().union(*(tool_set(k["tools"]) for k in working))
    in_any = set().union(*(tool_set(k["tools"]) for k in kits))

    absent = [t for t in tools if t.lower() not in in_working]
    if absent:
        notes = []
        for t in absent:
            if t.lower() in in_any:
                where = ", ".join(k["kit_id"] for k in kits if t.lower() in tool_set(k["tools"]))
                notes.append(f"{t} is only in {where} (not working)")
            else:
                notes.append(f"{t} is not in any kit")
        return "; ".join(absent), "; ".join(notes)

    options = [k for k in permitted_kits(group, kits) if is_working(k)]
    if not options:
        return "", "None of the permitted kits is working"
    gaps = [([t for t in tools if t.lower() not in tool_set(k["tools"])], k["kit_id"])
            for k in options]
    gap, kit_id = min(gaps, key=lambda item: len(item[0]))
    return "; ".join(gap), f"No single permitted kit has all tools; closest is {kit_id}"


def allocate(groups_df, kits_df, flexible=False):
    groups = groups_df.to_dict("records")
    kits = kits_df.to_dict("records")
    domains = build_domains(groups, kits, flexible)

    solver = Backtracker(domains)
    solution = solver.solve()
    result = Result(nodes=solver.nodes, backtracks=solver.backtracks,
                    limit_hit=solver.limit_hit)
    users = {value: g for g, value in solution.items()}

    for g in groups:
        gid = g["group_id"]
        if gid in solution:
            slot, kit = solution[gid]
            note = "" if slot == g["time_slot"] else f"Moved from {g['time_slot']}"
            result.allocated.append({"group_id": gid, "experiment": g["experiment"],
                                     "kit_id": kit, "time_slot": slot, "note": note})
        else:
            missing, reason = explain_failure(g, kits, domains[gid], users)
            result.unallocated.append({"group_id": gid, "experiment": g["experiment"],
                                       "time_slot": g["time_slot"],
                                       "unavailable_tools": missing, "reason": reason})
    return result


def result_to_frame(result):
    rows = [{**r, "status": "Allocated"} for r in result.allocated]
    rows += [{**r, "status": "Not allocated"} for r in result.unallocated]
    columns = ["group_id", "experiment", "status", "kit_id", "time_slot",
               "unavailable_tools", "reason", "note"]
    return pd.DataFrame(rows, columns=columns).fillna("")
