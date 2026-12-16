"""What kind of run a job is (M33.14, design-system/m33/run-kinds.html, option A): one word per
job for History's Kind column and filter, the job page's line and `mulebox history --kind`.

- `gate`: a full run of a project's gate job whose pass counts (gate_mark.py, passed.py);
- `related`: a run of only the tests a change reaches (`scope`, M34.2);
- `ordinary`: any other job an agent or the owner sent;
- `ci`: a GitHub Actions run on a node's runner (`kind = 'runner'`);
- `upgrade`: mulebox upgrading or restarting a node;
- `hold`: a person's hold on a node's slots (node_hold.py), which runs nothing.

`of` names a job's kind from the job itself; `clause` is the same test as SQL, for the filter
and the counts, so a row's word and the filter that finds it never disagree (the tests check
both against one set of jobs).
"""

from __future__ import annotations

from typing import Any

from mulebox.coordinator import gate_mark

KINDS = ("gate", "related", "ordinary", "ci", "upgrade", "hold")
_OWN = {"runner": "ci", "upgrade": "upgrade", "hold": "hold"}  # jobs.kind -> its run kind

# gate_mark.gates as a subquery, and passed.unverified's test of a pass that counts.
_GATES = ("(project, job) IN (SELECT project, job FROM gate_answers UNION SELECT project, narrows "
          "FROM jobs WHERE scope IS NOT NULL AND narrows IS NOT NULL)")
_BLANK = "COALESCE({}, '') = ''"
_RELATED = f"kind = 'job' AND NOT {_BLANK.format('scope')}"
_GATE = (f"kind = 'job' AND {_BLANK.format('scope')} AND {_BLANK.format('from_stage')} "
         f"AND {_BLANK.format('group_id')} AND left_out IS 0 "
         f"AND COALESCE(json_extract(tests, '$.fewer'), '') IN ('', 0) AND {_GATES}")
_SQL = {
    "gate": _GATE,
    "related": _RELATED,
    "ordinary": f"kind NOT IN ('runner', 'upgrade', 'hold') AND NOT ({_RELATED}) "
                f"AND NOT COALESCE(({_GATE}), 0)",
    "ci": "kind = 'runner'",
    "upgrade": "kind = 'upgrade'",
    "hold": "kind = 'hold'",
}


def of(job: dict[str, Any], seen: gate_mark.Gates) -> str:
    """The run kind of `job`, a store row or its wire shape; `seen` is gate_mark.gates."""
    own = _OWN.get(job.get("kind") or "job")
    if own:
        return own
    marked = gate_mark.mark({**job, "kind": "job"}, seen)
    return "related" if marked.get("scope") else "gate" if marked.get("gate") else "ordinary"


def clause(kind: str) -> str:
    """The SQL test of one kind, over the `jobs` table's columns; no parameters."""
    return _SQL[kind]
