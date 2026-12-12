import { resolveApiMediaUrl } from '../services/photoService';
import type { PhotoItem } from '../types/photo';
import { formatFileSize, formatUploadDate } from '../utils/format';
import {
  AlbumIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  ExpandIcon,
  ImagePlusIcon,
  RefreshIcon,
  SpinnerIcon,
  TrashIcon,
  UploadCloudIcon,
} from './Icons';

interface PhotoGridProps {
  photos: PhotoItem[];
  isLoading: boolean;
  loadError: string | null;
  deletingId: string | null;
  onRetry: () => void;
  onViewPhoto: (photo: PhotoItem) => void;
  onDeletePhoto: (photo: PhotoItem) => void;
  onUploadClick?: () => void;
  hasSearchFilter?: boolean;
}

function StatusPill({ status }: { status: string }) {
  const upper = status.toUpperCase();
  if (upper === 'READY') {
    return (
      <span className="status-badge status-processed">
        <CheckCircleIcon size={12} />
        <span>Ready</span>
      </span>
    );
  }
  if (upper === 'REJECTED') {
    return (
      <span className="status-badge status-rejected">
        <AlertCircleIcon size={12} />
        <span>Rejected</span>
      </span>
    );
  }
  return (
    <span className="status-badge status-pending">
      <SpinnerIcon size={12} />
      <span>Processing</span>
    </span>
  );
}

const SKELETON_ITEMS = [0, 1, 2, 3, 4, 5];

export function PhotoGrid({
  photos,
  isLoading,
  loadError,
  deletingId,
  onRetry,
  onViewPhoto,
  onDeletePhoto,
  onUploadClick,
  hasSearchFilter = false,
}: PhotoGridProps) {
  if (isLoading && photos.length === 0) {
    return (
      <section className="photo-grid" aria-label="Loading gallery">
        {SKELETON_ITEMS.map((item) => (
          <article key={item} className="card photo-card photo-card--skeleton" aria-hidden="true">
            <div className="skeleton-thumb shimmer" />
            <div className="photo-card-body">
              <div className="skeleton-line skeleton-line--lg shimmer" />
              <div className="skeleton-line skeleton-line--sm shimmer" />
            </div>
          </article>
        ))}
      </section>
    );
  }

  if (loadError && photos.length === 0) {
    return (
      <section className="card state-box">
        <div className="state-icon-wrap state-icon-wrap--error">
          <AlertCircleIcon size={24} />
        </div>
        <p className="state-title">Unable to load gallery</p>
        <p className="state-description">{loadError}</p>
        <button type="button" className="btn-secondary" onClick={onRetry}>
          <RefreshIcon size={14} />
          <span>Try Again</span>
        </button>
      </section>
    );
  }

  if (photos.length === 0) {
    return (
      <section className="card state-box">
        <div className="state-icon-wrap">
          <ImagePlusIcon size={24} />
        </div>
        <p className="state-title">
          {hasSearchFilter ? 'No matching photos found' : 'No photos in this album yet'}
        </p>
        <p className="state-description">
          {hasSearchFilter
            ? 'Try adjusting your search query or switching back to another album.'
            : 'Upload a JPG, PNG, or WEBP photo to trigger serverless S3 & Lambda thumbnail generation.'}
        </p>
        {!hasSearchFilter && onUploadClick && (
          <button type="button" className="btn-primary" onClick={onUploadClick}>
            <UploadCloudIcon size={16} />
            <span>Upload First Photo</span>
          </button>
        )}
      </section>
    );
  }

  return (
    <>
      {loadError && (
        <div className="feedback-banner feedback-banner--error" role="status">
          <span className="feedback-banner-content">
            <AlertCircleIcon size={16} />
            <span>Unable to refresh gallery: {loadError}</span>
          </span>
          <button type="button" className="btn-secondary btn-compact" onClick={onRetry}>
            <RefreshIcon size={13} />
            <span>Retry</span>
          </button>
        </div>
      )}

      <section className="photo-grid" aria-label="Photo gallery">
        {photos.map((photo) => {
          const thumbSrc = resolveApiMediaUrl(photo.thumbnail_url);
          const isReady = photo.status.toUpperCase() === 'READY';
          const isRejected = photo.status.toUpperCase() === 'REJECTED';

          return (
            <article key={photo.id} className="card photo-card">
              <button
                type="button"
                className="photo-thumb-btn"
                onClick={() => onViewPhoto(photo)}
                disabled={!isReady}
                aria-label={`View ${photo.title}`}
              >
                {thumbSrc ? (
                  <img
                    src={thumbSrc}
                    alt={photo.title}
                    className="photo-thumb-img"
                    loading="lazy"
                  />
                ) : (
                  <div className="photo-thumb-placeholder">
                    {isRejected ? (
                      <>
                        <AlertCircleIcon size={22} />
                        <span>{photo.error_reason || 'Invalid image'}</span>
                      </>
                    ) : (
                      <>
                        <SpinnerIcon size={22} />
                        <span>Generating thumbnail in AWS Lambda...</span>
                      </>
                    )}
                  </div>
                )}

                <span className="album-chip">
                  <AlbumIcon album={photo.album} size={11} />
                  <span>{photo.album}</span>
                </span>

                {isReady && (
                  <span className="photo-hover-pill" aria-hidden="true">
                    <ExpandIcon size={13} />
                    <span>Inspect</span>
                  </span>
                )}
              </button>

              <div className="photo-card-body">
                <div className="photo-card-top">
                  <h3 className="photo-title" title={photo.title}>
                    {photo.title}
                  </h3>
                  <StatusPill status={photo.status} />
                </div>

                <div className="photo-card-meta">
                  <div className="photo-meta-details">
                    <span>
                      {photo.width && photo.height
                        ? `${photo.width}×${photo.height} · `
                        : ''}
                      {formatFileSize(photo.size_bytes)}
                    </span>
                    <span className="photo-meta-date">
                      {formatUploadDate(photo.uploaded_at)}
                    </span>
                  </div>

                  <button
                    type="button"
                    className="btn-delete-icon"
                    onClick={() => onDeletePhoto(photo)}
                    disabled={deletingId === photo.id}
                    title={`Delete ${photo.title}`}
                    aria-label={`Delete ${photo.title}`}
                  >
                    {deletingId === photo.id ? (
                      <SpinnerIcon size={14} />
                    ) : (
                      <TrashIcon size={14} />
                    )}
                  </button>
                </div>
              </div>
            </article>
          );
        })}
      </section>
    </>
  );
}
