
"""v4: v3 two-pass mechanism search + evidence checklist; p_regress is a fixed function of audited checklist items (no free-form probability)."""
P1_SYSTEM = ("You are hunting for bugs a pull request could introduce, using the full codebase at its parent commit and its recent commit history. "
             "Do not decide whether the pull request should be merged. Reply with one JSON object and no other text.")
P1_TASK = """Task: list up to 3 of the most concrete bug or regression hypotheses this diff could introduce. List fewer if fewer are real. For each, fill every evidence field from the codebase above.
Output JSON schema:
{"hypotheses": [{
  "rank": int,
  "hypothesis": string,
  "failing_input": string (the exact call, input, config, or usage that fails; "none" if you cannot name one),
  "wrong_behavior": string (what happens instead: exception, wrong value, broken type, lost header, etc.),
  "trigger_path": [{"path": string, "symbol": string, "line": int}] (from the changed code to where the failure surfaces; cite existing code, not only the diff),
  "default_path": boolean (true if default configuration or common usage reaches this path; false if it needs an unusual platform, flag, or input),
  "default_path_why": string,
  "covering_tests": [{"path": string, "test": string}] (existing or added tests that execute this exact path; [] if none),
  "contract_change": boolean (true if a public API, type signature, documented behavior, or output format changes for existing users)
}]}"""
def p1_messages(header, body, diff, codebase):
    user = "\n".join([header, "", "===== CODEBASE AT PARENT COMMIT (+ recent commits) =====", codebase, "===== END CODEBASE =====", "",
        "===== PULL REQUEST =====", "Pull request body:", body.strip(), "", "Diff:", diff.rstrip(), "===== END PULL REQUEST =====", "", P1_TASK])
    return [{"role": "system", "content": P1_SYSTEM}, {"role": "user", "content": user}]
P2_SYSTEM = "You audit evidence for bug hypotheses about a pull request. Be strict: a box is true only if the cited evidence actually satisfies it. Reply with one JSON object and no other text."
P2_TASK = """For each hypothesis, answer each checklist item true or false:
A concrete_input: failing_input names a specific call, input, or configuration (not "some users", "edge cases", or "none").
B traced_path: trigger_path cites at least one existing file/symbol/line outside the diff and connects the changed code to the failure.
C default_path: the path is reached under default configuration or common usage (default_path is true and default_path_why is convincing).
D untested_path: covering_tests is empty, or the listed tests clearly do not exercise the failing input.
E contract_change: the change alters a public API, type, documented behavior, or output format for existing users.
Output JSON schema:
{"audit": [{"rank": int, "A": boolean, "B": boolean, "C": boolean, "D": boolean, "E": boolean, "note": string}]}"""
def p2_messages(header, body, diff, hypotheses_json):
    user = "\n".join([header, "", "Pull request body:", body.strip(), "", "Diff:", diff.rstrip(), "", "Hypotheses with evidence (from a codebase-wide review):", hypotheses_json, "", P2_TASK])
    return [{"role": "system", "content": P2_SYSTEM}, {"role": "user", "content": user}]
def p_from_items(a):
    """Fixed mapping. Neither A nor B: 0.02. Exactly one: 0.10. A and B: 0.30 + 0.25*C + 0.20*D + 0.15*E (max 0.90)."""
    A, B, C, D, E = (bool(a.get(k)) for k in "ABCDE")
    if not A and not B: return 0.02
    if A != B: return 0.10
    return round(min(0.90, 0.30 + 0.25*C + 0.20*D + 0.15*E), 2)
