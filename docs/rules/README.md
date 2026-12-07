# Rules

Every rule other code depends on lives here, one file per area, with an ID. Each rule names its code and its test. CI fails if a rule has no code or no test, or if code cites a rule that does not exist.

`scripts/check_rules.py` enforces this. `current_stage` in `pyproject.toml` is the stage being built:
- Rules of the current or a later stage may still be missing code and tests.
- Every rule of a finished stage (`stage < current_stage`) must name both.
- Any reference a rule names must exist, whatever its stage.

Moving `current_stage` to the next stage is how a stage closes, and the check fails until that stage's rules are complete. Rule IDs cited in `tests/` folders are not checked, so tests can use made-up IDs.

Format (YAML):

```yaml
- id: APP-01
  rule: Amounts are stored and summed exactly; rounding happens only for display or export.
  stage: 0
  code: app/money.py::for_display
  tests: [app/tests/test_money.py::test_rounding_happens_only_at_display]
```
