# Windows all-users safety design

**Status** Proposed only. No all-users operation is implemented or authorized by this design. Existing commands and the browser continue to target the signed-in Windows user for Store apps.

## Scope

Treat these as two separate decisions.

- Removing an installed Store app from existing accounts can affect other people's apps and local data.
- Removing the provisioned package changes what future accounts receive. It must never be inferred from a request to change existing accounts.

A future CLI-only feature would require an explicit scope for each operation. No implicit elevation, UI toggle, wildcard removal, classic uninstallers or silent approval. Retain the current protections for core apps and deny unknown, framework, dependency, security, managed and non-removable packages. Start with an explicit allowlist of tested, safe-rated Store apps.

## Review and authorization

1. Default to a read-only inventory. Report incomplete visibility and block execution when privileges or package information are insufficient. Never fall back to a smaller scope silently.
2. Require explicit catalog IDs. Show the machine, exact package identity and version, affected account count, future-account impact, possible data loss and recovery limits. Avoid printing account names or identifiers in logs.
3. Require an administrator on an authorized test or managed machine, an independently verified recovery plan, and fresh interactive confirmation naming the machine and scope. Reject unattended execution and generic confirmation flags.
4. Recheck the inventory and protection rules under the shared operation lock. Invalidate the review on any change. Stop on the first failure or cancellation, record each outcome and flag unattempted operations.
5. Keep a separate machine-level audit record with restricted access. Never offer ordinary per-user Restore for these operations. Explain when separate account recovery, reprovisioning or restoring a machine snapshot is required. Reinstallation cannot guarantee data recovery.

## Gates before implementation or release

- Resolve the scope and authorization policy in a dedicated review before implementing any privileged operation.
- Test refusal paths with fakes for missing permissions, unsupported packages, stale inventory, conflicting operations and partial failure.
- On a disposable Windows VM with a recoverable snapshot, test two existing accounts and one newly created account. Verify unchanged accounts, rollback and data behavior for each scope. Record OS build, package version and results without personal information.
- Keep this proposal separate from the current per-user packaging validation and release workflow.
