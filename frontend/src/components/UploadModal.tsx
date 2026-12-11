import { useEffect, useRef, useState } from 'react';
import type { ChangeEvent, DragEvent, FormEvent } from 'react';
import { ACCEPT_ATTRIBUTE, ALBUMS, formatFileSize, validatePhotoFile } from '../utils/format';

interface UploadModalProps {
  isOpen: boolean;
  isUploading: boolean;
  progress: number;
  onClose: () => void;
  onUpload: (file: File, title: string, album: string) => Promise<void>;
}

export function UploadModal({
  isOpen,
  isUploading,
  progress,
  onClose,
  onUpload,
}: UploadModalProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [title, setTitle] = useState<string>('');
  const [album, setAlbum] = useState<string>(ALBUMS[0]);
  const [error, setError] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState<boolean>(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!selectedFile) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(selectedFile);
    setPreviewUrl(url);
    return () => {
      URL.revokeObjectURL(url);
    };
  }, [selectedFile]);

  useEffect(() => {
    if (!isOpen) {
      setSelectedFile(null);
      setTitle('');
      setAlbum(ALBUMS[0]);
      setError(null);
      setIsDragOver(false);
    }
  }, [isOpen]);

  if (!isOpen) {
    return null;
  }

  const pickFile = (file: File) => {
    const validationErr = validatePhotoFile(file);
    if (validationErr) {
      setError(validationErr);
      return;
    }
    setError(null);
    setSelectedFile(file);
    if (!title.trim()) {
      const stem = file.name.replace(/\.[^.]+$/, '');
      setTitle(stem.slice(0, 120));
    }
  };

  const handleInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (f) {
      pickFile(f);
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
    if (isUploading) {
      return;
    }
    const f = e.dataTransfer.files[0];
    if (f) {
      pickFile(f);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedFile || isUploading) {
      return;
    }
    await onUpload(selectedFile, title.trim(), album);
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Upload photo">
      <div className="card modal-card">
        <div className="modal-header">
          <h2 className="card-title">Upload Photo</h2>
          <button
            type="button"
            className="feedback-dismiss"
            onClick={onClose}
            disabled={isUploading}
            aria-label="Close modal"
          >
            &times;
          </button>
        </div>

        <form onSubmit={handleSubmit} className="upload-form">
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPT_ATTRIBUTE}
            className="sr-only"
            onChange={handleInputChange}
          />

          <div
            className={`drop-area ${isDragOver ? 'drop-area--active' : ''}`}
            onDragOver={(e) => {
              e.preventDefault();
              if (!isUploading) setIsDragOver(true);
            }}
            onDragLeave={(e) => {
              e.preventDefault();
              setIsDragOver(false);
            }}
            onDrop={handleDrop}
            onClick={() => {
              if (!isUploading) fileInputRef.current?.click();
            }}
          >
            {previewUrl && selectedFile ? (
              <div className="preview-box">
                <img src={previewUrl} alt="Selected preview" className="preview-img" />
                <div className="preview-meta">
                  <span className="preview-name">{selectedFile.name}</span>
                  <span className="preview-size">
                    {formatFileSize(selectedFile.size)} &middot; Click to replace
                  </span>
                </div>
              </div>
            ) : (
              <div className="drop-empty">
                <p className="upload-zone-title">
                  Drag and drop a photo here, or click to browse
                </p>
                <p className="upload-zone-hint">
                  JPG, PNG, WEBP &middot; Max 10 MB
                </p>
              </div>
            )}
          </div>

          {error && (
            <div className="feedback-banner feedback-banner--error" role="alert">
              <span>{error}</span>
            </div>
          )}

          <div className="form-grid">
            <label className="form-field">
              <span>Title</span>
              <input
                type="text"
                className="text-input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Sunset at the pier"
                maxLength={120}
                disabled={isUploading}
              />
            </label>

            <label className="form-field">
              <span>Album</span>
              <select
                className="text-input"
                value={album}
                onChange={(e) => setAlbum(e.target.value)}
                disabled={isUploading}
              >
                {ALBUMS.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {isUploading && (
            <div className="upload-progress-wrap">
              <div className="upload-progress-header">
                <span className="upload-progress-name">Uploading photo...</span>
                <span className="upload-progress-pct">{progress}%</span>
              </div>
              <div className="progress-track">
                <div className="progress-fill" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}

          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={onClose}
              disabled={isUploading}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="btn-primary"
              disabled={!selectedFile || isUploading}
            >
              {isUploading ? 'Uploading...' : 'Upload to Gallery'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
