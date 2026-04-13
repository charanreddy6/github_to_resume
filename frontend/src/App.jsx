import React, { useState } from 'react'

export default function App() {
  const [githubId, setGithubId] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const handleGenerate = async () => {
    const id = githubId.trim()
    if (!id) { setError('Please enter a GitHub username.'); return }
    setError(''); setSuccess(''); setLoading(true)
    try {
      const response = await fetch('http://localhost:8000/generate-resume', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ github_id: id }),
      })
      if (!response.ok) {
        const err = await response.json()
        throw new Error(err.detail || 'Failed to generate resume')
      }
      const blob = await response.blob()
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${id}_resume.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      window.URL.revokeObjectURL(url)
      setSuccess('Resume downloaded successfully.')
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{ minHeight: '100vh', background: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div style={{ textAlign: 'center' }}>
        <h2 style={{ fontFamily: 'Arial, sans-serif', marginBottom: '24px', fontWeight: '600', color: '#111' }}>
          GitHub Resume Builder
        </h2>
        <div style={{ display: 'flex', gap: '8px', justifyContent: 'center' }}>
          <input
            type="text"
            placeholder="Enter GitHub username"
            value={githubId}
            onChange={e => setGithubId(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !loading && handleGenerate()}
            disabled={loading}
            style={{
              padding: '10px 14px',
              fontSize: '14px',
              border: '1px solid #ccc',
              borderRadius: '12px',
              width: '260px',
              outline: 'none',
              fontFamily: 'Arial, sans-serif',
            }}
          />
          <button
            onClick={handleGenerate}
            disabled={loading}
            style={{
              padding: '10px 20px',
              fontSize: '14px',
              background: loading ? '#999' : '#111',
              color: '#fff',
              border: 'none',
              borderRadius: '12px',
              cursor: loading ? 'not-allowed' : 'pointer',
              fontFamily: 'Arial, sans-serif',
            }}
          >
            {loading ? 'Generating...' : 'Generate Resume'}
          </button>
        </div>
        {error && <p style={{ color: 'red', marginTop: '12px', fontSize: '13px', fontFamily: 'Arial, sans-serif' }}>{error}</p>}
        {success && <p style={{ color: 'green', marginTop: '12px', fontSize: '13px', fontFamily: 'Arial, sans-serif' }}>{success}</p>}
      </div>
    </div>
  )
}
