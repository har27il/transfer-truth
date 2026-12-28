"""Single home for which NIM model each pipeline runs — nothing else defines one.

Two constants on purpose (June 25 post-mortem): the extraction ENGINE and the
outcome RESOLVER are different tasks with different safety properties. The
engine is graded by the golden eval (tests/golden/) and a bad model there
silently starves the whole site; the resolver fails safe by design (an
unparseable answer resolves to "unclear" and the positive-evidence rule drops
it). Keeping both defaults in ONE file makes drift impossible to miss — on
June 25 the engine default was edited to a reasoning model while the resolver
kept the old one, and the split-brain ran undetected for a week.

Env overrides:
  NIM_MODEL           engine only — golden-eval.yml uses this to A/B candidates.
  NIM_RESOLVER_MODEL  resolver only.

Changing DEFAULT_NIM_MODEL requires a green golden-eval run and an entry in
EVALUATED_MODELS (tests/test_nim_models.py) — the cron's test gate refuses to
run an unevaluated engine default. That test is the guard; do not "fix" it by
adding a model you haven't evaluated.
"""
import os

# The known-good default: passed the golden eval (>=80% pass / >=90% field
# accuracy). 2026-07-05: switched to nemotron-3-super after meta/llama-3.3-70b's
# serverless endpoint degraded into 100% timeouts. Eval run 28741893878:
# 87% pass / 98% field with NIM_MAX_TOKENS>=2048 (reasoning models need <think>
# headroom or they truncate into parse failures — never lower it below that).
# 2026-10-22: switched to nemotron-3-ultra after nemotron-3-super's hosted endpoint
# started returning 404 "Function not found" (no longer listed on build.nvidia.com).
# Eval run 39826481885: 85% pass / 97% field at NIM_MAX_TOKENS=2048.
# 2026-12-28: switched to qwen4-35b-a3b after nemotron-3-ultra started returning 404
# "Function not found" on 2026-12-24 (still listed in /v1/models, so the list proves
# nothing). Eval run 52289378910: 89% pass / 98% field at NIM_MAX_TOKENS=2048. Tried the
# same day and failed: minimax-m3.1-flash and step-5-preview (both timed out at 90s) and
# nemotron-3.5-super-vl-120b (run 52289538025).
DEFAULT_NIM_MODEL = "qwen/qwen4-35b-a3b"

ENGINE_MODEL = os.environ.get("NIM_MODEL", DEFAULT_NIM_MODEL)
RESOLVER_MODEL = os.environ.get("NIM_RESOLVER_MODEL", DEFAULT_NIM_MODEL)
