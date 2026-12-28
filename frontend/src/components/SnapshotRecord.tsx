import { ArrowUpRight, Database } from 'lucide-react';
import type { SnapshotEvidence } from '../types';

const official = (url?: string | null) => {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' && ['gis.fdot.gov', 'data.cityofgainesville.org'].includes(parsed.host) ? url : null;
  } catch { return null; }
};

export default function SnapshotRecord({ evidence, limitations = [] }: { evidence: SnapshotEvidence; limitations?: string[] }) {
  const source = official(evidence.source_url);
  return <div className="result-card snapshot-record" aria-label="Snowflake snapshot evidence">
    <div className="result-heading"><span className="eyebrow"><Database size={14} /> SNOWFLAKE · PINNED SNAPSHOT</span>
      <span className={'result-badge ' + (evidence.status === 'UNAVAILABLE' ? 'unavailable' : '')}>{evidence.status.replace('_', ' ').toLowerCase()}</span></div>
    {evidence.status === 'OBSERVED' && evidence.value != null &&
      <div className="measurement"><strong>{evidence.value.toLocaleString()}</strong><span>{evidence.unit}</span></div>}
    {evidence.status === 'UNAVAILABLE' && <p className="no-data">No observed value returned. A missing record is not zero.</p>}
    <dl>
      <div><dt>Snapshot</dt><dd>{evidence.snapshot_id}</dd></div>
      {evidence.feature_id && <div><dt>Source record</dt><dd>{evidence.feature_id}</dd></div>}
      {evidence.metric && <div><dt>Observation</dt><dd>{evidence.metric} · {evidence.year}</dd></div>}
      {evidence.source_field && <div><dt>Source field</dt><dd>{evidence.source_field}</dd></div>}
      {evidence.payload_sha256 && <div><dt>Content hash</dt><dd className="snapshot-hash">{evidence.payload_sha256}</dd></div>}
      {evidence.retrieved_at_utc && <div><dt>Queried at</dt><dd>{new Date(evidence.retrieved_at_utc).toLocaleString()}</dd></div>}
      <div><dt>Guard</dt><dd>{evidence.guard_status}</dd></div>
    </dl>
    {source && <a href={source} target="_blank" rel="noopener noreferrer">Open official source <ArrowUpRight size={13} /></a>}
    {evidence.status === 'CANDIDATE_ONLY' && <>
      <p className="result-description">Candidate proximity does not establish that two records describe the same entity.</p>
      {evidence.candidates.length ? <ul className="snapshot-candidates">{evidence.candidates.map(row => <li key={row.segment_id}>
        <span>{row.segment_id} · {row.distance_m.toFixed(2)} m</span>{official(row.source_url) && <a href={official(row.source_url)!} target="_blank" rel="noopener noreferrer">Source</a>}
      </li>)}</ul> : <p>No FDOT segment candidates within 100 metres.</p>}
    </>}
    {limitations.length > 0 && <ul className="snapshot-limitations">{limitations.map(text => <li key={text}>{text}</li>)}</ul>}
  </div>;
}
