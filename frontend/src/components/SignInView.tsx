import {
  AlertCircleIcon,
  CloudFrameLogo,
  CloudIcon,
  DatabaseIcon,
  MicrosoftIcon,
  ShieldCheckIcon,
  SpinnerIcon,
} from './Icons';

interface SignInViewProps {
  onSignIn: () => void;
  isSigningIn: boolean;
  error: string | null;
}

export function SignInView({ onSignIn, isSigningIn, error }: SignInViewProps) {
  return (
    <div className="signin-shell">
      <div className="card signin-split">
        <aside className="signin-showcase">
          <div className="signin-showcase-top">
            <div className="signin-brand-row">
              <CloudFrameLogo size={40} />
              <div>
                <span className="signin-brand-eyebrow">CLOUDFRAME STUDIO</span>
                <h1 className="signin-showcase-brand">CloudFrame</h1>
              </div>
            </div>

            <h2 className="signin-headline">
              Your photos, engineered across two clouds.
            </h2>
            <p className="signin-lead">
              A private, event-driven photo gallery combining AWS serverless storage and
              processing with Google Cloud Firestore and Firebase Hosting.
            </p>
          </div>

          <ul className="signin-features">
            <li className="signin-feature-item">
              <div className="signin-feature-icon" aria-hidden="true">
                <CloudIcon size={17} />
              </div>
              <div>
                <strong>AWS S3 + Lambda</strong>
                <span>Direct presigned uploads &amp; 480px Pillow thumbnails</span>
              </div>
            </li>
            <li className="signin-feature-item">
              <div className="signin-feature-icon" aria-hidden="true">
                <DatabaseIcon size={17} />
              </div>
              <div>
                <strong>Google Cloud Firestore</strong>
                <span>Real-time cross-cloud album &amp; metadata sync</span>
              </div>
            </li>
            <li className="signin-feature-item">
              <div className="signin-feature-icon" aria-hidden="true">
                <ShieldCheckIcon size={17} />
              </div>
              <div>
                <strong>Microsoft Entra ID</strong>
                <span>RS256 JWT verification &amp; private object isolation</span>
              </div>
            </li>
          </ul>
        </aside>

        <section className="signin-panel">
          <div className="signin-panel-header">
            <span className="signin-badge">Workspace Access</span>
            <h2 className="signin-panel-title">Sign in to your gallery</h2>
            <p className="signin-description">
              Authenticate with your Microsoft account to upload, filter, inspect, and
              manage your private photo library.
            </p>
          </div>

          {error && (
            <div className="feedback-banner feedback-banner--error" role="alert">
              <span className="feedback-banner-content">
                <AlertCircleIcon size={16} />
                <span>{error}</span>
              </span>
            </div>
          )}

          <button
            type="button"
            className="btn-microsoft signin-button"
            onClick={onSignIn}
            disabled={isSigningIn}
          >
            {isSigningIn ? (
              <>
                <SpinnerIcon size={16} />
                <span>Connecting to Microsoft...</span>
              </>
            ) : (
              <>
                <MicrosoftIcon size={18} />
                <span>Continue with Microsoft</span>
              </>
            )}
          </button>

          <p className="signin-footnote">
            Protected by Microsoft Entra ID OAuth 2.0 &amp; AWS Secrets Manager.
          </p>
        </section>
      </div>
    </div>
  );
}
