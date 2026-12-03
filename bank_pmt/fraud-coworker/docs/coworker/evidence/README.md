# Fraud tile certification evidence

Synthetic data only. Every transaction, cardholder, merchant and label behind these rows is generated. No customer data.

## manifest-381a917.json

- Written by `app/certification/generate_manifests.py` (K1) on 2026-10-21.
- Consumer revision `381a917f28a84f1e3bb2038dec1866005c3aaebc`. Kit revision `046fa7a758208ff3c2b08764fa86cff848d6d447` (from `app/vendor/fins-coworker-kit.lock.json`).
- Gate checks come from `ops.gate_run` in fevm-disputes-demo at that sha. `gate-rows-381a917.json` is the exact row set used.
- The app wheel was a local `apx build` in a clean checkout of 381a917. The UI bundle was reused from a build of identical app source (`git diff 381a917 -- app/src` is empty), because bun could not resolve the local `coworker-ds` file dependency in the temporary checkout.
- That wheel is not the deployed artifact. apx stamps the build time into the wheel version, so every build has a new digest. The deployed manifest must be generated from the `.build` wheel the parent deploys.

Verify offline:

```bash
cd app
uv run python certification/generate_manifests.py verify ../docs/coworker/evidence/manifest-381a917.json \
  --repo <checkout at 381a917> --app-wheel <that checkout>/app/.build/<wheel> \
  --rows-json ../docs/coworker/evidence/gate-rows-381a917.json
```

Drop `--rows-json` to re-read `ops.gate_run` (read-only, profile `disputes-demo`). A new gate run at the same sha makes the manifest stale, and verify says so.

## conformance-31de30a/

- Written by `app/certification/conformance.py run` (K3) on 2026-10-21 at consumer revision `31de30a`. The kit's `conformance_cli` exited 0: identity, state, surface-parity, approval, reconstruction and domain-evaluation all passed.
- Local and synthetic by the kit's own rules. Identity and state run the kit's synthetic adapters. The execution record is the app's mock approve path on fixture proposal `prop-0001`. The evaluation is the app suite (149 tests) and `tests/unit` (45 tests), all passed.
- The JUnit XML is not kept: it carries the host name. Its SHA-256 is the evaluation `input_digest`.
- The artifact digest is a local wheel, not the deployed one. This is not deployed evidence.

## Deployed smoke (K2)

No run is kept here. The parent runs `app/certification/deployed_smokes.py run` after each deploy. A read-only dry run on 2026-10-21 passed `obo.valid`, `obo.missing` and `obo.invalid` against `fraud-ffd-ui`. The fraud probes failed because that deploy predates the three-segment hero cohort and serves mock data.

## Documents (K4)

`docs/coworker/field-enablement-brief.md` and `docs/coworker/maintainer-dossier.md` are rendered by `app/certification/publish_docs.py` from `manifest-381a917.json` through the kit's publication renderer. The profile requires T1, T2, T4, T4P, T7 (real run and every plant) and the kit wheel binding. T4P joined the profile on 2026-10-22 with gate-2. T1 and T4P have no row at 381a917, so both documents say NOT CERTIFIED. The documents name their manifest, and that is the default manifest for `check`. `publish_docs.py check` fails if either document drifts from the manifest.

## certify-786d323/ (K5)

- Written by `app/certification/certify.py run --level local` on 2026-10-21 at consumer revision `786d323`. Exit 0.
- Level reached: local. Decision: `partially_evidenced`. Static 7 of 7 and local 4 of 4 checks passed. The consumer and deployed levels were not run.
- Static: clean build tree, kit lock agreement, kit sources at the lock revision, smoke aliases, the K1 manifest (verified against the 381a917 checkout and wheel), the K4 documents, writing rules.
- Local: the app suite (176 tests, includes `apx dev check`, `apx build`, vendor staging and vitest) and `tests/unit` (45 tests) all passed. The kit conformance runner passed 6 of 6. The kit `certification_cli` projected the report into `local-manifest.json` (local, synthetic) and `verify-local` re-derived it.
- `absent` in `certification.json` lists what a certified decision still needs: the consumer level, the deployed smoke run, the T1 gate rows, and gate evidence at the current revision (the manifest is at 381a917).
- The JUnit XML and the wheel copy are not kept. The local manifest names the wheel by digest.

Rerun from `app/`:

```bash
uv run python certification/certify.py run --level local --output-directory <new dir> \
  --app-wheel .build/<app wheel> \
  --manifest-repo <checkout at the manifest sha> --manifest-wheel <the wheel the manifest binds>
```

## live-<sha7>-<utc stamp>/ (K6)

One directory per `scripts/kit_live.sh <deployed sha>` run. The integrator runs it after each deploy of `fraud-ffd-ui`, from the deployed checkout (HEAD must be the deployed sha). `docs/coworker/live-runs.md` gets one row per run.

- `smoke/`: the K2 deployed smoke output (read-only GETs to the app and one serving endpoint GET).
- `manifest-<sha7>.json` and `gate-rows-<sha7>.json`: the K1 manifest from that sha's `ops.gate_run` rows (one read-only SELECT).
- The K4 brief and dossier in `docs/coworker/` are re-rendered from that manifest.
- `certify/`: certify-coworker at the highest level the evidence supports. `deployed` when the smoke run wrote a report, else `local`. The deployed level needs local to pass, the smoke output to verify, and the smoke report and the manifest to bind HEAD and the same wheel. It is never `certified`: the consumer level and the kit smoke checks outside the read-only scope stay absent.
- `README.md`: every step's exit code, every check, and what is absent.

The wheel copy stays outside the repo (default a temp dir per sha). With no `FRAUD_SMOKE_SIGNING_KEY` set, an ephemeral key signs and verifies the smoke in that run only, and the README says so.
