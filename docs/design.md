# Design decisions and limitations

- Local-first: the CLI and Android GUI do not upload source data.
- Size is a fast prefilter; SHA-256 is required to identify exact byte matches.
- Reports are auditable; mutation-capable portable commands only create copies into a non-existing destination and require `--apply`. The journal records a pre-copy entry and the outcome. An incomplete journal entry fails audit.
- The comparison reports read errors and skipped links/offline files. Unmatched entries are not declared missing if there are reported scan issues.
- The deduplicated snapshot uses a deterministic representative, not a judgement of which copy has the best context. Preserve separate album or conversation structures when placement is meaningful.
- Dates and device models are clues. Video timestamps may be UTC; modification dates can be copy dates. A WhatsApp filename may record sharing rather than capture. Conflicts and uncertain dates must be reviewed.
- Chronological copying hashes source bytes at copy time; the metadata preview itself does not pin the source content or capture date.
- Journal audit validates copied destinations, not source completeness. Interrupted copies are left for inspection, not automatically deleted.
- The tools assume a stable local filesystem and sufficient space. No claim is made about resisting concurrent malicious replacement, preserving all filesystem attributes, or verifying inaccessible Android storage.
- The original private in-place moves and quarantine logic remain outside the public release. The portable workflow uses verified copy to avoid changing sole copies.
- Keep reports, journals, filenames, screenshots and original media private; use generated fixtures. No credentials or device identifiers belong in the repository.
