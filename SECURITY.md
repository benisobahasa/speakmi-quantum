# Security policy

## Supported versions
The latest release on the default branch.

## Reporting a vulnerability
Please do **not** open a public issue for security problems. Contact the maintainers privately using the contact details in the repository profile, with steps to reproduce and the affected version. We aim to acknowledge reports within a week.

## Scope notes
* The local server binds to loopback by default, limits request size, and never logs request bodies. Binding elsewhere requires `--allow-remote`; if you do, set `--token` and put it behind a trusted network boundary.
* The extension inserts server text into pages with `textContent` only. Reports of any path that treats server or page text as HTML are in scope.
* The simulator and parsers process untrusted text: reports of crashes, excessive resource use or regex backtracking on crafted input are in scope.
