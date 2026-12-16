export const validationStatus = {
  policy_violation: 'Policy violation',
  verified_discrepancy: 'Mismatch found',
  potential_risk: 'Approval needed',
  cannot_validate: 'Information needed',
  passed: 'Passed',
} as const

export type FindingStatus = keyof typeof validationStatus
