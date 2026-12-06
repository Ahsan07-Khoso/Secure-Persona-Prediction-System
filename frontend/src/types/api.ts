/** Response envelope and pagination contracts shared with the Django API (docs/ARCHITECTURE.md §5.3). */
export interface ApiSuccess<T> {
  success: true;
  message: string;
  data: T;
}

export interface ApiErrorBody {
  success: false;
  message: string;
  error_code: string;
  errors?: Record<string, string[] | string>;
}

export interface Paginated<T> {
  results: T[];
  count: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type QueryValue = string | number | boolean | undefined | null;
export type ListParams = Record<string, QueryValue>;
