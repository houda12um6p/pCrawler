# Local-only reduced M3 protocol

Use [MACOS_TERMINAL.md](MACOS_TERMINAL.md) for the complete copyable setup, independent phase, resume and reporting commands.

- Protocol: `protocol_reduced_m3_v1.json`; separate from the original protocol and pending manifest.
- Runner: `run_local.py init`, `run_local.py run --session … --phase A|B|C|D|D_llm|E`, and `run_local.py status --session …`.
- Work: 137 jobs, with A/B/C first; one A/C/E repetition, three D seeds, all 16 B scenarios and unchanged replay controls.
- Models: user-selected `qwen2.5:3b` and `qwen2.5:7b`; exact local manifests are frozen before inference. One model and one request at a time on a dedicated loopback Ollama server.
- Case persistence: `model_cases.py` invokes unchanged request/evaluation functions; genuine responses and completed case reports are saved exclusively with digests. Interrupted cohorts reuse prior genuine measurements rather than issuing duplicate requests. Provider-unavailable usage stays null.
- Aggregation: `aggregate_local.py --session …` reuses the existing exact scorers and figure machinery with a reduced-protocol report adapter. It creates a fresh derived directory each time.
- Tests: `python -B experiments/additional_evaluation/local_reduced/test_local.py -v`. Synthetic responses exist only in temporary software-test directories and never in scientific results.
- Preservation: all 187 frozen supplied files and 814 earlier supplementary files are checked. Original protocols, prior outputs and the original 574-job manifest remain untouched. No HPC is assumed or used.

Reduced samples limit uncertainty estimates and generalization. A lower false-positive count with lower coverage is not automatically an improvement, guarded fallback is not model participation, and reproduced API association does not establish fingerprinting intent. Do not change the protocol, model manifests or serving settings mid-session; register a separate extension if necessary.
