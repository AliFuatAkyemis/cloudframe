import { resolveApiMediaUrl } from '../services/photoService';
import type { PhotoItem } from '../types/photo';
import { formatFileSize } from '../utils/format';

interface PhotoGridProps {
  photos: PhotoItem[];
  isLoading: boolean;
  loadError: string | null;
  deletingId: string | null;
  onRetry: () => void;
  onViewPhoto: (photo: PhotoItem) => void;
  onDeletePhoto: (photo: PhotoItem) => void;
}

function StatusPill({ status }: { status: string }) {
  const upper = status.toUpperCase();
  const cls =
    upper === 'READY'
      ? 'status-processed'
      : upper === 'REJECTED'
        ? 'status-rejected'
        : 'status-pending';
  const label =
    upper === 'READY' ? 'Ready' : upper === 'REJECTED' ? 'Rejected' : 'Processing';
  return <span className={`status-badge ${cls}`}>{label}</span>;
}

export function PhotoGrid({
  photos,
  isLoading,
  loadError,
  deletingId,
  onRetry,
  onViewPhoto,
  onDeletePhoto,
}: PhotoGridProps) {
  if (isLoading && photos.length === 0) {
    return (
      <section className="card state-box">
        <p className="state-title">Loading your photo gallery...</p>
      </section>
    );
  }

  if (loadError && photos.length === 0) {
    return (
      <section className="card state-box">
        <p className="state-title">Unable to load gallery</p>
        <p className="state-description">{loadError}</p>
        <button type="button" className="btn-secondary" onClick={onRetry}>
          Retry
        </button>
      </section>
    );
  }

  if (photos.length === 0) {
    return (
      <section className="card state-box">
        <p className="state-title">No photos in this album yet</p>
        <p className="state-description">
          Upload a JPG, PNG, or WEBP photo to trigger serverless thumbnail generation.
        </p>
      </section>
    );
  }

  return (
    <>
      {loadError && (
        <div className="feedback-banner feedback-banner--error" role="status">
          <span>Unable to refresh gallery: {loadError}</span>
          <button type="button" className="btn-secondary btn-compact" onClick={onRetry}>
            Retry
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
                  {isRejected
                    ? photo.error_reason || 'Invalid image'
                    : 'Generating thumbnail in AWS Lambda...'}
                </div>
              )}
              <span className="album-chip">{photo.album}</span>
            </button>

            <div className="photo-card-body">
              <div className="photo-card-top">
                <h3 className="photo-title" title={photo.title}>
                  {photo.title}
                </h3>
                <StatusPill status={photo.status} />
              </div>

              <div className="photo-card-meta">
                <span>
                  {photo.width && photo.height
                    ? `${photo.width}×${photo.height} · `
                    : ''}
                  {formatFileSize(photo.size_bytes)}
                </span>
                <button
                  type="button"
                  className="btn-text btn-danger-text"
                  onClick={() => onDeletePhoto(photo)}
                  disabled={deletingId === photo.id}
                >
                  {deletingId === photo.id ? 'Deleting...' : 'Delete'}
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
