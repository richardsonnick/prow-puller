# Prow Puller

A simple Python script to download artifacts from the latest run of a Prow job in Google Cloud Storage (GCS).

## Dependencies

- Python 3
- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) (for `gsutil`)

## Usage

The script takes a pull request number and a job name to find and download the latest Prow run artifacts.

```bash
python main.py <pr_number> <job_name> [options]
```

### Arguments

- `pr_number`: The pull request number (e.g., `69706`).
- `job_name`: The name of the Prow job (e.g., `rehearse-69706-pull-ci-openshift-tls-scanner-main-run-scanner-on-cluster`).

### Options

- `-d, --destination`: The local directory to download artifacts to. Defaults to the current directory.

### Example

```bash
python main.py 69706 rehearse-69706-pull-ci-openshift-tls-scanner-main-run-scanner-on-cluster -d ./artifacts
```
