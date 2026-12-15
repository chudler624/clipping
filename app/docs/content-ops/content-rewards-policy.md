# Content Rewards standard submission window (as used by this app)

**What the app uses:** a clip must be submitted to a Content Rewards campaign within **30 minutes** of posting it.

**Where this comes from (evidence label: OWNER-STATED, not independently verified):**
the owner's milestone brief of 2026-12-15 states this as the standard Content Rewards policy. The app has **not** found it on the public
campaign page (the Serhant page states no submission window) and has not read a Content Rewards policy document. UNKNOWN: the URL of the
official policy text. Add it here when the owner has it.

**How the app treats it**
- It is never applied automatically. The owner presses *Use the documented Content Rewards policy (30 min)* in the campaign workspace.
  That saves `submission_window_minutes = 30` as **owner-confirmed** with this file named as the source.
- A campaign's own brief overrides it: confirm the campaign's value in the requirements table to replace it.
- Only Content Rewards campaigns are offered the helper. For any other marketplace the window stays unknown until confirmed.
- A posting package is pinned to the requirements version it was made under. Applying the window later does not change a package that is
  already posted; the countdown for such a post stays "window unknown" (shown honestly) unless the owner corrects it.
- A countdown never starts from a draft preapproval; draft preapproval is a separate requirement.
