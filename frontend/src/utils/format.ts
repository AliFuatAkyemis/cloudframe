export const MAX_PHOTO_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

export const ACCEPT_ATTRIBUTE = '.jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp';

export const ALBUMS = ['Travel', 'Nature', 'Campus', 'Architecture', 'Other'] as const;

const EXTENSION_MIME_MAP: Record<string, string[]> = {
  '.jpg': ['image/jpeg', 'image/jpg'],
  '.jpeg': ['image/jpeg', 'image/jpg'],
  '.png': ['image/png'],
  '.webp': ['image/webp'],
};

export function validatePhotoFile(file: File): string | null {
  if (file.size === 0) {
    return 'The selected image is empty.';
  }

  const dotIndex = file.name.lastIndexOf('.');
  const extension = dotIndex >= 0 ? file.name.slice(dotIndex).toLowerCase() : '';
  const allowedMimes = EXTENSION_MIME_MAP[extension];

  if (!allowedMimes) {
    return 'Unsupported format. Please select a JPG, PNG, or WEBP image.';
  }

  if (file.type && !allowedMimes.includes(file.type.toLowerCase())) {
    return 'Image MIME type does not match a valid JPG, PNG, or WEBP file.';
  }

  if (file.size > MAX_PHOTO_SIZE_BYTES) {
    return 'Image exceeds the 10 MB maximum upload limit.';
  }

  return null;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const kb = bytes / 1024;
  if (kb < 1024) {
    return `${kb.toFixed(1)} KB`;
  }
  return `${(kb / 1024).toFixed(2)} MB`;
}

export function formatUploadDate(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return isoString;
  }
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}
