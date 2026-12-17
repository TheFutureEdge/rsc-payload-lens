# Security and maintenance

Inspect trusted UTF-8 captures from your own project. Use a memory and CPU
limit when evaluating artifacts from contributors. The parser never loads
resources, executes scripts or makes requests. The 16 MiB input ceiling
limits document size. It cannot guarantee a bounded runtime for adversarial
or severely malformed markup.

The CLI reports counters and budget names. Keep captures out of version
control. A saved document can contain private user data, credentials or
application state. Use the synthetic fixture to demonstrate problems.
For a suspected vulnerability, use private reporting on GitHub when
available, or [contact the maintainer](https://ipulseai.com/contact) to
request a private channel before sharing technical details.

Future Edge Group maintains the latest major release. Submit changes via
pull request under the MIT license. Include a synthetic regression case for
each new envelope, a measurement definition and the before/after effect.
Run the unit tests and test a built wheel outside the checkout before
tagging. Document changes to fields and counting rules in release notes.
