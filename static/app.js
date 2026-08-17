const state = {
  meetingId: null,
  record: null,
  records: [],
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
  loadSchedules: document.querySelector("#load-schedules"),
  schedules: document.querySelector("#schedules"),
  meetingSelect: document.querySelector("#meeting-select"),
  form: document.querySelector("#meeting-form"),
  formDate: document.querySelector("#form-date"),
  formHour: document.querySelector("#form-hour"),
};

initializeTimeControls();

async function loadInitial() {
  const response = await fetch("/api/meeting-specs");
  const records = await response.json();
  state.records = records;
  state.record =
    records.find((record) => record.meeting_spec.id === state.meetingId) || records[records.length - 1];
  state.meetingId = state.record?.meeting_spec.id;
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

async function createMeeting(event) {
  event.preventDefault();
  const formData = new FormData(el.form);
  const startValue = buildStartDateTime(formData);
  if (!isQuarterHour(startValue)) {
    el.message.textContent = "開始日時の分は 00 / 15 / 30 / 45 から選んでください。";
    el.formDate.focus();
    return;
  }
  const payload = {
    title: formData.get("title"),
    counterparty_name: formData.get("counterparty_name"),
    start_datetime: new Date(startValue).toISOString(),
    duration_minutes: Number(formData.get("duration_minutes") || 30),
    memo: formData.get("memo") || "",
  };
  const response = await fetch("/api/meeting-specs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  state.record = await response.json();
  state.meetingId = state.record.meeting_spec.id;
  el.message.textContent = "MeetingSpecを作成しました";
  el.form.reset();
  document.querySelector("#form-duration").value = "30";
  setDefaultDateTime();
  await loadInitial();
}

function initializeTimeControls() {
  for (let hour = 0; hour < 24; hour += 1) {
    const option = document.createElement("option");
    option.value = String(hour).padStart(2, "0");
    option.textContent = `${String(hour).padStart(2, "0")}時`;
    el.formHour.appendChild(option);
  }
  setDefaultDateTime();
}

function setDefaultDateTime() {
  const date = new Date();
  const roundedMinutes = Math.ceil(date.getMinutes() / 15) * 15;
  date.setMinutes(roundedMinutes, 0, 0);
  el.formDate.value = toLocalDateValue(date);
  el.formHour.value = String(date.getHours()).padStart(2, "0");
  const minute = String(date.getMinutes()).padStart(2, "0");
  const minuteInput = document.querySelector(`input[name="start_minute"][value="${minute}"]`);
  if (minuteInput) minuteInput.checked = true;
}

function buildStartDateTime(formData) {
  const date = formData.get("start_date");
  const hour = formData.get("start_hour");
  const minute = formData.get("start_minute");
  return `${date}T${hour}:${minute}`;
}

function isQuarterHour(value) {
  const date = new Date(value);
  return !Number.isNaN(date.getTime()) && [0, 15, 30, 45].includes(date.getMinutes());
}

function toLocalDateTimeValue(date) {
  const pad = (number) => String(number).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}

function toLocalDateValue(date) {
  const pad = (number) => String(number).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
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

async function loadSchedules() {
  el.schedules.textContent = "空き枠を取得中です";
  const response = await fetch(`/api/meeting-specs/${state.meetingId}/available-schedules`);
  const result = await response.json();
  renderSchedules(result.schedules || []);
}

async function selectSchedule(startedAt) {
  const response = await fetch(`/api/meeting-specs/${state.meetingId}/schedule`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ started_at: startedAt }),
  });
  state.record = await response.json();
  el.message.textContent = "候補日時を更新しました";
  render();
}

function render() {
  const record = state.record;
  if (!record) return;
  renderSelect();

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

function renderSelect() {
  el.meetingSelect.innerHTML = "";
  for (const record of state.records) {
    const option = document.createElement("option");
    option.value = record.meeting_spec.id;
    option.textContent = `${record.meeting_spec.title} / ${record.external_refs.jicoo_status}`;
    option.selected = record.meeting_spec.id === state.meetingId;
    el.meetingSelect.appendChild(option);
  }
}

function renderSchedules(schedules) {
  el.schedules.innerHTML = "";
  if (!schedules.length) {
    el.schedules.textContent = "この範囲に空き枠はありません。";
    return;
  }
  for (const schedule of schedules.slice(0, 12)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "schedule-button";
    button.textContent = `${formatDate(schedule.started_at)} / 残り${schedule.remaining_capacity}`;
    button.addEventListener("click", () => selectSchedule(schedule.started_at));
    el.schedules.appendChild(button);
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
el.loadSchedules.addEventListener("click", loadSchedules);
el.form.addEventListener("submit", createMeeting);
el.meetingSelect.addEventListener("change", async () => {
  state.meetingId = el.meetingSelect.value;
  await refresh();
});
loadInitial().catch((error) => {
  el.message.textContent = error.message;
});
