# Triggers

Workflows run when one of these files changes on main (workflow_dispatch isn't used).

| File | Runs | Content |
| --- | --- | --- |
| `freeze-run` | Freeze | `date=YYYY-MM-DD` (a first Tuesday), `lanes=all` or `id,id`, `regimes=yes` or `no` |
| `publish-run` | Publish now | anything (change it to run) |
| `correct-run` | Publish, correction mode | the month to correct, `YYYY-MM`, or `all` (every month still inside its correction window; needed when the base month is wrong) |
| `pin-run` | Pin bump now | anything (change it to run) |
| `site-run` | Site release (`site-N`, text only) | the release notes |
