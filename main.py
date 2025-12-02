import subprocess
import sys
import argparse
import re
import os
import platform
import json
import glob

try:
    import pandas as pd
    import matplotlib.pyplot as plt
    ANALYSIS_AVAILABLE = True
except ImportError:
    ANALYSIS_AVAILABLE = False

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


def write_metadata(destination, pr_number, job_name, run_id):
    """
    Writes metadata (pr_number, job_name, prow_job_id) to run_info.json in the destination.
    """
    # The downloaded artifacts end up in a subdirectory named after the run_id
    artifact_dir = os.path.join(destination, run_id)
    metadata_file = os.path.join(artifact_dir, "run_info.json")
    
    metadata = {
        'pr_number': pr_number,
        'job_name': job_name,
        'prow_job_id': run_id
    }
    
    # Write the metadata file
    try:
        with open(metadata_file, 'w') as f:
            json.dump(metadata, f, indent=2)
        print(f"Metadata written to {metadata_file}")
    except IOError as e:
        print(f"Warning: Could not write metadata to {metadata_file}: {e}", file=sys.stderr)


def download_artifacts(gcs_path, destination, pr_number=None, job_name=None, run_id=None):
    """
    Runs the 'gsutil -m cp -r' command to download artifacts.
    Optionally writes metadata after download.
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
        
        # Write metadata if we have the required info
        if pr_number and job_name and run_id:
            write_metadata(destination, pr_number, job_name, run_id)

    except subprocess.CalledProcessError as e:
        print(f"Error running gsutil cp command:", file=sys.stderr)
        # Stderr is not captured, so we don't print e.stderr
    except FileNotFoundError:
        print(f"Error: '{GSUTIL_CMD}' command not found.", file=sys.stderr)
        print("Please ensure the Google Cloud SDK is installed and 'gsutil' is in your system's PATH.", file=sys.stderr)


def find_run_directories(directory):
    """
    Finds all directories containing run_info.json with prow metadata.
    Returns a list of tuples: (directory_path, metadata_dict)
    """
    runs = []
    
    # Search for run_info.json files
    pattern = os.path.join(directory, '**', 'run_info.json')
    for json_file in glob.glob(pattern, recursive=True):
        try:
            with open(json_file, 'r') as f:
                metadata = json.load(f)
            
            # Check if this has prow metadata
            if 'prow_job_id' in metadata and 'pr_number' in metadata and 'job_name' in metadata:
                run_dir = os.path.dirname(json_file)
                runs.append((run_dir, metadata))
        except (json.JSONDecodeError, IOError) as e:
            print(f"Warning: Could not read {json_file}: {e}", file=sys.stderr)
    
    return runs


def analyze_runs(directory, pr_number=None, job_name=None):
    """
    Analyzes TLS scanner results from multiple runs.
    Filters by pr_number and job_name if provided.
    Generates compliance progress and TLS version distribution plots.
    """
    if not ANALYSIS_AVAILABLE:
        print("Error: pandas and matplotlib are required for analysis.", file=sys.stderr)
        print("Install them with: pip install pandas matplotlib", file=sys.stderr)
        sys.exit(1)
    
    runs = find_run_directories(directory)
    
    if not runs:
        print(f"No runs with prow metadata found in {directory}")
        return
    
    # Filter by pr_number and job_name if specified
    if pr_number:
        runs = [(d, m) for d, m in runs if m.get('pr_number') == pr_number]
    if job_name:
        runs = [(d, m) for d, m in runs if m.get('job_name') == job_name]
    
    if not runs:
        print(f"No runs matching the specified PR/Job found.")
        return
    
    # Sort by prow_job_id (numerically if possible)
    def sort_key(item):
        try:
            return int(item[1].get('prow_job_id', 0))
        except (ValueError, TypeError):
            return 0
    
    runs.sort(key=sort_key)
    
    print(f"Found {len(runs)} matching runs")
    
    data = []
    
    for run_dir, metadata in runs:
        prow_job_id = metadata.get('prow_job_id', 'unknown')
        run_pr = metadata.get('pr_number', 'unknown')
        run_job = metadata.get('job_name', 'unknown')
        
        # Look for results.csv in the run directory
        csv_file = os.path.join(run_dir, 'results.csv')
        if not os.path.exists(csv_file):
            print(f"Warning: No results.csv found in {run_dir}")
            continue
        
        try:
            df = pd.read_csv(csv_file)
            
            # Compliance columns to check
            cols_to_check = [
                'Ingress MinVersion Compliance',
                'Ingress Cipher Compliance',
                'API MinVersion Compliance',
                'API Cipher Compliance',
                'Kubelet MinVersion Compliance',
                'Kubelet Cipher Compliance'
            ]
            
            existing_cols = [c for c in cols_to_check if c in df.columns]
            
            if not existing_cols:
                print(f"Warning: No compliance columns found in {csv_file}")
                compliant_count = 0
            else:
                condition = None
                for col in existing_cols:
                    col_series = df[col].astype(str).str.lower().str.strip()
                    is_true = (col_series == 'true')
                    
                    if condition is None:
                        condition = is_true
                    else:
                        condition = condition & is_true
                
                compliant_count = condition.sum()
            
            # Count TLS Versions
            version_counts = {
                'TLSv1.0': 0,
                'TLSv1.1': 0,
                'TLSv1.2': 0,
                'TLSv1.3': 0
            }
            
            if 'TLS Version' in df.columns:
                tls_versions = df['TLS Version'].astype(str).fillna('')
                
                for val in tls_versions:
                    val_lower = val.lower()
                    if 'tlsv1.0' in val_lower:
                        version_counts['TLSv1.0'] += 1
                    if 'tlsv1.1' in val_lower:
                        version_counts['TLSv1.1'] += 1
                    if 'tlsv1.2' in val_lower:
                        version_counts['TLSv1.2'] += 1
                    if 'tlsv1.3' in val_lower:
                        version_counts['TLSv1.3'] += 1
            
            data.append({
                'ProwJobId': prow_job_id,
                'PRNumber': run_pr,
                'JobName': run_job,
                'CompliantComponents': compliant_count,
                'TotalComponents': len(df),
                'TLSVersionCounts': version_counts
            })
            
            print(f"Processed PR {run_pr}, Job ID {prow_job_id}: {compliant_count}/{len(df)} compliant")
            
        except Exception as e:
            print(f"Error processing {csv_file}: {e}")
    
    if not data:
        print("No data found to plot.")
        return
    
    df_plot = pd.DataFrame(data)
    
    # Create numeric index for plotting
    df_plot['RunIndex'] = range(1, len(df_plot) + 1)
    
    # Plotting
    fig, axs = plt.subplots(1, 2, figsize=(15, 6))
    
    # 1. Compliance Progress
    axs[0].plot(df_plot['RunIndex'], df_plot['CompliantComponents'], 
                marker='o', linestyle='-', color='b', label='Compliant Components')
    total_components = df_plot['TotalComponents'].iloc[0]
    axs[0].axhline(y=total_components, color='r', linestyle='--', 
                   label=f'Total Components ({total_components})')
    axs[0].set_title('Component Compliance Progress Over Time')
    axs[0].set_xlabel('Run (by Prow Job ID order)')
    axs[0].set_ylabel('Number of Compliant Components')
    axs[0].grid(True)
    axs[0].legend()
    axs[0].set_xticks(df_plot['RunIndex'])
    axs[0].set_xticklabels(df_plot['ProwJobId'], rotation=45, ha='right')
    
    # 2. TLS Version Distribution
    versions = ['TLSv1.0', 'TLSv1.1', 'TLSv1.2', 'TLSv1.3']
    for v in versions:
        counts = [d['TLSVersionCounts'].get(v, 0) for d in data]
        axs[1].plot(df_plot['RunIndex'], counts, marker='o', linestyle='-', label=v)
    
    axs[1].set_title('TLS Version Support Over Time')
    axs[1].set_xlabel('Run (by Prow Job ID order)')
    axs[1].set_ylabel('Count of Components Supporting Version')
    axs[1].grid(True)
    axs[1].legend()
    axs[1].set_xticks(df_plot['RunIndex'])
    axs[1].set_xticklabels(df_plot['ProwJobId'], rotation=45, ha='right')
    
    plt.tight_layout()
    
    # Generate output filename
    if pr_number:
        output_file = f'compliance_progress_pr{pr_number}.png'
    else:
        output_file = 'compliance_progress.png'
    
    plt.savefig(output_file)
    print(f"Graph saved to {output_file}")


def main():
    """
    Main function to parse arguments, find the latest run,
    download its artifacts, or analyze existing runs.
    """
    parser = argparse.ArgumentParser(
        description="Download artifacts from Prow jobs and analyze TLS scanner results."
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Download subcommand
    download_parser = subparsers.add_parser('download', help='Download artifacts from a Prow job')
    download_parser.add_argument(
        "pr_number",
        help="The pull request number (e.g., '69706')"
    )
    download_parser.add_argument(
        "job_name",
        help="The name of the Prow job (e.g., 'rehearse-69706-pull-ci-openshift-tls-scanner-main-run-scanner-on-cluster')"
    )
    download_parser.add_argument(
        "-d", "--destination",
        default=".",
        help="The local directory to download artifacts to (default: current directory)"
    )
    
    # Analyze subcommand
    analyze_parser = subparsers.add_parser('analyze', help='Analyze TLS scanner results')
    analyze_parser.add_argument(
        "directory",
        help="Directory containing TLS scanner results"
    )
    analyze_parser.add_argument(
        "-p", "--pr-number",
        help="Filter by pull request number"
    )
    analyze_parser.add_argument(
        "-j", "--job-name",
        help="Filter by job name"
    )
    
    args = parser.parse_args()
    
    if args.command == 'download':
        latest_run_id = find_latest_run_id(args.pr_number, args.job_name)

        if not latest_run_id:
            print("Could not determine the latest run ID. Exiting.")
            sys.exit(1)

        gcs_path_to_download = f"gs://{GCS_BUCKET}/{GCS_BASE_PATH}/{args.pr_number}/{args.job_name}/{latest_run_id}/"

        download_artifacts(gcs_path_to_download, args.destination, 
                          args.pr_number, args.job_name, latest_run_id)
    
    elif args.command == 'analyze':
        analyze_runs(args.directory, args.pr_number, args.job_name)
    
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
