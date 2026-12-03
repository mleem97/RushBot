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
