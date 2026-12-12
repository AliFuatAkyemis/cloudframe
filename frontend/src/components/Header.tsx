import { CloudFrameLogo, LogOutIcon, UploadCloudIcon } from './Icons';

interface HeaderProps {
  onUploadClick: () => void;
  userName?: string | null;
  userEmail?: string | null;
  onSignOut?: () => void;
  isEntraMode: boolean;
  mode?: 'local' | 'cloud';
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) {
    return 'CF';
  }
  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase();
  }
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function Header({
  onUploadClick,
  userName,
  userEmail,
  onSignOut,
  isEntraMode,
  mode,
}: HeaderProps) {
  const effectiveMode = mode ?? (isEntraMode ? 'cloud' : 'local');

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <div className="brand">
          <CloudFrameLogo size={36} className="brand-logo" />
          <div className="brand-text">
            <div className="brand-title-row">
              <h1 className="brand-name">CloudFrame</h1>
              <span
                className={`env-pill ${
                  effectiveMode === 'cloud' ? 'env-pill--cloud' : 'env-pill--local'
                }`}
              >
                <span className="env-dot" aria-hidden="true" />
                {effectiveMode === 'cloud' ? 'Multi-Cloud' : 'Local Mode'}
              </span>
            </div>
            <p className="brand-subtitle">Serverless Photo Studio · AWS + GCP</p>
          </div>
        </div>

        <div className="topbar-actions">
          {isEntraMode && userName ? (
            <div className="user-chip" title={userEmail ?? userName}>
              <span className="user-avatar" aria-hidden="true">
                {getInitials(userName)}
              </span>
              <span className="user-chip-name">{userName}</span>
              {onSignOut && (
                <button
                  type="button"
                  className="btn-icon-ghost"
                  onClick={onSignOut}
                  title="Sign out"
                  aria-label="Sign out"
                >
                  <LogOutIcon size={14} />
                  <span>Sign out</span>
                </button>
              )}
            </div>
          ) : (
            <span className="mode-pill">Local Dev Session</span>
          )}

          <button type="button" className="btn-primary" onClick={onUploadClick}>
            <UploadCloudIcon size={16} />
            <span>Upload Photo</span>
          </button>
        </div>
      </div>
    </header>
  );
}
