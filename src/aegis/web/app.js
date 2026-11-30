"use strict";
const $ = (id) => document.getElementById(id);
let token = sessionStorage.getItem("aegis-token") || "",
  selected = null,
  proposal = null,
  approval = null;
function notice(text, error = false) {
  $("notice").textContent = text;
  $("notice").classList.toggle("error", error);
}
async function api(path, body, raw = false) {
  const response = await fetch(path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : `Request failed (${response.status})`,
    );
  }
  return raw ? response.text() : response.json();
}
function node(tag, text, cls) {
  const n = document.createElement(tag);
  n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
async function guarded(fn) {
  try {
    await fn();
  } catch (e) {
    notice(e.message, true);
  }
}
async function refresh() {
  const packets = await api("/incidents?limit=50");
  $("packets").replaceChildren();
  if (!packets.length)
    $("packets").append(
      node(
        "p",
        "No saved packets yet. Investigate a scenario to begin.",
        "empty",
      ),
    );
  for (const p of packets) {
    const b = node(
      "button",
      "",
      "packet" + (selected?.id === p.id ? " selected" : ""),
    );
    b.append(
      node(
        "span",
        p.source === "live" ? "LIVE LAB EVIDENCE" : "SYNTHETIC REPLAY",
        "tag " + p.source,
      ),
      node("strong", p.deployment),
      node("span", p.cause.replaceAll("_", " "), "packet-cause"),
      node("small", new Date(p.collected_at).toLocaleString()),
    );
    b.onclick = () => guarded(() => select(p.id));
    $("packets").append(b);
  }
  const events = await api("/audit");
  $("audit").replaceChildren();
  for (const e of events.slice(-20).reverse()) {
    const row = node("div", "", "audit-row");
    row.append(
      node("time", new Date(e.at).toLocaleString()),
      node("strong", e.action.replaceAll("_", " ")),
      node("span", e.actor),
    );
    $("audit").append(row);
  }
}
async function connect() {
  await api("/fixtures");
  sessionStorage.setItem("aegis-token", token);
  $("token").value = "";
  document.querySelector(".connection").classList.add("connected");
  $("connection-title").textContent = "Connected to your local workbench";
  const cases = await api("/fixtures");
  $("scenario").replaceChildren();
  for (const c of cases) {
    const o = node("option", c.name.replaceAll("-", " "));
    o.value = c.name;
    $("scenario").append(o);
  }
  $("scenario").disabled =
    $("investigate").disabled =
    $("refresh").disabled =
      false;
  await refresh();
  notice("Connected. Choose a scenario or inspect a saved evidence packet.");
}
async function select(id) {
  selected = await api(`/incidents/${id}`);
  proposal = approval = null;
  $("proposal").hidden = true;
  $("reviewed").checked = false;
  $("approve").disabled = $("export").disabled = true;
  const { snapshot: s, diagnosis: d } = selected;
  $("empty-detail").hidden = true;
  $("incident").hidden = false;
  $("source").textContent =
    s.source === "live" ? "Live Kubernetes lab evidence" : "Synthetic replay";
  $("source").className = "tag " + s.source;
  $("when").textContent = new Date(s.collected_at).toLocaleString();
  $("target").textContent = `${s.deployment.namespace} / ${s.deployment.name}`;
  $("cause").textContent = d.cause.replaceAll("_", " ");
  $("cause").className = "cause " + d.cause;
  $("certainty").textContent =
    d.certainty === "observed"
      ? "Observed symptom · underlying cause may need investigation"
      : "Insufficient evidence · manual investigation required";
  $("summary").textContent = d.summary;
  $("evidence").replaceChildren();
  for (const f of d.evidence) {
    const row = node("div", "", "finding");
    row.append(node("code", f.ref), node("span", f.fact));
    $("evidence").append(row);
  }
  $("checks").replaceChildren(...d.next_checks.map((c) => node("li", c)));
  $("propose").disabled = !d.rollback_candidate || s.source !== "synthetic";
  $("boundary").textContent =
    s.source === "live"
      ? "Live packet: review evidence here. Planning and execution stay in the isolated CLI workflow with dedicated credentials."
      : d.rollback_candidate
        ? "Candidate only. Review and approval are required before an artifact can be exported."
        : "No rollback proposal is permitted for this evidence.";
  await refresh();
  notice(
    "Evidence loaded. Review the observations before considering a change.",
  );
}
function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("connect-form").onsubmit = (event) => {
  event.preventDefault();
  token = $("token").value.trim();
  guarded(connect);
};
$("refresh").onclick = () => guarded(refresh);
$("investigate").onclick = () =>
  guarded(async () => {
    $("investigate").disabled = true;
    try {
      const packet = await api("/incidents", { fixture: $("scenario").value });
      await select(packet.id);
    } finally {
      $("investigate").disabled = false;
    }
  });
$("propose").onclick = () =>
  guarded(async () => {
    $("propose").disabled = true;
    try {
      proposal = await api(`/incidents/${selected.id}/demo-plan`, {});
      const p = proposal.plan;
      $("risk").textContent = p.risk;
      $("plan-target").textContent =
        `${p.context}/${p.namespace}/${p.deployment} · UID ${p.uid}`;
      $("before").textContent = p.before_image;
      $("after").textContent = p.after_image;
      $("expiry").textContent = new Date(p.expires_at).toLocaleString();
      $("review-hash").textContent = proposal.review_hash;
      $("patch").textContent = JSON.stringify(p.patch, null, 2);
      $("reviewed").checked = false;
      $("approve").disabled = $("export").disabled = true;
      $("proposal").hidden = false;
      $("proposal").scrollIntoView({ behavior: "smooth", block: "start" });
      notice(
        "Proposal created. Inspect the exact target, patch preconditions, and risk before approving.",
      );
      await refresh();
    } finally {
      $("propose").disabled = false;
    }
  });
$("reviewed").onchange = () => {
  $("approve").disabled = !$("reviewed").checked || !!approval;
};
$("approve").onclick = () =>
  guarded(async () => {
    $("approve").disabled = true;
    try {
      const result = await api(`/plans/${proposal.plan.id}/approve`, {
        actor: "local-workbench-reviewer",
        review_hash: proposal.review_hash,
      });
      approval = result.approval_token;
      $("export").disabled = false;
      notice(
        "Exact plan approved for one synthetic artifact export. No cluster change was made.",
      );
      await refresh();
    } catch (e) {
      $("approve").disabled = false;
      throw e;
    }
  });
$("export").onclick = () =>
  guarded(async () => {
    $("export").disabled = true;
    const artifact = await api(`/plans/${proposal.plan.id}/export`, {
      token: approval,
    });
    approval = null;
    download(
      `aegis-${proposal.plan.id}.json`,
      JSON.stringify(artifact, null, 2),
      "application/json",
    );
    notice(
      "Guarded patch exported. Approval consumed. Synthetic evidence cannot authorize a live execution.",
    );
    await refresh();
  });
$("report").onclick = () =>
  guarded(async () =>
    download(
      `aegis-incident-${selected.id}.md`,
      await api(`/incidents/${selected.id}/report`, undefined, true),
      "text/markdown",
    ),
  );
if (token) guarded(connect);
