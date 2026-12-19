import { useId, useRef, useState } from "react";
import { useModalA11y } from "../hooks/useModalA11y.js";
import { loginUser, registerUser } from "../services/api.js";

export function AuthModal({
  isOpen,
  triggerRef,
  onClose,
  onAuthSuccess,
  onSlowStart
}) {
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const dialogRef = useRef(null);
  const emailInputRef = useRef(null);
  const titleId = useId();
  const usernameId = useId();
  const emailId = useId();
  const passwordId = useId();

  useModalA11y({
    isOpen,
    dialogRef,
    initialFocusRef: emailInputRef,
    triggerRef,
    onClose
  });

  if (!isOpen) return null;

  const isRegister = mode === "register";

  const handleSubmit = async (event) => {
    event.preventDefault();
    setErrorMsg("");
    setIsSubmitting(true);

    try {
      const result = isRegister
        ? await registerUser({
            username: username.trim(),
            email: email.trim(),
            password,
            onSlowStart
          })
        : await loginUser({
            email: email.trim(),
            password,
            onSlowStart
          });
      onAuthSuccess(result.user);
      onClose();
    } catch (error) {
      setErrorMsg(error?.message || "Authentication failed.");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className="modal-dialog modal-dialog-sm"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <button
          type="button"
          className="modal-close-btn"
          onClick={onClose}
          aria-label="Close sign in dialog"
        >
          <span aria-hidden="true">&times;</span>
        </button>

        <div className="auth-modal-inner">
          <h2 id={titleId} className="modal-title">
            {isRegister ? "Create Account" : "Sign In"}
          </h2>
          <p className="auth-modal-subtitle">
            Save your ratings and watchlist across sessions.
          </p>

          <div className="auth-mode-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={!isRegister}
              className={!isRegister ? "mode-btn is-active" : "mode-btn"}
              onClick={() => {
                setMode("login");
                setErrorMsg("");
              }}
            >
              Sign In
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={isRegister}
              className={isRegister ? "mode-btn is-active" : "mode-btn"}
              onClick={() => {
                setMode("register");
                setErrorMsg("");
              }}
            >
              Create Account
            </button>
          </div>

          <form className="auth-form" onSubmit={handleSubmit} noValidate>
            {isRegister && (
              <div className="form-field">
                <label htmlFor={usernameId}>Display Name</label>
                <input
                  id={usernameId}
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                  minLength={2}
                  maxLength={40}
                  required
                />
              </div>
            )}

            <div className="form-field">
              <label htmlFor={emailId}>Email</label>
              <input
                ref={emailInputRef}
                id={emailId}
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor={passwordId}>Password</label>
              <input
                id={passwordId}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete={isRegister ? "new-password" : "current-password"}
                minLength={6}
                required
              />
            </div>

            {errorMsg && (
              <p className="auth-error-msg" role="alert">
                {errorMsg}
              </p>
            )}

            <button
              type="submit"
              className="btn btn-primary btn-block"
              disabled={isSubmitting}
            >
              {isSubmitting
                ? "Submitting…"
                : isRegister
                  ? "Create Account"
                  : "Sign In"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
