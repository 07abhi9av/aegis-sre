# Threat model

## Trust and assets

This version is a single-user local workbench on a trusted Mac. Assets are the local lab credentials, incident metadata, baseline image identity, plan integrity, approval capability, and local action history. The OS user, installed kubectl binary, Python runtime, package dependencies, and manually selected dedicated lab kubeconfig are trusted. A process running as the same OS user can edit the database, replace the executable, or bypass the CLI. This is not a multi-tenant or independently authenticated approval system.

All pod-originated content, labels, event/log text, model responses, and network input are untrusted. Actor names record local attribution; they are not verified identities. A single API bearer token protects the replay API, not role separation between investigators and approvers.

## Threats and controls

| Threat | Control in this slice | Residual limitation |
|---|---|---|
| Accidental employer/production access | No discovery of default kubeconfig. Explicit lab file; fixed `kind-aegis`, `aegis-demo`; HTTPS loopback IP only; no proxy URL or credential plugins | Local tunnels can point to remote systems; local naming is not proof of ownership. Use only a disposable generated kind config |
| Read credentials used for mutation | Collector only exposes fixed `config view` and `get` commands; read-only lab Role; no executor | Lab setup uses a separate admin kubeconfig; keep it separate. kubectl and filesystem are trusted |
| Prompt injection through logs/events/annotations | Those fields never survive normalization; model receives only classification enum, certainty, proposal flag, and reference paths | Model prose may still be incorrect or contain instructions. Display as untrusted and do not execute it |
| Model invents remediation | No tool calling, no model input to planner, schema rejects extra fields, references must belong to evidence packet | Citation membership does not verify a statement's meaning |
| Exfiltration or paid model calls | No provider by default; fixed 127.0.0.1 Ollama address, no proxies or redirects; no model download | A separately configured daemon could use upstream services. Use an installed local model in local-only mode |
| Wrong workload selected | Owner UID/controller checks, full current-template match, fixed namespace, validated names | Unsupported admission mutations may produce abstention; RBAC is the real cluster security boundary |
| Stale review / replacement resource | Five-minute evidence/plan TTL, complete plan hash, live recollection, UID/resourceVersion/container/image JSON Patch tests | No atomic snapshot across Pods/ReplicaSets/Deployment; business compatibility is human-reviewed |
| Unapproved or replayed export | High-entropy one-time approval token stored as SHA-256; transactional state transitions and constant-time token comparison | Exported files can be copied. No apply-time expiry or live execution is provided |
| Approval token leakage | Tokens omitted from audit; CLI reads token from environment rather than command-line argument; API request body, no access log | Shell environment/history, terminal capture, OS inspection, or user-written files can still leak tokens |
| Secret leakage in collected errors | Raw kubectl stderr is not emitted; arbitrary messages and configuration values not persisted | Whole Pod/Deployment objects temporarily enter memory. Image/name/UID metadata remains visible locally |
| Local API misuse | Bind 127.0.0.1, minimum-length bearer token, no permissive CORS, no live kubeconfig endpoint or shell execution | No TLS, rate limits, federated auth, or hardened shared-network deployment |
| Local history tampering | Atomic successful transition history; database file mode 0600 | History is not append-only against the OS user, encrypted, signed, or tamper-evident. Denied attempts are returned as errors, not persisted audit entries |
| Denial of service | 5-second kubectl request timeout, 10-second subprocess timeout, 30-second collection window, 100 normalized pod cap, 2 MB post-read response cap | Captured subprocess/HTTP responses are buffered before size checks. Not a hardened resource boundary for hostile clusters |

## Explicit exclusions

No Secrets API, log collection, node exec, pod exec, application traffic capture, cloud credentials, production writes, LLM tool access, automated patch application, credential vault, or employer data is included. Avoid importing real incident dumps into fixtures. All committed incident examples are authored synthetic data.

Before a production pilot, separate identities and roles, implement an isolated executor or GitOps PR flow, enforce policy at execution, sign image/baseline provenance as required, externalize audit storage, add bounded streaming collection, and measure failure/recovery behavior under real cluster conditions. These are future requirements, not current guarantees.
