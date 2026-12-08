# Security policy

## Supported versions

Dubon is pre-1.0. Only the latest release and the `main` branch receive fixes.

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Report it privately through GitHub: go to the repository's **Security** tab and click
[**Report a vulnerability**](https://github.com/waynermaia/dubon/security/advisories/new).
Include what you found, how to reproduce it and what an attacker could do with it.

You can expect a first reply within a week. Once a fix is released, the advisory is
published and you are credited, unless you prefer otherwise.

## What is in scope

Dubon runs entirely on your Mac. The parts most worth scrutiny:

- the virtual microphone driver, which is loaded by the macOS audio service;
- the engine's local HTTP API (bound to `127.0.0.1`, POSTs require a custom header);
- the install scripts, which use `sudo` to place the driver.

## Voice models are code

RVC `.pth` models are Python pickles: loading one can execute arbitrary code inside the
voice converter. That is a property of the format, not a vulnerability in Dubon. Only load
models from sources you trust.
