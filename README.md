# GitHub Wrapped · Commit Season

A personal dashboard for exploring a year of GitHub activity. See your contributions, streaks, commits, lines added and removed, most active repositories, and top languages.

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/the-shop/mitnc/blob/main/LICENSE)

## Try the demo

Open [Commit Season on GitHub Pages](https://mtxben.github.io/github-wrapped/) or download [index.html](index.html) and open it in your browser. Use **Classic / Workbench** to switch layouts. The activity calendar can show contributions, commits, lines changed, or a color for each repository.

The HTML file works on its own and includes the Python script under **Sync guide → Download sync script**.

## Import your own data

You'll need Python 3 and the official GitHub CLI (`gh`). If you haven't signed in to GitHub through the CLI yet, run the first command. Run the sync command from the folder where you saved the script.

```sh
gh auth login --hostname github.com
python3 sync-github.py
```

In the dashboard, choose **Import JSON** and select `commit-season.json`.

To include earlier years and all branches still on GitHub, run a command like this.

```sh
python3 sync-github.py --from-year 2024 --all-branches
```

## Data and privacy

- The script uses your GitHub CLI session to read repositories it can access, including private ones. It saves the results to a local JSON file.
- The contribution calendar follows GitHub's rules. Repository statistics use commits attributed to your account on the selected branches. In all-branches mode, each commit is counted once per repository.
- The dashboard reads the JSON offline. **Export PNG** creates a summary that omits your username and repository names.
- You can share the HTML on its own. Keep the JSON private because it contains repository names and activity.

If you update `sync-github.py`, update the `bundled-sync-script` block in the HTML as well. That block contains the complete Python script encoded in Base64.
