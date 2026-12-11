import { resolveApiMediaUrl } from '../services/photoService';
import type { PhotoItem } from '../types/photo';
import { formatFileSize, formatUploadDate } from '../utils/format';

interface LightboxModalProps {
  photo: PhotoItem | null;
  isDownloading: boolean;
  isDeleting: boolean;
  onClose: () => void;
  onDownload: (photo: PhotoItem) => void;
  onDelete: (photo: PhotoItem) => void;
}

export function LightboxModal({
  photo,
  isDownloading,
  isDeleting,
  onClose,
  onDownload,
  onDelete,
}: LightboxModalProps) {
  if (!photo) {
    return null;
  }

  const imageSrc =
    resolveApiMediaUrl(photo.original_url) ??
    resolveApiMediaUrl(photo.thumbnail_url);

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={photo.title}
      onClick={onClose}
    >
      <div className="card lightbox-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <h2 className="card-title">{photo.title}</h2>
            <p className="lightbox-subtitle">
              {photo.album} &middot;{' '}
              {photo.width && photo.height ? `${photo.width}×${photo.height} · ` : ''}
              {formatFileSize(photo.size_bytes)} &middot;{' '}
              {formatUploadDate(photo.uploaded_at)}
            </p>
          </div>
          <button
            type="button"
            className="feedback-dismiss"
            onClick={onClose}
            aria-label="Close lightbox"
          >
            &times;
          </button>
        </div>

        <div className="lightbox-stage">
          {imageSrc ? (
            <img src={imageSrc} alt={photo.title} className="lightbox-img" />
          ) : (
            <p className="state-description">Preview not available.</p>
          )}
        </div>

        <div className="lightbox-footer">
          <span className="lightbox-sha">
            {photo.sha256 ? `SHA-256: ${photo.sha256.slice(0, 16)}...` : photo.original_name}
          </span>
          <div className="lightbox-actions">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => onDelete(photo)}
              disabled={isDeleting}
            >
              {isDeleting ? 'Deleting...' : 'Delete'}
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={() => onDownload(photo)}
              disabled={isDownloading}
            >
              {isDownloading ? 'Downloading...' : 'Download Original'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
