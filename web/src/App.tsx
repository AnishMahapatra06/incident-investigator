import { useEffect, useState } from "react";

type Incident = { start: number; end: number; metrics: string[] };
type Diagnosis = { root_cause: string; evidence: string[]; proposed_fix: string; seconds: number; steps?: string[] };
type Job = {
  id: number; fault: string; seed: number; status: string; error?: string; agent_error?: string;
  result?: { lstm: Incident[]; zscore: Incident[] }; diagnosis?: Diagnosis; decision?: string;
};

const FAULTS: Record<string, string> = { bad_deploy: "Bad deployment", memory_leak: "Memory leak", traffic_spike: "Traffic spike" };
const words = (s: string) => s.replaceAll("_", " ");

async function api<T>(path: string, method = "GET"): Promise<T> {
  const res = await fetch("/api" + path, { method });
  if (!res.ok) throw new Error(`Request failed (${res.status}). Check that the API is running.`);
  return res.json();
}

function Trace({ name, values, incidents }: { name: string; values: number[]; incidents: Incident[] }) {
  const min = Math.min(...values), span = Math.max(...values) - min || 1;
  const points = values.map((v, i) => `${i},${56 - ((v - min) / span) * 52}`).join(" ");
  return (
    <figure>
      <figcaption>{words(name)}</figcaption>
      <svg viewBox={`0 0 ${values.length} 60`} preserveAspectRatio="none" role="img" aria-label={`${words(name)} over time`}>
        {incidents.map((i) => <rect key={i.start} x={i.start} width={i.end - i.start + 1} height="60" />)}
        <polyline points={points} />
      </svg>
    </figure>
  );
}

export default function App() {
  const [job, setJob] = useState<Job>();
  const [metrics, setMetrics] = useState<Record<string, number[]>>();
  const [error, setError] = useState("");

  const working = job && !job.diagnosis && !job.agent_error &&
    (job.status === "queued" || job.status === "running" || (job.status === "done" && job.result!.lstm.length > 0));

  useEffect(() => {
    if (!working) return;
    const timer = setTimeout(() => {
      api<Job>(`/jobs/${job.id}`).then((j) => { setJob(j); setError(""); })
        .catch((e) => { setError(e.message); setJob({ ...job }); });
    }, 1500);
    return () => clearTimeout(timer);
  }, [job, working]);

  async function run(fault: string) {
    setError(""); setJob(undefined); setMetrics(undefined);
    const seed = Math.floor(Math.random() * 1000);
    try {
      const data = await api<{ metrics: Record<string, number[]> }>(`/scenarios/${fault}?seed=${seed}`);
      setMetrics(data.metrics);
      const { id } = await api<{ id: number }>(`/jobs/${fault}?seed=${seed}`, "POST");
      setJob({ id, fault, seed, status: "queued" });
    } catch (e) { setError((e as Error).message); }
  }

  async function decide(decision: string) {
    try {
      await api(`/jobs/${job!.id}/decision/${decision}`, "POST");
      setJob({ ...job!, decision });
    } catch (e) { setError((e as Error).message); }
  }

  const d = job?.diagnosis;
  return (
    <main>
      <h1>Incident Investigator</h1>
      <p>Inject a fault into a simulated server and see what the agent concludes.</p>
      <nav>
        {Object.entries(FAULTS).map(([key, label]) => (
          <button key={key} disabled={!!working} onClick={() => run(key)}>{label}</button>
        ))}
      </nav>
      {error && <p className="alert">{error}</p>}
      {metrics && (
        <section>
          {Object.entries(metrics).map(([name, values]) => <Trace key={name} name={name} values={values} incidents={job?.result?.lstm ?? []} />)}
        </section>
      )}
      <div aria-live="polite">
        {working && <p>{job.status === "done" ? "Anomaly found. The agent is investigating…" : "Looking for anomalies…"}</p>}
        {job?.status === "failed" && <p className="alert">Detection failed: {job.error}</p>}
        {job?.agent_error && <p className="alert">The agent failed: {job.agent_error}</p>}
        {job?.status === "done" && job.result!.lstm.length === 0 && <p>No anomaly detected. Run another fault.</p>}
        {d && (
          <article>
            <h2>Likely cause: {words(d.root_cause)}</h2>
            <ul>{d.evidence.map((e) => <li key={e}>{e}</li>)}</ul>
            <h3>Proposed fix</h3>
            <p>{d.proposed_fix}</p>
            <small>Checked with {d.steps?.map(words).join(", ")} in {d.seconds} seconds.</small>
            {job.decision
              ? <p><strong>Fix {job.decision}.</strong> The decision is saved; nothing is run on a server.</p>
              : <nav><button onClick={() => decide("approved")}>Approve fix</button><button onClick={() => decide("rejected")}>Reject fix</button></nav>}
          </article>
        )}
      </div>
    </main>
  );
}
