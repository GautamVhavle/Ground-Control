/**
 * Helpers for aggregating per-model download jobs.
 */

import type { DownloadJobResponse, DownloadJobState } from "@/types/api";

/** Download job states that mean a file is still in flight. */
export const ACTIVE_DOWNLOAD_STATES: readonly DownloadJobState[] = [
  "pending",
  "downloading",
  "paused",
];

/** Aggregated download progress for one model. */
export interface ModelDownloadSummary {
  /** True while at least one file of the model is still downloading. */
  active: boolean;
  /** Progress from 0 to 100. */
  progress: number;
  downloadedBytes: number;
  totalBytes: number;
  /** Error message of the most recent failed job, if any. */
  error: string | null;
}

/**
 * Combine every download job belonging to one model into a single progress view.
 *
 * @param jobs - All download jobs reported by the backend.
 * @param modelId - Registry id of the model.
 * @param fallbackSizeBytes - Model size used when job totals are not known yet.
 * @returns Aggregated active progress, byte counts and last error.
 */
export function summarizeModelDownloads(
  jobs: readonly DownloadJobResponse[],
  modelId: string,
  fallbackSizeBytes: number,
): ModelDownloadSummary {
  const modelJobs = jobs.filter((job) => job.model_id === modelId);
  const activeJobs = modelJobs.filter((job) => ACTIVE_DOWNLOAD_STATES.includes(job.state));
  if (activeJobs.length > 0) {
    const downloadedBytes = activeJobs.reduce((sum, job) => sum + job.downloaded_bytes, 0);
    const reportedTotal = activeJobs.reduce((sum, job) => sum + job.total_bytes, 0);
    const totalBytes = reportedTotal > 0 ? reportedTotal : fallbackSizeBytes;
    const progress = totalBytes > 0 ? Math.min(100, (downloadedBytes / totalBytes) * 100) : 0;
    return { active: true, progress, downloadedBytes, totalBytes, error: null };
  }
  const failed = modelJobs.filter((job) => job.state === "failed");
  const lastFailure = failed.length > 0 ? failed[failed.length - 1] : undefined;
  return {
    active: false,
    progress: 0,
    downloadedBytes: 0,
    totalBytes: fallbackSizeBytes,
    error: lastFailure?.error_message ?? null,
  };
}
