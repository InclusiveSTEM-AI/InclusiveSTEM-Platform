import { useEffect, useState } from 'react'

// Quality checks are shown exactly as the backend reports them. "PASS" means
// the available evidence satisfied a check; it is not a claim that the document
// is educationally effective. Heuristic confidence is never called accuracy.
const STATUS_HELP = {
  PASS: 'The available evidence satisfied this check.',
  WARNING: 'Something is uncertain or incomplete and should be reviewed.',
  FAILED: 'A required output is missing or malformed.',
  NOT_EVALUATED: 'The information needed to judge this check is not available.',
}
const STATUS_LABEL = {
  PASS: 'Pass',
  WARNING: 'Warning',
  FAILED: 'Failed',
  NOT_EVALUATED: 'Not evaluated',
}

function percent(value) {
  return typeof value === 'number' && Number.isFinite(value) ? Math.round(value * 1000) / 10 + '%' : '—'
}

export default function QualityReport({ doc, api, onSource }) {
  const [report, setReport] = useState(null)
  const [classifier, setClassifier] = useState(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    setReport(null); setClassifier(null); setErr('')
    if (!doc) return
    api('/api/quality/' + doc.id).then(setReport).catch(error => setErr('Could not load the quality report (' + error.message + ').'))
    api('/api/classifier').then(setClassifier).catch(() => setClassifier(null))
  }, [doc?.id])

  if (!doc) {
    return (
      <>
        <h2>Accessibility Quality Report</h2>
        <div className="empty">Open a document from Home or Analysis first.</div>
      </>
    )
  }
  if (err) {
    return <><h2>Accessibility Quality Report</h2><div className="error-box" role="alert"><p>{err}</p></div></>
  }
  if (!report) {
    return <><h2>Accessibility Quality Report</h2><p className="status-line" role="status"><span className="spinner" /> Running document checks…</p></>
  }

  const summary = report.summary || {}
  const docMethod = report.classifier || {}
  const metrics = classifier?.metrics

  return (
    <div className="quality">
      <h2>Accessibility Quality Report</h2>
      <p>
        Checks for <b>{report.name}</b>. These statuses describe extraction and representation
        checks, not educational effectiveness. The original heuristic “confidence” value is not
        a calibrated probability and is labelled as such below.
      </p>

      <section className="card">
        <h3>Summary</h3>
        <div className="quality-summary">
          {['PASS', 'WARNING', 'FAILED', 'NOT_EVALUATED'].map(status => (
            <div key={status} className={'quality-stat ' + status}>
              <b>{summary[status] || 0}</b>
              <span>{STATUS_LABEL[status]}</span>
            </div>
          ))}
          <div className="quality-stat neutral">
            <b>{summary.elements || 0}</b>
            <span>content elements</span>
          </div>
        </div>
        <p className="muted">{STATUS_HELP.PASS} {STATUS_HELP.WARNING} {STATUS_HELP.FAILED} {STATUS_HELP.NOT_EVALUATED}</p>
        <p className="muted">Report generated: {report.generated_at}. Checks run on this saved document; re-upload to reflect pipeline changes.</p>
      </section>

      <section className="card" aria-labelledby="document-checks-heading">
        <h3 id="document-checks-heading">Document-level checks</h3>
        <ul className="check-list">
          {report.checks.map(check => (
            <li key={check.id} className={'quality-check ' + check.status}>
              <div className="check-head">
                <span className={'status-pill ' + check.status}>{STATUS_LABEL[check.status]}</span>
                <b>{check.title}</b>
              </div>
              <p>{check.detail}</p>
              {check.element_ids?.length > 0 && (
                <div className="check-links">
                  <span className="muted">Related elements:</span>
                  {check.element_ids.map(id => (
                    <button key={id} className="link" onClick={() => onSource?.(id)}>{id}</button>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>

      <section className="card" aria-labelledby="classifier-heading">
        <h3 id="classifier-heading">Classifier status</h3>
        <p>
          <b>Method used for this document:</b> {docMethod.method || 'not recorded'}.
          {' '}{docMethod.reason || 'No further classifier diagnostics were recorded.'}
        </p>
        {classifier ? (
          <>
            <p>
              <b>Runtime classifier:</b> {classifier.method === 'xgboost' ? 'XGBoost model loaded' : 'Rule-based classification'}.
              {' '}{classifier.reason}
            </p>
            {classifier.method === 'xgboost' && (
              <p className="notice">
                {classifier.production_ready                  ? 'The loaded model is marked production-ready by its metadata. That marker is only as trustworthy as the dataset and evaluation behind it.'
                  : 'The loaded model is not marked production-ready. Its scores must not be presented as validated confidence.'}
                {classifier.warning && ' ' + classifier.warning}
              </p>
            )}
            {classifier.method !== 'xgboost' && classifier.demo_model_present && (
              <p className="notice">
                A synthetic demo model exists on disk, but it is deliberately not loaded because
                it is not production-ready. Set <code>CLASSIFIER_META</code> and
                {' '}<code>CLASSIFIER_ALLOW_SYNTHETIC=1</code> only to test inference.
              </p>
            )}
            {metrics ? (
              <div>
                <h4>Recorded evaluation metrics (from model metadata)</h4>
                {classifier.training_kind === 'synthetic' && (
                  <p className="notice" role="note">
                    These metrics come from synthetic demo data. They are not evidence of
                    real-world performance and must not be cited as such.
                  </p>
                )}
                <div className="table-wrap">
                  <table>
                    <caption>Model scores are not calibrated probabilities.</caption>
                    <thead><tr><th scope="col">Measure</th><th scope="col">Value</th></tr></thead>
                    <tbody>
                      <tr><td>Accuracy</td><td>{percent(metrics.accuracy)}</td></tr>
                      <tr><td>Macro precision</td><td>{percent(metrics.macro_precision)}</td></tr>
                      <tr><td>Macro recall</td><td>{percent(metrics.macro_recall)}</td></tr>
                      <tr><td>Macro F1</td><td>{percent(metrics.macro_f1)}</td></tr>
                    </tbody>
                  </table>
                </div>
                <p className="muted">
                  Metadata path: <code>{classifier.meta_path}</code>. Trained: {classifier.trained_at || 'unknown'}.
                </p>
              </div>
            ) : (
              <p className="muted">
                No evaluation metrics are available to display. No accuracy or calibration is claimed.
              </p>
            )}
          </>
        ) : <p className="muted">Classifier status is unavailable.</p>}
      </section>

      <details className="card">
        <summary>Element-level checks and heuristic scores</summary>
        <p className="muted">
          “Heuristic score” is the legacy rule-based value. It is not a probability and was not
          calibrated against a labelled dataset.
        </p>
        {report.elements.map(element => (
          <article key={element.id} className="element-report">
            <h4>
              <span className="tag">{element.type}</span> {element.id}
              <span className="muted"> · page {element.page} · review: {element.review || 'none'}</span>
            </h4>
            <p className="muted">
              Heuristic score: {element.heuristic_confidence == null ? 'not available' : element.heuristic_confidence}
              {' '}(not a calibrated probability)
            </p>
            {element.checks.length === 0 ? <p className="muted">No element-level checks recorded.</p> : (
              <ul className="mini-check-list">
                {element.checks.map((check, index) => (
                  <li key={index}>
                    <span className={'status-pill ' + check.status}>{STATUS_LABEL[check.status] || check.status}</span>
                    {' '}{check.check || check.title || 'Check'}
                    {check.detail && <span className="muted"> — {check.detail}</span>}
                  </li>
                ))}
              </ul>
            )}
          </article>
        ))}
      </details>

      <p className="muted">{report.note}</p>
    </div>
  )
}
