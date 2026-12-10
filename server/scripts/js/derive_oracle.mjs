// Reads a workspace as JSON on stdin and prints what the frontend's own code derives from it: task costs, resolved
// reports, lake statuses and the budget rows. tests/db/test_derived_views.py compares this with the SQL views.
import { calculateBudgetSummary, buildSiteBudgetRows } from '../../../app/src/domain/budget.js'
import { isTaskOverdue } from '../../../app/src/domain/tasks.js'
import { deriveWorkspace } from '../../../app/src/domain/siteState.js'
import { dashboardSites } from '../../../app/src/data/pilotSites.js'
import { waterBodies } from '../../../app/src/data/waterBodies.js'

let input = ''
for await (const chunk of process.stdin) input += chunk
const workspace = JSON.parse(input)

if (workspace.listPilotSites) {
  console.log(JSON.stringify(dashboardSites.map((site) => ({ id: site.id, name: site.name, location: site.location, status: site.status, bbox: waterBodies[site.id].bbox, imageBox: site.imageBox, center: site.coordinates, areaHa: site.areaHa, outline: site.boundary, holes: site.boundaryHoles, reviewNote: site.reviewNote, boundarySource: site.boundarySource }))))
} else {
  const derived = deriveWorkspace(workspace)
  const rows = buildSiteBudgetRows(derived.sites, derived.tasks, workspace.siteBudgets, workspace.expenses)
  console.log(JSON.stringify({
    tasks: derived.tasks.map((task) => ({
      id: task.id, budget: task.budget, actualCost: task.actualCost, pendingCost: task.pendingCost,
      extraBudget: task.extraBudget, remainingBudget: task.remainingBudget, overdue: isTaskOverdue(task),
    })),
    reports: derived.communityReports.map((report) => ({ id: report.id, resolved: report.resolved })),
    sites: derived.sites.map((site) => ({ id: site.id, status: site.status, openReports: site.openReports })),
    budgetRows: rows,
    budgetSummary: calculateBudgetSummary(rows, derived.tasks),
  }))
}
