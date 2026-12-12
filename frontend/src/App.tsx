import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMsal } from '@azure/msal-react';
import './App.css';
import {
  acquireAuthToken,
  isEntraConfigured,
  loginRequest,
} from './auth/msalConfig';
import { Header } from './components/Header';
import {
  AlbumIcon,
  AlertCircleIcon,
  CheckCircleIcon,
  CloseIcon,
  CloudIcon,
  DatabaseIcon,
  RefreshIcon,
  SearchIcon,
  ZapIcon,
} from './components/Icons';
import { LightboxModal } from './components/LightboxModal';
import { PhotoGrid } from './components/PhotoGrid';
import { SignInView } from './components/SignInView';
import { UploadModal } from './components/UploadModal';
import {
  checkHealth,
  deletePhoto,
  downloadOriginalPhoto,
  listPhotos,
  uploadPhoto,
} from './services/photoService';
import type { PhotoItem } from './types/photo';
import { trackEvent } from './utils/analytics';
import { ALBUMS } from './utils/format';

interface FeedbackState {
  type: 'success' | 'error';
  message: string;
}

export function App() {
  const msal = isEntraConfigured ? useMsal() : null;
  const activeAccount =
    msal?.instance.getActiveAccount() ?? msal?.accounts[0] ?? null;
  const accountId = activeAccount?.homeAccountId ?? null;
  const activeAccountRef = useRef(activeAccount);
  activeAccountRef.current = activeAccount;

  const [mode, setMode] = useState<'local' | 'cloud'>(
    isEntraConfigured ? 'cloud' : 'local',
  );
  const [isSigningIn, setIsSigningIn] = useState<boolean>(false);
  const [authError, setAuthError] = useState<string | null>(null);

  const [selectedAlbum, setSelectedAlbum] = useState<string>('All');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [photos, setPhotos] = useState<PhotoItem[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [isUploadOpen, setIsUploadOpen] = useState<boolean>(false);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);

  const [activePhoto, setActivePhoto] = useState<PhotoItem | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<FeedbackState | null>(null);

  const pollTimerRef = useRef<number | null>(null);
  const fetchSeqRef = useRef<number>(0);
  const isAuthenticated = !isEntraConfigured || Boolean(accountId);

  const getToken = useCallback(async (): Promise<string | null> => {
    if (!isEntraConfigured) {
      return null;
    }
    return acquireAuthToken(activeAccountRef.current);
  }, []);

  useEffect(() => {
    let cancelled = false;
    checkHealth()
      .then((health) => {
        if (!cancelled && health.mode === 'cloud') {
          setMode('cloud');
        }
      })
      .catch(() => {
        // Keep default local mode when health check is unreachable.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const fetchPhotos = useCallback(async () => {
    if (!isAuthenticated) {
      return;
    }
    const reqId = ++fetchSeqRef.current;
    setIsLoading(true);
    setLoadError(null);
    try {
      const token = await getToken();
      const data = await listPhotos(selectedAlbum, token);
      if (reqId !== fetchSeqRef.current) {
        return;
      }
      setPhotos(data.photos);
      setTotal(data.total);
    } catch (error) {
      if (reqId !== fetchSeqRef.current) {
        return;
      }
      const message =
        error instanceof Error ? error.message : 'Could not fetch photos.';
      setLoadError(message);
    } finally {
      if (reqId === fetchSeqRef.current) {
        setIsLoading(false);
      }
    }
  }, [accountId, getToken, isAuthenticated, selectedAlbum]);

  useEffect(() => {
    if (isAuthenticated) {
      void fetchPhotos();
    }
  }, [fetchPhotos, isAuthenticated]);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
      }
    };
  }, []);

  const pollUntilProcessed = useCallback(
    (photoId: string, attempt: number) => {
      if (attempt >= 8) {
        return;
      }
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
      }
      pollTimerRef.current = window.setTimeout(async () => {
        try {
          const token = await getToken();
          const data = await listPhotos(selectedAlbum, token);
          setPhotos(data.photos);
          setTotal(data.total);
          setLoadError(null);
          const item = data.photos.find((p) => p.id === photoId);
          if (item && item.status === 'PROCESSING') {
            pollUntilProcessed(photoId, attempt + 1);
          }
        } catch {
          // Ignore transient polling error; user can click Refresh.
        }
      }, 2000);
    },
    [getToken, selectedAlbum],
  );

  const visiblePhotos = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) {
      return photos;
    }
    return photos.filter(
      (photo) =>
        photo.title.toLowerCase().includes(q) ||
        photo.original_name.toLowerCase().includes(q) ||
        photo.album.toLowerCase().includes(q),
    );
  }, [photos, searchQuery]);

  const handleSignIn = async () => {
    if (!msal) {
      return;
    }
    setIsSigningIn(true);
    setAuthError(null);
    try {
      const response = await msal.instance.loginPopup(loginRequest);
      msal.instance.setActiveAccount(response.account);
      trackEvent('sign_in_microsoft', { method: 'entra_id' });
    } catch (error) {
      const message =
        error instanceof Error ? error.message : 'Microsoft sign-in failed.';
      setAuthError(message);
    } finally {
      setIsSigningIn(false);
    }
  };

  const handleSignOut = async () => {
    if (!msal) {
      return;
    }
    setPhotos([]);
    setTotal(0);
    await msal.instance.logoutPopup();
  };

  const handleUpload = async (file: File, title: string, album: string) => {
    setFeedback(null);
    setIsUploading(true);
    setUploadProgress(0);
    try {
      const token = await getToken();
      const created = await uploadPhoto(
        file,
        title,
        album,
        mode,
        token,
        (percent) => setUploadProgress(percent),
      );
      trackEvent('upload_photo', {
        album: created.album,
        file_type: created.file_type,
        mode,
      });
      setIsUploadOpen(false);
      setFeedback({
        type: 'success',
        message:
          created.status === 'PROCESSING'
            ? `"${created.title}" uploaded to S3 — AWS Lambda is generating the thumbnail.`
            : `"${created.title}" added to ${created.album}.`,
      });
      await fetchPhotos();
      if (created.status === 'PROCESSING') {
        pollUntilProcessed(created.id, 0);
      }
    } catch (error) {
      const message =
        error instanceof Error ? error.message : 'Photo upload failed.';
      setFeedback({ type: 'error', message });
    } finally {
      setIsUploading(false);
      setUploadProgress(0);
    }
  };

  const handleViewPhoto = (photo: PhotoItem) => {
    setActivePhoto(photo);
    trackEvent('view_photo', { album: photo.album, file_type: photo.file_type });
  };

  const handleDownload = async (photo: PhotoItem) => {
    setDownloadingId(photo.id);
    try {
      const token = await getToken();
      await downloadOriginalPhoto(photo, token);
      trackEvent('download_photo', { album: photo.album, file_type: photo.file_type });
    } catch (error) {
      const message =
        error instanceof Error ? error.message : 'Failed to download photo.';
      setFeedback({ type: 'error', message });
    } finally {
      setDownloadingId(null);
    }
  };

  const handleDelete = async (photo: PhotoItem) => {
    setDeletingId(photo.id);
    try {
      const token = await getToken();
      await deletePhoto(photo.id, token);
      trackEvent('delete_photo', { album: photo.album });
      if (activePhoto?.id === photo.id) {
        setActivePhoto(null);
      }
      setFeedback({ type: 'success', message: `"${photo.title}" deleted.` });
      await fetchPhotos();
    } catch (error) {
      const message =
        error instanceof Error ? error.message : 'Failed to delete photo.';
      setFeedback({ type: 'error', message });
    } finally {
      setDeletingId(null);
    }
  };

  if (isEntraConfigured && !activeAccount) {
    return (
      <SignInView
        onSignIn={() => {
          void handleSignIn();
        }}
        isSigningIn={isSigningIn}
        error={authError}
      />
    );
  }

  return (
    <div className="app-shell">
      <Header
        onUploadClick={() => setIsUploadOpen(true)}
        isEntraMode={isEntraConfigured}
        mode={mode}
        userName={activeAccount?.name ?? activeAccount?.username ?? null}
        userEmail={activeAccount?.username ?? null}
        onSignOut={
          isEntraConfigured
            ? () => {
                void handleSignOut();
              }
            : undefined
        }
      />

      <main className="main-content">
        <section className="gallery-toolbar" aria-label="Gallery summary and controls">
          <div className="toolbar-top">
            <div className="gallery-heading-group">
              <div className="gallery-title-row">
                <h2 className="gallery-title">
                  {selectedAlbum === 'All' ? 'All Photos' : `${selectedAlbum} Album`}
                </h2>
                <span className="count-badge">{total}</span>
              </div>
              <div className="stack-chips">
                {mode === 'cloud' ? (
                  <>
                    <span className="stack-chip">
                      <CloudIcon size={12} />
                      <span>AWS S3</span>
                    </span>
                    <span className="stack-chip">
                      <ZapIcon size={12} />
                      <span>Lambda Thumbnails</span>
                    </span>
                    <span className="stack-chip">
                      <DatabaseIcon size={12} />
                      <span>GCP Firestore</span>
                    </span>
                  </>
                ) : (
                  <span className="stack-chip">
                    <DatabaseIcon size={12} />
                    <span>Local SQLite + Pillow</span>
                  </span>
                )}
              </div>
            </div>

            <div className="toolbar-controls">
              <div className="search-field">
                <SearchIcon size={14} className="search-field-icon" />
                <input
                  type="search"
                  className="search-input"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search title or filename..."
                  aria-label="Search photos"
                />
                {searchQuery && (
                  <button
                    type="button"
                    className="search-clear-btn"
                    onClick={() => setSearchQuery('')}
                    aria-label="Clear search"
                  >
                    <CloseIcon size={13} />
                  </button>
                )}
              </div>

              <button
                type="button"
                className="btn-secondary btn-compact"
                onClick={() => {
                  void fetchPhotos();
                }}
                disabled={isLoading}
              >
                <RefreshIcon size={14} className={isLoading ? 'cf-spin' : ''} />
                <span>Refresh</span>
              </button>
            </div>
          </div>

          <div className="album-bar" role="tablist" aria-label="Filter by album">
            {['All', ...ALBUMS].map((albumName) => (
              <button
                key={albumName}
                type="button"
                role="tab"
                aria-selected={selectedAlbum === albumName}
                className={`album-pill ${
                  selectedAlbum === albumName ? 'album-pill--active' : ''
                }`}
                onClick={() => setSelectedAlbum(albumName)}
              >
                <AlbumIcon album={albumName} size={13} />
                <span>{albumName}</span>
              </button>
            ))}
          </div>
        </section>

        {feedback && (
          <div
            className={`feedback-banner ${
              feedback.type === 'success'
                ? 'feedback-banner--success'
                : 'feedback-banner--error'
            }`}
            role="status"
          >
            <span className="feedback-banner-content">
              {feedback.type === 'success' ? (
                <CheckCircleIcon size={16} />
              ) : (
                <AlertCircleIcon size={16} />
              )}
              <span>{feedback.message}</span>
            </span>
            <button
              type="button"
              className="feedback-dismiss"
              onClick={() => setFeedback(null)}
              aria-label="Dismiss notification"
            >
              <CloseIcon size={14} />
            </button>
          </div>
        )}

        <PhotoGrid
          photos={visiblePhotos}
          isLoading={isLoading}
          loadError={loadError}
          deletingId={deletingId}
          hasSearchFilter={Boolean(searchQuery.trim())}
          onUploadClick={() => setIsUploadOpen(true)}
          onRetry={() => {
            void fetchPhotos();
          }}
          onViewPhoto={handleViewPhoto}
          onDeletePhoto={(photo) => {
            void handleDelete(photo);
          }}
        />
      </main>

      <UploadModal
        isOpen={isUploadOpen}
        isUploading={isUploading}
        progress={uploadProgress}
        onClose={() => setIsUploadOpen(false)}
        onUpload={handleUpload}
      />

      <LightboxModal
        photo={activePhoto}
        isDownloading={downloadingId === activePhoto?.id}
        isDeleting={deletingId === activePhoto?.id}
        onClose={() => setActivePhoto(null)}
        onDownload={(photo) => {
          void handleDownload(photo);
        }}
        onDelete={(photo) => {
          void handleDelete(photo);
        }}
      />
    </div>
  );
}

export default App;
