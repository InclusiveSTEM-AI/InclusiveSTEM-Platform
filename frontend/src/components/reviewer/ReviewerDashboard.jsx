import StaffShell from '../layout/StaffShell.jsx'
import ReviewQueue from './ReviewQueue.jsx'
import ResearchDashboard from '../research/ResearchDashboard.jsx'

const TABS = [['queue', 'Review queue'], ['research', 'Research metrics']]
export default function ReviewerDashboard({ route, go }) {
  return <StaffShell role="reviewer" title="Accessibility reviewer" tabs={TABS} route={route} go={go}>{tab => <>
    <h2>{TABS.find(t => t[0] === tab)[1]}</h2>
    {tab === 'queue' ? <ReviewQueue /> : <ResearchDashboard canImport={false} />}
  </>}</StaffShell>
}
