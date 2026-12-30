# Installers

One command builds each installer, on Linux, macOS or Windows:

```
python packaging/build.py mac        # dist/Cky-<version>-Mac.dmg
python packaging/build.py windows    # dist/Cky-<version>-Windows-Setup.exe
```

You need [uv](https://docs.astral.sh/uv/) and curl. For Windows installers also NSIS (`makensis`). To build the Mac app on Linux also `xorriso` and `rcodesign` (`cargo install apple-codesign`). Everything else is downloaded at fixed versions. `.github/workflows/installers.yml` builds both on GitHub, installs them there and tries them, each time the version in `cky/__init__.py` changes on `main`. If everything passes on Windows and on a Mac, it publishes them as a release, with notes from `notes.py`. If GitHub has no Mac free, that version is not published. To start it by hand, use the Actions page; it publishes only with "share" ticked.

## What people see when they install

**Mac** (Apple silicon, macOS 14 or later): open the .dmg and drag Cky to Applications. The app is not notarized by Apple, so the first start is blocked. The person goes to System Settings > Privacy & Security, scrolls down, presses **Open Anyway** and confirms ([Apple's page](https://support.apple.com/102445)). Then Cky's setup guide goes through the permissions, one at a time: Accessibility, Screen Recording and Microphone, under the name Cky. On macOS 27.3 or later, the first one is under Privacy & Security > System & App Protection Override instead.

**Windows** (10 or 11, 64-bit): run the Setup file. It has no questions, needs no administrator, and starts Cky when done. The file is not signed, so SmartScreen may show a blue warning: **More info**, then **Run anyway**. Some workplaces block that. Remove Cky in Settings > Apps.

## Signing

Nothing here needs a paid account. To get rid of the warnings:

- **Mac:** needs an Apple Developer Program membership. Then set `CKY_MAC_IDENTITY` to the name of the "Developer ID Application" certificate and `CKY_MAC_NOTARY_PROFILE` to a profile stored with `xcrun notarytool store-credentials`, and build on a Mac. This path has not been tried.
- **Windows:** needs a signing certificate or service, and even then SmartScreen can warn until enough people have installed it ([Microsoft's page](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options)). Not set up here.

Without a paid certificate, macOS ties the permissions a person gave to one exact build, so every update would lose them. `CKY_MAC_CERT` names a file with a self-made certificate and its key. Signing every release with the same one is meant to let macOS see updates as the same app. **Keep that file secret, and never replace it.** On GitHub it goes in the secret `CKY_MAC_CERT`.

## Before publishing

The workflow runs `python packaging/verify.py` on both. It opens the finished files. It checks that `personal_account.py` and keys are not in there, that Claude Code is the very file Anthropic published (compared with PyPI), and that the notices in `licenses` came along.

## Decisions

- The app is a small program (`launcher.c`) around a normal Python, not PyInstaller. macOS shows permissions under the app's own name, and both systems can be built on one machine.
- Claude Code is included exactly as Anthropic published it, and is not signed again. [Anthropic's conditions](https://code.claude.com/docs/en/legal-and-compliance) require that, and whoever publishes the installers must agree to its Commercial Terms.
- People connect Claude with their own API key. Anthropic does not let other developers' apps offer Claude plan sign-in without its approval.
- The speech model is included, so the first start downloads nothing.
- Parts of the libraries that Cky never uses are left out, about 100 MB: `av.py` stands in for PyAV, which faster-whisper only needs for opening sound files, and unused text recognition models are dropped. Most of what is left is Claude Code (325 MB) and the speech model (140 MB).
- Windows installs for one person in `%LOCALAPPDATA%\Programs\Cky`, which avoids the administrator prompt.
- Settings stay when the app is removed, unless the person says yes to deleting them.
