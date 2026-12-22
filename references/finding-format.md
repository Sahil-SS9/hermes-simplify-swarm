# The Finding Format

All three agents report findings with the same fields, so a script can merge them.

| Field | Meaning |
|---|---|
| `id` | Agent prefix and number: `hyg-001`, `cla-001`, `cor-001` |
| `file`, `line` | Where it is, path from the repository root |
| `language` | `typescript`, `javascript`, `python`, `go` or `rust` |
| `category`, `subcategory` | From the agent's own list |
| `description` | One line |
| `current_code` | The code in question |
| `suggested_change` | What to do, or `null` if only flagging |
| `confidence` | `high`, `medium` or `low` |
| `override_risk` | `SAFE`, `CAREFUL` or `RISKY` |
| `evidence` | What was checked to support it: the search run and its result, the call sites read, the path through the code. An opinion is not evidence |

Agents may add fields of their own. `status` is added later by the merge step, never
by an agent.
