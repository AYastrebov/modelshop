export interface Info {
  name: string;
  version: string;
  auth_required: boolean;
  /** false: viewing needs a signed-in session too */
  public_read: boolean;
  authenticated: boolean;
  slicer: 'bambu' | 'orca' | 'none';
  /** build volume in mm */
  bed: [number, number, number];
}

export type Status = 'draft' | 'published';

export interface ProjectSummary {
  slug: string;
  title: string;
  description: string;
  tags: string[];
  status: Status;
  created: string;
  updated: string;
  published_at: string | null;
  cover: string | null;
  model_count: number;
}

export type ModelFormat = 'stl' | '3mf' | 'step';

export interface ModelFile {
  path: string;
  format: ModelFormat;
  size: number;
}

export interface Model {
  name: string;
  note: string | null;
  files: ModelFile[];
  view_path: string | null;
  dims: [number, number, number] | null;
  volume_cm3: number | null;
}

export interface FileEntry {
  path: string;
  size: number;
  mtime: string;
  kind: 'image' | 'model' | 'text' | 'other';
}

export interface Run {
  id: string;
  started: string;
  duration: number;
  exit_code: number;
  label: string;
}

export interface HistoryEntry {
  hash: string;
  date: string;
  message: string;
}

export interface ProjectDetail extends ProjectSummary {
  readme: string | null;
  printing: string | null;
  /** SPEC.md: what the part must do, and the measurements it is built on */
  spec: string | null;
  /** PRINTS.md: results of real prints, newest first */
  prints: string | null;
  /** what the last run of the model scripts verified */
  report: Report | null;
  models: Model[];
  previews: string[];
  refs: FileEntry[];
  files: FileEntry[];
  runs: Run[];
  history: HistoryEntry[];
}

export interface ProjectPatch {
  title?: string;
  description?: string;
  tags?: string[];
  cover?: string | null;
  status?: Status;
}

export interface Claim {
  id: string;
  ok: boolean;
  value: unknown;
  expected: string;
  detail: string;
}

export interface CheckWarning {
  code: string;
  message: string;
  accepted?: string;
}

export interface Report {
  time: string | null;
  crashed: boolean;
  counts: { exports?: number; checked?: number; claims?: number; failed?: number; open_warnings?: number; accepted?: number };
  claims: Claim[];
  checks: { name: string; warnings: CheckWarning[] }[];
}
