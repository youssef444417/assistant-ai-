import { motion } from 'framer-motion'
import { useMemo, useState } from 'react'
import prologicLogo from '../assets/logo-prologic.png'
import { loginRequest, registerRequest, setStoredToken } from '../services/api'
import './Login.css'

export default function Login({ onLoginSuccess, notice = '' }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [mode, setMode] = useState('login')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(notice)

  const emailValid = useMemo(
    () => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()),
    [email],
  )
  const passwordValid = password.length >= 8
  const nameValid = mode !== 'register' || fullName.trim().length >= 2
  const isFormValid = emailValid && passwordValid && nameValid

  async function handleSubmit(event) {
    event.preventDefault()
    if (!isFormValid) return
    setError('')
    setLoading(true)

    try {
      const result = mode === 'login'
        ? await loginRequest(email.trim(), password)
        : await registerRequest(fullName.trim(), email.trim(), password)

      if (!result?.accessToken || !result?.user) {
        throw new Error('Authentication failed.')
      }

      setStoredToken(result.accessToken)
      onLoginSuccess(result.user)
    } catch (err) {
      const message =
        err.response?.data?.detail ||
        err.response?.data?.message ||
        err.message ||
        'Login failed. Check your credentials.'
      setError(typeof message === 'string' ? message : 'Login failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <motion.div
        className="login-card saas-card"
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45, ease: 'easeOut' }}
      >
        <div className="login-brand">
          <img src={prologicLogo} alt="Prologic Tunisia" className="login-logo" />
          <div>
            <h1>Prologic AI Proposal Generator</h1>
            <p>Enterprise presales engineering platform</p>
          </div>
        </div>

        <form className="login-form" onSubmit={handleSubmit}>
          {mode === 'register' && (
            <label className={`login-field${fullName.trim().length > 0 && !nameValid ? ' is-invalid' : ''}`}>
              <span>Full name</span>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Your full name"
                required
                autoComplete="name"
              />
              {fullName.trim().length > 0 && !nameValid && (
                <span className="field-hint-error">Enter at least 2 characters.</span>
              )}
            </label>
          )}

          <label className={`login-field${email.trim().length > 0 && !emailValid ? ' is-invalid' : ''}`}>
            <span>Email</span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              required
              autoComplete="email"
            />
            {email.trim().length > 0 && !emailValid && (
              <span className="field-hint-error">Enter a valid email address.</span>
            )}
          </label>

          <label className={`login-field${password.length > 0 && !passwordValid ? ' is-invalid' : ''}`}>
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              required
              minLength={8}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            />
            {password.length > 0 && !passwordValid && (
              <span className="field-hint-error">Password must be at least 8 characters.</span>
            )}
          </label>

          {error && <p className="login-error" role="alert">{error}</p>}

          <button type="submit" className="btn-primary login-submit" disabled={loading || !isFormValid}>
            {loading ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
          </button>
        </form>

        <p className="login-switch">
          {mode === 'login' ? (
            <>
              Need an account?{' '}
              <button type="button" className="link-button" onClick={() => setMode('register')}>
                Register
              </button>
            </>
          ) : (
            <>
              Already registered?{' '}
              <button type="button" className="link-button" onClick={() => setMode('login')}>
                Sign in
              </button>
            </>
          )}
        </p>
      </motion.div>
    </div>
  )
}
