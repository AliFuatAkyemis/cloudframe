import type {
  HealthResponse,
  PhotoItem,
  PhotoListResponse,
  PresignUploadResponse,
} from '../types/photo';

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '');

function authHeaders(token?: string | null): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function extractErrorMessage(payload: string, fallback: string): string {
  try {
    const parsed = JSON.parse(payload) as { detail?: unknown };
    if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
      return parsed.detail;
    }
  } catch {
    // Non-JSON response; use fallback.
  }
  return fallback;
}

export function resolveApiMediaUrl(url?: string | null): string | null {
  if (!url) {
    return null;
  }
  if (url.startsWith('http://') || url.startsWith('https://')) {
    return url;
  }
  return `${API_BASE}${url}`;
}

export async function checkHealth(): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE}/api/health`);
  if (!response.ok) {
    throw new Error('Backend health check failed.');
  }
  return (await response.json()) as HealthResponse;
}

export async function listPhotos(
  album: string,
  token?: string | null,
): Promise<PhotoListResponse> {
  const query =
    album && album !== 'All' ? `?album=${encodeURIComponent(album)}` : '';
  const response = await fetch(`${API_BASE}/api/photos${query}`, {
    headers: authHeaders(token),
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(extractErrorMessage(text, 'Failed to load gallery photos.'));
  }
  return (await response.json()) as PhotoListResponse;
}

function putFileWithProgress(
  url: string,
  file: File,
  headers: Record<string, string>,
  onProgress?: (percent: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', url);
    for (const [key, value] of Object.entries(headers)) {
      xhr.setRequestHeader(key, value);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve();
        return;
      }
      reject(new Error(`Direct S3 upload failed with status ${xhr.status}.`));
    };

    xhr.onerror = () => {
      reject(new Error('Network error while uploading photo to S3.'));
    };

    xhr.send(file);
  });
}

function uploadLocalMultipart(
  file: File,
  title: string,
  album: string,
  token?: string | null,
  onProgress?: (percent: number) => void,
): Promise<PhotoItem> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}/api/photos`);
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as PhotoItem);
        } catch {
          reject(new Error('Unexpected response from server.'));
        }
        return;
      }
      reject(
        new Error(
          extractErrorMessage(
            xhr.responseText,
            `Upload failed with status ${xhr.status}.`,
          ),
        ),
      );
    };

    xhr.onerror = () => {
      reject(new Error('Network error while uploading photo.'));
    };

    const formData = new FormData();
    formData.append('file', file);
    formData.append('title', title);
    formData.append('album', album);
    xhr.send(formData);
  });
}

export async function uploadPhoto(
  file: File,
  title: string,
  album: string,
  mode: string,
  token?: string | null,
  onProgress?: (percent: number) => void,
): Promise<PhotoItem> {
  if (mode === 'cloud') {
    const lower = file.name.toLowerCase();
    const contentType =
      file.type ||
      (lower.endsWith('.png')
        ? 'image/png'
        : lower.endsWith('.webp')
          ? 'image/webp'
          : 'image/jpeg');

    const presignRes = await fetch(`${API_BASE}/api/photos/presign`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...authHeaders(token),
      },
      body: JSON.stringify({
        filename: file.name,
        content_type: contentType,
        size_bytes: file.size,
        title,
        album,
      }),
    });

    if (!presignRes.ok) {
      const text = await presignRes.text();
      throw new Error(extractErrorMessage(text, 'Failed to prepare photo upload.'));
    }

    const presign = (await presignRes.json()) as PresignUploadResponse;
    await putFileWithProgress(
      presign.upload_url,
      file,
      presign.upload_headers,
      onProgress,
    );
    return presign.photo;
  }

  return uploadLocalMultipart(file, title, album, token, onProgress);
}

export async function deletePhoto(
  photoId: string,
  token?: string | null,
): Promise<void> {
  const response = await fetch(
    `${API_BASE}/api/photos/${encodeURIComponent(photoId)}`,
    {
      method: 'DELETE',
      headers: authHeaders(token),
    },
  );
  if (!response.ok) {
    const text = await response.text();
    throw new Error(extractErrorMessage(text, 'Failed to delete photo.'));
  }
}

export async function downloadOriginalPhoto(
  photo: PhotoItem,
  token?: string | null,
): Promise<void> {
  const url = resolveApiMediaUrl(photo.download_url);
  if (!url) {
    throw new Error('Original image URL is not available.');
  }

  if (photo.download_url?.startsWith('http')) {
    const link = document.createElement('a');
    link.href = url;
    link.download = photo.original_name;
    link.rel = 'noopener noreferrer';
    document.body.appendChild(link);
    link.click();
    link.remove();
    return;
  }

  const res = await fetch(url, { headers: authHeaders(token) });
  if (!res.ok) {
    throw new Error('Failed to download original photo.');
  }
  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = objectUrl;
  link.download = photo.original_name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}
