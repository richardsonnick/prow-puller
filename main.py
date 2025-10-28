import subprocess
import sys
import argparse
import re
import os
import platform

GCS_BUCKET = "test-platform-results"
GCS_BASE_PATH = "pr-logs/pull/openshift_release"
GSUTIL_CMD = "gsutil" 


def find_latest_run_id(pr_number, job_name):
    """
    Finds the latest (highest) run ID for a given Prow job using 'gsutil ls'.
    """
    job_path = f"gs://{GCS_BUCKET}/{GCS_BASE_PATH}/{pr_number}/{job_name}/"
    command = [GSUTIL_CMD, 'ls', job_path]

    print(f"Querying for runs in: {job_path}")

    try:
        env = os.environ.copy()
        env["PYTHONWARNINGS"] = "ignore:NotOpenSSLWarning"
        result = subprocess.run(command, check=True, text=True, capture_output=True, env=env)

        run_ids = []
        pattern = re.compile(re.escape(job_name) + r"/(\d+)/")

        for line in result.stdout.splitlines():
            match = pattern.search(line)
            if match:
                run_ids.append(int(match.group(1)))

        if not run_ids:
            print(f"No valid run ID directories found in stdout:\n{result.stdout}", file=sys.stderr)
            return None

        # Find the latest (max) run ID
        latest_run_id = max(run_ids)
        print(f"Found {len(run_ids)} runs. Latest run ID: {latest_run_id}")
        return str(latest_run_id)

    except subprocess.CalledProcessError as e:
        print(f"Error querying GCS path {job_path}:", file=sys.stderr)
        print(e.stderr, file=sys.stderr)
        return None
    except FileNotFoundError:
        print(f"Error: '{GSUTIL_CMD}' command not found.", file=sys.stderr)
        print("Please ensure the Google Cloud SDK is installed and 'gsutil' is in your system's PATH.", file=sys.stderr)
        return None
    except Exception as e:
        print(f"An unexpected error occurred while finding run ID: {e}", file=sys.stderr)
        return None


def download_artifacts(gcs_path, destination):
    """
    Runs the 'gsutil -m cp -r' command to download artifacts.
    """
    command = [
        GSUTIL_CMD,
    ]

    # On macos, the multiprocessing that gsutil uses crashes python.
    if platform.system() == "Darwin":
        command.extend(["-o", "GSUtil:parallel_process_count=1"])

    command.extend([
        '-m',
        'cp',
        '-r',
        gcs_path,
        destination
    ])

    print(f"Running command: {' '.join(command)}")

    try:
        env = os.environ.copy()
        env["PYTHONWARNINGS"] = "ignore:NotOpenSSLWarning"
        subprocess.run(command, check=True, env=env)
        print(f"\nSuccessfully downloaded artifacts to {destination}.")

    except subprocess.CalledProcessError as e:
        print(f"Error running gsutil cp command:", file=sys.stderr)
        # Stderr is not captured, so we don't print e.stderr
    except FileNotFoundError:
        print(f"Error: '{GSUTIL_CMD}' command not found.", file=sys.stderr)
        print("Please ensure the Google Cloud SDK is installed and 'gsutil' is in your system's PATH.", file=sys.stderr)


def main():
    """
    Main function to parse arguments, find the latest run,
    and download its artifacts.
    """
    parser = argparse.ArgumentParser(
        description="Download artifacts from the latest run of a Prow job."
    )
    parser.add_argument(
        "pr_number",
        help="The pull request number (e.g., '69706')"
    )
    parser.add_argument(
        "job_name",
        help="The name of the Prow job (e.g., 'rehearse-69706-pull-ci-openshift-tls-scanner-main-run-scanner-on-cluster')"
    )
    parser.add_argument(
        "-d", "--destination",
        default=".",
        help="The local directory to download artifacts to (default: current directory)"
    )

    args = parser.parse_args()

    latest_run_id = find_latest_run_id(args.pr_number, args.job_name)

    if not latest_run_id:
        print("Could not determine the latest run ID. Exiting.")
        sys.exit(1)

    gcs_path_to_download = f"gs://{GCS_BUCKET}/{GCS_BASE_PATH}/{args.pr_number}/{args.job_name}/{latest_run_id}/"

    download_artifacts(gcs_path_to_download, args.destination)

main()
