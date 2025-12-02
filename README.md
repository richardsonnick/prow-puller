# Prow Puller

A Python tool to download artifacts from Prow jobs in Google Cloud Storage (GCS) and analyze TLS scanner compliance results.

## Dependencies

- Python 3
- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) (for `gsutil`)
- `pandas` and `matplotlib` (for analyze mode)

## Usage

The tool has two modes: **download** and **analyze**.

### Download Mode

Download artifacts from the latest run of a Prow job.

```bash
python main.py download <pr_number> <job_name> [options]
```

#### Arguments

- `pr_number`: The pull request number (e.g., `69706`).
- `job_name`: The name of the Prow job (e.g., `rehearse-69706-pull-ci-openshift-tls-scanner-main-run-scanner-on-cluster`).

#### Options

- `-d, --destination`: The local directory to download artifacts to. Defaults to the current directory.

#### Example

```bash
python main.py download 69706 rehearse-69706-pull-ci-openshift-tls-scanner-main-run-scanner-on-cluster -d ./artifacts
```

After downloading, a `run_info.json` file is created containing the PR number, job name, and Prow job ID for tracking.

### Analyze Mode

Analyze TLS scanner results from multiple runs and generate compliance progress charts.

```bash
python main.py analyze <directory> [options]
```

#### Arguments

- `directory`: Directory containing TLS scanner results (with `run_info.json` and `results.csv` files).

#### Options

- `-p, --pr-number`: Filter results by pull request number.
- `-j, --job-name`: Filter results by job name.

#### Example

```bash
python main.py analyze ./artifacts -p 69706
```

This generates a compliance progress chart showing:
1. **Component Compliance Progress** - Number of compliant components over time
2. **TLS Version Support** - Distribution of TLS versions across runs

![Compliance Progress Chart](docs/compliance_progress.png)

## Run Metadata

Each downloaded run includes a `run_info.json` file with:

```json
{
  "pr_number": "69706",
  "job_name": "rehearse-69706-pull-ci-openshift-tls-scanner-main-run-scanner-on-cluster",
  "prow_job_id": "1234567890"
}
```

This metadata is used by the analyze mode to identify and sort runs.
