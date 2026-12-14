import { useEffect, useState } from "react";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export default function App() {
  const [health, setHealth] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function checkHealth() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/health`);
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.detail?.database || body.detail || "API health check failed");
      }
      setHealth(body);
    } catch (err) {
      setHealth(null);
      setError(err.message || "Unable to connect to the API");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    checkHealth();
  }, []);

  return (
    <main className="page">
      <section className="panel">
        <p className="eyebrow">AUreka · IPO automation</p>
        <h1>IPO Note & Investment Working</h1>
        <p className="intro">
          Development foundation — API and PostgreSQL connectivity check.
        </p>

        <div className="status-row">
          <span>Backend and database</span>
          <strong className={health ? "ok" : error ? "bad" : "pending"}>
            {loading ? "Checking…" : health ? "Connected" : "Not connected"}
          </strong>
        </div>

        {health && (
          <pre>{JSON.stringify(health, null, 2)}</pre>
        )}
        {error && <p className="error">Connection error: {String(error)}</p>}

        <button onClick={checkHealth} disabled={loading}>
          {loading ? "Checking…" : "Check connection again"}
        </button>
      </section>
    </main>
  );
}
