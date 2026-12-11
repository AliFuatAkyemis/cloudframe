export type PhotoStatus = 'PROCESSING' | 'READY' | 'REJECTED';

export interface PhotoItem {
  id: string;
  title: string;
  album: string;
  original_name: string;
  file_type: string;
  mime_type: string;
  size_bytes: number;
  width?: number | null;
  height?: number | null;
  sha256?: string | null;
  status: PhotoStatus | string;
  error_reason?: string | null;
  uploaded_at: string;
  processed_at?: string | null;
  thumbnail_url?: string | null;
  original_url?: string | null;
  download_url?: string | null;
}

export interface PhotoListResponse {
  photos: PhotoItem[];
  total: number;
}

export interface HealthResponse {
  status: string;
  service: string;
  mode: 'local' | 'cloud' | string;
  auth_enabled: boolean;
}

export interface PresignUploadResponse {
  photo: PhotoItem;
  upload_url: string;
  upload_headers: Record<string, string>;
  expires_in: number;
}
