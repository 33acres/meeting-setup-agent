const state = {
  meetingId: null,
  record: null,
};

const el = {
  title: document.querySelector("#title"),
  counterparty: document.querySelector("#counterparty"),
  schedule: document.querySelector("#schedule"),
  timezone: document.querySelector("#timezone"),
  evidence: document.querySelector("#evidence"),
  refs: document.querySelector("#refs"),
  reply: document.querySelector("#reply"),
  status: document.querySelector("#status"),
  commit: document.querySelector("#commit"),
  message: document.querySelector("#message"),
  refresh: document.querySelector("#refresh"),
};

async function loadInitial() {
  const response = await fetch("/api/meeting-specs");
  const records = await response.json();
  state.record = records[0];
  state.meetingId = state.record.meeting_spec.id;
  render();
}

async function refresh() {
  if (!state.meetingId) {
    await loadInitial();
    return;
  }
  const response = await fetch(`/api/meeting-specs/${state.meetingId}`);
  state.record = await response.json();
  render();
}

async function commit() {
  el.commit.disabled = true;
  el.message.textContent = "Commit実行中です";
  const response = await fetch(`/api/meeting-specs/${state.meetingId}/commit`, { method: "POST" });
  const result = await response.json();
  state.record = result.record;
  el.message.textContent = result.message;
  render();
}

function render() {
  const record = state.record;
  if (!record) return;

  const spec = record.meeting_spec;
  const refs = record.external_refs;
  el.title.textContent = spec.title;
  el.counterparty.textContent = `${spec.counterparty.name} <${spec.counterparty.email}>`;
  el.schedule.textContent = `${formatDate(spec.start_datetime)} - ${formatDate(spec.end_datetime)}`;
  el.timezone.textContent = spec.timezone;
  el.refs.textContent = JSON.stringify(refs, null, 2);
  el.reply.textContent = record.reply_text || "Jicoo承認後に生成されます。";

  el.status.textContent = refs.jicoo_status;
  el.status.className = `status ${refs.jicoo_status.toLowerCase()}`;
  el.commit.disabled = ["REQUESTED", "CONFIRMED"].includes(refs.jicoo_status);

  el.evidence.innerHTML = "";
  for (const item of spec.evidence) {
    const node = document.createElement("div");
    node.className = "evidence-item";
    node.innerHTML = `<blockquote></blockquote><p></p>`;
    node.querySelector("blockquote").textContent = item.quote;
    node.querySelector("p").textContent = item.reason;
    el.evidence.appendChild(node);
  }
}

function formatDate(value) {
  return new Intl.DateTimeFormat("ja-JP", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

el.commit.addEventListener("click", commit);
el.refresh.addEventListener("click", refresh);
loadInitial().catch((error) => {
  el.message.textContent = error.message;
});
