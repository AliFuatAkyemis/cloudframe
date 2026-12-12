import { useEffect, useState } from 'react';
import { resolveApiMediaUrl } from '../services/photoService';
import type { PhotoItem } from '../types/photo';
import { formatFileSize, formatUploadDate } from '../utils/format';
import {
  AlbumIcon,
  CheckIcon,
  CloseIcon,
  CopyIcon,
  DownloadIcon,
  SpinnerIcon,
  TrashIcon,
} from './Icons';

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
  const [copiedSha, setCopiedSha] = useState(false);

  useEffect(() => {
    setCopiedSha(false);
  }, [photo?.id]);

  useEffect(() => {
    if (!photo) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [photo, onClose]);

  if (!photo) {
    return null;
  }

  const imageSrc =
    resolveApiMediaUrl(photo.original_url) ??
    resolveApiMediaUrl(photo.thumbnail_url);

  const handleCopySha = async () => {
    if (!photo.sha256 || !navigator.clipboard) {
      return;
    }
    try {
      await navigator.clipboard.writeText(photo.sha256);
      setCopiedSha(true);
      window.setTimeout(() => setCopiedSha(false), 1800);
    } catch {
      // Clipboard write unavailable; ignore silently.
    }
  };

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
          <div className="lightbox-title-block">
            <h2 className="card-title">{photo.title}</h2>
            <div className="lightbox-chips">
              <span className="meta-chip">
                <AlbumIcon album={photo.album} size={12} />
                <span>{photo.album}</span>
              </span>
              {photo.width && photo.height && (
                <span className="meta-chip">
                  {photo.width}×{photo.height}
                </span>
              )}
              <span className="meta-chip">{formatFileSize(photo.size_bytes)}</span>
              <span className="meta-chip">{formatUploadDate(photo.uploaded_at)}</span>
            </div>
          </div>

          <button
            type="button"
            className="btn-modal-close"
            onClick={onClose}
            aria-label="Close lightbox"
          >
            <CloseIcon size={16} />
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
          {photo.sha256 ? (
            <button
              type="button"
              className="sha-copy-pill"
              onClick={() => {
                void handleCopySha();
              }}
              title="Copy full SHA-256 digest"
            >
              {copiedSha ? <CheckIcon size={13} /> : <CopyIcon size={13} />}
              <span>
                {copiedSha
                  ? 'SHA-256 copied'
                  : `SHA-256: ${photo.sha256.slice(0, 16)}...`}
              </span>
            </button>
          ) : (
            <span className="lightbox-sha">{photo.original_name}</span>
          )}

          <div className="lightbox-actions">
            <button
              type="button"
              className="btn-secondary btn-danger-outline"
              onClick={() => onDelete(photo)}
              disabled={isDeleting}
            >
              {isDeleting ? (
                <>
                  <SpinnerIcon size={14} />
                  <span>Deleting...</span>
                </>
              ) : (
                <>
                  <TrashIcon size={14} />
                  <span>Delete</span>
                </>
              )}
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={() => onDownload(photo)}
              disabled={isDownloading}
            >
              {isDownloading ? (
                <>
                  <SpinnerIcon size={14} />
                  <span>Downloading...</span>
                </>
              ) : (
                <>
                  <DownloadIcon size={15} />
                  <span>Download Original</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
