# Recovery and archive workflow

## A. Gather without deleting

Identify each physical disk, available capacity and health. Inventory old phone
backups, SD cards and computer folders. Copy accessible phone data to separate
destination folders, preserve source names and directories, and record errors.
For a failing phone, prioritise accessible irreplaceable files and avoid
unnecessary operations. Android device access is limited to authorised,
readable storage; inaccessible content is not verified.

## B. Build the metadata inventory

Collect source path, original name, format, dimensions, device make/model,
capture/create dates and byte size. Count each physical-path occurrence and
separate probable own-camera content from messaging and other media. Use
monthly coverage to identify unexplained gaps; absence of files is not proof
of loss (there may have been no photographs taken).

Search other local backups for missing intervals or known camera filenames,
then verify recovered copies with hashes. Update the inventory after recovery.
Do not assume older reports include newly recovered files.

## C. Exact duplicates

Same byte size is a fast prefilter, not proof. SHA-256 equality identifies
byte-identical content to very high confidence; renames do not change bytes.
Resized, edited or recompressed images generally have different hashes and
are not automatically removed. Review scan errors. One representative per
hash is a theoretical minimum; preserve intentionally duplicated contexts.

## D. Retention and quarantine (historical manual policy; public tool is copy-only)

Choose a retained reference per proposed removal. Prefer camera originals,
native WhatsApp backups over scattered exports within the same sent/received/
private context, and retain deliberate albums. A folder name is not proof
that files were deliberately curated. Review ambiguous groups.

Before moving anything, check both candidate and reference still exist,
size and SHA-256 match the recorded values, and paths are outside unrelated
archives. Exclude reparse points, ensure candidates are not also references,
and refuse overwrites. Quarantine on the same volume with preserved original
relative paths. Append a journal with OriginalPath, RetainPath, QuarantinePath,
SizeBytes, SHA256, Status and Reason. Reconcile journal against actual files.
If references move later, explicitly resolve their replacements and verify
those hashes again. Do not delete the quarantine early.

## E. Chronological archive (preview and verified copy implemented)

Build a new archive rather than reorganising the only copy in place.
Derive a month from capture metadata, then other creation data and original
filename, qualifying uncertainty. A WhatsApp filename usually describes
sharing rather than necessarily capture. A filesystem modification timestamp
may be the time of copying. Keep uncertain files for review. Use separate
Camera and Other categories; preserve intentional albums and the original
messaging hierarchy outside the chronological view.

Update the inventory after all recovery and quarantine. Exclude quarantine
from active archive scanning. Inspect proposals, resolve date conflicts,
and handle filename collisions without overwrites. Copy to a destination
with sufficient free space, compare source and destination SHA-256 and record
a reversible mapping. Do not delete a source merely because a plan exists.

## F. Final audit and ongoing backups

Verify retained file content, quarantine journals, counts, byte totals, and
any errors. Keep independent backup copies, ideally including an off-site
copy. Spot-check restored photos and videos and verify hashes after copying.
Maintain a repeatable workflow for future phone imports. Only after independent
verification and an explicit decision should redundant quarantined files be
permanently deleted.
