interface HeaderProps {
  onUploadClick: () => void;
  userName?: string | null;
  userEmail?: string | null;
  onSignOut?: () => void;
  isEntraMode: boolean;
}

export function Header({
  onUploadClick,
  userName,
  userEmail,
  onSignOut,
  isEntraMode,
}: HeaderProps) {
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <polyline points="21 15 16 10 5 21" />
            </svg>
          </div>
          <div>
            <h1 className="brand-name">CloudFrame</h1>
            <p className="brand-subtitle">Multi-cloud photo gallery</p>
          </div>
        </div>

        <div className="topbar-actions">
          {isEntraMode && userName ? (
            <div className="user-chip" title={userEmail ?? userName}>
              <span className="user-chip-name">{userName}</span>
              {onSignOut && (
                <button type="button" className="btn-text" onClick={onSignOut}>
                  Sign out
                </button>
              )}
            </div>
          ) : (
            <span className="mode-pill">Local Mode</span>
          )}

          <button type="button" className="btn-primary" onClick={onUploadClick}>
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
            Upload Photo
          </button>
        </div>
      </div>
    </header>
  );
}
