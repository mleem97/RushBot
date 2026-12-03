# RushBot pre-deploy

The workflow creates a ZIP of the exact checkout, including the test suite but
not local configuration changes, virtual environments, or other untracked
files. The Linux and Windows jobs verify its SHA-256, extract it to a directory
with a space in its name, run the real platform installer and open and close
the desktop window. They then run dependency, syntax, lint, security, and
branch-coverage checks in the installed environment. The reports are attached
to each CI job.

Require the status check **Pre-deploy gate** for the `main` branch in GitHub
after its first successful run. Cancelled, skipped, and failed dependencies
do not qualify as a pass. Use the candidate from a **successful main run**
for manual distribution. A candidate from a failed, pending, or pull request
run is not a release. This workflow does not publish or deploy automatically.

A real USB or Wireless Debugging device and an up-to-date authorized game
session are still required for manual PvE and PvP acceptance. The automated
tests use a fake Android transport and do not enter a live match.

## Candidate build provenance

A push to this repository's `main` branch produces a **verified-main-candidate**
only after the required gate succeeds and a dedicated GitHub-hosted job checks
the digest of the exact matrix-tested ZIP, signs it through GitHub Actions
artifact attestations and verifies the returned bundle. Pull requests, feature
branch pushes, and manual dispatches do not receive signing permission.
There is no release or deployment automation.

Independently verify downloaded assets from the successful main run, using the
full commit SHA from that run:

```bash
sha256sum --strict -c rushbot.zip.sha256
gh attestation verify rushbot.zip \
  --repo mleem97/RushBot --bundle rushbot.attestation.jsonl \
  --signer-workflow mleem97/RushBot/.github/workflows/ci.yml \
  --source-ref refs/heads/main --source-digest YOUR_FULL_COMMIT_SHA \
  --predicate-type https://slsa.dev/provenance/v1 --deny-self-hosted-runners
```

These controls target the [SLSA v1.2 Build Track](https://slsa.dev/spec/v1.2/).
The attestation uses the Build Provenance **v1** predicate, which is not the
same as the **v1.2** overall specification. No formal SLSA level, isolated
reusable-builder claim, or Source Track conformance is asserted. An unsigned
`candidate` artifact is for CI diagnostics only, not for distribution.
