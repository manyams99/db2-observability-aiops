# Publication checklist

Before a public GitHub push:

1. Confirm the project contains only fictional lab data and original project material.
2. Keep actual passwords, API tokens, local virtual environments, trained model binary files, logs and reports out of Git.
3. Review all files and any screenshots. Do not publish employer names in code comments, internal URLs, proprietary operational details or company data.
4. Initialize a local repository and inspect the files that would be staged.

```cmd
git init -b main
git check-ignore -v .env .venv models reports
git status --short
git add --dry-run .
```

Do not stage or push if credentials or local artifacts appear in the dry run. Inspect the actual staged file list again before the first commit.

5. Create an empty GitHub repository without initializing it with a README, license or gitignore, since the project already contains local files.
6. Commit the reviewed source files and use the HTTPS remote supplied by GitHub. Publish publicly only after checking the repository contents and selecting appropriate licensing/visibility preferences.

GitHub reference: https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github

## Suggested project caption

Db2 LUW Observability & AIOps Lab — containerized database, synthetic workload, custom metrics exporter, Grafana dashboards, Isolation Forest anomaly detection, and local evidence-based diagnostics. No paid LLM API required.

A LinkedIn post should describe the actual local experiment, note the small demonstration baseline, and avoid implying production deployment or autonomous root-cause resolution.
