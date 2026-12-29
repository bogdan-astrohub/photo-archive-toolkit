# Publish Photo Archive Toolkit on GitHub

The ZIP is ready to extract and test. Nothing has been published for you.

## 1. Run the demo first

Install Python 3.10 or later; extract the ZIP outside your actual photo archive and open the extracted project folder. Double-click `Run_Demo.bat`, or in a terminal:

```powershell
python demo.py
python -m unittest discover -s tests -v
```

Open the demo-output folder and inspect the reports and distinct output folders. The demo does not use any of your real data. Re-run with a fresh name using `python demo.py --out demo-output-2`.

## 2. Review the content

Read README.md and docs/case-study.md. The initial portfolio version includes anonymised aggregate case-study figures; remove them if you prefer not to publish them. Never add your original personal media, inventories, quarantine maps, device identifiers, recovery journals, or actual drive paths. Do not upload your previous private ZIPs. The included .gitignore blocks common local output formats but is not a guarantee of privacy.

Choose a license if you want people to reuse the software; MIT is a simple choice if you want permissive reuse, but you should decide. In GitHub, you can add a LICENSE file using the license template after pushing. Without a license, do not describe the repository as open source. Identify yourself as the project owner and acknowledge AI assistance accurately. Review code and be ready to explain it.

## 3. Create a private GitHub repository

1. Sign in at https://github.com/new
2. Repository name: `photo-archive-toolkit`
3. Description: `Local-first photo recovery, exact deduplication and checksum-verified archiving across Android and desktop backups.`
4. Choose **Private** initially.
5. Leave README, .gitignore and license initialisation unchecked (the project already has its own files).
6. Click **Create repository** and copy the HTTPS URL displayed on the quick setup page.

## 4. Upload the code using Git (recommended)

Install Git from https://git-scm.com/download/win. Open PowerShell in the extracted project folder (the folder containing README.md and archive_tool.py).

If this is your first use of Git, configure a name and a verified GitHub email (a GitHub-provided no-reply address is fine):

```powershell
git config --global user.name "YOUR NAME"
git config --global user.email "YOUR GITHUB EMAIL"
```

Then run:

```powershell
git init -b main
git add README.md .gitignore archive_tool.py archive_actions.py demo.py Run_Demo.bat docs tests android .github
git status
git diff --cached --stat
git diff --cached --name-only
```

Check the displayed file list. Only code, docs and tests should be staged. If anything private appears, stop and unstage it with `git restore --staged -- PATH` (on an initial commit, use `git rm --cached -- PATH` if needed). Then:

```powershell
git commit -m "Initial portable photo archive toolkit release"
git remote add origin https://github.com/YOUR-USERNAME/photo-archive-toolkit.git
git remote -v
git push -u origin main
```

Replace YOUR-USERNAME with your GitHub username or use the copied URL. Git may prompt for browser authentication. Do not put credentials in the repository.

Alternative: use GitHub Desktop to add the extracted folder as a new local repository, review the changed files, commit and publish privately.

Official GitHub guide: https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github

## 5. Verify, then publish

- Open your repository and check every committed file and the rendered README.
- Open **Actions** to check the Windows/Linux test workflow. If a matrix job fails, investigate before claiming cross-platform support.
- Optionally choose a license. Choose visibility **Public** in Settings only once you are satisfied with the private preview.
- Add repository topics: `backup`, `data-integrity`, `deduplication`, `python`, `android`, `digital-preservation`.
- Optionally create a GitHub Release tagged `v0.1.0` with the source ZIP or the automatically generated source archive. Do not attach private archives.

## 6. Portfolio wording

Project title: **Photo Archive Toolkit — local-first media recovery and verification**

Short description: Designed and implemented a safety-first, reproducible workflow for reconciling multi-device media archives using SHA-256 exact duplicate detection, metadata-driven classification, verified copy operations and audit journals. Validated 25,237 duplicate groups in a real archive; extracted an AI-assisted portable Python implementation with automated tests.

Only use that description if you are comfortable explaining your own contributions versus AI assistance. The historical numbers refer to the original archive, not test results for the current release.

## 7. Updating the project

After modifying code or documentation, run tests again, inspect `git status` and changes, then commit and push selected files. Do not commit generated outputs. Preserve private recovery records independently from this repository.
