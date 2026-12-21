# Privacy audit

This review inspected the tracked current tree: documentation, configuration, source/test text, historical development materials, six ZIP/gzip evidence containers, and screenshot metadata. Git history was not rewritten; all existing branches and important evidence were retained.

## Sanitization

Personal macOS home/checkout paths were replaced with `${HOME}` and `${AWILINE_ROOT}` in current public text and evidence copies. Set `AWILINE_ROOT` to your own checkout when reproducing historical commands. Windows-style encodings of the same username were anonymized where found. Synthetic `/Users/tester`, `/Users/builder` and controlled-home fixtures are intentional test inputs, not personal paths.

Four compressed evidence containers required equivalent path sanitization. Observed outcomes, versions, error text apart from identifying paths, and recorded historical digests remain preserved. **Historical hashes describe original unsanitized experimental inputs/artifacts; sanitized evidence bytes and aggregate fingerprints are not byte-identical to the originals.** Use Git history for forensic comparison; do not treat sanitized archives as fresh runtime attestations.

The existing three application screenshots contain game/library and environment labels, no visible credentials or personal home paths. Their UI is real and was not fabricated. Screenshot inspection in this follow-up uses the previously observed images and metadata, not a newly captured app session.

## Scope and residual exposure

Credential-pattern checks cover common private-key headers, GitHub/AWS token formats and contextual review of credential-related material. No credential was identified by these checks. This is not an exhaustive proof of absence of secrets. Game titles, host models, OS versions, hashes and technical runtime identities are retained as useful engineering evidence.

Historical commits still contain original paths, and Git author metadata remains unchanged. Removing current paths cannot retract earlier public copies. No credentials were found that would require rotation. Existing attribution, public source URLs and copyright/license information were preserved.

Local untracked product notes, local agent settings, games, prefixes, caches, and user documents were excluded from publication. The original working tree's Steam modifications were preserved separately from this integration work.
