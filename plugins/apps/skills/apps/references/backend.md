# Implement the backend for a mobile journey

Start from the repository's current backend and client. Trace one user action through the UI, API, authorization decision, durable change and response. Use the existing services unless a stated requirement calls for a different one. For a greenfield project, select the smallest backend that satisfies the agreed account, storage, data residency and offline needs. A device-only utility can keep its data local.

## Define a contract the mobile team can exercise

1. Write the actor, resource owner, permitted operation, expected result and failure states. Decide whether the operation completes locally or needs a server decision. Identify the trusted source for each state shown on screen.
2. Specify request fields, response shape, validation, stable identifiers, authentication and versioning. Define error codes the UI can map to corrective actions. Paginate large collections with a stable sort and a deterministic tie-breaker. Retain ordering and deduplicate when a live update arrives during pagination.
3. Model ownership, unique constraints, foreign keys, state transitions and indexing around real queries. If the domain requires exact monetary amounts, record currency with integer minor units or a suitable exact decimal type. Use server times for authoritative events and keep client observation times separately when needed.
4. Generate or write the client models in the project's normal location. Cover absent optional fields, unknown enum values and old clients sending an earlier request shape. Exercise the contract through the same client entry point the app uses.

## Build one vertical slice

For a field-service app, let a team member create a work order and attach a photo. Give the work order a client-generated operation ID. Persist the draft and its pending operation atomically on device if offline creation is supported. Display the draft immediately and show a pending indicator until the server accepts it.

At the API, derive the caller from the authenticated session, verify active team membership and validate the fields. Bind the idempotency key to the caller, operation and payload. Enforce uniqueness in the database and commit both the business change and its recorded result atomically. Replay the original result for a matching retry. Reject an incompatible payload reusing that key. For edits, compare the submitted version to the stored revision and return the current revision on conflict. Test a race between two callers and a network loss immediately after the commit.

For hosted Supabase, use client-safe credentials on device and server-only credentials inside trusted handlers. Apply explicit grants and row-level policies on exposed tables. Cover read, insert, update and delete separately. Exercise the policy with ordinary authenticated sessions. Test an authorized member, a second team, a revoked role and an unauthenticated caller. For another backend, apply equivalent checks at its API or datastore boundary. [Supabase row-level security](https://supabase.com/docs/guides/database/postgres/row-level-security)

## Manage files and external services

- Give an attachment a server-authorized owner and scoped storage key. Validate size and supported content, use private objects when required, and authorize downloads separately. Use bounded signed URLs if the product needs temporary links. Mark the work order's attachment ready only after upload confirmation. Reconcile interrupted uploads and expired or orphaned objects. [Supabase storage access control](https://supabase.com/docs/guides/storage/security/access-control)
- For an external action such as dispatching a notification, persist the business result and an outbox record in the same transaction. Let a worker perform the side effect with a stable operation key and bounded retries. Track provider acceptance and downstream delivery separately where the provider exposes both. An ambiguous timeout needs reconciliation before reissuing an irreversible action.
- Implement provider callbacks according to the provider's documented authentication mechanism. Persist the provider event ID, process duplicates and out-of-order callbacks deterministically, and match callbacks to the correct tenant. Use sandbox credentials and synthetic destinations for integration tests.

## Migrate and verify

1. Inspect deployed schema history and the oldest mobile build still supported. Add a compatible table or nullable field first. Deploy support for both old and new shapes, backfill in restartable batches, verify counts and invariants, then enforce constraints. Remove an old field only after supported clients have stopped using it.
2. Test migrations from both an empty local database and a sanitized prior schema with representative rows. Verify grants, indexes and policies after migration. For a large table, inspect the query plan and evaluate locks. Test recovery using a disposable database and a verified backup. [Supabase migration workflow](https://supabase.com/docs/guides/deployment/database-migrations)
3. Run the happy path from the mobile app through the real local or staging API and database. Repeat with an expired session, denied ownership, duplicate request, interrupted upload and concurrent edit. Query the resulting records using a scoped test identity and confirm exactly which writes and side effects occurred.
4. Record the client build, schema revision, API environment, fixture IDs and test outcome. Distinguish mocked provider behavior from an actual sandbox integration. Report unverified live behavior as such.
