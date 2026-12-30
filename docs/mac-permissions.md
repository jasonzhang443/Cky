# Permissions on a Mac

When something is missing, Cky opens a setup guide with these steps and a button to the right page. Until screen recording and the control of other apps are allowed, Cky does nothing.

Cky needs three permissions, all in **System Settings > Privacy & Security**:

1. **Microphone,** to hear you.
2. **Screen Recording,** to read your screen.
3. **Permission to control other apps,** to click, to type and to notice the keys that stop it. Its place depends on your macOS version, as shown below.

**Which app gets them?** When you start Cky from its source, macOS asks for **Terminal**, not for Cky. Then every command and script that you run in Terminal gets the same access. If you don't want that, use [the Cky app](https://github.com/jasonzhang443/Cky/releases/latest) and give the access to Cky, not to Terminal. After an update of the app you'll probably have to give it again.

**macOS 27.3 or later.** The Accessibility page now lists only apps that Apple has approved as assistive technology, and Cky isn't one. Use the new page instead. If you allowed the app before you updated to 27.3, Apple says that it stays allowed.

1. Open **System & App Protection Override**, click **+** and choose the app.
2. Press the gray button **Override System Protections**, read the five warnings, and press OK next to each one if you agree.
3. Click **Allow System & App Protection Override**, enter your password and click **Modify Settings**.
4. Quit Cky and start it again.

> **This lets the app read and control everything on your Mac,** including your files, your messages and the websites where you are signed in. macOS doesn't limit it to what Cky needs. Allow it only if you trust Cky and accept that risk.

macOS also offers **Choose Apps**, which limits the access to apps that you pick. Cky hasn't been tested that way, and the keys that stop it may not work, so don't rely on it yet.

**macOS 27.0 to 27.2.** Turn the app on under **Device Control and Data Access**. We haven't tried these versions.

**macOS 14 to 26.** Turn the app on under **Accessibility**.

To take the access back on 27.3, select the app on the same page and click **−**. Apple explains these permissions [on its support page](https://support.apple.com/149699).
