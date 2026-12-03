# Changelog

## [Unreleased]

### Fixed

- Make the Linux installer and runtime agree on where to find ADB, including
  explicit executable paths and Android SDK directories.
- Use the selected ADB executable for both explicit TCP targets and fresh,
  validated screen captures instead of relying on PATH or a cached frame.
- Keep Tk widget updates on the GUI thread and allow a failed start to be
  retried without reopening the app.
- Replace the obsolete duplicate GitHub Actions workflow with a Linux installer
  and desktop smoke test in the cross-platform workflow.
