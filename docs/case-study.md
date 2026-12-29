# Case study: consolidating a fragmented personal media archive

## Problem

Years of Android phone migrations and partial backups created repeated files, inconsistent directory layouts, missing intervals and conflicting metadata. The archive included photos and videos from phone camera folders, messaging exports, screenshots, removable storage and laptop copies. The objective was to consolidate the media while retaining provenance and avoiding accidental loss.

## Method

1. Recover accessible source media into separate staging areas.
2. Build an inventory using file metadata and investigate date gaps.
3. Group same-size files and compare SHA-256; treat identical content separately from visual similarity.
4. Choose retained references based on context, preserving intentional albums and native messaging data.
5. Preflight same-volume moves into quarantine, maintain journals and verify references. Chronologically organise selected active media by year and month, with explicit handling of uncertain origin.
6. Compare the laptop against the active external archive, recover selected missing content, and route it by source category.
7. Reconcile move/copy journals, resolve updated retained references and repeat a final audit.

## Recorded checkpoint

The personal project recorded 114,487 expected active and quarantined paths (76,437 active records and 38,050 quarantined records). Of those, 64,456 files were freshly hashed in the duplicate audit, including all 38,050 quarantine files and 26,406 active duplicate-group members. Each of 25,237 duplicate groups had at least one freshly verified active counterpart. The other active paths were checked for existence and size; four missing files were later confirmed as intentional removals. No unexplained issue remained in that scoped audit after those exceptions were accounted for.

The quarantine represented about 22.02 GiB. This is a quarantine footprint, not space already freed by permanent deletion. The latest operation ledger contained 108,778 successful events; events can refer to the same file at multiple stages and are not unique media counts.

## What was generalised

The original phone-comparison GUI and core duplicate/chronology software are reused. Portable folder comparison, copy-only deduplication, explicit copy previews, non-overwriting verified copies and journal audit adapt the same principles to arbitrary user-selected folders. Private drive-specific PowerShell scripts, plans, restoration logs and actual files remain private. The public release does not automate destructive quarantine or restoration; these would require a separately reviewed implementation.

## What the result does not prove

A scoped audit is not an independent second backup. A hash comparison does not certify that media are visually identical, that all historical files were recovered, or that original timestamps are correct. These numbers are historical aggregate records, not reproducible benchmark data. Synthetic demo fixtures illustrate the current portable tool without disclosing any original media.
