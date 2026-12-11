interface SignInViewProps {
  onSignIn: () => void;
  isSigningIn: boolean;
  error: string | null;
}

export function SignInView({ onSignIn, isSigningIn, error }: SignInViewProps) {
  return (
    <div className="signin-shell">
      <div className="card signin-card">
        <div className="signin-brand">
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

        <p className="signin-description">
          Sign in with your Microsoft Entra ID account to upload photos to AWS S3,
          trigger serverless Lambda thumbnail processing, and manage albums in Google
          Cloud Firestore.
        </p>

        {error && (
          <div className="feedback-banner feedback-banner--error" role="alert">
            <span>{error}</span>
          </div>
        )}

        <button
          type="button"
          className="btn-primary signin-button"
          onClick={onSignIn}
          disabled={isSigningIn}
        >
          {isSigningIn ? 'Signing in...' : 'Sign in with Microsoft'}
        </button>
      </div>
    </div>
  );
}
