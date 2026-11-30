# Threat model

## Trust boundary

V1 is a single-user local workbench for a disposable lab. The OS user, filesystem, Python/kubectl binaries, dependency supply chain, and explicitly selected lab configurations are trusted. A process running as the same OS user can change the database, substitute a baseline, or bypass the application. Actor names are attribution strings, not independently verified identities. This is not two-person approval, multi-tenancy, or production authorization.

Untrusted inputs include workload-originated data, annotations, event/log messages, HTTP bodies, and model output. Assets include lab credentials, image identity, incident metadata, approval capability, workflow integrity, and history. Generated configs/tokens/database live in ignored paths. Never use employer credentials or raw production incident dumps.

| Threat | V1 control | Residual limit |
|---|---|---|
| Accidental production access | Explicit dedicated config; fixed context/namespace; HTTPS loopback IP only; no insecure TLS, proxies, or credential plugins | A local tunnel can front another system. Local naming is not proof of ownership; use only the generated disposable cluster |
| Read credential used to write | Fixed read collector; separate reader and executor ServiceAccounts; real reader patch and Secret requests are denied in experiment | Local OS user and kubectl binary are trusted |
| Over-broad remediation | Single named Deployment, digest-only policy, full plan hash, exact evidence binding, deterministic patch reconstruction | Kubernetes RBAC bounds verb/resource, not individual JSON fields. Executor code is trusted |
| Stale or recreated workload | Five-minute evidence/plan TTL; reader/writer identity comparison; server-enforced UID/resourceVersion/container/image tests | Resource collection is not atomic; approval is not a compatibility proof |
| Export capability used to execute | Separate approval purpose stored transactionally; no execution HTTP endpoint; synthetic execution approval refused | A user holding an admin config can independently bypass the product |
| Double execution / process crash | Durable token consumption before write; unique execution row; concurrent-claim tests; no automatic write retry | A crash can leave executing. Reconcile cluster state manually before issuing a fresh plan |
| Write reply lost | Uncertain state rather than retry or success; token remains consumed | Application cannot atomically commit SQLite and Kubernetes; uncertainty is inherent |
| Rollback accepted but service still broken | Poll read-only for complete rollout and exact running digest; verification_failed is distinct from success; independent demo ledger probes | Demo idempotency is not general application or financial correctness |
| Prompt injection | Free-text messages/logs/annotations discarded; model receives only classification enums, candidate flag and evidence-reference paths; model has no tools | Prose can still be wrong. Citation membership is not semantic verification |
| Exfiltration / paid inference | Model disabled by default; fixed loopback Ollama address, no proxies/redirects; no model download | A separately configured daemon may use upstream providers. Use a local model in local-only mode |
| Local API abuse / browser injection | Loopback binding, bearer authentication, no permissive CORS; static UI CSP; dynamic data rendered using textContent, not HTML injection | No network TLS, rate limits, federated auth, or hardened shared deployment. Browser tab session storage contains the bearer token |
| Credential leakage | Tokens excluded from audit/reports; CLI approval token supplied via environment; generated files mode 0600 and ignored | OS inspection, shell history, terminal captures, browser scripts, or copied files may still leak credentials |
| History tampering | Atomic successful transition events with private database file | Local history is not immutable, signed, encrypted, or tamper-evident. Pre-claim denials are errors; the harness records tested denials separately |
| Resource exhaustion | kubectl request/subprocess/collection timeouts; normalized pod and response-size limits; bounded verification polling | Responses are buffered before size checks; not a hardened hostile-cluster boundary |

## Recovery semantics

Exported files can be copied; export expiry cannot be enforced by Kubernetes from a JSON file. The optional executor checks expiry immediately before apply, but API processing can finish after that instant. The JSON Patch tests protect against intervening resource changes. No automatic retry is performed after a claim, even for uncertain outcomes. Inspect `aegis execution PLAN_ID`, collect fresh evidence, and reconcile observed state before any new approval.

Keep the dedicated executor config separate from the web process. Its RBAC permits patch on `payment-api` only and read-only workload inspection; it cannot list Secrets, exec into pods, delete namespaces, or patch other Deployments. The experiment's admin config exists solely for explicit lab setup/fault injection and is never loaded by the web server or ordinary collector.

## Production exclusions

No real financial transactions, employer data, production writes, log/Secret collection, remote cloud provisioning, model tool use, automatic memory/replica changes, or production compliance claim is included. Before a production pilot, independently authenticated roles, execution policy enforcement outside a trusted local process, supply-chain/baseline attestations, external audit, bounded streaming collection, and workload-specific verification remain necessary.
