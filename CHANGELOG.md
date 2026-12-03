# Changelog

## [Unreleased]

### Fixed
- Wait briefly for the Co-op transition before choosing a floor and avoid
  exiting a recognized dungeon screen through its Back button.

- Make the Linux installer and runtime agree on where to find ADB, including
  explicit executable paths and Android SDK directories.
- Use the selected ADB executable for both explicit TCP targets and fresh,
  validated screen captures instead of relying on PATH or a cached frame.
- Keep Tk widget updates on the GUI thread and allow a failed start to be
  retried without reopening the app.
- Replace the obsolete duplicate GitHub Actions workflow with a Linux installer
  and desktop smoke test in the cross-platform workflow.

### Added
- Attest and verify exact tested main-branch candidates with signed build provenance.
- Build a checksummed pre-deploy candidate from the checked-out Git tree, install
  and test that exact archive on Linux and Windows, and expose one required gate.

- Verify dependency consistency, Python syntax, and branch-aware coverage in
  the environment created by the platform installer; publish per-job reports.
- Exercise installer and launcher failures, ADB transport, model recovery,
  screen-to-grid processing, and representative offline GUI and game workflows.

### Changed

- Windows uses the same ADB lookup as Linux and passes launcher flags and exit
  codes through to callers, without invoking a package manager.
- Reject invalid port ranges and handle empty image-reference directories
  without crashing recognition.

- Restore syntax lint and a security report in CI, with high-severity findings
  blocking verification.
